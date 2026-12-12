import { describe, expect, it } from "vitest";
import { formatINR } from "../lib/format";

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
});
