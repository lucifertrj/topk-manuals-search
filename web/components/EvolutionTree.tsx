"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

type Node = { pos: THREE.Vector3; born: number; parent: number };

function grow(count: number): Node[] {
  let seed = 11;
  const random = () => {
    seed = (seed * 48271) % 2147483647;
    return (seed - 1) / 2147483646;
  };
  const nodes: Node[] = [{ pos: new THREE.Vector3(0, -4.6, 0), born: 0, parent: -1 }];
  while (nodes.length < count) {
    const pool = nodes.slice(-18);
    const parentIndex = nodes.indexOf(pool[Math.floor(random() * pool.length)]);
    const parent = nodes[parentIndex];
    const spread = 0.5 + parent.pos.y * 0.04;
    nodes.push({
      pos: new THREE.Vector3(
        parent.pos.x + (random() - 0.5) * spread * 2.2,
        parent.pos.y + 0.45 + random() * 0.5,
        parent.pos.z + (random() - 0.5) * spread,
      ),
      born: nodes.length,
      parent: parentIndex,
    });
  }
  return nodes;
}

export default function EvolutionTree() {
  const holder = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = holder.current;
    if (!element) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    element.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 100);
    camera.position.set(0, 0.6, 13);

    const styles = getComputedStyle(element);
    const edgeColor = new THREE.Color(styles.getPropertyValue("--tree-edge").trim() || "#c9ccc4");
    const nodeColor = new THREE.Color(styles.getPropertyValue("--tree-node").trim() || "#4a37c8");

    const TOTAL = 150;
    const nodes = grow(TOTAL);
    const group = new THREE.Group();
    scene.add(group);

    const edgePositions = new Float32Array((nodes.length - 1) * 2 * 3);
    let e = 0;
    for (const node of nodes) {
      if (node.parent < 0) continue;
      nodes[node.parent].pos.toArray(edgePositions, e);
      node.pos.toArray(edgePositions, e + 3);
      e += 6;
    }
    const edgeGeometry = new THREE.BufferGeometry();
    edgeGeometry.setAttribute("position", new THREE.BufferAttribute(edgePositions, 3));
    const drawCount = new THREE.BufferAttribute(new Float32Array(1), 1);
    const edgeMaterial = new THREE.LineBasicMaterial({ color: edgeColor, transparent: true, opacity: 0.5 });
    const edges = new THREE.LineSegments(edgeGeometry, edgeMaterial);
    group.add(edges);

    const nodeGeometry = new THREE.BufferGeometry();
    nodeGeometry.setAttribute(
      "position",
      new THREE.BufferAttribute(new Float32Array(nodes.flatMap((n) => n.pos.toArray())), 3),
    );
    const nodeMaterial = new THREE.PointsMaterial({ color: nodeColor, size: 0.11, transparent: true, opacity: 0.9 });
    const points = new THREE.Points(nodeGeometry, nodeMaterial);
    group.add(points);

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const draw = (time: number) => {
      const visible = reduced ? nodes.length : Math.min(nodes.length, Math.floor(((time * 0.012) % (nodes.length + 60))));
      edgeGeometry.setDrawRange(0, Math.max(0, visible - 1) * 2);
      nodeGeometry.setDrawRange(0, visible);
      drawCount.needsUpdate = true;
      group.rotation.y = Math.sin(time * 0.00013) * 0.35;
      renderer.render(scene, camera);
    };

    const resize = () => {
      const { clientWidth, clientHeight } = element;
      if (!clientWidth || !clientHeight) return;
      camera.aspect = clientWidth / clientHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(clientWidth, clientHeight, false);
      if (reduced) draw(99999);
    };
    const observer = new ResizeObserver(resize);
    observer.observe(element);
    resize();
    if (!reduced) renderer.setAnimationLoop(draw);

    return () => {
      observer.disconnect();
      renderer.setAnimationLoop(null);
      edgeGeometry.dispose();
      nodeGeometry.dispose();
      edgeMaterial.dispose();
      nodeMaterial.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, []);

  return <div ref={holder} className="tree" aria-hidden="true" />;
}
