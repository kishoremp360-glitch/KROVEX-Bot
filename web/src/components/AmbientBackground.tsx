"use client";

import { motion } from "framer-motion";

export function AmbientBackground({
  variant = "default",
}: {
  variant?: "default" | "soft" | "dashboard";
}) {
  const palette =
    variant === "dashboard"
      ? ["rgba(109,92,231,0.16)", "rgba(56,189,248,0.12)", "rgba(34,197,94,0.08)"]
      : variant === "soft"
        ? ["rgba(109,92,231,0.12)", "rgba(99,102,241,0.10)", "rgba(14,165,233,0.08)"]
        : ["rgba(109,92,231,0.18)", "rgba(79,70,229,0.12)", "rgba(56,189,248,0.10)"];

  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
      <motion.div
        className="absolute -top-24 -left-16 h-72 w-72 rounded-full blur-3xl"
        style={{ background: palette[0] }}
        animate={{ x: [0, 40, -10, 0], y: [0, 25, 10, 0], scale: [1, 1.08, 0.96, 1] }}
        transition={{ duration: 14, repeat: Infinity, ease: "easeInOut" }}
      />
      <motion.div
        className="absolute top-1/3 -right-20 h-80 w-80 rounded-full blur-3xl"
        style={{ background: palette[1] }}
        animate={{ x: [0, -30, 10, 0], y: [0, -20, 30, 0], scale: [1, 0.95, 1.06, 1] }}
        transition={{ duration: 16, repeat: Infinity, ease: "easeInOut" }}
      />
      <motion.div
        className="absolute -bottom-20 left-1/3 h-72 w-72 rounded-full blur-3xl"
        style={{ background: palette[2] }}
        animate={{ x: [0, 25, -20, 0], y: [0, -15, 10, 0], scale: [1, 1.05, 0.98, 1] }}
        transition={{ duration: 18, repeat: Infinity, ease: "easeInOut" }}
      />
      <div className="absolute inset-0 opacity-[0.35] [background-image:linear-gradient(to_right,rgba(109,92,231,0.07)_1px,transparent_1px),linear-gradient(to_bottom,rgba(109,92,231,0.07)_1px,transparent_1px)] [background-size:48px_48px] [mask-image:radial-gradient(ellipse_at_center,black_35%,transparent_85%)]" />
    </div>
  );
}
