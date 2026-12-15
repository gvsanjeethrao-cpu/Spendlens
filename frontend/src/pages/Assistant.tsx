import * as React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { motion } from "framer-motion";
import { toast } from "sonner";
import { ArrowUp, Bot, Calculator, ChevronRight, FileSearch, MessageSquarePlus, Search, ShieldCheck, Sparkles, Trash2, AlertTriangle, ReceiptText } from "lucide-react";
import { api, type ChatPayload, type Conversation, type Message, type ToolTrace } from "@/lib/api";
import { useApp, useAsync } from "@/lib/store";
import { cn, fmtDate, money } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ChatChart } from "@/components/charts";

const SUGGESTIONS = [
  "How much did I spend last month?",
  "How much did I spend on groceries this year?",
  "Which restaurant did I visit the most?",
  "What were my five largest expenses?",
  "How much have I paid in restaurant tips?",
  "Compare my spending in October and November.",
  "What products did I purchase at Costco?",
  "Find receipts containing handwritten notes.",
];

const TOOL_LABEL: Record<string, { label: string; icon: React.ElementType }> = {
  get_total_expenses: { label: "Calculating expenses", icon: Calculator },
  get_monthly_expenses: { label: "Calculating monthly totals", icon: Calculator },
  get_expenses_by_category: { label: "Calculating category totals", icon: Calculator },
  get_expenses_by_vendor: { label: "Ranking vendors", icon: Calculator },
  get_receipt_details: { label: "Retrieving transaction details", icon: ReceiptText },
  search_receipts: { label: "Searching receipts", icon: Search },
  search_products: { label: "Searching products", icon: Search },
  similarity_search: { label: "Semantic search over receipts", icon: FileSearch },
  get_tip_summary: { label: "Summarizing tips", icon: Calculator },
  compare_spending_periods: { label: "Comparing periods", icon: Calculator },
  get_largest_expenses: { label: "Finding largest expenses", icon: Calculator },
};

function ToolChip({ t }: { t: ToolTrace }) {
  const [open, setOpen] = React.useState(false);
  const meta = TOOL_LABEL[t.name] ?? { label: t.name, icon: Sparkles };
  const Icon = meta.icon;
  const args = Object.entries(t.arguments ?? {}).filter(([, v]) => v !== null);
  return (
    <div className="rounded-lg border bg-surface text-xs">
      <button onClick={() => setOpen(!open)} className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left">
        <Icon className={cn("size-3.5", t.status === "ok" ? "text-primary" : "text-danger")} />
        <span className="font-medium">{meta.label}</span>
        <span className="truncate text-faint">{t.summary}</span>
        <span className="ml-auto text-faint tabular">{t.duration_ms} ms</span>
        <ChevronRight className={cn("size-3.5 text-faint transition-transform", open && "rotate-90")} />
      </button>
      {open && (
        <div className="space-y-2 border-t px-2.5 py-2">
          <div><span className="text-faint">tool</span> <code>{t.name}</code></div>
          <div><span className="text-faint">arguments</span> <code className="break-all">{args.length ? args.map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ") : "none"}</code></div>
          <pre className="max-h-56 overflow-auto whitespace-pre-wrap rounded-md bg-surface-2 p-2 text-[11px]">{JSON.stringify(t.result, null, 1)}</pre>
        </div>
      )}
    </div>
  );
}

function AssistantMessage({ content, payload }: { content: string; payload: ChatPayload | null }) {
  const { openReceipt } = useApp();
  const v = payload?.validation as Record<string, unknown> | undefined;
  return (
    <div className="flex gap-3">
      <div className="grid size-7 shrink-0 place-items-center rounded-full bg-primary-soft text-primary"><Bot className="size-4" /></div>
      <div className="min-w-0 flex-1">
        {payload?.tool_trace?.length ? <div className="mb-2 space-y-1.5">{payload.tool_trace.map((t, i) => <ToolChip key={i} t={t} />)}</div> : null}
        <div className="prose-chat text-sm leading-relaxed"><ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown></div>
        {payload?.chart && <ChatChart chart={payload.chart} />}
        {payload?.sources?.length ? (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {payload.sources.map((s) => (
              <button key={s.receipt_id} onClick={() => openReceipt(s.receipt_id)} className="inline-flex items-center gap-1.5 rounded-full border bg-surface px-2.5 py-1 text-xs hover:border-primary/50 hover:text-primary">
                <ReceiptText className="size-3" />#{s.receipt_id} {s.vendor} · {fmtDate(s.date, { month: "short", day: "numeric" })} · {money(s.amount, s.currency)}
              </button>
            ))}
          </div>
        ) : null}
        {payload && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px] text-faint">
            {v?.fallback_used ? <Badge variant="warning"><AlertTriangle />Deterministic answer from tool data</Badge>
              : v?.abstained || payload.insufficient_data ? <Badge variant="warning">Insufficient data</Badge>
              : payload.tool_trace.length ? <Badge variant="success"><ShieldCheck />Numbers verified against {payload.tool_trace.length} tool result{payload.tool_trace.length > 1 ? "s" : ""}</Badge> : null}
            {v?.corrective_reask ? <Badge variant="outline">self-corrected</Badge> : null}
            {(v?.dropped_source_ids as number[] | undefined)?.length ? <Badge variant="outline">{(v!.dropped_source_ids as number[]).length} stale source(s) removed</Badge> : null}
            <span>{(payload.latency_ms / 1000).toFixed(1)}s · {payload.model}</span>
          </div>
        )}
      </div>
    </div>
  );
}

