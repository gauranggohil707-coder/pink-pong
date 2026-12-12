import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "../context/AuthContext";
import { ProtectedRoute } from "../components/auth/ProtectedRoute";
import { AppShell } from "../components/layout/AppShell";
import { LoginPage } from "../pages/LoginPage";
import { validatePasswordStrength } from "../lib/password";

function renderWithRouter(initialEntries: string[]) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter initialEntries={initialEntries}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <AppShell>
                    <div>Dashboard Protected Content</div>
                  </AppShell>
                </ProtectedRoute>
              }
            />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

describe("Phase A Frontend Auth", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("enforces client-side password strength rules", () => {
    expect(validatePasswordStrength("abc1")).toMatch(/8 characters/);
    expect(validatePasswordStrength("password123")).toMatch(/too common/i);
    expect(validatePasswordStrength("AaravPass1", "aarav@company.in")).toMatch(
      /email name/i
    );
    expect(validatePasswordStrength("StrongBiz#2026", "aarav@company.in")).toBeNull();
  });

  it("redirects unauthenticated users from protected route to /login and returns after login", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/me") || url.endsWith("/api/auth/refresh")) {
        return new Response(JSON.stringify({ detail: "Authentication required" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/api/auth/login")) {
        return new Response(
          JSON.stringify({
            user: {
              id: 1,
              email: "owner@sme.in",
              full_name: "Aarav Mehta",
              business_name: "Mehta Packaging",
              role: "owner",
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response("{}", { status: 404 });
    });

    renderWithRouter(["/dashboard"]);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Sign in to Cash-Flow Agent/i })).toBeInTheDocument();
    });

    // Inline email validation
    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "not-an-email" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign in/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(/valid email/i);

    // Valid login redirects back to /dashboard
    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "owner@sme.in" },
    });
    fireEvent.change(screen.getByLabelText(/^Password$/i), {
      target: { value: "StrongBiz#2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign in/i }));

    await waitFor(() => {
      expect(screen.getByText("Dashboard Protected Content")).toBeInTheDocument();
    });
    expect(fetchMock).toHaveBeenCalled();
  });

  it("shows generic error on failed login and logs out via profile menu", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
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
      if (url.endsWith("/api/auth/logout")) {
        return new Response(JSON.stringify({ message: "Logged out successfully." }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/api/auth/login")) {
        return new Response(JSON.stringify({ detail: "Invalid email or password." }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response("{}", { status: 401 });
    });

    renderWithRouter(["/dashboard"]);

    await waitFor(() => {
      expect(screen.getByText("Dashboard Protected Content")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Account menu/i }));
    expect(screen.getByText("Mehta Packaging")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("menuitem", { name: /Log out/i }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Sign in to Cash-Flow Agent/i })).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "owner@sme.in" },
    });
    fireEvent.change(screen.getByLabelText(/^Password$/i), {
      target: { value: "WrongPass#123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign in/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Invalid email or password.");
    });
  });
});
