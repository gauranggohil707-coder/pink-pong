import { describe, expect, it } from "vitest";
import { formatCurrency, formatCurrencyCompact } from "../lib/format";

describe("formatCurrency", () => {
  it("formats positive USD and CAD amounts cleanly", () => {
    expect(formatCurrency(182000)).toBe("$182,000");
    expect(formatCurrency(1234567, "USD")).toBe("$1,234,567");
    expect(formatCurrency(3300, "CAD")).toBe("CA$3,300");
  });

  it("formats zero cleanly", () => {
    expect(formatCurrency(0)).toBe("$0");
  });

  it("formats negative amounts with unicode minus before currency symbol", () => {
    expect(formatCurrency(-12000)).toBe("−$12,000");
  });

  it("formats compact chart axis labels cleanly", () => {
    expect(formatCurrencyCompact(1800000)).toBe("$1.8M");
    expect(formatCurrencyCompact(50000)).toBe("$50K");
  });
});
