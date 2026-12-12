import { describe, expect, it } from "vitest";
import { formatINR, formatINRCompact } from "../lib/format";

describe("formatINR", () => {
  it("formats positive Indian rupee amounts with Indian grouping", () => {
    expect(formatINR(182000)).toBe("₹1,82,000");
    expect(formatINR(1234567)).toBe("₹12,34,567");
  });

  it("formats zero cleanly", () => {
    expect(formatINR(0)).toBe("₹0");
  });

  it("formats negative amounts with unicode minus before rupee symbol", () => {
    expect(formatINR(-12000)).toBe("−₹12,000");
  });

  it("formats compact chart axis labels in ₹ (K / L / Cr)", () => {
    expect(formatINRCompact(25000000)).toBe("₹2.5Cr");
    expect(formatINRCompact(180000)).toBe("₹1.8L");
    expect(formatINRCompact(50000)).toBe("₹50K");
  });
});
