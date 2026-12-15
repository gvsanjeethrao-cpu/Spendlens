import * as React from "react";
import { Link } from "react-router-dom";
import { ArrowDownUp, Download, NotebookPen, Receipt, Search } from "lucide-react";
import { api, type ReceiptRow } from "@/lib/api";
import { useApp, useAsync } from "@/lib/store";
import { fmtDate, money } from "@/lib/utils";
import { EmptyState, PageHeader } from "@/components/Layout";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, NativeSelect } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { CategoryChip } from "@/components/ReceiptDrawer";

type SortKey = "transaction_date" | "vendor_name" | "amount_cents" | "category";

export function ExpensesPage() {
  const { categories, vendors, version, openReceipt } = useApp();
  const [search, setSearch] = React.useState("");
  const [q, setQ] = React.useState("");
  const [f, setF] = React.useState<Record<string, string>>({});
  const [sort, setSort] = React.useState<{ key: SortKey; dir: 1 | -1 }>({ key: "transaction_date", dir: -1 });

  React.useEffect(() => { const t = setTimeout(() => setQ(search), 250); return () => clearTimeout(t); }, [search]);
  const { data, loading } = useAsync<ReceiptRow[]>(() => api.receipts({ ...f, search: q || undefined }), [q, JSON.stringify(f), version]);

  const rows = React.useMemo(() => {
    const r = [...(data ?? [])];
    r.sort((a, b) => {
      const va = a[sort.key] ?? "", vb = b[sort.key] ?? "";
      return (va < vb ? -1 : va > vb ? 1 : 0) * sort.dir;
    });
    return r;
  }, [data, sort]);

  const th = (key: SortKey, label: string, cls = "") => (
    <th className={`px-4 py-2.5 font-medium ${cls}`}>
      <button className="inline-flex items-center gap-1 hover:text-fg" onClick={() => setSort({ key, dir: sort.key === key ? (sort.dir === 1 ? -1 : 1) : -1 })}>{label}<ArrowDownUp className="size-3" /></button>
    </th>
  );
  const upd = (k: string, v: string) => setF((prev) => ({ ...prev, [k]: v || undefined } as Record<string, string>));

  return (
    <>
      <PageHeader title="All expenses" description="Search by vendor, product, category or handwritten notes. Click a row for details and the original image."
        actions={<>
          <Button variant="outline" asChild><a href="/api/export/expenses.csv"><Download />Expenses CSV</a></Button>
          <Button variant="outline" asChild><a href="/api/export/line_items.csv"><Download />Line items CSV</a></Button>
        </>} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[240px] flex-1">
          <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-faint" />
          <Input className="pl-9" placeholder="Search vendor, product, category, note…" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <NativeSelect value={f.status ?? ""} onChange={(e) => upd("status", e.target.value)} aria-label="Status"><option value="">Any status</option><option value="confirmed">Confirmed</option><option value="pending">Pending</option></NativeSelect>
        <NativeSelect value={f.category ?? ""} onChange={(e) => upd("category", e.target.value)} aria-label="Category"><option value="">All categories</option>{categories.map((c) => <option key={c.id}>{c.name}</option>)}</NativeSelect>
        <NativeSelect value={f.vendor ?? ""} onChange={(e) => upd("vendor", e.target.value)} aria-label="Vendor" className="max-w-[180px]"><option value="">All vendors</option>{vendors.map((v) => <option key={v}>{v}</option>)}</NativeSelect>
        <Input type="date" className="w-[145px]" value={f.start_date ?? ""} onChange={(e) => upd("start_date", e.target.value)} aria-label="From" />
        <Input type="date" className="w-[145px]" value={f.end_date ?? ""} onChange={(e) => upd("end_date", e.target.value)} aria-label="To" />
        <Input className="w-[90px]" placeholder="Min" inputMode="decimal" value={f.min_amount ?? ""} onChange={(e) => upd("min_amount", e.target.value)} aria-label="Minimum amount" />
        <Input className="w-[90px]" placeholder="Max" inputMode="decimal" value={f.max_amount ?? ""} onChange={(e) => upd("max_amount", e.target.value)} aria-label="Maximum amount" />
      </div>

      {loading && !data ? <Skeleton className="h-96" /> : !rows.length ? (
        <EmptyState icon={Receipt} title={q || Object.values(f).some(Boolean) ? "No receipts match" : "No receipts yet"} description={q || Object.values(f).some(Boolean) ? "Try different search terms or filters." : "Upload your first receipt to get started."}
          action={<Button asChild><Link to="/upload">Upload receipts</Link></Button>} />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b bg-surface-2/60 text-left text-xs text-muted">
                <tr>{th("transaction_date", "Date")}{th("vendor_name", "Vendor")}{th("category", "Category")}<th className="px-4 py-2.5 font-medium">Details</th>{th("amount_cents", "Amount", "text-right")}</tr>
              </thead>
              <tbody className="divide-y">
                {rows.map((r) => (
                  <tr key={r.id} onClick={() => openReceipt(r.id)} className="cursor-pointer transition-colors hover:bg-surface-2/60">
                    <td className="whitespace-nowrap px-4 py-3 text-muted tabular">{fmtDate(r.transaction_date)}</td>
                    <td className="px-4 py-3"><div className="font-medium">{r.vendor_name ?? <span className="text-faint">Unknown</span>}</div><div className="text-xs text-faint">#{r.id}{r.payment_method ? ` · ${r.payment_method}` : ""}</div></td>
                    <td className="px-4 py-3"><CategoryChip name={r.category} /></td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {r.status === "pending" && <Badge variant="warning">pending</Badge>}
                        {r.issue_count > 0 && r.status === "pending" && <Badge variant="warning">{r.issue_count} to check</Badge>}
                        {r.is_demo && <Badge variant="outline">demo</Badge>}
                        {r.note_count > 0 && <Badge><NotebookPen />note</Badge>}
                        {r.tip && <Badge>tip {money(r.tip, r.currency)}</Badge>}
                        <span className="text-xs text-faint">{r.item_count} items</span>
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right font-medium tabular">{money(r.amount, r.currency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t px-4 py-2.5 text-xs text-muted">{rows.length} receipts</div>
        </Card>
      )}
    </>
  );
}
