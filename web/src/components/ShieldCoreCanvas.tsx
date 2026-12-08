"use client";

import { useEffect, useRef } from "react";

interface Point3D {
  x: number;
  y: number;
  z: number;
}

export function ShieldCoreCanvas({
  accent = "#8B5CF6",
  threatMode = false,
}: {
  accent?: string;
  threatMode?: boolean;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const size = 340;
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    ctx.scale(dpr, dpr);

    // Generate Fibonacci sphere vertices for crisp 3D cyber core
    const numPoints = 48;
    const vertices: Point3D[] = [];
    const goldenAngle = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < numPoints; i++) {
      const y = 1 - (i / (numPoints - 1)) * 2;
      const radiusAtY = Math.sqrt(1 - y * y);
      const theta = goldenAngle * i;
      vertices.push({
        x: Math.cos(theta) * radiusAtY,
        y,
        z: Math.sin(theta) * radiusAtY,
      });
    }

    // Precompute edges between nearby vertices
    const edges: [number, number][] = [];
    for (let i = 0; i < numPoints; i++) {
      for (let j = i + 1; j < numPoints; j++) {
        const dx = vertices[i].x - vertices[j].x;
        const dy = vertices[i].y - vertices[j].y;
        const dz = vertices[i].z - vertices[j].z;
        if (dx * dx + dy * dy + dz * dz < 0.62) {
          edges.push([i, j]);
        }
      }
    }

    let angleY = 0;
    let angleX = 0.28;
    let targetTiltX = 0.28;
    let targetTiltY = 0;
    let rafId = 0;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const onPointerMove = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      const nx = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
      const ny = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
      targetTiltX = 0.28 + ny * 0.45;
      targetTiltY = nx * 0.55;
    };

    canvas.addEventListener("pointermove", onPointerMove);

    const render = () => {
      ctx.clearRect(0, 0, size, size);
      const cx = size / 2;
      const cy = size / 2;
      const r = 104;

      if (!reducedMotion) {
        angleY += threatMode ? 0.015 : 0.007;
        angleX += (targetTiltX - angleX) * 0.06;
      }

      const rotY = angleY + targetTiltY * 0.35;
      const cosY = Math.cos(rotY);
      const sinY = Math.sin(rotY);
      const cosX = Math.cos(angleX);
      const sinX = Math.sin(angleX);

      // Outer glowing halo
      const halo = ctx.createRadialGradient(cx, cy, 20, cx, cy, 155);
      halo.addColorStop(0, threatMode ? "rgba(239, 68, 68, 0.22)" : "rgba(139, 92, 246, 0.22)");
      halo.addColorStop(0.55, "rgba(34, 211, 238, 0.07)");
      halo.addColorStop(1, "rgba(8, 10, 18, 0)");
      ctx.fillStyle = halo;
      ctx.fillRect(0, 0, size, size);

      // Tilted orbital rings
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(angleY * 0.35);
      ctx.strokeStyle = "rgba(34, 211, 238, 0.26)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.ellipse(0, 0, 146, 46, 0.35, 0, Math.PI * 2);
      ctx.stroke();

      ctx.strokeStyle = threatMode ? "rgba(239, 68, 68, 0.35)" : "rgba(139, 92, 246, 0.32)";
      ctx.beginPath();
      ctx.ellipse(0, 0, 134, 42, -0.55, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      // Project 3D vertices
      const projected = vertices.map((v) => {
        const x1 = v.x * cosY - v.z * sinY;
        const z1 = v.z * cosY + v.x * sinY;
        const y2 = v.y * cosX - z1 * sinX;
        const z2 = z1 * cosX + v.y * sinX;
        const scale = 2.6 / (2.6 - z2);
        return {
          sx: cx + x1 * r * scale,
          sy: cy + y2 * r * scale,
          z: z2,
          scale,
        };
      });

      // Draw wireframe edges
      for (const [i, j] of edges) {
        const a = projected[i];
        const b = projected[j];
        const avgZ = (a.z + b.z) * 0.5;
        const alpha = Math.max(0.08, Math.min(0.65, (avgZ + 1) * 0.34));
        ctx.strokeStyle = threatMode
          ? `rgba(239, 68, 68, ${alpha})`
          : avgZ > 0
            ? `rgba(34, 211, 238, ${alpha})`
            : `rgba(139, 92, 246, ${alpha * 0.85})`;
        ctx.lineWidth = avgZ > 0.2 ? 1.25 : 0.75;
        ctx.beginPath();
        ctx.moveTo(a.sx, a.sy);
        ctx.lineTo(b.sx, b.sy);
        ctx.stroke();
      }

      // Draw vertices sorted back-to-front
      const sorted = [...projected].sort((a, b) => a.z - b.z);
      for (const p of sorted) {
        const alpha = Math.max(0.2, Math.min(1, (p.z + 1.1) * 0.52));
        ctx.fillStyle = p.z > 0.15 ? `rgba(34, 211, 238, ${alpha})` : `rgba(139, 92, 246, ${alpha})`;
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, p.z > 0.2 ? 2.6 : 1.7, 0, Math.PI * 2);
        ctx.fill();
      }

      // Center core emblem
      ctx.fillStyle = accent;
      ctx.beginPath();
      ctx.arc(cx, cy, 4.5, 0, Math.PI * 2);
      ctx.fill();

      if (!reducedMotion && !document.hidden && isVisible) {
        rafId = requestAnimationFrame(render);
      } else {
        rafId = 0;
      }
    };

    let isVisible = true;
    const observer = new IntersectionObserver(
      ([entry]) => {
        isVisible = entry?.isIntersecting ?? true;
        if (isVisible && !reducedMotion && !document.hidden && rafId === 0) {
          rafId = requestAnimationFrame(render);
        }
      },
      { threshold: 0.05 }
    );
    observer.observe(canvas);

    const onVisibility = () => {
      if (!document.hidden && isVisible && !reducedMotion && rafId === 0) {
        rafId = requestAnimationFrame(render);
      }
    };
    document.addEventListener("visibilitychange", onVisibility);

    render();

    return () => {
      cancelAnimationFrame(rafId);
      observer.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      canvas.removeEventListener("pointermove", onPointerMove);
    };
  }, [accent, threatMode]);

  return (
    <div className="relative flex items-center justify-center select-none">
      <canvas
        ref={canvasRef}
        className="w-[290px] h-[290px] sm:w-[340px] sm:h-[340px] cursor-grab active:cursor-grabbing"
      />
    </div>
  );
}
