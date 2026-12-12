interface SkeletonProps {
  className?: string;
}

export function Skeleton({ className = "h-4 w-full" }: SkeletonProps) {
  return (
    <div
      aria-hidden="true"
      className={`animate-pulse rounded-lg bg-slate-200/80 ${className}`}
    />
  );
}

export function KpiCardSkeleton() {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <Skeleton className="h-4 w-28" />
      <Skeleton className="mt-3 h-9 w-36" />
      <Skeleton className="mt-3 h-4 w-44" />
    </div>
  );
}

export function ChartCardSkeleton() {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <Skeleton className="h-5 w-44" />
      <Skeleton className="mt-2 h-4 w-64" />
      <Skeleton className="mt-6 h-72 w-full" />
    </div>
  );
}
