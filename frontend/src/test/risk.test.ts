import React from "react";
import { describe, expect, it } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { RiskTable } from "../components/dashboard/RiskTable";
import { getRiskLevel } from "../lib/risk";
import type { InvoiceRisk } from "../types";

describe("getRiskLevel", () => {
  it("classifies high, medium, and low risk probabilities including boundaries", () => {
    expect(getRiskLevel(0.82)).toBe("high");
    expect(getRiskLevel(0.54)).toBe("medium");
    expect(getRiskLevel(0.12)).toBe("low");
    expect(getRiskLevel(0.5)).toBe("medium");
    expect(getRiskLevel(0.7)).toBe("high");
  });
});

describe("RiskTable sort toggle", () => {
  const sampleInvoices: InvoiceRisk[] = [
    {
      invoice_id: "INV-101",
      customer: "Alpha Goods",
      amount: 90000,
      late_probability: 0.45,
      expected_pay_date: "2026-12-20",
      suggestion: "Monitor until due date",
    },
    {
      invoice_id: "INV-102",
      customer: "Beta Traders",
      amount: 25000,
      late_probability: 0.88,
      expected_pay_date: "2026-12-28",
      suggestion: "Send reminder",
    },
  ];

  it("toggles sort direction and updates aria-sort for Late risk and Amount", () => {
    render(React.createElement(RiskTable, { invoices: sampleInvoices }));

    const table = screen.getByRole("table");
    const lateRiskHeader = within(table).getByRole("columnheader", {
      name: /Late risk/i,
    });
    const amountHeader = within(table).getByRole("columnheader", {
      name: /Amount/i,
    });

    // Default sort is Late risk descending: INV-102 (0.88) first
    expect(lateRiskHeader).toHaveAttribute("aria-sort", "descending");
    expect(amountHeader).toHaveAttribute("aria-sort", "none");

    let rows = within(table).getAllByRole("row").slice(1);
    expect(within(rows[0]).getByText("INV-102")).toBeInTheDocument();

    // Toggle Late risk to ascending: INV-101 (0.45) first
    fireEvent.click(
      within(lateRiskHeader).getByRole("button", { name: /Late risk/i })
    );
    expect(lateRiskHeader).toHaveAttribute("aria-sort", "ascending");
    rows = within(table).getAllByRole("row").slice(1);
    expect(within(rows[0]).getByText("INV-101")).toBeInTheDocument();

    // Sort by Amount descending: INV-101 (90,000) first, then toggle to ascending: INV-102 (25,000) first
    const amountButton = within(amountHeader).getByRole("button", {
      name: /Amount/i,
    });
    fireEvent.click(amountButton);
    expect(amountHeader).toHaveAttribute("aria-sort", "descending");
    expect(lateRiskHeader).toHaveAttribute("aria-sort", "none");
    rows = within(table).getAllByRole("row").slice(1);
    expect(within(rows[0]).getByText("INV-101")).toBeInTheDocument();

    fireEvent.click(amountButton);
    expect(amountHeader).toHaveAttribute("aria-sort", "ascending");
    rows = within(table).getAllByRole("row").slice(1);
    expect(within(rows[0]).getByText("INV-102")).toBeInTheDocument();
  });
});
