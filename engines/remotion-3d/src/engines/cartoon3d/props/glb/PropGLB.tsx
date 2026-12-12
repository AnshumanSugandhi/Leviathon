import React, { useEffect, useMemo } from "react";
import * as THREE from "three";
import { useGLTF } from "@react-three/drei";
import { INK_OUTLINE_MATERIAL } from "../../materials/toon";

interface PropGLBProps {
  url: string;
  position?: [number, number, number];
  rotation?: [number, number, number];
  scale?: number | [number, number, number];
  tint?: string;
  outlineScale?: number;
}

export const PropGLB: React.FC<PropGLBProps> = ({
  url,
  position = [0, 0, 0],
  rotation = [0, 0, 0],
  scale = 1,
  tint,
  outlineScale = 1.03,
}) => {
  const { scene } = useGLTF(url);

  const cloned = useMemo(() => {
    const root = scene.clone(true);
    const outlines: Array<{ parent: THREE.Object3D; mesh: THREE.Mesh }> = [];

    root.traverse((obj: THREE.Object3D) => {
      if (!(obj instanceof THREE.Mesh)) return;
      const srcMat = Array.isArray(obj.material) ? obj.material[0] : obj.material;
      const baseColor =
        tint
          ? new THREE.Color(tint)
          : srcMat && "color" in srcMat && srcMat.color instanceof THREE.Color
            ? srcMat.color.clone()
            : new THREE.Color("#D4D4D8");

      obj.material = new THREE.MeshToonMaterial({
        color: baseColor,
        map: srcMat && "map" in srcMat ? (srcMat.map as THREE.Texture | null) : null,
      });
      obj.castShadow = true;
      obj.receiveShadow = true;

      if (obj.parent) {
        const outlineMesh = new THREE.Mesh(obj.geometry, INK_OUTLINE_MATERIAL);
        outlineMesh.position.copy(obj.position);
        outlineMesh.rotation.copy(obj.rotation);
        outlineMesh.scale.copy(obj.scale).multiplyScalar(outlineScale);
        outlines.push({ parent: obj.parent, mesh: outlineMesh });
      }
    });

    outlines.forEach(({ parent, mesh }) => parent.add(mesh));
    return root;
  }, [scene, tint, outlineScale]);

  useEffect(() => {
    return () => {
      cloned.traverse((obj: THREE.Object3D) => {
        if (!(obj instanceof THREE.Mesh)) return;
        const mat = obj.material;
        if (Array.isArray(mat)) {
          mat.forEach((m) => {
            if (m !== INK_OUTLINE_MATERIAL) m.dispose();
          });
        } else if (mat && mat !== INK_OUTLINE_MATERIAL) {
          mat.dispose();
        }
      });
    };
  }, [cloned]);

  return <primitive object={cloned} position={position} rotation={rotation} scale={scale} />;
};