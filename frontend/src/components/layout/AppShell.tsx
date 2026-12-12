import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  Bell,
  ChevronDown,
  FileText,
  LayoutDashboard,
  LineChart,
  LogOut,
  Menu,
  Search,
  Settings,
  SlidersHorizontal,
  Upload,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { ChatWidget } from "../chatbot/ChatWidget";

interface AppShellProps {
  children: ReactNode;
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "PP";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function AppShell({ children }: AppShellProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleOutside = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
        setMobileNavOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, []);

  const handleLogout = async () => {
    setMenuOpen(false);
    await logout();
    navigate("/login", { replace: true });
  };

  const scrollToSection = (sectionId: string) => {
    setMobileNavOpen(false);
    if (location.pathname !== "/dashboard") {
      navigate(`/dashboard#${sectionId}`);
      return;
    }
    document.getElementById(sectionId)?.scrollIntoView({ behavior: "smooth" });
  };

  const handleHeaderSearch = (value: string) => {
    setSearchTerm(value);
    window.dispatchEvent(new CustomEvent("pinkpong:search", { detail: value }));
  };

  const openWhatIf = () => {
    setMobileNavOpen(false);
    window.dispatchEvent(
      new CustomEvent("pinkpong:open-chat", {
        detail: "What if my sales decrease by 20%?",
      })
    );
  };

  const navItems = (
    <nav aria-label="Main navigation" className="space-y-1">
      <Link
        to="/dashboard"
        onClick={() => setMobileNavOpen(false)}
        className={`flex items-center gap-3 rounded-lg px-3.5 py-2.5 text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-pink-600 ${
          location.pathname === "/dashboard"
            ? "bg-pink-600 text-white shadow-sm"
            : "text-slate-600 hover:bg-pink-50 hover:text-pink-700"
        }`}
      >
        <LayoutDashboard className="h-4 w-4" aria-hidden="true" />
        <span>Dashboard</span>
      </Link>

      <button
        type="button"
        onClick={() => scrollToSection("invoices-section")}
        className="flex w-full items-center gap-3 rounded-lg px-3.5 py-2.5 text-left text-sm font-medium text-slate-600 transition-colors hover:bg-pink-50 hover:text-pink-700 focus:outline-none focus:ring-2 focus:ring-pink-600"
      >
        <FileText className="h-4 w-4" aria-hidden="true" />
        <span>Invoices</span>
      </button>

      <button
        type="button"
        onClick={() => scrollToSection("customers-section")}
        className="flex w-full items-center gap-3 rounded-lg px-3.5 py-2.5 text-left text-sm font-medium text-slate-600 transition-colors hover:bg-pink-50 hover:text-pink-700 focus:outline-none focus:ring-2 focus:ring-pink-600"
      >
        <Users className="h-4 w-4" aria-hidden="true" />
        <span>Customers</span>
      </button>

      <button
        type="button"
        onClick={() => scrollToSection("forecast-section")}
        className="flex w-full items-center gap-3 rounded-lg px-3.5 py-2.5 text-left text-sm font-medium text-slate-600 transition-colors hover:bg-pink-50 hover:text-pink-700 focus:outline-none focus:ring-2 focus:ring-pink-600"
      >
        <LineChart className="h-4 w-4" aria-hidden="true" />
        <span>Forecast</span>
      </button>

      <button
        type="button"
        onClick={openWhatIf}
        className="flex w-full items-center gap-3 rounded-lg px-3.5 py-2.5 text-left text-sm font-medium text-slate-600 transition-colors hover:bg-pink-50 hover:text-pink-700 focus:outline-none focus:ring-2 focus:ring-pink-600"
      >
        <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
        <span>What-If</span>
      </button>

      {user?.role === "owner" && (
        <Link
          to="/"
          onClick={() => setMobileNavOpen(false)}
          className={`flex items-center gap-3 rounded-lg px-3.5 py-2.5 text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-pink-600 ${
            location.pathname === "/"
              ? "bg-pink-600 text-white shadow-sm"
              : "text-slate-600 hover:bg-pink-50 hover:text-pink-700"
          }`}
        >
          <Upload className="h-4 w-4" aria-hidden="true" />
          <span>Upload Data</span>
        </Link>
      )}

      <Link
        to="/settings"
        onClick={() => setMobileNavOpen(false)}
        className={`flex items-center gap-3 rounded-lg px-3.5 py-2.5 text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-pink-600 ${
          location.pathname === "/settings"
            ? "bg-pink-600 text-white shadow-sm"
            : "text-slate-600 hover:bg-pink-50 hover:text-pink-700"
        }`}
      >
        <Settings className="h-4 w-4" aria-hidden="true" />
        <span>Settings</span>
      </Link>
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Desktop Left Sidebar */}
      <aside className="hidden w-56 shrink-0 flex-col border-r border-slate-200 bg-white lg:flex">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-100 px-5">
          <Link
            to="/dashboard"
            className="flex items-center gap-2.5 rounded-lg focus:outline-none focus:ring-2 focus:ring-pink-600"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-pink-600 text-white shadow-sm">
              <span className="h-2.5 w-2.5 rounded-full bg-white" />
            </span>
            <span className="text-base font-semibold tracking-tight text-slate-900">
              Pink Pong
            </span>
          </Link>
        </div>
        <div className="flex-1 px-3 py-4">{navItems}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/40"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="relative z-10 flex w-64 flex-col bg-white p-4 shadow-xl">
            <div className="flex items-center justify-between pb-4">
              <span className="flex items-center gap-2 font-semibold text-slate-900">
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-pink-600">
                  <span className="h-2 w-2 rounded-full bg-white" />
                </span>
                Pink Pong
              </span>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileNavOpen(false)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {navItems}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 sm:px-6 lg:px-8">
          <div className="flex flex-1 items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setMobileNavOpen(true)}
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>

