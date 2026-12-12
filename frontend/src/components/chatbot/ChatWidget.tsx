import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bot,
  Loader2,
  MessageSquare,
  Minimize2,
  RefreshCw,
  Send,
  Sparkles,
  Square,
  Trash2,
} from "lucide-react";
import {
  clearChatSession,
  getChatHistory,
  getChatSuggestions,
  sendChatMessage,
} from "../../lib/api";
import { getFriendlyErrorMessage } from "../../lib/errors";
import { useAuth } from "../../context/AuthContext";
import type { ChatAction, ChatHistoryItem, UIBlock } from "../../types";
import { ChatBlocks } from "./ChatBlocks";

interface ChatMessageUI {
  id: string;
  role: "user" | "assistant";
  content: string;
  blocks?: UIBlock[];
  actions?: ChatAction[];
  data_sources?: string[];
  as_of_date?: string | null;
  status?: "ok" | "partial" | "error";
  timestamp: string;
}

function renderInlineMarkdown(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

function SimpleMarkdown({ text }: { text: string }) {
  const lines = text.split("\n");
  return (
    <div className="space-y-1.5 text-sm leading-relaxed">
      {lines.map((line, idx) => {
        const trimmed = line.trim();
        if (!trimmed) {
          return <div key={idx} className="h-1" />;
        }
        if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
          return (
            <div key={idx} className="flex gap-1.5 pl-1">
              <span aria-hidden="true">•</span>
              <span>{renderInlineMarkdown(trimmed.slice(2))}</span>
            </div>
          );
        }
        return <p key={idx}>{renderInlineMarkdown(line)}</p>;
      })}
    </div>
  );
}

