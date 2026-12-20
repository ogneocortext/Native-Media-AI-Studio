/**
 * Inline 3D model preview for media library grid cards.
 *
 * A lightweight alternative to the full `ModelPreview` (designed for the
 * detail modal). Grid cards are small, so this skips decimation and uses a
 * simple PBR setup with gentle auto-rotation so the model feels alive at
 * thumbnail size.
 *
 * Errors and loading states are handled inline so a single bad GLB never
 * breaks the grid row. Three.js objects are disposed on unmount and URL
 * change to avoid GPU memory leaks as users scroll through the library.
 */

import { Suspense, useEffect, useRef, useState, Component, type ReactNode } from "react";
import { Canvas, useFrame, useLoader, useThree } from "@react-three/fiber";
import { OrbitControls, Environment } from "@react-three/drei";
import * as THREE from "three";
import { mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { getGLTFLoader } from "../../../utils/gltfLoader";
import { Eye, AlertCircle } from "lucide-react";

/**
 * Error boundary for the GLTF loader. drei's useGLTF throws into the
 * nearest error boundary; without one a bad GLB tears down the page.
 */
class ErrorCatcher extends Component<
  { children: ReactNode; onError: () => void },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch() {
    this.props.onError();
  }
  // eslint-disable-next-line @typescript-eslint/promise-function-async -- class render() must stay synchronous; React 19 types include Promise in ReactNode
  render() {
    if (this.state.failed) return null;
    return this.props.children;
  }
}

function InlineModelView({ url, onLoading }: { url: string; onLoading?: (v: boolean) => void }) {
  const gl = useThree((s) => s.gl);
  const { scene } = useLoader(getGLTFLoader(gl), url);
  const outerGroupRef = useRef<THREE.Group>(null);
  const [cloned, setCloned] = useState<THREE.Object3D | null>(null);
  const [ready, setReady] = useState(false);

  // Process the loaded scene asynchronously so the loading overlay paints
  // before the main thread blocks on normals computation.
  useEffect(() => {
    let cancelled = false;
    onLoading?.(true);
    const run = () => {
      const processed = processScene(scene);
      if (cancelled) return;
      setCloned(processed);
      setReady(true);
      onLoading?.(false);
    };
    const timer = setTimeout(run, 50);
    return () => {
      cancelled = true;
      clearTimeout(timer);
      onLoading?.(false);
    };
  }, [scene]);

  // Gentle hover + rotate so the model feels alive at thumbnail size.
  useFrame(({ clock }) => {
    if (outerGroupRef.current && ready) {
      outerGroupRef.current.rotation.y = clock.elapsedTime * 0.5;
      outerGroupRef.current.position.y = Math.sin(clock.elapsedTime * 0.8) * 0.03;
    }
  });

  // Dispose of Three.js objects when the component unmounts or the scene
  // changes, preventing GPU memory leaks as users scroll through the grid.
  useEffect(() => {
    return () => {
      if (cloned) {
        cloned.traverse((obj: THREE.Object3D) => {
          if (!(obj instanceof THREE.Mesh)) return;
          const mesh = obj as THREE.Mesh;
          mesh.geometry.dispose();
          const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
          for (const mat of mats) mat.dispose();
        });
      }
    };
  }, [cloned]);

  if (!cloned) return null;
  return (
    <group ref={outerGroupRef}>
      <primitive object={cloned} />
    </group>
  );
}

/**
 * Process a loaded GLB scene for inline preview: clone, merge vertices,
 * recompute normals, apply a simple PBR material, and recenter to fit the
 * card. Synchronous — no decimation, since grid cards display models at
 * thumbnail size. Called inside a setTimeout so the loading overlay paints
 * first.
 */
function processScene(scene: THREE.Object3D): THREE.Object3D {
  const c = scene.clone(true);

  c.traverse((obj: THREE.Object3D) => {
    if (!(obj instanceof THREE.Mesh)) return;
    const mesh = obj as THREE.Mesh;
    const g = mesh.geometry;

    // Non-indexed geometries need mergeVertices before computeVertexNormals,
    // otherwise the shader gets flat per-face normals and the model looks
    // like a "spike forest" of faceted triangles.
    if (!g.index) {
      mesh.geometry = mergeVertices(g, 0.0001);
    }
    const geom = mesh.geometry;
    geom.computeVertexNormals();
    geom.computeBoundingBox();
    geom.computeBoundingSphere();

    mesh.material = new THREE.MeshStandardMaterial({
      color: 0xb8b8c4,
      metalness: 0.3,
      roughness: 0.5,
      envMapIntensity: 0.7,
      flatShading: false,
    });
    mesh.castShadow = true;
    mesh.receiveShadow = true;
  });

  const box = new THREE.Box3().setFromObject(c);
  if (!box.isEmpty()) {
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z) || 1;
    c.position.set(-center.x, -center.y, -center.z);
    c.scale.setScalar(1.5 / maxDim);
  }
  return c;
}

export function Inline3DPreview({ url }: { url: string }) {
  const [hasError, setHasError] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setHasError(false);
    setLoading(true);
  }, [url]);

  if (hasError) {
    return (
      <div className="w-full h-full flex flex-col items-center justify-center text-center p-2 text-[10px] text-red-400/70 bg-red-950/10 border border-red-500/20 rounded-lg">
        <AlertCircle size={14} className="mb-1" />
        <span className="text-[9px]">3D load failed</span>
      </div>
    );
  }

  return (
    <div className="w-full h-full rounded-lg border border-violet-500/30 bg-gradient-to-b from-gray-900 to-black overflow-hidden relative">
      {/* key on url so the Canvas remounts when a different model is
          selected, ensuring old Three.js objects are garbage-collected. */}
      <Canvas
        key={url}
        camera={{ position: [3, 2, 4], fov: 40, near: 0.05, far: 50 }}
        dpr={[1, 2]}
        shadows="soft"
        gl={{ antialias: true, toneMapping: THREE.ACESFilmicToneMapping }}
        onCreated={({ gl }) => {
          gl.setClearColor("#0a0a0f", 1);
        }}
      >
        <Suspense fallback={null}>
          <Environment preset="studio" background={false} blur={0.6} />
        </Suspense>
        <ambientLight intensity={0.3} />
        <directionalLight
          position={[3, 4, 3]}
          intensity={1.2}
          color="#ffffff"
          castShadow
        />
        <Suspense fallback={null}>
          <ErrorCatcher onError={() => setHasError(true)}>
            <InlineModelView url={url} onLoading={setLoading} />
          </ErrorCatcher>
        </Suspense>
        <OrbitControls
          enablePan={false}
          autoRotate
          autoRotateSpeed={0.8}
          minDistance={2}
          maxDistance={8}
          target={[0, 0, 0]}
          enableDamping
          dampingFactor={0.1}
        />
      </Canvas>

      {loading && (
        <div className="absolute inset-0 bg-black/70 backdrop-blur-sm flex flex-col items-center justify-center text-center p-4">
          <div className="w-8 h-8 border-2 border-violet-400/30 border-t-violet-400 rounded-full animate-spin mb-2" />
          <p className="text-[10px] text-gray-200">Loading 3D…</p>
        </div>
      )}
      <div className="pointer-events-none absolute bottom-1 right-1 text-[9px] text-gray-500 bg-black/60 px-1 py-0.5 rounded">
        <Eye size={8} /> GLB
      </div>
    </div>
  );
}