            <div className="relative hidden w-full max-w-md sm:block">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                type="search"
                aria-label="Search invoices and customers"
                value={searchTerm}
                onChange={(e) => handleHeaderSearch(e.target.value)}
                placeholder="Search invoices, customers..."
                className="w-full rounded-lg border border-slate-200 bg-slate-100/80 py-1.5 pl-9 pr-3 text-sm text-slate-800 placeholder:text-slate-400 focus:border-pink-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-pink-600/20"
              />
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => scrollToSection("alerts-heading")}
              aria-label="Jump to alerts"
              className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-800 focus:outline-none focus:ring-2 focus:ring-pink-600"
            >
              <Bell className="h-4 w-4" aria-hidden="true" />
              <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-pink-600" />
            </button>

            {user && (
              <div ref={menuRef} className="relative">
                <button
                  type="button"
                  onClick={() => setMenuOpen((prev) => !prev)}
                  aria-haspopup="menu"
                  aria-expanded={menuOpen}
                  aria-label="Account menu"
                  className="inline-flex items-center gap-2 rounded-lg px-2 py-1 text-sm text-slate-700 hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-pink-600 focus:ring-offset-2"
                >
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-pink-100 text-xs font-semibold text-pink-700">
                    {getInitials(user.full_name)}
                  </span>
                  <div className="hidden text-left sm:block">
                    <p className="max-w-[130px] truncate text-xs font-semibold text-slate-900">
                      {user.full_name}
                    </p>
                    <p className="text-[11px] capitalize text-slate-500">
                      {user.role}
                    </p>
                  </div>
                  <ChevronDown className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                </button>

                {menuOpen && (
                  <div
                    role="menu"
                    aria-label="Profile options"
                    className="absolute right-0 z-30 mt-2 w-64 rounded-xl border border-slate-200 bg-white p-2 shadow-lg"
                  >
                    <div className="border-b border-slate-100 px-3 py-2.5">
                      <p className="truncate text-sm font-semibold text-slate-900">
                        {user.full_name}
                      </p>
                      <p className="truncate text-xs text-slate-500">
                        {user.business_name}
                      </p>
                      <span className="mt-1.5 inline-block rounded-full bg-pink-50 px-2 py-0.5 text-[11px] font-medium capitalize text-pink-700">
                        {user.role}
                      </span>
                    </div>

                    <Link
                      to="/settings"
                      role="menuitem"
                      onClick={() => setMenuOpen(false)}
                      className="mt-1 flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Settings className="h-4 w-4" aria-hidden="true" />
                      <span>Settings &amp; Claude API</span>
                    </Link>

                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => void handleLogout()}
                      className="mt-0.5 flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm font-medium text-red-600 hover:bg-red-50 focus:outline-none focus:ring-2 focus:ring-pink-600"
                    >
                      <LogOut className="h-4 w-4" aria-hidden="true" />
                      <span>Log out</span>
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1200px] flex-1 px-4 py-6 sm:px-6 sm:py-7 lg:px-8">
          {children}
        </main>
      </div>

      <ChatWidget />
    </div>
  );
}
