import { BarChart3, TrendingDown, TrendingUp } from "lucide-react";
import { useApp } from "@/lib/store";
import { categoryColor, cn, fmtDate, money, monthLabel, num } from "@/lib/utils";
import { EmptyState, PageHeader } from "@/components/Layout";
import { FiltersBar } from "@/components/FiltersBar";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { BarList, Bars, Heatmap, SimpleLine } from "@/components/charts";
import { CategoryChip } from "@/components/ReceiptDrawer";
import { OtherCurrencies, useDashboard } from "./Overview";

const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

export function Analytics() {
  const { data: d, loading, error } = useDashboard();
  const { colors, theme, openReceipt } = useApp();

  if (error) return <EmptyState icon={BarChart3} title="Analytics unavailable" description={error} />;
  if (loading && !d) return <div className="grid gap-4 lg:grid-cols-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-72" />)}</div>;
  if (!d) return null;
  const cur = d.currency;
  if (!d.totals) return (<><PageHeader title="Analytics" /><FiltersBar /><EmptyState icon={BarChart3} title="No data for these filters" description="Try a wider date range or clear the filters." /></>);

  const mom = d.month_over_month;
  const prevTotal = num(mom.previous.totals.find((t) => t.currency === cur)?.total);
  const curTotal = num(mom.current.totals.find((t) => t.currency === cur)?.total);
  const momCats = Array.from(new Set([...mom.previous.rows, ...mom.current.rows].filter((r) => r.currency === cur).map((r) => String(r.category))));

  return (
    <>
      <PageHeader title="Analytics" description={`Interactive breakdowns in ${cur}. Filters apply to every chart.`} />
      <FiltersBar />
      <OtherCurrencies d={d} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><div><CardTitle>Monthly totals</CardTitle><CardDescription>Spend per month</CardDescription></div></CardHeader>
          <CardContent><Bars currency={cur} data={d.monthly.map((m) => ({ label: monthLabel(String(m.month)), value: num(m.total) }))} /></CardContent>
        </Card>
        <Card>
          <CardHeader><div><CardTitle>Receipts per month</CardTitle><CardDescription>Transaction count (separate chart: different scale)</CardDescription></div></CardHeader>
          <CardContent><Bars currency={cur} valueLabel="Receipts" format={(v) => String(v)} data={d.monthly.map((m) => ({ label: monthLabel(String(m.month)), value: num(m.receipt_count) }))} /></CardContent>
        </Card>

        <Card>
          <CardHeader><div><CardTitle>Spending by category</CardTitle><CardDescription>Consistent category colors across the app</CardDescription></div></CardHeader>
          <CardContent><BarList currency={cur} rows={d.by_category.map((c) => ({ label: String(c.category), value: num(c.total), sub: `${c.receipt_count} receipts`, color: categoryColor(colors, String(c.category), theme === "dark") }))} /></CardContent>
        </Card>
        <Card>
          <CardHeader><div><CardTitle>Spending by vendor</CardTitle><CardDescription>Top 10 by total</CardDescription></div></CardHeader>
          <CardContent><BarList currency={cur} rows={d.by_vendor.map((v) => ({ label: String(v.vendor), value: num(v.total), sub: `${v.visit_count}×` }))} /></CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader><div><CardTitle>Daily pattern</CardTitle><CardDescription>Day of week × week (last 26 weeks in range); darker = more spent</CardDescription></div></CardHeader>
          <CardContent>
            <Heatmap currency={cur} daily={d.daily.map((x) => ({ date: String(x.date), value: num(x.total), count: num(x.receipt_count), weekday: num(x.weekday), week: String(x.week) }))} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader><div><CardTitle>Daily spending</CardTitle><CardDescription>Total per day</CardDescription></div></CardHeader>
          <CardContent><SimpleLine currency={cur} data={d.daily.map((x) => ({ label: fmtDate(String(x.date), { month: "short", day: "numeric" }), value: num(x.total) }))} /></CardContent>
        </Card>
        <Card>
          <CardHeader><div><CardTitle>By day of week</CardTitle><CardDescription>Total spent on each weekday</CardDescription></div></CardHeader>
          <CardContent><Bars currency={cur} data={DAYS.map((name, i) => ({ label: name, value: num(d.weekday.find((w) => num(w.weekday) === i)?.total) }))} /></CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div><CardTitle>Month over month</CardTitle><CardDescription>{fmtDate(mom.previous.start, { month: "long" })} vs {fmtDate(mom.current.start, { month: "long" })} (to {fmtDate(mom.current.end)})</CardDescription></div>
            <div className="text-right">
              <div className="text-lg font-semibold tabular">{money(curTotal, cur)}</div>
              <div className={cn("flex items-center justify-end gap-1 text-xs", curTotal > prevTotal ? "text-danger" : "text-primary")}>
                {curTotal > prevTotal ? <TrendingUp className="size-3" /> : <TrendingDown className="size-3" />}vs {money(prevTotal, cur)}
              </div>
            </div>
          </CardHeader>
          <CardContent>
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs text-muted"><th className="py-2 font-medium">Category</th><th className="py-2 text-right font-medium">Previous</th><th className="py-2 text-right font-medium">Current</th></tr></thead>
              <tbody className="divide-y">
                {momCats.map((c) => (
                  <tr key={c}>
                    <td className="py-2"><CategoryChip name={c} /></td>
                    <td className="py-2 text-right tabular text-muted">{money((mom.previous.rows.find((r) => r.category === c && r.currency === cur)?.total as string) ?? "0", cur)}</td>
                    <td className="py-2 text-right font-medium tabular">{money((mom.current.rows.find((r) => r.category === c && r.currency === cur)?.total as string) ?? "0", cur)}</td>
                  </tr>
                ))}
                {!momCats.length && <tr><td colSpan={3} className="py-6 text-center text-muted">No spending in either month.</td></tr>}
              </tbody>
            </table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><div><CardTitle>Largest expenses</CardTitle><CardDescription>Top receipts by amount</CardDescription></div></CardHeader>
          <CardContent className="px-2">
            {d.largest.map((r, i) => (
              <button key={String(r.receipt_id)} onClick={() => openReceipt(Number(r.receipt_id))} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left hover:bg-surface-2">
                <span className="w-5 text-xs text-faint tabular">{i + 1}</span>
                <div className="min-w-0 flex-1"><div className="truncate text-sm">{r.vendor}</div><div className="text-xs text-muted">{fmtDate(r.date as string)} · {r.category}</div></div>
                <span className="text-sm font-medium tabular">{money(r.amount as string, String(r.currency))}</span>
              </button>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><div><CardTitle>Most purchased products</CardTitle><CardDescription>From line items</CardDescription></div></CardHeader>
          <CardContent>
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs text-muted"><th className="py-2 font-medium">Product</th><th className="py-2 text-right font-medium">Times</th><th className="py-2 text-right font-medium">Spent</th></tr></thead>
              <tbody className="divide-y">
                {d.top_products.map((p) => (
                  <tr key={String(p.product)}><td className="max-w-[220px] truncate py-2">{p.product}</td><td className="py-2 text-right tabular">{p.purchase_count}</td><td className="py-2 text-right tabular">{money(p.total as string, String(p.currency))}</td></tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><div><CardTitle>Restaurant tips</CardTitle><CardDescription>Handwritten tips on confirmed receipts</CardDescription></div></CardHeader>
          <CardContent>
            {d.tips ? (
              <div className="grid grid-cols-3 gap-3">
                <div><div className="text-xs text-muted">Total tips</div><div className="text-xl font-semibold tabular">{money(d.tips.total_tip as string, cur)}</div></div>
                <div><div className="text-xs text-muted">Average tip</div><div className="text-xl font-semibold tabular">{money(d.tips.average_tip as string, cur)}</div></div>
                <div><div className="text-xs text-muted">Tipped receipts</div><div className="text-xl font-semibold tabular">{d.tips.tipped_receipt_count}</div></div>
              </div>
            ) : <p className="text-sm text-muted">No tips recorded in this range.</p>}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
