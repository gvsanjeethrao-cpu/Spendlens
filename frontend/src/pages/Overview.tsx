import { Link } from "react-router-dom";
import { ArrowRight, Coins, Database, HandCoins, Receipt, ShoppingBasket, Upload, Utensils, Shirt, Package, Wallet, CalendarDays } from "lucide-react";
import { api, type Dashboard } from "@/lib/api";
import { useApp, useAsync } from "@/lib/store";
import { fmtDate, money, monthLabel, num } from "@/lib/utils";
import { PageHeader, EmptyState } from "@/components/Layout";
import { FiltersBar } from "@/components/FiltersBar";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { BarList, CategoryDonut, TrendArea } from "@/components/charts";
import { CategoryChip } from "@/components/ReceiptDrawer";

export function KpiCard({ label, value, sub, icon: Icon }: { label: string; value: string; sub?: React.ReactNode; icon: React.ElementType }) {
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between text-xs text-muted">{label}<Icon className="size-4 text-faint" /></div>
      <div className="mt-2 text-2xl font-semibold tracking-tight tabular">{value}</div>
      {sub && <div className="mt-1 text-xs text-muted">{sub}</div>}
    </Card>
  );
}

export function useDashboard() {
  const { filters, version } = useApp();
  return useAsync<Dashboard>(() => api.dashboard(filters), [JSON.stringify(filters), version]);
}

export function OtherCurrencies({ d }: { d: Dashboard }) {
  if (!d.other_currency_totals.length) return null;
  return (
    <div className="mb-4 rounded-lg border bg-surface px-4 py-2.5 text-xs text-muted">
      Showing <b className="text-fg">{d.currency}</b> only. Other currencies are reported separately, never summed:{" "}
      {d.other_currency_totals.map((t) => <span key={String(t.currency)} className="mr-3 font-medium text-fg tabular">{money(t.total as string, String(t.currency))} <span className="font-normal text-muted">({t.receipt_count} receipts)</span></span>)}
    </div>
  );
}

const HIGHLIGHTS = [
  { name: "Groceries", icon: ShoppingBasket },
  { name: "Food & Dining", icon: Utensils },
  { name: "Clothing", icon: Shirt },
  { name: "Miscellaneous", icon: Package },
];

export function Overview() {
  const { data: d, loading, error } = useDashboard();
  const { openReceipt } = useApp();

  if (error) return <EmptyState icon={Database} title="Can't reach the backend" description={<>Start it with <code className="rounded bg-surface-2 px-1">uv run uvicorn app.main:app --reload</code>. ({error})</>} />;

  const empty = d && !d.totals && !d.available_currencies.length;
  return (
    <>
      <PageHeader title="Overview" description="Every figure is computed with SQL from your confirmed receipts."
        actions={<Button asChild><Link to="/upload"><Upload />Upload receipts</Link></Button>} />
      <FiltersBar />
      {loading && !d ? <Skeletons /> : empty ? (
        <EmptyState icon={Receipt} title="No confirmed receipts yet" description="Upload a receipt and confirm it on the review screen, or load the clearly labeled demo data from Settings."
          action={<div className="flex gap-2"><Button asChild><Link to="/upload">Upload a receipt</Link></Button><Button variant="outline" asChild><Link to="/settings">Load demo data</Link></Button></div>} />
      ) : d && (
        <>
          <OtherCurrencies d={d} />
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <KpiCard label="Total spent (filtered)" icon={Wallet} value={money(d.totals?.total as string, d.currency)} sub={`${d.totals?.receipt_count ?? 0} receipts`} />
            <KpiCard label="This month" icon={CalendarDays} value={money((d.this_month?.total as string) ?? "0", d.currency)} sub={`${d.this_month?.receipt_count ?? 0} receipts · as of ${fmtDate(d.as_of)}`} />
            <KpiCard label="This year" icon={Coins} value={money((d.this_year?.total as string) ?? "0", d.currency)} sub={`${d.this_year?.receipt_count ?? 0} receipts`} />
            <KpiCard label="Average transaction" icon={Receipt} value={money(d.totals?.average as string, d.currency)} sub={<>Restaurant tips: <b className="text-fg">{money((d.tips?.total_tip as string) ?? "0", d.currency)}</b></>} />
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
            <Card>
              <CardHeader><div><CardTitle>Monthly spending</CardTitle><CardDescription>{d.currency} · total per month</CardDescription></div></CardHeader>
              <CardContent>
                {d.monthly.length ? <TrendArea currency={d.currency} data={d.monthly.map((m) => ({ label: monthLabel(String(m.month)), value: num(m.total), count: num(m.receipt_count) }))} /> : <p className="py-16 text-center text-sm text-muted">No dated receipts.</p>}
              </CardContent>
            </Card>
            <Card>
              <CardHeader><div><CardTitle>By category</CardTitle><CardDescription>Top 7, the rest grouped as Other</CardDescription></div></CardHeader>
              <CardContent><CategoryDonut currency={d.currency} rows={d.by_category.map((c) => ({ category: String(c.category), value: num(c.total), count: num(c.receipt_count) }))} /></CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            {HIGHLIGHTS.map(({ name, icon: Icon }) => {
              const row = d.by_category.find((c) => c.category === name);
              return (
                <Card key={name} className="p-4">
                  <div className="flex items-center gap-2 text-xs text-muted"><Icon className="size-4" />{name}</div>
                  <div className="mt-1.5 text-lg font-semibold tabular">{money((row?.total as string) ?? "0", d.currency)}</div>
                  <div className="text-xs text-faint">{row?.receipt_count ?? 0} receipts</div>
                </Card>
              );
            })}
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader><div><CardTitle>Recent transactions</CardTitle><CardDescription>Latest confirmed receipts</CardDescription></div>
                <Link to="/expenses" className="flex items-center gap-1 text-xs text-primary hover:underline">View all <ArrowRight className="size-3" /></Link></CardHeader>
              <CardContent className="px-2">
                {d.recent.map((r) => (
                  <button key={String(r.receipt_id)} onClick={() => openReceipt(Number(r.receipt_id))} className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left hover:bg-surface-2">
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium">{r.vendor ?? "Unknown vendor"}</div>
                      <div className="text-xs text-muted"><CategoryChip name={r.category as string} /> · {fmtDate(r.date as string)}</div>
                    </div>
                    <div className="text-sm font-medium tabular">{money(r.amount as string, String(r.currency))}</div>
                  </button>
                ))}
              </CardContent>
            </Card>
            <Card>
              <CardHeader><div><CardTitle>Top vendors</CardTitle><CardDescription>By total spent</CardDescription></div><HandCoins className="size-4 text-faint" /></CardHeader>
              <CardContent>
                <BarList currency={d.currency} rows={d.by_vendor.slice(0, 7).map((v) => ({ label: String(v.vendor), value: num(v.total), sub: `${v.visit_count} visits` }))} />
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </>
  );
}

function Skeletons() {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24" />)}</div>
      <div className="grid gap-4 xl:grid-cols-[1.6fr_1fr]"><Skeleton className="h-80" /><Skeleton className="h-80" /></div>
    </div>
  );
}
