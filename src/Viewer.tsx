import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { api } from "./api";

/** Two tones instead of smooth light. The outline is a shell seen from inside, which must not shade the model. */
function drawn(material: THREE.Material) {
  const { color, map, vertexColors, side, transparent, opacity, name } = material as THREE.MeshStandardMaterial;
  const steps = new THREE.DataTexture(new Uint8Array([120, 255]), 2, 1, THREE.RedFormat);
  steps.needsUpdate = true;
  material.dispose();
  return new THREE.MeshToonMaterial({ color, map, vertexColors, side, shadowSide: side, transparent, opacity, name, gradientMap: steps });
}

/** The exported model, to turn around. */
export function Viewer({ id, version, toon = false }: { id: string; version: number; toon?: boolean }) {
  const holder = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<"loading" | "shown" | "none">("loading");
  const [wire, setWire] = useState(false);
  const apply = useRef<(wire: boolean) => void>(() => {});

  useEffect(() => {
    const place = holder.current!;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.toneMapping = THREE.NeutralToneMapping;
    renderer.shadowMap.enabled = true;
    place.append(renderer.domElement);
    const scene = new THREE.Scene();
    const light = new THREE.PMREMGenerator(renderer);
    scene.environment = light.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environmentIntensity = 0.45;
    const camera = new THREE.PerspectiveCamera(32, 1, 0.01, 1000);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    let gone = false;
    const size = new ResizeObserver(() => {
      const { clientWidth: w, clientHeight: h } = place;
      if (!w || !h) return;
      renderer.setSize(w, h);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    });
    size.observe(place);

    setState("loading");
    void (async () => {
      const data = await api.file(id, "model.glb").catch(() => new ArrayBuffer(0));
      if (gone) return;
      if (!data.byteLength) return setState("none");
      try {
        const { scene: model } = await new GLTFLoader().parseAsync(data, "");
        if (gone) return;
        const box = new THREE.Box3().setFromObject(model);
        const middle = box.getCenter(new THREE.Vector3());
        const reach = Math.max(box.getSize(new THREE.Vector3()).length() / 2, 0.001);
        const materials = new Set<THREE.Material>();
        model.traverse((o) => {
          if (!(o instanceof THREE.Mesh)) return;
          o.castShadow = o.receiveShadow = true;
          if (toon) o.material = Array.isArray(o.material) ? o.material.map(drawn) : drawn(o.material);
          for (const m of [o.material].flat()) materials.add(m);
        });
        apply.current = (on) => materials.forEach((m) => { if ("wireframe" in m) m.wireframe = on; });
        scene.add(model);
        const sun = new THREE.DirectionalLight("#fff", 1.5);
        sun.position.copy(middle).add(new THREE.Vector3(-0.8, 1.6, 1).multiplyScalar(reach * 2));
        sun.target.position.copy(middle);
        sun.castShadow = true;
        sun.shadow.mapSize.set(2048, 2048);
        sun.shadow.normalBias = reach / 250;
        Object.assign(sun.shadow.camera, { left: -reach * 1.6, right: reach * 1.6, top: reach * 1.6, bottom: -reach * 1.6, near: reach / 10, far: reach * 8 });
        const floor = new THREE.Mesh(new THREE.CircleGeometry(reach * 8, 48), new THREE.ShadowMaterial({ opacity: 0.45 }));
        floor.rotation.x = -Math.PI / 2;
        floor.position.set(middle.x, box.min.y, middle.z);
        floor.receiveShadow = true;
        // From behind, so that dark models stand out from the dark stage.
        const edge = new THREE.DirectionalLight("#fff", 0.7);
        edge.position.copy(middle).add(new THREE.Vector3(1, 0.7, -1.2).multiplyScalar(reach * 2));
        edge.target = sun.target;
        scene.add(sun, sun.target, edge, floor);
        if (toon) { sun.intensity = 2.2; scene.add(new THREE.HemisphereLight("#fff", "#c9c4dd", 1.3)); }
        const far = (reach / Math.sin((camera.fov * Math.PI) / 360)) * 1.1;
        camera.near = far / 200;
        camera.far = far * 20;
        camera.position.copy(middle).add(new THREE.Vector3(0.75, 0.5, 1.2).setLength(far));
        camera.updateProjectionMatrix();
        controls.target.copy(middle);
        controls.minDistance = reach / 5;
        controls.maxDistance = far * 4;
        setState("shown");
      } catch {
        if (!gone) setState("none");
      }
    })();
    renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });

    return () => {
      gone = true;
      size.disconnect();
      renderer.setAnimationLoop(null);
      controls.dispose();
      scene.traverse((o) => { if (o instanceof THREE.Mesh) { o.geometry.dispose(); [o.material].flat().forEach((m) => m.dispose()); } });
      light.dispose();
      renderer.dispose();
      renderer.domElement.remove();
      apply.current = () => {};
    };
  }, [id, version, toon]);

  useEffect(() => apply.current(wire), [wire, state]);

  return (
    <div className="viewer">
      <div ref={holder} className="canvas" aria-label="Modelo em 3D" />
      {state === "none" && <p className="stage-note">Ainda não há modelo para mostrar.</p>}
      {state === "shown" && <button type="button" className="quiet wire" aria-pressed={wire} onClick={() => setWire(!wire)}>Malha</button>}
    </div>
  );
}
