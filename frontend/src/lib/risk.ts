export type RiskLevel = "high" | "medium" | "low";

export function getRiskLevel(probability: number): RiskLevel {
  if (probability >= 0.7) {
    return "high";
  }
  if (probability >= 0.5) {
    return "medium";
  }
  return "low";
}
