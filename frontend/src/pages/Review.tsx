import * as React from "react";
import { useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { AlertTriangle, CheckCircle2, ChevronDown, Copy, Minus, Plus, RotateCw, Save, Trash2, ZoomIn, ZoomOut, Info } from "lucide-react";
import { api, type Issue, type Receipt } from "@/lib/api";
import { useApp } from "@/lib/store";
import { cn, money } from "@/lib/utils";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, Label, NativeSelect, Textarea } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { ReceiptImage } from "@/components/ReceiptDrawer";

type Form = {
  vendor_name: string; transaction_date: string; transaction_time: string; receipt_number: string; subtotal: string; tax: string; discounts: string;
  tip: string; printed_total: string; handwritten_total: string; currency: string; payment_method: string; category: string;
  line_items: { description: string; quantity: string; unit_price: string; line_total: string }[];
  additional_charges: { label: string; amount: string }[]; handwritten_notes: string[];
};

const s = (v: string | null | undefined) => v ?? "";
function toForm(r: Receipt): Form {
  return {
    vendor_name: s(r.vendor_name), transaction_date: s(r.transaction_date), transaction_time: s(r.transaction_time), receipt_number: s(r.receipt_number),
    subtotal: s(r.subtotal), tax: s(r.tax), discounts: s(r.discount), tip: s(r.tip), printed_total: s(r.printed_total), handwritten_total: s(r.handwritten_total),
    currency: s(r.currency), payment_method: s(r.payment_method), category: s(r.category),
    line_items: r.line_items.map((li) => ({ description: s(li.description), quantity: s(li.quantity), unit_price: s(li.unit_price), line_total: s(li.line_total) })),
    additional_charges: r.additional_charges.map((c) => ({ label: s(c.label), amount: s(c.amount) })), handwritten_notes: [...r.handwritten_notes],
  };
}
const nul = (v: string) => (v.trim() === "" ? null : v.trim());
function toBody(f: Form) {
  return {
    ...Object.fromEntries(Object.entries(f).filter(([, v]) => typeof v === "string").map(([k, v]) => [k, nul(v as string)])),
    line_items: f.line_items.map((li) => ({ description: nul(li.description), quantity: nul(li.quantity), unit_price: nul(li.unit_price), line_total: nul(li.line_total) })),
    additional_charges: f.additional_charges.map((c) => ({ label: nul(c.label), amount: nul(c.amount) })),
    handwritten_notes: f.handwritten_notes.filter((n) => n.trim()),
  };
}

// Map validation issue fields to form fields.
const FIELD_ALIAS: Record<string, string> = { handwritten_tip: "tip", discounts: "discounts", discount: "discounts" };
function issuesFor(issues: Issue[], field: string) {
  return issues.filter((i) => (FIELD_ALIAS[i.field] ?? i.field) === field);
}

function Field({ label, field, issues, children }: { label: string; field: string; issues: Issue[]; children: React.ReactElement<{ className?: string }> }) {
  const mine = issuesFor(issues, field);
  const kind = mine.find((i) => i.kind === "inconsistent") ? "inconsistent" : mine.find((i) => i.kind === "missing") ? "missing" : mine.find((i) => i.kind === "uncertain") ? "uncertain" : null;
  return (
    <div>
      <div className="mb-1 flex items-center justify-between gap-2">
        <Label>{label}</Label>
        {kind === "uncertain" && <Badge variant="warning" title={mine.map((m) => m.message).join("\n")}>needs review</Badge>}
        {kind === "missing" && <Badge variant="warning">missing</Badge>}
        {kind === "inconsistent" && <Badge variant="danger">inconsistent</Badge>}
      </div>
      {React.cloneElement(children, { className: cn(children.props.className, kind === "missing" && "border-amber-400 bg-amber-50/60 dark:bg-amber-500/10", kind === "uncertain" && "border-amber-400/70", kind === "inconsistent" && "border-red-400 bg-red-50/60 dark:bg-red-500/10") })}
      {mine.map((m, i) => (
        <p key={i} className={cn("mt-1 text-[11px]", m.kind === "inconsistent" ? "text-danger" : "text-warning")}>
          {m.message}{m.computed != null && <> Computed <b className="tabular">{m.computed}</b> vs extracted <b className="tabular">{m.extracted}</b>.</>}
        </p>
      ))}
    </div>
  );
}