export function AssistantPage() {
  const { version } = useApp();
  const convs = useAsync<Conversation[]>(() => api.conversations(), [version]);
  const [convId, setConvId] = React.useState<number | null>(null);
  const [messages, setMessages] = React.useState<Message[]>([]);
  const [input, setInput] = React.useState("");
  const [sending, setSending] = React.useState(false);
  const endRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, sending]);

  const openConv = async (id: number) => { setConvId(id); setMessages(await api.messages(id)); };
  const newChat = () => { setConvId(null); setMessages([]); };

  const send = async (text: string) => {
    const msg = text.trim();
    if (!msg || sending) return;
    setInput("");
    setSending(true);
    setMessages((m) => [...m, { id: Date.now(), role: "user", content: msg, payload: null, created_at: "" }]);
    try {
      const r = await api.chat(msg, convId);
      setConvId(r.conversation_id);
      setMessages((m) => [...m, { id: r.message_id, role: "assistant", content: r.answer_markdown, payload: r, created_at: "" }]);
      convs.reload();
    } catch (e) {
      toast.error((e as Error).message);
      setMessages((m) => [...m, { id: Date.now() + 1, role: "assistant", content: `Sorry, the request failed: ${(e as Error).message}`, payload: null, created_at: "" }]);
    } finally { setSending(false); }
  };

  return (
    <div className="grid h-[calc(100vh-7.5rem)] gap-4 lg:grid-cols-[240px_1fr]">
      <aside className="hidden flex-col overflow-hidden rounded-xl border bg-surface lg:flex">
        <div className="p-3"><Button variant="outline" className="w-full" onClick={newChat}><MessageSquarePlus />New chat</Button></div>
        <div className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-2">
          {(convs.data ?? []).map((c) => (
            <div key={c.id} className={cn("group flex items-center rounded-lg", convId === c.id ? "bg-primary-soft" : "hover:bg-surface-2")}>
              <button onClick={() => openConv(c.id)} className={cn("min-w-0 flex-1 truncate px-2.5 py-2 text-left text-sm", convId === c.id ? "text-primary" : "text-muted")}>{c.title}</button>
              <button className="hidden p-1.5 text-faint hover:text-danger group-hover:block" aria-label="Delete conversation"
                onClick={async () => { await api.deleteConversation(c.id); if (convId === c.id) newChat(); convs.reload(); }}><Trash2 className="size-3.5" /></button>
            </div>
          ))}
          {!convs.data?.length && <p className="px-2.5 py-2 text-xs text-faint">No conversations yet.</p>}
        </div>
      </aside>

      <section className="flex min-h-0 flex-col overflow-hidden rounded-xl border bg-surface">
        <div className="flex-1 overflow-y-auto px-4 py-6 md:px-8">
          {messages.length === 0 ? (
            <div className="mx-auto flex max-w-2xl flex-col items-center pt-8 text-center">
              <div className="grid size-12 place-items-center rounded-2xl bg-primary-soft text-primary"><Sparkles className="size-6" /></div>
              <h2 className="mt-4 text-lg font-semibold">Ask about your spending</h2>
              <p className="mt-1 max-w-md text-sm text-muted">Answers are grounded only in your confirmed receipts. Totals come from SQL tools; product and note questions use semantic search. Every number is checked before you see it.</p>
              <div className="mt-6 grid w-full gap-2 sm:grid-cols-2">
                {SUGGESTIONS.map((s) => <button key={s} onClick={() => send(s)} className="rounded-xl border bg-background/60 px-3.5 py-2.5 text-left text-sm text-muted transition-colors hover:border-primary/40 hover:text-fg">{s}</button>)}
              </div>
            </div>
          ) : (
            <div className="mx-auto max-w-3xl space-y-6">
              {messages.map((m) => (
                <motion.div key={m.id} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }}>
                  {m.role === "user" ? (
                    <div className="flex justify-end"><div className="max-w-[80%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm text-white">{m.content}</div></div>
                  ) : <AssistantMessage content={m.content} payload={m.payload} />}
                </motion.div>
              ))}
              {sending && (
                <div className="flex items-center gap-3 text-sm text-muted">
                  <div className="grid size-7 place-items-center rounded-full bg-primary-soft text-primary"><Bot className="size-4" /></div>
                  <span className="flex items-center gap-1">Calling tools and checking numbers<span className="inline-flex gap-0.5">{[0, 1, 2].map((i) => <motion.span key={i} className="size-1 rounded-full bg-current" animate={{ opacity: [0.2, 1, 0.2] }} transition={{ repeat: Infinity, duration: 1, delay: i * 0.2 }} />)}</span></span>
                </div>
              )}
              <div ref={endRef} />
            </div>
          )}
        </div>
        <form onSubmit={(e) => { e.preventDefault(); send(input); }} className="border-t p-3 md:px-8">
          <div className="mx-auto flex max-w-3xl items-end gap-2 rounded-xl border bg-background/60 p-2 focus-within:ring-2 focus-within:ring-[var(--ring)]">
            <textarea rows={1} value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ask about your expenses…"
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); } }}
              className="max-h-40 min-h-[36px] flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none placeholder:text-faint" />
            <Button type="submit" size="icon" disabled={!input.trim() || sending} aria-label="Send"><ArrowUp /></Button>
          </div>
        </form>
      </section>
    </div>
  );
}
