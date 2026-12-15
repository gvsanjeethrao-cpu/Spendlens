import * as React from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { FileText, ImageOff, NotebookPen, Pencil, Trash2 } from "lucide-react";
import { api, type Receipt } from "@/lib/api";
import { useApp } from "@/lib/store";
import { categoryColor, fmtDate, money } from "@/lib/utils";
import { Sheet } from "./ui/sheet";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { NativeSelect } from "./ui/input";
import { Skeleton } from "./ui/skeleton";

export function CategoryChip({ name }: { name: string | null }) {
  const { colors, theme } = useApp();
  return (
    <span className="inline-flex items-center gap-1.5 text-sm">
      <span className="size-2 rounded-full" style={{ background: categoryColor(colors, name, theme === "dark") }} />
      {name ?? "Uncategorized"}
    </span>
  );
}

export function ReceiptImage({ receipt, className }: { receipt: Pick<Receipt, "id" | "file_name" | "is_demo">; className?: string }) {
  const [failed, setFailed] = React.useState(false);
  if (!receipt.file_name || failed) {
    return (
      <div className={`grid place-items-center rounded-lg border border-dashed bg-surface-2 p-8 text-center text-xs text-muted ${className ?? ""}`}>
        <div><ImageOff className="mx-auto mb-2 size-5" />{receipt.is_demo ? "Demo record: synthetic data, no original image." : "No original file available."}</div>
      </div>
    );
  }
  return <img src={`/api/receipts/${receipt.id}/preview`} alt={`Receipt ${receipt.id}`} onError={() => setFailed(true)} className={`w-full rounded-lg border bg-white object-contain ${className ?? ""}`} />;
}

/** Detail drawer used by All Expenses and by chat source chips. */
export function ReceiptDrawer() {
  const { openReceiptId, openReceipt, categories, bump } = useApp();
  const [r, setR] = React.useState<Receipt | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (openReceiptId === null) return;
    setR(null); setError(null);
    api.receipt(openReceiptId).then(setR).catch((e) => setError(e.message));
  }, [openReceiptId]);

  const recategorize = async (category: string) => {
    if (!r) return;
    try {
      const updated = await api.updateReceipt(r.id, {
        vendor_name: r.vendor_name, transaction_date: r.transaction_date, transaction_time: r.transaction_time, receipt_number: r.receipt_number,
        subtotal: r.subtotal, tax: r.tax, discounts: r.discount, tip: r.tip, printed_total: r.printed_total, handwritten_total: r.handwritten_total,
        currency: r.currency, payment_method: r.payment_method, category,
        line_items: r.line_items.map((li) => ({ description: li.description, quantity: li.quantity, unit_price: li.unit_price, line_total: li.line_total })),
        additional_charges: r.additional_charges, handwritten_notes: r.handwritten_notes,
      });
      setR(updated); bump();
      toast.success(`Moved to ${category}`);
    } catch (e) { toast.error((e as Error).message); }
  };

  const remove = async () => {
    if (!r || !confirm(`Delete receipt #${r.id}? This removes it from the database and the search index.`)) return;
    try { await api.deleteReceipt(r.id); toast.success("Receipt deleted"); openReceipt(null); bump(); } catch (e) { toast.error((e as Error).message); }
  };

  return (
    <Sheet open={openReceiptId !== null} onOpenChange={(o) => !o && openReceipt(null)}
      title={r ? r.vendor_name ?? "Unknown vendor" : `Receipt #${openReceiptId ?? ""}`}
      description={r ? `Receipt #${r.id} · ${fmtDate(r.transaction_date)}${r.is_demo ? " · demo data" : ""}` : undefined}>
      {error && <div className="p-6 text-sm text-danger">{error === "Receipt not found." ? "This receipt no longer exists (it may have been deleted)." : error}</div>}
      {!r && !error && <div className="grid gap-4 p-6 md:grid-cols-2"><Skeleton className="h-96" /><Skeleton className="h-96" /></div>}
      {r && (
        <div className="grid gap-6 p-6 md:grid-cols-[1fr_1.1fr]">
          <div><ReceiptImage receipt={r} className="max-h-[70vh]" /></div>
          <div className="space-y-5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={r.status === "confirmed" ? "success" : "warning"}>{r.status}</Badge>
              {r.is_demo && <Badge variant="outline">demo</Badge>}
              {r.mime_type?.includes("pdf") && <Badge variant="outline"><FileText />PDF</Badge>}
            </div>
            <div>
              <div className="text-xs text-muted">Amount</div>
              <div className="text-3xl font-semibold tracking-tight tabular">{money(r.amount, r.currency)}</div>
              {r.tip && <div className="text-xs text-muted">includes handwritten tip {money(r.tip, r.currency)}</div>}
            </div>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
              {([["Date", fmtDate(r.transaction_date)], ["Time", r.transaction_time ?? "—"], ["Payment", r.payment_method ?? "—"], ["Receipt #", r.receipt_number ?? "—"],
                ["Subtotal", money(r.subtotal, r.currency)], ["Tax", money(r.tax, r.currency)], ["Discount", r.discount ? `-${money(r.discount, r.currency)}` : "—"], ["Currency", r.currency ?? "—"]] as const).map(([k, v]) => (
                <div key={k}><dt className="text-xs text-muted">{k}</dt><dd className="tabular">{v}</dd></div>
              ))}
            </dl>
            <div>
              <div className="mb-1.5 text-xs text-muted">Category</div>
              <NativeSelect value={r.category ?? ""} onChange={(e) => recategorize(e.target.value)} className="w-full">
                {categories.map((c) => <option key={c.id} value={c.name}>{c.name}</option>)}
              </NativeSelect>
            </div>
            <div>
              <div className="mb-1.5 text-xs text-muted">Line items</div>
              <div className="divide-y rounded-lg border text-sm">
                {r.line_items.length === 0 && <div className="px-3 py-2 text-muted">No line items.</div>}
                {r.line_items.map((li, i) => (
                  <div key={i} className="flex gap-3 px-3 py-2">
                    <span className="flex-1 truncate">{li.description ?? <em className="text-faint">unreadable</em>}</span>
                    {li.quantity && li.quantity !== "1" && <span className="text-xs text-faint">×{li.quantity}</span>}
                    <span className="tabular">{money(li.line_total, r.currency)}</span>
                  </div>
                ))}
              </div>
            </div>
            {r.handwritten_notes.length > 0 && (
              <div className="rounded-lg border bg-warning-soft/40 p-3 text-sm">
                <div className="mb-1 flex items-center gap-1.5 text-xs font-medium text-warning"><NotebookPen className="size-3.5" />Handwritten notes</div>
                {r.handwritten_notes.map((n, i) => <p key={i} className="italic">“{n}”</p>)}
              </div>
            )}
            <div className="flex flex-wrap gap-2 pt-2">
              <Button variant="outline" asChild><Link to={`/review/${r.id}`} onClick={() => openReceipt(null)}><Pencil />Edit / review</Link></Button>
              <Button variant="ghost" className="text-danger hover:text-danger" onClick={remove}><Trash2 />Delete</Button>
            </div>
          </div>
        </div>
      )}
    </Sheet>
  );
}
