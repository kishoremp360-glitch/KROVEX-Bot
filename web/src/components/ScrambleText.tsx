"use client";

import { useEffect, useState } from "react";

const GLYPHS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#$%&*";

export function ScrambleText({
  text,
  className = "",
  speedMs = 26,
}: {
  text: string;
  className?: string;
  speedMs?: number;
}) {
  const [display, setDisplay] = useState(text);

  useEffect(() => {
    if (typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setDisplay(text);
      return;
    }

    let frame = 0;
    const totalFrames = text.length + 6;
    const id = window.setInterval(() => {
      frame += 1;
      const next = text
        .split("")
        .map((ch, idx) => {
          if (ch === " ") return " ";
          if (idx < frame - 2) return ch;
          return GLYPHS[(idx + frame * 3) % GLYPHS.length];
        })
        .join("");
      setDisplay(next);
      if (frame >= totalFrames) {
        setDisplay(text);
        window.clearInterval(id);
      }
    }, speedMs);

    return () => window.clearInterval(id);
  }, [text, speedMs]);

  return <span className={className}>{display}</span>;
}
