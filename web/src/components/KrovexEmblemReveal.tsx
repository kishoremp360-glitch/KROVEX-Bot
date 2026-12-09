"use client";

import { motion } from "framer-motion";

export function KrovexEmblemReveal({ size = 24 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <motion.path
        d="M16 3L27 7.5V15.5C27 22.4 22.3 27.9 16 29.5C9.7 27.9 5 22.4 5 15.5V7.5L16 3Z"
        stroke="#6D5CE7"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        initial={{ pathLength: 0, opacity: 0.4 }}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: 0.65, ease: [0.16, 1, 0.3, 1] }}
      />
      <motion.path
        d="M11.5 16L14.5 19L20.5 12.5"
        stroke="#4F46E5"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        initial={{ pathLength: 0, opacity: 0 }}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: 0.4, delay: 0.25, ease: [0.16, 1, 0.3, 1] }}
      />
    </svg>
  );
}
