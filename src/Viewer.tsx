import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { api, type Clip } from "./api";

/** Two tones instead of smooth light. The outline is a shell seen from inside, which must not shade the model. */
function drawn(material: THREE.Material) {
  const { color, map, vertexColors, side, transparent, opacity, name } = material as THREE.MeshStandardMaterial;
  const steps = new THREE.DataTexture(new Uint8Array([120, 255]), 2, 1, THREE.RedFormat);
  steps.needsUpdate = true;
  material.dispose();
  return new THREE.MeshToonMaterial({ color, map, vertexColors, side, shadowSide: side, transparent, opacity, name, gradientMap: steps });
}

type Player = { names: string[]; play: (name?: string) => void; run: (on: boolean) => void; seek: (part: number) => void; bones: (on: boolean) => void };

/** The box of everything while it moves. Bones and parts tell where it goes, without counting every point again. */
function whereItGoes(model: THREE.Object3D, mixer: THREE.AnimationMixer | undefined, seconds: number) {
  // What bends is measured where its bones are now, not where it was bound.
  mixer?.setTime(0);
  model.updateMatrixWorld(true);
  model.traverse((o) => { if (o instanceof THREE.SkinnedMesh) { o.skeleton.update(); o.computeBoundingBox(); } });
  const box = new THREE.Box3().setFromObject(model);
  if (!mixer) return box;
  const before = new THREE.Box3(), now = new THREE.Box3(), spot = new THREE.Vector3();
  const spots = (all: THREE.Box3) => { model.updateMatrixWorld(true); all.makeEmpty(); model.traverse((o) => all.expandByPoint(spot.setFromMatrixPosition(o.matrixWorld))); };
  spots(before);
  const whole = box.clone();
  for (let i = 0; i <= 12; i++) {
    mixer.setTime((seconds * i) / 12.001);
    spots(now);
    whole.union(new THREE.Box3(box.min.clone().add(now.min).sub(before.min), box.max.clone().add(now.max).sub(before.max)));
  }
  mixer.setTime(0);
  return whole;
}

