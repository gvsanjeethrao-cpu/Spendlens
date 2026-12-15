import * as React from "react";
import { Link } from "react-router-dom";
import { motion, AnimatePresence } from "framer-motion";
import { toast } from "sonner";
import { AlertCircle, CheckCircle2, CircleDashed, FileText, Loader2, MinusCircle, UploadCloud, ArrowRight, Clock } from "lucide-react";
import { api, type Job, type ReceiptRow } from "@/lib/api";
import { useApp, useAsync } from "@/lib/store";
import { cn, fmtDate, money } from "@/lib/utils";
import { PageHeader } from "@/components/Layout";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

const STAGES: [string, string][] = [["preprocessing", "Preprocessing"], ["ocr", "OCR"], ["handwriting", "Handwriting"], ["extraction", "AI extraction"], ["validation", "Validation"]];
type Item = { key: string; file: File; preview: string | null; job: Job | null };

function StageIcon({ s }: { s: string }) {
  if (s === "done") return <CheckCircle2 className="size-4 text-primary" />;
  if (s === "running") return <Loader2 className="size-4 animate-spin text-accent" />;
  if (s === "skipped") return <MinusCircle className="size-4 text-faint" />;
  if (s === "error") return <AlertCircle className="size-4 text-danger" />;
  return <CircleDashed className="size-4 text-faint" />;
}

