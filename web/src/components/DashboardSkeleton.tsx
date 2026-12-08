"use client";

export function DashboardSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading security telemetry">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {[0, 1, 2].map((i) => (
          <div
            key={i}
            className="h-24 rounded-xl bg-[#101421] border border-slate-800/80 p-4 animate-pulse flex flex-col justify-between"
          >
            <div className="h-3 w-24 rounded bg-[#171D2E]" />
            <div className="h-6 w-32 rounded bg-[#171D2E]" />
          </div>
        ))}
      </div>

      <div className="rounded-xl bg-[#101421] border border-slate-800/80 p-5 space-y-3">
        <div className="h-4 w-44 rounded bg-[#171D2E] animate-pulse mb-4" />
        {Array.from({ length: rows }).map((_, idx) => (
          <div
            key={idx}
            className="h-12 rounded-lg bg-[#0B0F1A] border border-slate-800/60 animate-pulse"
          />
        ))}
      </div>
    </div>
  );
}
