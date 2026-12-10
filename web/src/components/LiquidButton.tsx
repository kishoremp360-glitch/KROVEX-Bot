"use client";

import Link from "next/link";
import { motion, useMotionTemplate, useMotionValue } from "framer-motion";
import type { MouseEvent, ReactNode } from "react";

type Common = {
  children: ReactNode;
  className?: string;
  variant?: "primary" | "secondary" | "ghost";
  size?: "sm" | "md";
};

type ButtonProps = Common & {
  href?: undefined;
  onClick?: () => void;
  type?: "button" | "submit";
  target?: undefined;
  rel?: undefined;
  "aria-disabled"?: boolean;
};

type LinkProps = Common & {
  href: string;
  onClick?: () => void;
  type?: undefined;
  target?: string;
  rel?: string;
  "aria-disabled"?: boolean;
};

export function LiquidButton(props: ButtonProps | LinkProps) {
  const { children, className = "", variant = "primary", size = "md" } = props;
  const mx = useMotionValue(50);
  const my = useMotionValue(50);

  function onMove(e: MouseEvent<HTMLElement>) {
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    mx.set(((e.clientX - r.left) / r.width) * 100);
    my.set(((e.clientY - r.top) / r.height) * 100);
  }

  const base =
    "group relative inline-flex items-center justify-center gap-2 overflow-hidden rounded-xl font-semibold transition-transform duration-200 hover:-translate-y-0.5 active:translate-y-0 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#6D5CE7]";
  const sizes = size === "sm" ? "px-3.5 py-2 text-xs" : "px-5 py-3 text-sm";
  const variants = {
    primary:
      "text-white shadow-[0_10px_30px_rgba(91,75,216,0.28)] hover:shadow-[0_16px_36px_rgba(91,75,216,0.34)] border border-[#7C6AE6]/40",
    secondary:
      "text-[#172033] bg-white/80 border border-slate-200 hover:border-violet-300 shadow-sm backdrop-blur",
    ghost: "text-[#5B6475] hover:text-[#172033] border border-transparent",
  } as const;

  const style =
    variant === "primary"
      ? {
          background:
            "linear-gradient(135deg, #5B4BD8 0%, #6D5CE7 35%, #4F6BFF 100%)",
        }
      : undefined;

  const inner = (
    <>
      {variant === "primary" && (
        <>
          <motion.span
            aria-hidden
            className="pointer-events-none absolute -inset-[40%] opacity-70 blur-xl"
            style={{
              background: useMotionTemplate`radial-gradient(180px circle at ${mx}% ${my}%, rgba(255,255,255,0.55), rgba(255,255,255,0.08) 35%, transparent 65%)`,
            }}
          />
          <span aria-hidden className="pointer-events-none absolute inset-0 opacity-60 [background:linear-gradient(120deg,transparent_20%,rgba(255,255,255,0.28)_45%,transparent_70%)] [background-size:220%_220%] group-hover:animate-[gradientShift_2.2s_ease_infinite]" />
          <span aria-hidden className="pointer-events-none absolute inset-[1px] rounded-[11px] bg-[linear-gradient(180deg,rgba(255,255,255,0.18),rgba(255,255,255,0.02))]" />
        </>
      )}
      {variant === "secondary" && (
        <motion.span
          aria-hidden
          className="pointer-events-none absolute -inset-[30%] opacity-0 group-hover:opacity-100 transition-opacity blur-xl"
          style={{
            background: useMotionTemplate`radial-gradient(160px circle at ${mx}% ${my}%, rgba(109,92,231,0.22), rgba(79,139,255,0.10) 35%, transparent 70%)`,
          }}
        />
      )}
      <span className="relative z-10 inline-flex items-center gap-2">{children}</span>
    </>
  );

  const cls = `${base} ${sizes} ${variants[variant]} ${className}`;

  if ("href" in props && props.href) {
    const href = props.href;
    const external = href.startsWith("http") || href.startsWith("mailto:");
    if (external) {
      return (
        <a href={href} target={props.target} rel={props.rel} className={cls} style={style} onMouseMove={onMove}>
          {inner}
        </a>
      );
    }
    return (
      <Link href={href} className={cls} style={style} onMouseMove={onMove} onClick={props.onClick}>
        {inner}
      </Link>
    );
  }

  return (
    <button type={props.type || "button"} onClick={props.onClick} className={cls} style={style} onMouseMove={onMove} aria-disabled={props["aria-disabled"]}>
      {inner}
    </button>
  );
}
