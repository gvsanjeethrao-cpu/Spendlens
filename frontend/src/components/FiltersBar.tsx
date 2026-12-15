import { CalendarRange, RotateCcw } from "lucide-react";
import { useApp } from "@/lib/store";
import { Input, NativeSelect } from "./ui/input";
import { Button } from "./ui/button";

function iso(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function presets(today: Date): Record<string, [string, string] | null> {
  const t = iso(today);
  const minus = (days: number) => iso(new Date(today.getFullYear(), today.getMonth(), today.getDate() - days));
  return {
    all: null,
    month: [iso(new Date(today.getFullYear(), today.getMonth(), 1)), t],
    last_month: [iso(new Date(today.getFullYear(), today.getMonth() - 1, 1)), iso(new Date(today.getFullYear(), today.getMonth(), 0))],
    "30d": [minus(29), t],
    "90d": [minus(89), t],
    ytd: [iso(new Date(today.getFullYear(), 0, 1)), t],
    last_year: [iso(new Date(today.getFullYear() - 1, 0, 1)), iso(new Date(today.getFullYear() - 1, 11, 31))],
  };
}
const LABELS: Record<string, string> = { all: "All time", month: "This month", last_month: "Last month", "30d": "Last 30 days", "90d": "Last 90 days", ytd: "Year to date", last_year: "Last year", custom: "Custom range" };

/** Global filters (one row above the charts): drive every chart and metric via query params. */
export function FiltersBar({ showCurrency = true }: { showCurrency?: boolean }) {
  const { filters, setFilters, categories, vendors, currencies, health } = useApp();
  const today = health ? new Date(`${health.server_date}T00:00:00`) : new Date();
  const p = presets(today);
  const current = Object.entries(p).find(([, v]) => (v === null ? !filters.start_date && !filters.end_date : v[0] === filters.start_date && v[1] === filters.end_date))?.[0] ?? "custom";
  const active = Object.values(filters).some(Boolean);

  return (
    <div className="mb-5 flex flex-wrap items-center gap-2">
      <div className="flex items-center gap-2">
        <CalendarRange className="size-4 text-faint" />
        <NativeSelect value={current} onChange={(e) => {
          const v = e.target.value;
          if (v === "custom") return setFilters({ ...filters, start_date: filters.start_date ?? iso(new Date(today.getFullYear(), today.getMonth(), 1)), end_date: filters.end_date ?? iso(today) });
          const range = p[v];
          setFilters({ ...filters, start_date: range?.[0], end_date: range?.[1] });
        }} aria-label="Date range">
          {Object.keys(LABELS).map((k) => <option key={k} value={k}>{LABELS[k]}</option>)}
        </NativeSelect>
      </div>
      {current === "custom" && (
        <>
          <Input type="date" className="w-[150px]" value={filters.start_date ?? ""} onChange={(e) => setFilters({ ...filters, start_date: e.target.value || undefined })} aria-label="Start date" />
          <span className="text-xs text-faint">to</span>
          <Input type="date" className="w-[150px]" value={filters.end_date ?? ""} onChange={(e) => setFilters({ ...filters, end_date: e.target.value || undefined })} aria-label="End date" />
        </>
      )}
      <NativeSelect value={filters.category ?? ""} onChange={(e) => setFilters({ ...filters, category: e.target.value || undefined })} aria-label="Category">
        <option value="">All categories</option>
        {categories.map((c) => <option key={c.id} value={c.name}>{c.name}</option>)}
      </NativeSelect>
      <NativeSelect value={filters.vendor ?? ""} onChange={(e) => setFilters({ ...filters, vendor: e.target.value || undefined })} aria-label="Vendor" className="max-w-[200px]">
        <option value="">All vendors</option>
        {vendors.map((v) => <option key={v} value={v}>{v}</option>)}
      </NativeSelect>
      {showCurrency && currencies.length > 1 && (
        <NativeSelect value={filters.currency ?? ""} onChange={(e) => setFilters({ ...filters, currency: e.target.value || undefined })} aria-label="Currency">
          <option value="">Main currency</option>
          {currencies.map((c) => <option key={c} value={c}>{c}</option>)}
        </NativeSelect>
      )}
      {active && <Button variant="ghost" size="sm" onClick={() => setFilters({})}><RotateCcw />Reset</Button>}
    </div>
  );
}
