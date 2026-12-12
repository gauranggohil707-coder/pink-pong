import { AlertTriangle, CheckCircle2, Clock } from "lucide-react";
import { formatPercent } from "../../lib/format";
import { getRiskLevel, type RiskLevel } from "../../lib/risk";

interface RiskPillProps {
  probability: number;
}

const PILL_CONFIG: Record<
  RiskLevel,
  { label: string; classes: string; Icon: typeof AlertTriangle }
> = {
  high: {
    label: "High",
    classes: "border-red-200 bg-red-50 text-red-700",
    Icon: AlertTriangle,
  },
  medium: {
    label: "Medium",
    classes: "border-amber-200 bg-amber-50 text-amber-700",
    Icon: Clock,
  },
  low: {
    label: "Low",
    classes: "border-green-200 bg-green-50 text-green-700",
    Icon: CheckCircle2,
  },
};

export function RiskPill({ probability }: RiskPillProps) {
  const level = getRiskLevel(probability);
  const { label, classes, Icon } = PILL_CONFIG[level];

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium tabular-nums ${classes}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>
        {label} {formatPercent(probability)}
      </span>
    </span>
  );
}