function Viewer({ r }: { r: Receipt }) {
  const [zoom, setZoom] = React.useState(1);
  const [rot, setRot] = React.useState(0);
  return (
    <Card className="flex h-full flex-col overflow-hidden">
      <div className="flex items-center gap-1 border-b px-3 py-2">
        <span className="mr-auto truncate text-xs text-muted">{r.file_name ?? "Original"}</span>
        <Button variant="ghost" size="icon" onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))} aria-label="Zoom out"><ZoomOut /></Button>
        <span className="w-10 text-center text-xs tabular text-muted">{Math.round(zoom * 100)}%</span>
        <Button variant="ghost" size="icon" onClick={() => setZoom((z) => Math.min(4, z + 0.25))} aria-label="Zoom in"><ZoomIn /></Button>
        <Button variant="ghost" size="icon" onClick={() => setRot((x) => (x + 90) % 360)} aria-label="Rotate"><RotateCw /></Button>
        {r.file_name && <Button variant="ghost" size="sm" asChild><a href={`/api/receipts/${r.id}/file`} target="_blank" rel="noreferrer">Original</a></Button>}
      </div>
      <div className="flex-1 overflow-auto bg-surface-2 p-4">
        <div style={{ transform: `scale(${zoom}) rotate(${rot}deg)`, transformOrigin: "top center", transition: "transform .15s" }}>
          <ReceiptImage receipt={r} />
        </div>
      </div>
    </Card>
  );
}

