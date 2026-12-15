"use client";

import { useEffect, useRef } from "react";

export function LiquidGlassLight() {
  const orbRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (
      typeof window === "undefined" ||
      !window.matchMedia("(hover: hover) and (pointer: fine)").matches ||
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      return;
    }

    const onMove = (e: PointerEvent) => {
      if (!orbRef.current) return;
      orbRef.current.style.transform = `translate3d(${e.clientX - 210}px, ${e.clientY - 210}px, 0)`;
      orbRef.current.style.opacity = "1";
    };

    window.addEventListener("pointermove", onMove, { passive: true });
    return () => window.removeEventListener("pointermove", onMove);
  }, []);

  return (
    <div
      ref={orbRef}
      aria-hidden="true"
      className="pointer-events-none fixed top-0 left-0 w-[420px] h-[420px] rounded-full opacity-0 transition-opacity duration-300 -z-10"
      style={{
        background:
          "radial-gradient(circle, rgba(34,211,238,0.11) 0%, rgba(139,92,246,0.08) 40%, transparent 72%)",
        filter: "blur(24px)",
      }}
    />
  );
}
