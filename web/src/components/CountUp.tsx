"use client";

export function CountUp({
  value,
  suffix = "",
  className = "",
}: {
  value: number;
  suffix?: string;
  className?: string;
}) {
  return <span className={className}>{value.toLocaleString()}{suffix}</span>;
}
