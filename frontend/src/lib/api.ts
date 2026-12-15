// Typed client for the FastAPI backend. All AI calls happen on the server; no keys here.

export type Issue = { field: string; kind: "missing" | "uncertain" | "inconsistent" | "duplicate" | "warning"; message: string; computed?: string | null; extracted?: string | null };
export type Duplicate = { receipt_id: number; kind: "exact" | "fuzzy"; reason: string };
export type LineItem = { id?: number; description: string | null; quantity: string | null; unit_price: string | null; line_total: string | null; unit_price_cents?: number | null; line_total_cents?: number | null };
export type Charge = { label: string | null; amount: string | null };

export type Receipt = {
  id: number; status: "pending" | "confirmed"; is_demo: boolean;
  vendor_name: string | null; transaction_date: string | null; transaction_time: string | null; receipt_number: string | null;
  currency: string | null; payment_method: string | null; category: string | null; category_confidence: number | null;
  subtotal: string | null; tax: string | null; discount: string | null; charges: string | null; tip: string | null;
  printed_total: string | null; handwritten_total: string | null; amount: string | null; amount_cents: number | null;
  file_name: string | null; mime_type: string | null; file_hash: string | null;
  raw_ocr_text: string | null; trocr_text: string | null;
  line_items: LineItem[]; additional_charges: Charge[]; handwritten_notes: string[];
  extraction: Record<string, unknown> | null; validation: Issue[] | null; duplicate: Duplicate[] | null;
  processing: { timings?: Record<string, number>; notes?: string[]; categorization?: Record<string, unknown>; trocr_regions?: { box: number[]; reasons: string[]; trocr_text: string }[]; tesseract_available?: boolean; model?: string } | null;
  created_at: string; confirmed_at: string | null;
};

export type ReceiptRow = {
  id: number; status: string; is_demo: boolean; vendor_name: string | null; transaction_date: string | null; currency: string | null;
  amount: string | null; amount_cents: number | null; tip: string | null; category: string | null; payment_method: string | null;
  file_name: string | null; item_count: number; note_count: number; issue_count: number; created_at: string;
};

export type Job = { id: string | null; file_name: string; status: "running" | "done" | "error"; stages: Record<string, string>; receipt_id: number | null; error: string | null };

export type Category = { id: number; name: string; color: string; receipt_count: number };

export type MoneyRow = Record<string, string | number | null>;
export type Dashboard = {
  currency: string; available_currencies: string[]; other_currency_totals: MoneyRow[];
  totals: MoneyRow | null; this_month: MoneyRow | null; this_year: MoneyRow | null;
  monthly: MoneyRow[]; by_category: MoneyRow[]; by_vendor: MoneyRow[]; daily: MoneyRow[]; weekday: MoneyRow[];
  largest: MoneyRow[]; recent: MoneyRow[]; tips: MoneyRow | null; top_products: MoneyRow[];
  month_over_month: { previous: { start: string; end: string; rows: MoneyRow[]; totals: MoneyRow[] }; current: { start: string; end: string; rows: MoneyRow[]; totals: MoneyRow[] } };
  as_of: string;
};

export type ToolTrace = { name: string; arguments: Record<string, unknown>; result: Record<string, unknown>; status: string; summary: string; duration_ms: number };
export type Source = { receipt_id: number; vendor: string | null; date: string | null; amount: string | null; currency: string | null; category: string | null };
export type ChartData = { type: "bar" | "line" | "donut"; title: string; currency: string | null; data: { label: string; value: number }[] };
export type ChatPayload = { sources: Source[]; tool_trace: ToolTrace[]; chart: ChartData | null; insufficient_data: boolean; validation: Record<string, unknown>; latency_ms: number; model: string };
export type ChatResponse = ChatPayload & { conversation_id: number; message_id: number; answer_markdown: string; cited_receipt_ids: number[] };
export type Message = { id: number; role: "user" | "assistant"; content: string; payload: ChatPayload | null; created_at: string };
export type Conversation = { id: number; title: string; updated_at: string; message_count: number };

