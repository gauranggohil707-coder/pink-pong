import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "../context/AuthContext";
import { ChatWidget } from "../components/chatbot/ChatWidget";

// Stub scrollIntoView in jsdom
Element.prototype.scrollIntoView = vi.fn();

// Mock ResizeObserver for Recharts ResponsiveContainer in jsdom
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver = ResizeObserverStub;

function renderChatWidget() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter>
          <ChatWidget />
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

describe("Cash-Flow Agent AI CFO ChatWidget", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("opens, loads suggestions, sends a message, renders rich blocks and quick actions, and clears history", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = (init?.method || "GET").toUpperCase();

      if (url.endsWith("/api/auth/me")) {
        return new Response(
          JSON.stringify({
            id: 1,
            email: "owner@sme.in",
            full_name: "Aarav Mehta",
            business_name: "Mehta Packaging",
            role: "owner",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/chat/session/") && method === "GET") {
        return new Response(
          JSON.stringify({ session_id: "user-1-default", messages: [] }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/chat/suggestions")) {
        return new Response(
          JSON.stringify({ suggestions: ["What is my current cash position?"] }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/chat") && method === "POST") {
        return new Response(
          JSON.stringify({
            session_id: "user-1-default",
            answer: "Your current cash balance is **₹1,70,000**.",
            blocks: [
              {
                type: "kpi_cards",
                data: {
                  cards: [
                    { label: "Current Cash Balance", value: "₹1,70,000", tone: "default" },
                  ],
                },
              },
              {
                type: "warning",
                data: { severity: "warning", title: "Alert", message: "Watch overdue AR." },
              },
              {
                type: "table",
                data: {
                  title: "Top Overdue",
                  columns: [{ key: "customer", label: "Customer" }],
                  rows: [{ customer: "Alpha Traders" }],
                },
              },
              {
                type: "reminder_drafts",
                data: {
                  drafts: [
                    {
                      customer: "Alpha Traders",
                      total_amount: 100000,
                      subject: "Payment Reminder",
                      body: "Please settle INV-T1.",
                    },
                  ],
                },
              },
            ],
            actions: [{ id: "view_risky_customers", label: "View Risky Customers" }],
            data_sources: ["get_cash_position"],
            as_of_date: "2026-12-12",
            status: "ok",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/chat/session/") && method === "DELETE") {
        return new Response(JSON.stringify({ status: "ok" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response("{}", { status: 404 });
    });

    renderChatWidget();

    const launcher = await screen.findByRole("button", {
      name: /Open Cash-Flow Agent AI CFO chat/i,
    });
    fireEvent.click(launcher);

    expect(
      await screen.findByRole("dialog", { name: /Cash-Flow Agent AI CFO chat/i })
    ).toBeInTheDocument();

    const suggestionBtn = await screen.findByRole("button", {
      name: /What is my current cash position\?/i,
    });
    fireEvent.click(suggestionBtn);

    await waitFor(() => {
      expect(screen.getAllByText(/1,70,000/).length).toBeGreaterThanOrEqual(2);
    });
    expect(screen.getByText(/Watch overdue AR\./)).toBeInTheDocument();
    expect(screen.getAllByText(/Alpha Traders/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Sources: get_cash_position/)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /View Risky Customers/i })
    ).toBeInTheDocument();

    // Clear conversation with confirmation
    fireEvent.click(screen.getByRole("button", { name: /Clear conversation/i }));
    fireEvent.click(screen.getByRole("button", { name: /^Clear$/i }));

    await waitFor(() => {
      expect(screen.queryByText(/Sources: get_cash_position/)).not.toBeInTheDocument();
    });
  });

  it("handles chat API errors gracefully with retry button", async () => {
    let attempts = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = (init?.method || "GET").toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return new Response(
          JSON.stringify({
            id: 1,
            email: "owner@sme.in",
            full_name: "Aarav Mehta",
            business_name: "Mehta Packaging",
            role: "owner",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/chat/session/") || url.endsWith("/api/chat/suggestions")) {
        return new Response(JSON.stringify({ session_id: "user-1-default", messages: [], suggestions: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/api/chat") && method === "POST") {
        attempts += 1;
        if (attempts === 1) {
          return new Response(JSON.stringify({ detail: "Temporary error" }), {
            status: 500,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response(
          JSON.stringify({
            session_id: "user-1-default",
            answer: "Recovered cash balance is **₹1,70,000**.",
            blocks: [],
            actions: [],
            data_sources: ["get_cash_position"],
            as_of_date: "2026-12-12",
            status: "ok",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response("{}", { status: 404 });
    });

    renderChatWidget();
    fireEvent.click(await screen.findByRole("button", { name: /Open Cash-Flow Agent AI CFO chat/i }));

    const input = screen.getByLabelText(/Ask Cash-Flow Agent AI CFO/i);
    fireEvent.change(input, { target: { value: "Cash status?" } });
    fireEvent.click(screen.getByRole("button", { name: /Send message/i }));

    const retryBtn = await screen.findByRole("button", { name: /Retry/i });
    fireEvent.click(retryBtn);

    await waitFor(() => {
      expect(screen.getByText(/Recovered cash balance/)).toBeInTheDocument();
    });
  });
});