export function ReviewPage() {
  const { id } = useParams();
  const rid = Number(id);
  const nav = useNavigate();
  const { categories, bump } = useApp();
  const [r, setR] = React.useState<Receipt | null>(null);
  const [form, setForm] = React.useState<Form | null>(null);
  const [busy, setBusy] = React.useState<string | null>(null);
  const [dirty, setDirty] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    api.receipt(rid).then((x) => { setR(x); setForm(toForm(x)); }).catch((e) => setError(e.message));
  }, [rid]);

  if (error) return <div className="text-sm text-danger">{error}</div>;
  if (!r || !form) return <div className="grid gap-4 lg:grid-cols-2"><Skeleton className="h-[80vh]" /><Skeleton className="h-[80vh]" /></div>;

  const issues = r.validation ?? [];
  const set = (patch: Partial<Form>) => { setForm({ ...form, ...patch }); setDirty(true); };
  const inp = (k: keyof Form, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <Input value={form[k] as string} onChange={(e) => set({ [k]: e.target.value } as Partial<Form>)} {...props} />
  );

  const save = async () => {
    setBusy("save");
    try { const x = await api.updateReceipt(r.id, toBody(form)); setR(x); setForm(toForm(x)); setDirty(false); bump(); toast.success("Saved and re-validated"); return x; }
    catch (e) { toast.error((e as Error).message); return null; } finally { setBusy(null); }
  };
  const confirmIt = async () => {
    if (dirty && !(await save())) return;
    setBusy("confirm");
    try { await api.confirmReceipt(r.id); bump(); toast.success("Receipt confirmed", { description: "It now feeds analytics and the AI assistant." }); nav("/expenses"); }
    catch (e) { toast.error((e as Error).message); } finally { setBusy(null); }
  };
  const remove = async () => {
    if (!confirm("Delete this receipt?")) return;
    await api.deleteReceipt(r.id); bump(); toast.success("Deleted"); nav(-1);
  };

  const counts = { missing: issues.filter((i) => i.kind === "missing").length, uncertain: issues.filter((i) => i.kind === "uncertain").length, inconsistent: issues.filter((i) => i.kind === "inconsistent").length };
  const cat = r.processing?.categorization as { rationale?: string; confidence?: number; retrieved_example_receipt_ids?: number[] } | undefined;

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="mr-auto">
          <h1 className="text-xl font-semibold tracking-tight">Review receipt #{r.id}</h1>
          <p className="text-sm text-muted">Check the extracted values against the original, fix anything flagged, then confirm.</p>
        </div>
        <Badge variant={r.status === "confirmed" ? "success" : "warning"}>{r.status}</Badge>
        <Button variant="ghost" className="text-danger hover:text-danger" onClick={remove}><Trash2 />Delete</Button>
        <Button variant="outline" onClick={save} disabled={!!busy || !dirty}><Save />{busy === "save" ? "Saving…" : "Save"}</Button>
        {r.status === "pending" && <Button onClick={confirmIt} disabled={!!busy}><CheckCircle2 />{busy === "confirm" ? "Confirming…" : "Confirm & save"}</Button>}
      </div>

      {(r.duplicate ?? []).length > 0 && (
        <div className="mb-4 rounded-lg border border-warning/40 bg-warning-soft px-4 py-3 text-sm">
          <div className="flex items-center gap-2 font-medium text-warning"><Copy className="size-4" />Possible duplicate</div>
          {r.duplicate!.map((d) => <p key={`${d.kind}-${d.receipt_id}`} className="mt-1 text-muted">{d.kind === "exact" ? "Exact file match" : "Similar receipt"}: {d.reason} <a className="text-primary underline" href={`/review/${d.receipt_id}`}>Open #{d.receipt_id}</a>. Delete this copy or confirm it if it is a separate purchase.</p>)}
        </div>
      )}

      <div className="mb-4 flex flex-wrap gap-2 text-xs">
        {counts.inconsistent > 0 && <Badge variant="danger"><AlertTriangle />{counts.inconsistent} inconsistent</Badge>}
        {counts.missing > 0 && <Badge variant="warning">{counts.missing} missing</Badge>}
        {counts.uncertain > 0 && <Badge variant="warning">{counts.uncertain} need review</Badge>}
        {!issues.length && <Badge variant="success"><CheckCircle2 />All checks passed</Badge>}
        {(r.processing?.notes ?? []).map((n) => <Badge key={n} variant="outline"><Info />{n}</Badge>)}
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
        <div className="lg:sticky lg:top-20 lg:h-[calc(100vh-7rem)]"><Viewer r={r} /></div>

        <div className="space-y-4">
          <Card className="space-y-4 p-5">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Vendor" field="vendor_name" issues={issues}>{inp("vendor_name")}</Field>
              <Field label="Category" field="category" issues={issues}>
                <NativeSelect value={form.category} onChange={(e) => set({ category: e.target.value })} className="w-full">
                  <option value="">—</option>{categories.map((c) => <option key={c.id}>{c.name}</option>)}
                </NativeSelect>
              </Field>
              <Field label="Date" field="transaction_date" issues={issues}>{inp("transaction_date", { type: "date" })}</Field>
              <Field label="Time" field="transaction_time" issues={issues}>{inp("transaction_time", { placeholder: "HH:MM" })}</Field>
              <Field label="Receipt number" field="receipt_number" issues={issues}>{inp("receipt_number")}</Field>
              <Field label="Payment method" field="payment_method" issues={issues}>{inp("payment_method")}</Field>
              <Field label="Currency (ISO 4217)" field="currency" issues={issues}>{inp("currency", { maxLength: 3, placeholder: "USD" })}</Field>
            </div>
            {cat?.rationale && <p className="text-xs text-muted">AI category: {cat.rationale} {cat.retrieved_example_receipt_ids?.length ? `(compared with ${cat.retrieved_example_receipt_ids.length} of your confirmed receipts)` : ""}</p>}
          </Card>

          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between"><h3 className="text-sm font-semibold">Line items</h3>
              <Button size="sm" variant="ghost" onClick={() => set({ line_items: [...form.line_items, { description: "", quantity: "1", unit_price: "", line_total: "" }] })}><Plus />Add item</Button></div>
            <div className="grid grid-cols-[1fr_64px_88px_88px_32px] gap-2 px-1 pb-1 text-[11px] text-faint"><span>Description</span><span>Qty</span><span>Unit</span><span>Total</span><span /></div>
            <div className="space-y-2">
              {form.line_items.map((li, i) => {
                const bad = issues.filter((x) => x.field === `line_items[${i}]`);
                return (
                  <div key={i}>
                    <div className="grid grid-cols-[1fr_64px_88px_88px_32px] gap-2">
                      {(["description", "quantity", "unit_price", "line_total"] as const).map((k) => (
                        <Input key={k} value={li[k]} className={cn(k !== "description" && "tabular text-right", bad.some((b) => b.kind === "inconsistent") && "border-red-400", bad.some((b) => b.kind !== "inconsistent") && !li[k] && "border-amber-400 bg-amber-50/60 dark:bg-amber-500/10")}
                          onChange={(e) => { const items = [...form.line_items]; items[i] = { ...li, [k]: e.target.value }; set({ line_items: items }); }} />
                      ))}
                      <Button variant="ghost" size="icon" aria-label="Remove item" onClick={() => set({ line_items: form.line_items.filter((_, j) => j !== i) })}><Minus /></Button>
                    </div>
                    {bad.map((b, j) => <p key={j} className={cn("mt-1 text-[11px]", b.kind === "inconsistent" ? "text-danger" : "text-warning")}>{b.message}{b.computed && <> Computed <b>{b.computed}</b> vs <b>{b.extracted}</b>.</>}</p>)}
                  </div>
                );
              })}
            </div>
          </Card>

          <Card className="p-5">
            <h3 className="mb-3 text-sm font-semibold">Totals</h3>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Subtotal" field="subtotal" issues={issues}>{inp("subtotal", { className: "tabular" })}</Field>
              <Field label="Discounts" field="discounts" issues={issues}>{inp("discounts", { className: "tabular" })}</Field>
              <Field label="Tax" field="tax" issues={issues}>{inp("tax", { className: "tabular" })}</Field>
              <Field label="Printed total" field="printed_total" issues={issues}>{inp("printed_total", { className: "tabular" })}</Field>
              <Field label="Handwritten tip" field="tip" issues={issues}>{inp("tip", { className: "tabular" })}</Field>
              <Field label="Handwritten total" field="handwritten_total" issues={issues}>{inp("handwritten_total", { className: "tabular" })}</Field>
            </div>
            <div className="mt-4">
              <div className="mb-1 flex items-center justify-between"><Label>Additional charges (service, delivery…)</Label>
                <Button size="sm" variant="ghost" onClick={() => set({ additional_charges: [...form.additional_charges, { label: "", amount: "" }] })}><Plus />Add</Button></div>
              {form.additional_charges.map((c, i) => (
                <div key={i} className="mb-2 grid grid-cols-[1fr_110px_32px] gap-2">
                  <Input value={c.label} placeholder="Label" onChange={(e) => { const a = [...form.additional_charges]; a[i] = { ...c, label: e.target.value }; set({ additional_charges: a }); }} />
                  <Input value={c.amount} placeholder="0.00" className="tabular text-right" onChange={(e) => { const a = [...form.additional_charges]; a[i] = { ...c, amount: e.target.value }; set({ additional_charges: a }); }} />
                  <Button variant="ghost" size="icon" aria-label="Remove charge" onClick={() => set({ additional_charges: form.additional_charges.filter((_, j) => j !== i) })}><Minus /></Button>
                </div>
              ))}
            </div>
            <div className="mt-4 flex items-center justify-between rounded-lg bg-surface-2 px-4 py-3">
              <span className="text-sm text-muted">Amount counted in analytics {dirty && <span className="text-xs">(save to recompute)</span>}</span>
              <span className="text-xl font-semibold tabular">{money(r.amount, r.currency)}</span>
            </div>
          </Card>

          <Card className="p-5">
            <div className="mb-2 flex items-center justify-between"><h3 className="text-sm font-semibold">Handwritten notes</h3>
              <Button size="sm" variant="ghost" onClick={() => set({ handwritten_notes: [...form.handwritten_notes, ""] })}><Plus />Add</Button></div>
            {form.handwritten_notes.length === 0 && <p className="text-sm text-muted">No handwritten notes detected.</p>}
            {form.handwritten_notes.map((n, i) => (
              <div key={i} className="mb-2 flex gap-2">
                <Textarea rows={1} value={n} onChange={(e) => { const a = [...form.handwritten_notes]; a[i] = e.target.value; set({ handwritten_notes: a }); }} />
                <Button variant="ghost" size="icon" aria-label="Remove note" onClick={() => set({ handwritten_notes: form.handwritten_notes.filter((_, j) => j !== i) })}><Minus /></Button>
              </div>
            ))}
          </Card>

          <details className="group rounded-xl border bg-surface">
            <summary className="flex cursor-pointer list-none items-center justify-between px-5 py-3 text-sm font-medium">Processing details (OCR, handwriting, timings)<ChevronDown className="size-4 transition-transform group-open:rotate-180" /></summary>
            <div className="space-y-4 px-5 pb-5 text-xs">
              {r.processing?.timings && <div className="flex flex-wrap gap-2">{Object.entries(r.processing.timings).map(([k, v]) => <Badge key={k} variant="outline">{k}: {v}s</Badge>)}<Badge variant="outline">model: {r.processing.model}</Badge></div>}
              <div><div className="mb-1 font-medium text-muted">Tesseract OCR text</div><pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-lg bg-surface-2 p-3">{r.raw_ocr_text || "(none)"}</pre></div>
              <div><div className="mb-1 font-medium text-muted">TrOCR handwriting candidates</div>
                {(r.processing?.trocr_regions ?? []).length ? (
                  <ul className="space-y-1">{r.processing!.trocr_regions!.map((t, i) => <li key={i} className="flex gap-2"><span className="font-mono">{t.trocr_text || "∅"}</span><span className="text-faint">({t.reasons.join(", ")})</span></li>)}</ul>
                ) : <p className="text-muted">No regions analysed.</p>}
              </div>
            </div>
          </details>
        </div>
      </div>
    </div>
  );
}