export type Health = { openai_configured: boolean; model: string; reasoning_effort: string; embedding_model: string; tesseract_available: boolean; tesseract_path: string | null; trocr_enabled: boolean; trocr_loaded: boolean; vector_chunks: number | null; server_date: string };

export class ApiError extends Error {}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch { /* not JSON */ }
    throw new ApiError(msg);
  }
  return res.json() as Promise<T>;
}

const json = (method: string, body?: unknown): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });

export function qs(params: Record<string, string | number | null | undefined>): string {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v !== null && v !== undefined && v !== "") p.set(k, String(v)); });
  const s = p.toString();
  return s ? `?${s}` : "";
}

export const api = {
  health: () => request<Health>("/api/health"),
  dashboard: (f: Record<string, string | undefined>) => request<Dashboard>(`/api/analytics/dashboard${qs(f)}`),
  filters: () => request<{ vendors: string[]; currencies: string[]; categories: Category[]; date_range: { min: string | null; max: string | null } }>("/api/analytics/filters"),
  receipts: (f: Record<string, string | number | undefined>) => request<ReceiptRow[]>(`/api/receipts${qs(f)}`),
  receipt: (id: number) => request<Receipt>(`/api/receipts/${id}`),
  updateReceipt: (id: number, body: unknown) => request<Receipt>(`/api/receipts/${id}`, json("PUT", body)),
  confirmReceipt: (id: number) => request<Receipt>(`/api/receipts/${id}/confirm`, json("POST")),
  deleteReceipt: (id: number) => request<{ deleted: number }>(`/api/receipts/${id}`, json("DELETE")),
  upload: (files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return request<{ jobs: Job[] }>("/api/receipts/upload", { method: "POST", body: fd });
  },
  job: (id: string) => request<Job>(`/api/jobs/${id}`),
  chat: (message: string, conversation_id: number | null) => request<ChatResponse>("/api/chat", json("POST", { message, conversation_id })),
  conversations: () => request<Conversation[]>("/api/conversations"),
  messages: (id: number) => request<Message[]>(`/api/conversations/${id}/messages`),
  deleteConversation: (id: number) => request(`/api/conversations/${id}`, json("DELETE")),
  settings: () => request<{ default_currency: string; categories: Category[]; has_demo_data: boolean }>("/api/settings"),
  updateSettings: (body: { default_currency: string }) => request("/api/settings", json("PUT", body)),
  addCategory: (name: string, color: string) => request<Category[]>("/api/categories", json("POST", { name, color })),
  updateCategory: (id: number, name: string, color: string) => request<Category[]>(`/api/categories/${id}`, json("PUT", { name, color })),
  deleteCategory: (id: number) => request<Category[]>(`/api/categories/${id}`, json("DELETE")),
  rebuildIndex: () => request<{ receipts: number; chunks: number }>("/api/admin/rebuild-index", json("POST")),
  loadDemo: () => request<{ receipts: number; chunks: number }>("/api/demo/load", json("POST")),
  clearDemo: () => request<{ deleted: number }>("/api/demo", json("DELETE")),
  evaluation: () => request<EvalResults>("/api/evaluation/latest"),
};

export type EvalResults = { available: false; command: string } | ({ available: true; runs: string[] } & EvalData);
export type EvalData = {
  timestamp: string; models: Record<string, string>; environment: Record<string, unknown>;
  extraction: { pipelines: Record<string, Record<string, number | null>>; per_receipt: Record<string, unknown>[]; few_shot_vs_zero_shot?: Record<string, Record<string, number | null>> };
  categorization: { strategies: Record<string, { accuracy: number; macro_f1: number; weighted_f1: number; report: Record<string, unknown> }>; n_test: number; predictions: Record<string, unknown>[] };
  rag: { k: number; precision_at_k: number; recall_at_k: number; mrr: number; numpy_rank_agreement: number; per_query: Record<string, unknown>[] };
  chatbot: { numerical_accuracy: number | null; source_attribution_accuracy: number | null; unsupported_claim_rate: number | null; correct_abstention_rate: number | null; per_question: Record<string, unknown>[] };
  test_cases: { name: string; passed: boolean; detail: string }[];
  latency: Record<string, { p50: number; p95: number; n: number }>;
  notes: string[];
};