function formatClockTime(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return "";
  }
  return parsed.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function ChatWidget() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessageUI[]>([]);
  const [suggestions, setSuggestions] = useState<string[]>([
    "What is my current cash position?",
    "Predict my cash flow for the next 30 days.",
    "Which customers have the highest payment risk?",
    "What if my sales decrease by 20%?",
  ]);
  const [inputValue, setInputValue] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lastFailedMessage, setLastFailedMessage] = useState<string | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const listEndRef = useRef<HTMLDivElement>(null);

  const sessionId = user ? `user-${user.id}-default` : "default";

  useEffect(() => {
    if (!user || !isOpen) return;
    let active = true;

    async function hydrate() {
      try {
        const [hist, sugg] = await Promise.all([
          getChatHistory(sessionId),
          getChatSuggestions(),
        ]);
        if (!active) return;
        if (sugg.suggestions.length > 0) {
          setSuggestions(sugg.suggestions);
        }
        setMessages(
          hist.messages.map((m: ChatHistoryItem) => ({
            id: String(m.id),
            role: m.role,
            content: m.content,
            blocks: m.blocks,
            actions: m.actions,
            data_sources: m.data_sources,
            as_of_date: m.as_of_date,
            status: m.status,
            timestamp: m.created_at,
          }))
        );
      } catch {
        // Non-blocking hydration fallback
      }
    }

    void hydrate();
    return () => {
      active = false;
    };
  }, [user, isOpen, sessionId]);

  useEffect(() => {
    if (isOpen) {
      listEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, isOpen, isSending]);

  useEffect(() => {
    const onOpenChat = (event: Event) => {
      const prompt = (event as CustomEvent<string>).detail;
      setIsOpen(true);
      if (prompt) {
        setInputValue(prompt);
      }
    };
    window.addEventListener("cashflow:open-chat", onOpenChat);
    return () => window.removeEventListener("cashflow:open-chat", onOpenChat);
  }, []);

  useEffect(() => {
    const onKeyDown = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape" && isOpen) {
        setIsOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen]);

  if (!user) {
    return null;
  }

  const handleSend = async (rawText?: string) => {
    const text = (rawText ?? inputValue).trim();
    if (!text || isSending) return;

    setErrorMsg(null);
    setLastFailedMessage(null);
    if (!rawText) {
      setInputValue("");
    }

    const userMsg: ChatMessageUI = {
      id: `u-${Date.now()}`,
      role: "user",
      content: text,
      timestamp: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setIsSending(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const resp = await sendChatMessage(sessionId, text, controller.signal);
      const aiMsg: ChatMessageUI = {
        id: `a-${Date.now()}`,
        role: "assistant",
        content: resp.answer,
        blocks: resp.blocks,
        actions: resp.actions,
        data_sources: resp.data_sources,
        as_of_date: resp.as_of_date,
        status: resp.status,
        timestamp: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, aiMsg]);
    } catch (err) {
      if ((err as Error)?.name === "AbortError") {
        setErrorMsg("Request cancelled.");
      } else {
        setErrorMsg(getFriendlyErrorMessage(err));
        setLastFailedMessage(text);
      }
    } finally {
      abortRef.current = null;
      setIsSending(false);
    }
  };

  const handleCancel = () => {
    abortRef.current?.abort();
  };

  const handleClearConfirmed = async () => {
    try {
      await clearChatSession(sessionId);
      setMessages([]);
      setErrorMsg(null);
      setConfirmClear(false);
    } catch (err) {
      setErrorMsg(getFriendlyErrorMessage(err));
    }
  };

  const handleActionClick = (action: ChatAction, msg?: ChatMessageUI) => {
    if (
      action.id === "view_risky_customers" ||
      action.id === "view_overdue_invoices" ||
      action.id === "view_forecast"
    ) {
      navigate("/dashboard");
      return;
    }
    if (action.id === "run_simulation") {
      void handleSend("What if my sales decrease by 20%?");
      return;
    }
    if (action.id === "generate_report") {
      const summary = [
        `Cash-Flow Agent AI CFO Financial Summary (${user.business_name})`,
        `Generated: ${new Date().toISOString()}`,
        `Sources: ${(msg?.data_sources || []).join(", ") || "dashboard"}`,
        "",
        msg?.content || "No summary available.",
      ].join("\n");
      const blob = new Blob([summary], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "cash-flow-agent-cfo-report.txt";
      a.click();
      URL.revokeObjectURL(url);
    }
  };

  const handleInputKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void handleSend();
    }
  };

  return (
    <>
      {!isOpen && (
        <button
          type="button"
          onClick={() => setIsOpen(true)}
          aria-label="Open Cash-Flow Agent AI CFO chat"
          className="fixed bottom-5 right-5 z-40 inline-flex items-center gap-2 rounded-full bg-pink-600 px-4 py-3 text-sm font-semibold text-white shadow-lg transition-transform hover:scale-[1.02] hover:bg-pink-700 focus:outline-none focus:ring-2 focus:ring-pink-600 focus:ring-offset-2"
        >
          <MessageSquare className="h-5 w-5" aria-hidden="true" />
          <span>Cash-Flow Agent AI CFO</span>
        </button>
      )}

      {isOpen && (
        <section
          role="dialog"
          aria-label="Cash-Flow Agent AI CFO chat"
          className="fixed inset-0 z-50 flex flex-col bg-white shadow-2xl sm:inset-auto sm:bottom-5 sm:right-5 sm:h-[640px] sm:w-[400px] sm:max-h-[calc(100vh-2.5rem)] sm:max-w-[calc(100vw-2.5rem)] sm:rounded-2xl sm:border sm:border-slate-200"
        >
          {/* Header */}
          <header className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <div className="flex items-center gap-2.5">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-pink-600 text-white">
                <Bot className="h-4 w-4" aria-hidden="true" />
              </span>
              <div>
                <div className="flex items-center gap-1.5">
                  <h2 className="text-sm font-semibold text-slate-900">
                    Cash-Flow Agent AI CFO
                  </h2>
                  <span
                    title="Online"
                    className="h-2 w-2 rounded-full bg-green-500"
                    aria-label="Online"
                  />
                </div>
                <p className="text-[11px] text-slate-500">{user.business_name}</p>
              </div>
            </div>

            <div className="flex items-center gap-1">
              {messages.length > 0 && !confirmClear && (
                <button
                  type="button"
                  onClick={() => setConfirmClear(true)}
                  aria-label="Clear conversation"
                  title="Clear conversation"
                  className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-600"
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </button>
              )}
              <button
                type="button"
                onClick={() => setIsOpen(false)}
                aria-label="Minimize chat"
                title="Minimize"
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-600"
              >
                <Minimize2 className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </header>

          {confirmClear && (
            <div
              role="alertdialog"
              aria-label="Confirm clear conversation"
              className="flex items-center justify-between border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900"
            >
              <span>Clear this chat history?</span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setConfirmClear(false)}
                  className="rounded px-2 py-1 font-medium text-slate-700 hover:bg-amber-100"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={() => void handleClearConfirmed()}
                  className="rounded bg-red-600 px-2.5 py-1 font-semibold text-white hover:bg-red-700"
                >
                  Clear
                </button>
              </div>
            </div>
          )}

          {/* Messages */}
          <div className="flex-1 space-y-4 overflow-y-auto bg-slate-50 px-4 py-4">
            {messages.length === 0 && (
              <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                  <Sparkles className="h-4 w-4 text-indigo-600" aria-hidden="true" />
                  <span>Ask your AI CFO anything</span>
                </div>
                <p className="text-xs text-slate-500">
                  Every number comes directly from your verified invoices, forecasts, and transactions.
                </p>
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {suggestions.slice(0, 5).map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => void handleSend(q)}
                      className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left text-xs font-medium text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-600"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col ${
                  msg.role === "user" ? "items-end" : "items-start"
                }`}
              >
                <div
                  className={`max-w-[92%] rounded-2xl px-3.5 py-2.5 shadow-sm ${
                    msg.role === "user"
                      ? "bg-pink-600 text-white"
                      : "border border-slate-200 bg-white text-slate-900"
                  }`}
                >
                  <SimpleMarkdown text={msg.content} />
                  {msg.role === "assistant" && msg.blocks && (
                    <ChatBlocks blocks={msg.blocks} />
                  )}

                  {msg.role === "assistant" && msg.actions && msg.actions.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-100 pt-2.5">
                      {msg.actions.map((act) => (
                        <button
                          key={act.id}
                          type="button"
                          onClick={() => handleActionClick(act, msg)}
                          className="rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100 focus:outline-none focus:ring-2 focus:ring-indigo-600"
                        >
                          {act.label}
                        </button>
                      ))}
                    </div>
                  )}

                  {msg.role === "assistant" &&
                    msg.data_sources &&
                    msg.data_sources.length > 0 && (
                      <p className="mt-2 border-t border-slate-100 pt-1.5 text-[11px] text-slate-400">
                        Sources: {msg.data_sources.join(", ")}
                        {msg.as_of_date ? ` · As of ${msg.as_of_date}` : ""}
                      </p>
                    )}
                </div>
                <span className="mt-1 px-1 text-[10px] text-slate-400">
                  {formatClockTime(msg.timestamp)}
                </span>
              </div>
            ))}

            {isSending && (
              <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-xs text-slate-600">
                <div className="flex items-center gap-2">
                  <Loader2 className="h-4 w-4 animate-spin text-indigo-600" aria-hidden="true" />
                  <span>Analyzing your financial data…</span>
                </div>
                <button
                  type="button"
                  onClick={handleCancel}
                  aria-label="Cancel request"
                  className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                >
                  <Square className="h-2.5 w-2.5" aria-hidden="true" />
                  <span>Cancel</span>
                </button>
              </div>
            )}

            {errorMsg && (
              <div
                role="alert"
                className="flex items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-900"
              >
                <span>{errorMsg}</span>
                {lastFailedMessage && (
                  <button
                    type="button"
                    onClick={() => void handleSend(lastFailedMessage)}
                    className="inline-flex shrink-0 items-center gap-1 rounded border border-red-300 bg-white px-2 py-1 font-semibold text-red-700 hover:bg-red-50"
                  >
                    <RefreshCw className="h-3 w-3" aria-hidden="true" />
                    <span>Retry</span>
                  </button>
                )}
              </div>
            )}

            <div ref={listEndRef} />
          </div>

          {/* Input */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleSend();
            }}
            className="border-t border-slate-200 bg-white p-3"
          >
            <label htmlFor="ai-cfo-input" className="sr-only">
              Ask Cash-Flow Agent AI CFO
            </label>
            <div className="flex items-end gap-2">
              <textarea
                id="ai-cfo-input"
                rows={1}
                disabled={isSending}
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                onKeyDown={handleInputKeyDown}
                placeholder="Ask about cash, invoices, or what-if…"
                className="max-h-28 flex-1 resize-none rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-600/20 disabled:bg-slate-100"
              />
              <button
                type="submit"
                disabled={isSending || !inputValue.trim()}
                aria-label="Send message"
                className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-pink-600 text-white hover:bg-pink-700 focus:outline-none focus:ring-2 focus:ring-pink-600 focus:ring-offset-1 disabled:cursor-not-allowed disabled:bg-pink-300"
              >
                <Send className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </form>
        </section>
      )}
    </>
  );
}