export function UploadPage() {
  const [items, setItems] = React.useState<Item[]>([]);
  const [drag, setDrag] = React.useState(false);
  const inputRef = React.useRef<HTMLInputElement>(null);
  const { bump, version, health } = useApp();
  const pending = useAsync<ReceiptRow[]>(() => api.receipts({ status: "pending" }), [version]);

  // Poll running jobs.
  React.useEffect(() => {
    const running = items.filter((i) => i.job?.id && i.job.status === "running");
    if (!running.length) return;
    const t = setInterval(async () => {
      const updates = await Promise.all(running.map((i) => api.job(i.job!.id!).catch(() => null)));
      setItems((prev) => prev.map((it) => {
        const u = updates.find((x) => x && x.id === it.job?.id);
        if (u && u.status !== it.job?.status) {
          if (u.status === "done") { toast.success(`${it.file.name} processed`, { description: "Review the extracted fields before saving." }); bump(); }
          if (u.status === "error") toast.error(`${it.file.name} failed`, { description: u.error ?? undefined });
        }
        return u ? { ...it, job: u } : it;
      }));
    }, 800);
    return () => clearInterval(t);
  }, [items, bump]);

  const addFiles = async (files: File[]) => {
    if (!files.length) return;
    const newItems: Item[] = files.map((f) => ({ key: `${f.name}-${f.size}-${Math.random()}`, file: f, preview: f.type.startsWith("image/") ? URL.createObjectURL(f) : null, job: null }));
    setItems((prev) => [...newItems, ...prev]);
    try {
      const { jobs } = await api.upload(files);
      setItems((prev) => prev.map((it) => {
        const idx = newItems.findIndex((n) => n.key === it.key);
        return idx >= 0 ? { ...it, job: jobs[idx] } : it;
      }));
      jobs.filter((j) => j.status === "error").forEach((j) => toast.error(j.error ?? "Upload failed"));
    } catch (e) {
      toast.error((e as Error).message);
      setItems((prev) => prev.map((it) => newItems.some((n) => n.key === it.key) ? { ...it, job: { id: null, file_name: it.file.name, status: "error", stages: {}, receipt_id: null, error: (e as Error).message } } : it));
    }
  };

  return (
    <>
      <PageHeader title="Upload receipts" description="Photos, scans and PDF invoices. Each file runs through preprocessing, OCR, handwriting recognition, AI extraction and validation." />
      {health && !health.tesseract_available && (
        <div className="mb-4 flex items-start gap-2 rounded-lg border border-warning/30 bg-warning-soft px-4 py-3 text-sm text-warning">
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <span>Tesseract is not installed on the server, so the printed-text OCR stage will be skipped (extraction still uses the image, TrOCR and the multimodal model). See the README to install it and set <code>TESSERACT_CMD</code>.</span>
        </div>
      )}
      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); addFiles(Array.from(e.dataTransfer.files)); }}
        onClick={() => inputRef.current?.click()} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && inputRef.current?.click()}
        className={cn("flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed bg-surface px-6 py-12 text-center transition-colors",
          drag ? "border-primary bg-primary-soft" : "hover:border-primary/50")}>
        <div className="grid size-12 place-items-center rounded-full bg-primary-soft text-primary"><UploadCloud className="size-6" /></div>
        <div className="mt-3 text-sm font-medium">Drop receipts here or click to browse</div>
        <div className="mt-1 text-xs text-muted">JPG, PNG, WEBP, TIFF or PDF · multiple files supported · originals are stored untouched</div>
        <input ref={inputRef} type="file" multiple accept="image/*,application/pdf" className="hidden" onChange={(e) => { addFiles(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
      </div>

      <AnimatePresence initial={false}>
        {items.length > 0 && (
          <div className="mt-6 space-y-3">
            {items.map((it) => (
              <motion.div key={it.key} initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                <Card className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center">
                  <div className="size-16 shrink-0 overflow-hidden rounded-lg border bg-surface-2">
                    {it.preview ? <img src={it.preview} alt="" className="size-full object-cover" /> : <div className="grid size-full place-items-center text-faint"><FileText className="size-6" /></div>}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2"><span className="truncate text-sm font-medium">{it.file.name}</span><span className="text-xs text-faint">{(it.file.size / 1024).toFixed(0)} KB</span></div>
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5">
                      {STAGES.map(([k, label]) => (
                        <span key={k} className="flex items-center gap-1.5 text-xs text-muted"><StageIcon s={it.job?.stages?.[k] ?? (it.job ? "pending" : "pending")} />{label}</span>
                      ))}
                    </div>
                    {it.job?.status === "error" && <div className="mt-2 text-xs text-danger">{it.job.error}</div>}
                  </div>
                  <div className="shrink-0">
                    {it.job?.status === "done" && it.job.receipt_id ? (
                      <Button asChild size="sm"><Link to={`/review/${it.job.receipt_id}`}>Review & confirm<ArrowRight /></Link></Button>
                    ) : it.job?.status === "error" ? <Badge variant="danger">Failed</Badge> : <Badge><Loader2 className="animate-spin" />Processing</Badge>}
                  </div>
                </Card>
              </motion.div>
            ))}
          </div>
        )}
      </AnimatePresence>

      <Card className="mt-6">
        <CardHeader><div><CardTitle>Awaiting review</CardTitle><CardDescription>Pending receipts are excluded from analytics and the assistant until you confirm them.</CardDescription></div><Clock className="size-4 text-faint" /></CardHeader>
        <CardContent className="px-2">
          {pending.data?.length ? pending.data.map((r) => (
            <Link key={r.id} to={`/review/${r.id}`} className="flex items-center gap-3 rounded-lg px-3 py-2.5 hover:bg-surface-2">
              <div className="min-w-0 flex-1"><div className="truncate text-sm font-medium">{r.vendor_name ?? r.file_name ?? `Receipt #${r.id}`}</div><div className="text-xs text-muted">{fmtDate(r.transaction_date)} · uploaded {r.created_at.slice(0, 16)}</div></div>
              {r.issue_count > 0 && <Badge variant="warning">{r.issue_count} to check</Badge>}
              <span className="text-sm tabular">{money(r.amount, r.currency)}</span>
              <ArrowRight className="size-4 text-faint" />
            </Link>
          )) : <p className="px-3 py-4 text-sm text-muted">Nothing pending. Uploaded receipts appear here until confirmed.</p>}
        </CardContent>
      </Card>
    </>
  );
}
