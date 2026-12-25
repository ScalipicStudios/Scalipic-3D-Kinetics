// Zolt 3D Studio - Unity import helpers (TEMPLATE, NOT YET TESTED).
// Target: Unity 6000.7.1f1 + HDRP.
// Copy into the Unity project at Assets/Editor/ZoltUnityImport.cs.
// Only assets under ZoltRoot are processed, so other project content is untouched.
//
// What it does:
//  - Models: 1:1 scale (file scale), no cameras/lights.
//  - Meshes named *_COL become MeshColliders without renderers.
//  - Textures: *_Normal -> Normal Map; *_MaskMap / data maps -> linear (sRGB off);
//    *_BaseColor / *_Emissive -> sRGB.
//  - Menu "Zolt/Create HDRP Lit Material From Selected Textures": builds an HDRP/Lit
//    material from Texture_<Asset>_BaseColor / _Normal / _MaskMap / _Emissive.
//  - LOD Groups are created by Unity itself from children named *_LOD0, *_LOD1, ...
//
// Verify every behaviour in the real project before relying on it.

using System.IO;
using UnityEditor;
using UnityEditor.Rendering.HighDefinition;
using UnityEngine;

public class ZoltAssetPostprocessor : AssetPostprocessor
{
    const string ZoltRoot = "Assets/Zolt/";

    bool InScope => assetPath.Replace('\\', '/').StartsWith(ZoltRoot);

    void OnPreprocessModel()
    {
        if (!InScope) return;
        var mi = (ModelImporter)assetImporter;
        mi.globalScale = 1f;
        mi.useFileScale = true;
        mi.importCameras = false;
        mi.importLights = false;
        mi.importNormals = ModelImporterNormals.Import;
        mi.importTangents = ModelImporterTangents.CalculateMikk;
    }

    void OnPostprocessModel(GameObject root)
    {
        if (!InScope) return;
        foreach (var mf in root.GetComponentsInChildren<MeshFilter>(true))
        {
            if (!mf.gameObject.name.EndsWith("_COL")) continue;
            var go = mf.gameObject;
            var col = go.AddComponent<MeshCollider>();
            col.sharedMesh = mf.sharedMesh;
            var mr = go.GetComponent<MeshRenderer>();
            if (mr != null) Object.DestroyImmediate(mr);
            Object.DestroyImmediate(mf);
        }
    }

    void OnPreprocessTexture()
    {
        if (!InScope) return;
        var ti = (TextureImporter)assetImporter;
        string n = Path.GetFileNameWithoutExtension(assetPath);
        if (n.EndsWith("_Normal"))
        {
            ti.textureType = TextureImporterType.NormalMap;
        }
        else if (n.EndsWith("_MaskMap") || n.EndsWith("_Metallic") || n.EndsWith("_Roughness") ||
                 n.EndsWith("_AO") || n.EndsWith("_Height") || n.EndsWith("_DetailMask"))
        {
            ti.textureType = TextureImporterType.Default;
            ti.sRGBTexture = false;
        }
        else if (n.EndsWith("_BaseColor") || n.EndsWith("_Emissive"))
        {
            ti.textureType = TextureImporterType.Default;
            ti.sRGBTexture = true;
        }
    }
}

public static class ZoltHdrpMaterialBuilder
{
    [MenuItem("Zolt/Create HDRP Lit Material From Selected Textures")]
    static void Build()
    {
        Texture2D baseColor = null, normal = null, mask = null, emissive = null;
        string folder = null, asset = null;
        foreach (var obj in Selection.objects)
        {
            if (obj is not Texture2D tex) continue;
            string path = AssetDatabase.GetAssetPath(tex);
            folder ??= Path.GetDirectoryName(path);
            string n = tex.name;
            if (n.EndsWith("_BaseColor")) { baseColor = tex; asset = n.Substring(0, n.Length - "_BaseColor".Length); }
            else if (n.EndsWith("_Normal")) normal = tex;
            else if (n.EndsWith("_MaskMap")) mask = tex;
            else if (n.EndsWith("_Emissive")) emissive = tex;
        }
        if (baseColor == null || folder == null)
        {
            Debug.LogError("[Zolt] Select at least a *_BaseColor texture (plus _Normal/_MaskMap/_Emissive).");
            return;
        }

        var shader = Shader.Find("HDRP/Lit");
        if (shader == null) { Debug.LogError("[Zolt] HDRP/Lit shader not found. Is HDRP installed?"); return; }

        string matName = asset.StartsWith("Texture_") ? "Material_" + asset.Substring("Texture_".Length) : "Material_" + asset;
        string matPath = Path.Combine(folder, matName + ".mat").Replace('\\', '/');
        if (File.Exists(matPath))
        {
            Debug.LogError($"[Zolt] {matPath} already exists. Not overwriting.");
            return;
        }

        var mat = new Material(shader);
        mat.SetTexture("_BaseColorMap", baseColor);
        if (normal != null) mat.SetTexture("_NormalMap", normal);
        if (mask != null) mat.SetTexture("_MaskMap", mask);
        if (emissive != null)
        {
            mat.SetTexture("_EmissiveColorMap", emissive);
            mat.SetColor("_EmissiveColor", Color.white);
        }
        HDMaterial.ValidateMaterial(mat); // sets HDRP keywords (_NORMALMAP, _MASKMAP, ...)
        AssetDatabase.CreateAsset(mat, matPath);
        AssetDatabase.SaveAssets();
        Debug.Log($"[Zolt] Created {matPath}");
    }
}