/** The exported model, to turn around. What moves can be played, as a whole or each object by itself. */
export function Viewer({ id, version, toon = false, clips = [] }: { id: string; version: number; toon?: boolean; clips?: Clip[] }) {
  const [object, setObject] = useState("");
  const file = clips.find((c) => c.object === object)?.whole ?? "model.glb";
  const player = useRef<Player>(undefined);
  const bar = useRef<HTMLInputElement>(null);
  const [names, setNames] = useState<string[]>([]);
  const [name, setName] = useState("");
  const [running, setRunning] = useState(true);
  const [bones, setBones] = useState(false);
  const [boned, setBoned] = useState(false);
  const holder = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<"loading" | "shown" | "none">("loading");
  const [wire, setWire] = useState(false);
  const tick = useRef<(seconds: number) => void>(() => {});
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
      const data = await api.file(id, file).catch(() => new ArrayBuffer(0));
      if (gone) return;
      if (!data.byteLength) return setState("none");
      try {
        const { scene: model, animations } = await new GLTFLoader().parseAsync(data, "");
        if (gone) return;
        const mixer = animations.length ? new THREE.AnimationMixer(model) : undefined;
        const longest = Math.max(0, ...animations.map((a) => a.duration));
        let action = mixer?.clipAction(animations[0]).play();
        const box = whereItGoes(model, mixer, longest);
        const middle = box.getCenter(new THREE.Vector3());
        const reach = Math.max(box.getSize(new THREE.Vector3()).length() / 2, 0.001);
        const materials = new Set<THREE.Material>();
        model.traverse((o) => {
          if (!(o instanceof THREE.Mesh)) return;
          o.castShadow = o.receiveShadow = true;
          if (o instanceof THREE.SkinnedMesh) o.frustumCulled = false;
          if (toon) o.material = Array.isArray(o.material) ? o.material.map(drawn) : drawn(o.material);
          for (const m of [o.material].flat()) materials.add(m);
        });
        apply.current = (on) => materials.forEach((m) => { if ("wireframe" in m) m.wireframe = on; });
        scene.add(model);
        const lines: THREE.SkeletonHelper[] = [];
        const roots = new Set<THREE.Object3D>();
        model.traverse((o) => { if (o instanceof THREE.Bone && !(o.parent instanceof THREE.Bone)) roots.add(o); });
        for (const root of roots) {
          const line = new THREE.SkeletonHelper(root);
          line.setColors(new THREE.Color("#ff5f5c"), new THREE.Color("#ffd0c9"));
          line.visible = false;
          line.renderOrder = 2;
          lines.push(line);
          scene.add(line);
        }
        let on = true;
        player.current = {
          names: animations.map((a) => a.name),
          play: (which) => { const next = animations.find((a) => a.name === which); if (!mixer || !next) return; mixer.stopAllAction(); action = mixer.clipAction(next).reset().play(); },
          run: (now) => { on = now; },
          seek: (part) => { if (action) { action.time = part * action.getClip().duration; mixer?.update(0); } },
          bones: (shown) => lines.forEach((l) => { l.visible = shown; }),
        };
        tick.current = (seconds) => {
          if (!mixer || !action) return;
          mixer.update(on ? seconds : 0);
          if (on && bar.current) bar.current.value = String(action.time / Math.max(action.getClip().duration, 0.001));
        };
        setNames(player.current.names);
        setName(player.current.names[0] ?? "");
        setBoned(lines.length > 0);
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
        const from = new THREE.Vector3(0.75, 0.5, 1.2).normalize();
        let far = (reach / Math.sin((camera.fov * Math.PI) / 360)) * 1.1;
        if (mixer) {
          // A long walk is mostly empty ground, so only as far as its corners need, with room for the player below.
          const across = new THREE.Vector3(0, 1, 0).cross(from).normalize(), above = from.clone().cross(across);
          const open = Math.tan((camera.fov * Math.PI) / 360) * 0.72;
          far = 0;
          for (const x of [box.min.x, box.max.x]) for (const y of [box.min.y, box.max.y]) for (const z of [box.min.z, box.max.z]) {
            const c = new THREE.Vector3(x, y, z).sub(middle);
            far = Math.max(far, c.dot(from) + Math.max(Math.abs(c.dot(above)) / open, Math.abs(c.dot(across)) / (open * Math.max(camera.aspect, 0.3))));
          }
        }
        camera.near = far / 200;
        camera.far = far * 20;
        camera.position.copy(middle).add(from.multiplyScalar(far));
        camera.updateProjectionMatrix();
        controls.target.copy(middle);
        controls.minDistance = reach / 5;
        controls.maxDistance = far * 4;
        setState("shown");
      } catch {
        if (!gone) setState("none");
      }
    })();
    let last = performance.now();
    renderer.setAnimationLoop(() => {
      const now = performance.now();
      tick.current(Math.min((now - last) / 1000, 0.1));
      last = now;
      controls.update();
      renderer.render(scene, camera);
    });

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
      tick.current = () => {};
      player.current = undefined;
    };
  }, [id, version, toon, file]);

  useEffect(() => apply.current(wire), [wire, state]);
  useEffect(() => player.current?.bones(bones), [bones, state]);
  useEffect(() => player.current?.run(running), [running, state]);
  useEffect(() => player.current?.play(name), [name, state]);
  const objects = [...new Set(clips.map((c) => c.object))];

  return (
    <div className="viewer">
      <div ref={holder} className="canvas" aria-label="Modelo em 3D" />
      {state === "none" && <p className="stage-note">Ainda não há modelo para mostrar.</p>}
      {state === "shown" && (
        <div className="looks">
          {boned && <button type="button" className="quiet" aria-pressed={bones} onClick={() => setBones(!bones)}>Esqueleto</button>}
          <button type="button" className="quiet" aria-pressed={wire} onClick={() => setWire(!wire)}>Malha</button>
        </div>
      )}
      {objects.length > 0 && (
        <div className="player">
          <div role="group" aria-label="O que se vê">
            <button type="button" className="quiet" aria-pressed={!object} onClick={() => setObject("")}>Cena inteira</button>
            {objects.map((o) => <button key={o} type="button" className="quiet" aria-pressed={o === object} onClick={() => setObject(o)}>{o.replaceAll("_", " ")}</button>)}
          </div>
          {state === "shown" && names.length > 0 && (
            <div className="time">
              <button type="button" className="quiet" aria-label={running ? "Pausa" : "Reproduzir"} onClick={() => setRunning(!running)}>
                <svg viewBox="0 0 12 12" width="12" height="12" fill="currentColor" aria-hidden="true">{running ? <path d="M2 1h3v10H2zM7 1h3v10H7z" /> : <path d="M2.500 1 11 6l-8.500 5z" />}</svg>
              </button>
              <input ref={bar} type="range" min={0} max={1} step={0.001} defaultValue={0} aria-label="Momento" onInput={(e) => { setRunning(false); player.current?.seek(Number(e.currentTarget.value)); }} />
              {object && names.length > 1 && names.map((n) => <button key={n} type="button" className="quiet" aria-pressed={n === name} onClick={() => setName(n)}>{n}</button>)}
              {object && names.length === 1 && <span>{names[0]}</span>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
