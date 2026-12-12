import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, CheckCircle2, KeyRound, Loader2, ShieldCheck } from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { useAuth } from "../context/AuthContext";
import { getSettingsStatus, saveGeminiKey } from "../lib/api";
import { getFriendlyErrorMessage } from "../lib/errors";

export function SettingsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const isOwner = user?.role === "owner";

  const statusQuery = useQuery({
    queryKey: ["settings-status"],
    queryFn: () => getSettingsStatus(),
  });

  const [apiKey, setApiKey] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const handleSaveKey = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSavedMsg(null);
    const trimmed = apiKey.trim();
    if (!trimmed.startsWith("AIza") || trimmed.length < 25) {
      setErrorMsg("Please enter a valid Google Gemini API key starting with AIza.");
      return;
    }

    setSubmitting(true);
    try {
      const updated = await saveGeminiKey(trimmed);
      setApiKey("");
      setSavedMsg(`Connected to Gemini (${updated.model}). Your AI CFO is now live.`);
      await queryClient.invalidateQueries({ queryKey: ["settings-status"] });
    } catch (err) {
      setErrorMsg(getFriendlyErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  const isConnected = statusQuery.data?.llm_configured || statusQuery.data?.gemini_configured;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Settings
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Manage your business profile, ML predictor status, and Google Gemini AI CFO connection.
        </p>
      </div>

      {/* Profile card */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="h-5 w-5 text-pink-600" aria-hidden="true" />
          <h2 className="text-base font-semibold text-slate-900">Workspace Profile</h2>
        </div>
        <dl className="mt-4 grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-xs font-medium text-slate-500">Full name</dt>
            <dd className="mt-0.5 font-medium text-slate-900">{user?.full_name}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">Business name</dt>
            <dd className="mt-0.5 font-medium text-slate-900">{user?.business_name}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">Email</dt>
            <dd className="mt-0.5 font-medium text-slate-900">{user?.email}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">Role</dt>
            <dd className="mt-0.5 capitalize font-medium text-pink-700">{user?.role}</dd>
          </div>
        </dl>
      </section>

      {/* Gemini API Connection card */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <Bot className="h-5 w-5 text-pink-600" aria-hidden="true" />
            <h2 className="text-base font-semibold text-slate-900">
              Gemini AI CFO Connection (Google AI Studio)
            </h2>
          </div>

          {statusQuery.data && (
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                isConnected
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                  : "border-amber-200 bg-amber-50 text-amber-800"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  isConnected ? "bg-emerald-500" : "bg-amber-500"
                }`}
              />
              {isConnected
                ? `Connected (${statusQuery.data.model})`
                : "Fallback Mode (No Gemini API key set)"}
            </span>
          )}
        </div>

        <p className="mt-2 text-sm text-slate-600">
          Paste your Google AI Studio (Gemini) API key so Cash-Flow Agent AI CFO can answer any
          custom question using <code className="text-xs">gemini-2.5-flash</code> grounded in your
          deterministic backend tools. Your key is stored strictly on the backend in{" "}
          <code className="text-xs">backend/.env</code> and never sent back to the browser.
        </p>

        {errorMsg && (
          <div className="mt-4">
            <ErrorBanner message={errorMsg} />
          </div>
        )}

        {savedMsg && (
          <div
            role="status"
            className="mt-4 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-900"
          >
            <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
            <span>{savedMsg}</span>
          </div>
        )}

        {isOwner ? (
          <form onSubmit={handleSaveKey} className="mt-4 space-y-3">
            <div>
              <label
                htmlFor="gemini-api-key"
                className="block text-xs font-medium text-slate-700"
              >
                Google AI Studio (Gemini) API Key
              </label>
              <div className="relative mt-1">
                <KeyRound
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  id="gemini-api-key"
                  type="password"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder="AIzaSy..."
                  className="w-full rounded-lg border border-slate-300 bg-white py-2.5 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-pink-600 focus:outline-none focus:ring-2 focus:ring-pink-600/20"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={submitting || !apiKey.trim()}
              className="inline-flex items-center gap-2 rounded-lg bg-pink-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-pink-700 focus:outline-none focus:ring-2 focus:ring-pink-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:bg-pink-300"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  <span>Verifying with Gemini…</span>
                </>
              ) : (
                <span>Connect Gemini API</span>
              )}
            </button>
          </form>
        ) : (
          <p className="mt-4 text-xs text-amber-800">
            Only business owners can update the Gemini API key.
          </p>
        )}
      </section>
    </div>
  );
}
