import * as React from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CheckCircle2, FlaskConical, Terminal, XCircle } from "lucide-react";
import { api, type EvalResults } from "@/lib/api";
import { useAsync, useApp } from "@/lib/store";
import { cn } from "@/lib/utils";
import { EmptyState, PageHeader } from "@/components/Layout";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { KpiCard } from "./Overview";
import { TooltipBox } from "@/components/charts";

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${(v * 100).toFixed(1)}%`);
// Validated categorical slots (fixed order), light / dark steps.
const SLOTS = { light: ["#257de0", "#f47230", "#00b894", "#f2a600"], dark: ["#338ced", "#e76624", "#00a888", "#d28e05"] };
const PIPE_LABEL: Record<string, string> = { traditional_ocr_regex: "OCR + regex", llm_only: "Multimodal LLM only", hybrid: "Hybrid (production)", hybrid_zero_shot: "Hybrid, zero-shot" };
const METRIC_LABEL: Record<string, string> = { vendor_accuracy: "Vendor", date_accuracy: "Date", total_accuracy: "Total", tax_accuracy: "Tax", line_item_f1: "Line items F1", price_accuracy: "Item prices", tip_accuracy: "Tip", note_cer: "Note CER" };

function GroupedBars({ data, series, height = 280, labels = {} }: { data: Record<string, string | number>[]; series: string[]; height?: number; labels?: Record<string, string> }) {
  const name = (k: string) => labels[k] ?? PIPE_LABEL[k] ?? k;
  const { theme } = useApp();
  const colors = SLOTS[theme === "dark" ? "dark" : "light"];
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barGap={2} barCategoryGap="20%">
        <CartesianGrid vertical={false} stroke="var(--grid)" />
        <XAxis dataKey="metric" tick={{ fontSize: 11, fill: "var(--text-faint)" }} axisLine={false} tickLine={false} />
        <YAxis domain={[0, 1]} tickFormatter={(v) => `${Math.round(v * 100)}%`} tick={{ fontSize: 11, fill: "var(--text-faint)" }} axisLine={false} tickLine={false} width={44} />
        <Tooltip cursor={{ fill: "var(--surface-2)" }} content={({ active, payload, label }) => active && payload?.length ? (
          <TooltipBox title={String(label)} rows={payload.map((p, i) => ({ label: name(String(p.dataKey)), value: pct(p.value as number), color: colors[i % colors.length] }))} />) : null} />
        <Legend formatter={(v) => <span className="text-xs text-muted">{name(String(v))}</span>} iconType="square" iconSize={10} />
        {series.map((s, i) => <Bar isAnimationActive={false} key={s} dataKey={s} fill={colors[i % colors.length]} radius={[4, 4, 0, 0]} maxBarSize={28} stroke="var(--surface)" strokeWidth={1} />)}
      </BarChart>
    </ResponsiveContainer>
  );
}

function Table({ rows, cols }: { rows: Record<string, unknown>[]; cols?: string[] }) {
  if (!rows.length) return <p className="text-sm text-muted">No rows.</p>;
  const keys = cols ?? Object.keys(rows[0]);
  return (
    <div className="max-h-[420px] overflow-auto rounded-lg border">
      <table className="w-full text-xs">
        <thead className="sticky top-0 bg-surface-2 text-left text-muted"><tr>{keys.map((k) => <th key={k} className="whitespace-nowrap px-3 py-2 font-medium">{k.replace(/_/g, " ")}</th>)}</tr></thead>
        <tbody className="divide-y">
          {rows.map((r, i) => (
            <tr key={i}>{keys.map((k) => {
              const v = r[k];
              const ok = typeof v === "boolean";
              return <td key={k} className={cn("max-w-[260px] truncate px-3 py-1.5 tabular", ok && (v ? "text-primary" : "text-danger"))} title={typeof v === "string" ? v : undefined}>{ok ? (v ? "✓" : "✗") : v === null || v === undefined ? "—" : typeof v === "number" ? (Number.isInteger(v) ? v : v.toFixed(3)) : String(v)}</td>;
            })}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function EvaluationPage() {
  const { data, loading, error } = useAsync<EvalResults>(() => api.evaluation(), []);
  const [tab, setTab] = React.useState<"extraction" | "categorization" | "rag" | "chatbot" | "tests">("extraction");

  if (loading) return <Skeleton className="h-96" />;
  if (error) return <EmptyState icon={FlaskConical} title="Couldn't load evaluation results" description={error} />;
  if (!data || !data.available) return (
    <>
      <PageHeader title="AI evaluation" description="Accuracy measured against manually verified ground truth on a separate evaluation dataset." />
      <EmptyState icon={FlaskConical} title="Evaluation has not been run yet" description={<>Run it from the project root:<pre className="mt-3 inline-block rounded-lg bg-surface-2 px-3 py-2 text-left text-xs"><Terminal className="mr-1.5 inline size-3.5" />{data?.available === false ? data.command : "uv run python -m evaluation.run_eval"}</pre><br />Results are written to evaluation/results/ and appear here automatically.</>} />
    </>
  );

  const e = data;
  const pipes = Object.keys(e.extraction.pipelines);
  const metrics = Object.keys(METRIC_LABEL).filter((m) => m !== "note_cer" && pipes.some((p) => e.extraction.pipelines[p][m] !== undefined && e.extraction.pipelines[p][m] !== null));
  const extractionData = metrics.map((m) => ({ metric: METRIC_LABEL[m], ...Object.fromEntries(pipes.map((p) => [p, e.extraction.pipelines[p][m] ?? 0])) }));
  const strategies = Object.keys(e.categorization.strategies);
  const catData = ["accuracy", "macro_f1", "weighted_f1"].map((m) => ({ metric: m.replace("_", " "), ...Object.fromEntries(strategies.map((s) => [s, (e.categorization.strategies[s] as unknown as Record<string, number>)[m]])) }));
  const passed = e.test_cases.filter((t) => t.passed).length;

  return (
    <>
      <PageHeader title="AI evaluation" description={`Run ${e.timestamp} · ${Object.entries(e.models).map(([k, v]) => `${k}: ${v}`).join(" · ")}`} />
      {e.notes?.length > 0 && <div className="mb-4 space-y-1 rounded-lg border bg-surface px-4 py-3 text-xs text-muted">{e.notes.map((n) => <p key={n}>• {n}</p>)}</div>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard icon={FlaskConical} label="Hybrid total accuracy" value={pct(e.extraction.pipelines.hybrid?.total_accuracy)} sub={`vendor ${pct(e.extraction.pipelines.hybrid?.vendor_accuracy)} · date ${pct(e.extraction.pipelines.hybrid?.date_accuracy)}`} />
        <KpiCard icon={FlaskConical} label="Categorization (production)" value={pct(e.categorization.strategies.retrieval_few_shot?.accuracy)} sub={`macro F1 ${pct(e.categorization.strategies.retrieval_few_shot?.macro_f1)} · n=${e.categorization.n_test}`} />
        <KpiCard icon={FlaskConical} label={`RAG precision@${e.rag.k} / recall@${e.rag.k}`} value={`${pct(e.rag.precision_at_k)} / ${pct(e.rag.recall_at_k)}`} sub={`MRR ${e.rag.mrr.toFixed(2)} · NumPy rank agreement ${pct(e.rag.numpy_rank_agreement)}`} />
        <KpiCard icon={FlaskConical} label="Chatbot numerical accuracy" value={pct(e.chatbot.numerical_accuracy)} sub={`unsupported claims ${pct(e.chatbot.unsupported_claim_rate)} · abstention ${pct(e.chatbot.correct_abstention_rate)}`} />
      </div>

      <div className="mt-5 flex flex-wrap gap-1 border-b">
        {(["extraction", "categorization", "rag", "chatbot", "tests"] as const).map((t) => (
          <button key={t} onClick={() => setTab(t)} className={cn("-mb-px border-b-2 px-3 py-2 text-sm capitalize", tab === t ? "border-primary text-fg" : "border-transparent text-muted hover:text-fg")}>{t === "rag" ? "RAG retrieval" : t === "tests" ? `Test cases (${passed}/${e.test_cases.length})` : t}</button>
        ))}
      </div>

      <div className="mt-4 space-y-4">
        {tab === "extraction" && (
          <>
            <Card><CardHeader><div><CardTitle>Extraction pipelines compared</CardTitle><CardDescription>Share of receipts where each field matches ground truth exactly (amounts to the cent)</CardDescription></div></CardHeader>
              <CardContent><GroupedBars data={extractionData} series={pipes} labels={Object.fromEntries(pipes.map((p) => [p, `${PIPE_LABEL[p] ?? p} (n=${e.extraction.pipelines[p].n})`]))} /></CardContent></Card>
            <Card><CardHeader><div><CardTitle>Pipeline metrics</CardTitle><CardDescription>Note CER = character error rate on handwritten notes (lower is better)</CardDescription></div></CardHeader>
              <CardContent><Table rows={pipes.map((p) => ({ pipeline: PIPE_LABEL[p] ?? p, ...e.extraction.pipelines[p] }))} /></CardContent></Card>
            <Card><CardHeader><div><CardTitle>Expected vs predicted</CardTitle><CardDescription>Per receipt, per pipeline</CardDescription></div></CardHeader>
              <CardContent><Table rows={e.extraction.per_receipt} /></CardContent></Card>
          </>
        )}
        {tab === "categorization" && (
          <>
            <Card><CardHeader><div><CardTitle>Categorization strategies</CardTitle><CardDescription>sklearn classification_report on {e.categorization.n_test} held-out receipts</CardDescription></div></CardHeader>
              <CardContent><GroupedBars data={catData} series={strategies} /></CardContent></Card>
            <Card><CardHeader><div><CardTitle>Expected vs predicted</CardTitle></div></CardHeader><CardContent><Table rows={e.categorization.predictions} /></CardContent></Card>
          </>
        )}
        {tab === "rag" && <Card><CardHeader><div><CardTitle>Retrieval per query</CardTitle><CardDescription>Labeled relevant receipt ids vs retrieved top-{e.rag.k}</CardDescription></div></CardHeader><CardContent><Table rows={e.rag.per_query} /></CardContent></Card>}
        {tab === "chatbot" && (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <KpiCard icon={FlaskConical} label="Numerical accuracy" value={pct(e.chatbot.numerical_accuracy)} />
              <KpiCard icon={FlaskConical} label="Source attribution" value={pct(e.chatbot.source_attribution_accuracy)} />
              <KpiCard icon={FlaskConical} label="Unsupported-claim rate" value={pct(e.chatbot.unsupported_claim_rate)} />
              <KpiCard icon={FlaskConical} label="Correct abstention" value={pct(e.chatbot.correct_abstention_rate)} />
            </div>
            <Card><CardHeader><div><CardTitle>Questions</CardTitle><CardDescription>Answer numbers checked against SQL ground truth</CardDescription></div></CardHeader><CardContent><Table rows={e.chatbot.per_question} /></CardContent></Card>
            <Card><CardHeader><div><CardTitle>Latency</CardTitle></div></CardHeader><CardContent><Table rows={Object.entries(e.latency).map(([k, v]) => ({ stage: k, p50_s: v.p50, p95_s: v.p95, n: v.n }))} /></CardContent></Card>
          </>
        )}
        {tab === "tests" && (
          <Card><CardContent className="divide-y pt-2">
            {e.test_cases.map((t) => (
              <div key={t.name} className="flex items-start gap-3 py-3">
                {t.passed ? <CheckCircle2 className="mt-0.5 size-4 text-primary" /> : <XCircle className="mt-0.5 size-4 text-danger" />}
                <div><div className="text-sm font-medium">{t.name}</div><div className="text-xs text-muted">{t.detail}</div></div>
                <Badge className="ml-auto" variant={t.passed ? "success" : "danger"}>{t.passed ? "pass" : "fail"}</Badge>
              </div>
            ))}
          </CardContent></Card>
        )}
      </div>
    </>
  );
}
