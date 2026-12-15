import * as React from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { categoryColor, cn, isDark, money, num } from "@/lib/utils";
import { useApp } from "@/lib/store";

const AXIS = { fontSize: 11, fill: "var(--text-faint)" };

function useSeriesColor() {
  const { theme } = useApp();
  return theme === "dark" ? "#338ced" : "#257de0";
}

export function TooltipBox({ title, rows }: { title: string; rows: { label: string; value: string; color?: string }[] }) {
  return (
    <div className="rounded-lg border bg-surface px-3 py-2 text-xs shadow-lg">
      <div className="mb-1 font-medium text-fg">{title}</div>
      {rows.map((r) => (
        <div key={r.label} className="flex items-center gap-2 text-muted">
          {r.color && <span className="size-2 rounded-sm" style={{ background: r.color }} />}
          <span>{r.label}</span><span className="ml-auto pl-4 font-medium text-fg tabular">{r.value}</span>
        </div>
      ))}
    </div>
  );
}

type Point = { label: string; value: number; count?: number };

/** Single-series area chart with crosshair tooltip (change over time). */
export function TrendArea({ data, currency, height = 240 }: { data: Point[]; currency: string; height?: number }) {
  const color = useSeriesColor();
  const id = React.useId().replace(/:/g, "");
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id={`g${id}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.18} />
            <stop offset="100%" stopColor={color} stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke="var(--grid)" />
        <XAxis dataKey="label" tick={AXIS} axisLine={false} tickLine={false} />
        <YAxis tick={AXIS} axisLine={false} tickLine={false} width={56} tickFormatter={(v) => money(v, currency, { compact: true })} />
        <Tooltip cursor={{ stroke: "var(--text-faint)", strokeDasharray: "3 3" }}
          content={({ active, payload, label }) => active && payload?.length ? (
            <TooltipBox title={String(label)} rows={[{ label: "Spent", value: money(payload[0].value as number, currency), color },
              ...(payload[0].payload.count !== undefined ? [{ label: "Receipts", value: String(payload[0].payload.count) }] : [])]} />
          ) : null} />
        <Area isAnimationActive={false} type="monotone" dataKey="value" stroke={color} strokeWidth={2} fill={`url(#g${id})`} activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function SimpleLine({ data, currency, height = 220 }: { data: Point[]; currency: string; height?: number }) {
  const color = useSeriesColor();
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--grid)" />
        <XAxis dataKey="label" tick={AXIS} axisLine={false} tickLine={false} minTickGap={24} />
        <YAxis tick={AXIS} axisLine={false} tickLine={false} width={56} tickFormatter={(v) => money(v, currency, { compact: true })} />
        <Tooltip cursor={{ stroke: "var(--text-faint)", strokeDasharray: "3 3" }}
          content={({ active, payload, label }) => active && payload?.length ? <TooltipBox title={String(label)} rows={[{ label: "Spent", value: money(payload[0].value as number, currency), color }]} /> : null} />
        <Line isAnimationActive={false} type="monotone" dataKey="value" stroke={color} strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

/** Vertical bars, one series. colorFor lets category charts keep entity colors. */
export function Bars({ data, currency, height = 240, colorFor, valueLabel = "Spent", format }: {
  data: Point[]; currency: string; height?: number; colorFor?: (label: string) => string; valueLabel?: string; format?: (v: number) => string;
}) {
  const color = useSeriesColor();
  const fmt = format ?? ((v: number) => money(v, currency));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="22%">
        <CartesianGrid vertical={false} stroke="var(--grid)" />
        <XAxis dataKey="label" tick={AXIS} axisLine={false} tickLine={false} interval={0} tickFormatter={(v: string) => (v.length > 12 ? `${v.slice(0, 11)}…` : v)} />
        <YAxis tick={AXIS} axisLine={false} tickLine={false} width={56} tickFormatter={(v) => (format ? String(v) : money(v, currency, { compact: true }))} />
        <Tooltip cursor={{ fill: "var(--surface-2)" }}
          content={({ active, payload, label }) => active && payload?.length ? <TooltipBox title={String(label)} rows={[{ label: valueLabel, value: fmt(payload[0].value as number), color: colorFor ? colorFor(String(label)) : color }]} /> : null} />
        <Bar isAnimationActive={false} dataKey="value" radius={[4, 4, 0, 0]} maxBarSize={44}>
          {data.map((d) => <Cell key={d.label} fill={colorFor ? colorFor(d.label) : color} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Donut of category spend: top 7 + "Other" (never more than 8 hues), legend with values. */
export function CategoryDonut({ rows, currency, height = 220 }: { rows: { category: string; value: number; count?: number }[]; currency: string; height?: number }) {
  const { colors, theme } = useApp();
  const sorted = [...rows].sort((a, b) => b.value - a.value);
  const top = sorted.slice(0, 7);
  const rest = sorted.slice(7);
  const data = rest.length ? [...top, { category: "Other", value: rest.reduce((s, r) => s + r.value, 0), count: rest.reduce((s, r) => s + (r.count ?? 0), 0) }] : top;
  const total = data.reduce((s, d) => s + d.value, 0);
  const dark = theme === "dark";
  return (
    <div className="grid grid-cols-1 items-center gap-4 sm:grid-cols-[minmax(0,200px)_1fr]">
      <ResponsiveContainer width="100%" height={height}>
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="category" innerRadius="62%" outerRadius="92%" paddingAngle={1} stroke="var(--surface)" strokeWidth={2} isAnimationActive={false}>
            {data.map((d) => <Cell key={d.category} fill={categoryColor(colors, d.category, dark)} />)}
          </Pie>
          <Tooltip content={({ active, payload }) => active && payload?.length ? (
            <TooltipBox title={String(payload[0].name)} rows={[{ label: "Spent", value: money(payload[0].value as number, currency), color: categoryColor(colors, String(payload[0].name), dark) },
              { label: "Share", value: `${((num(payload[0].value) / (total || 1)) * 100).toFixed(1)}%` }]} />) : null} />
        </PieChart>
      </ResponsiveContainer>
      <ul className="space-y-1.5 text-sm">
        {data.map((d) => (
          <li key={d.category} className="flex items-center gap-2">
            <span className="size-2.5 shrink-0 rounded-sm" style={{ background: categoryColor(colors, d.category, dark) }} />
            <span className="truncate text-muted">{d.category}</span>
            <span className="ml-auto pl-3 font-medium tabular">{money(d.value, currency)}</span>
            <span className="w-11 text-right text-xs text-faint tabular">{((d.value / (total || 1)) * 100).toFixed(0)}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Ranked horizontal bars in plain HTML (labels always visible). */
export function BarList({ rows, currency, meta }: { rows: { label: string; value: number; sub?: string; color?: string }[]; currency: string; meta?: string }) {
  const color = useSeriesColor();
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <div className="space-y-2.5">
      {meta && <div className="text-[11px] text-faint">{meta}</div>}
      {rows.map((r) => (
        <div key={r.label} className="group" title={`${r.label}: ${money(r.value, currency)}${r.sub ? ` · ${r.sub}` : ""}`}>
          <div className="mb-1 flex items-baseline justify-between gap-3 text-sm">
            <span className="truncate">{r.label}</span>
            <span className="shrink-0 font-medium tabular">{money(r.value, currency)}{r.sub && <span className="ml-2 text-xs font-normal text-faint">{r.sub}</span>}</span>
          </div>
          <div className="h-1.5 rounded-full bg-surface-2">
            <div className="h-1.5 rounded-full transition-all group-hover:brightness-110" style={{ width: `${(r.value / max) * 100}%`, background: r.color ?? color }} />
          </div>
        </div>
      ))}
    </div>
  );
}

const RAMP_LIGHT = ["#eef1f4", "#cdeee2", "#8edcc0", "#3fbf92", "#0b8a63"];
const RAMP_DARK = ["#16213a", "#14453a", "#18705a", "#22a47c", "#5fe0b2"];
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

/** Day-of-week x week heatmap (sequential, one hue light -> dark). */
export function Heatmap({ daily, currency }: { daily: { date: string; value: number; count: number; weekday: number; week: string }[]; currency: string }) {
  const { theme } = useApp();
  const ramp = theme === "dark" ? RAMP_DARK : RAMP_LIGHT;
  const [hover, setHover] = React.useState<string | null>(null);
  const weeks = Array.from(new Set(daily.map((d) => d.week))).sort().slice(-26);
  const byKey = new Map(daily.map((d) => [`${d.week}-${d.weekday}`, d]));
  const values = daily.map((d) => d.value).filter((v) => v > 0).sort((a, b) => a - b);
  const q = (p: number) => values[Math.min(values.length - 1, Math.floor(p * values.length))] ?? 0;
  const thresholds = [q(0.25), q(0.5), q(0.75)];
  const step = (v: number) => (v <= 0 ? 0 : v <= thresholds[0] ? 1 : v <= thresholds[1] ? 2 : v <= thresholds[2] ? 3 : 4);
  if (!weeks.length) return <div className="py-10 text-center text-sm text-muted">No dated transactions in this range.</div>;
  const hovered = hover ? byKey.get(hover) : null;
  return (
    <div>
      <div className="flex gap-2 overflow-x-auto pb-1">
        <div className="grid grid-rows-7 gap-[3px] pt-0 text-[10px] text-faint">
          {DAYS.map((d) => <div key={d} className="flex h-3.5 items-center">{d}</div>)}
        </div>
        <div className="flex gap-[3px]">
          {weeks.map((w) => (
            <div key={w} className="grid grid-rows-7 gap-[3px]">
              {DAYS.map((_, wd) => {
                const cell = byKey.get(`${w}-${wd}`);
                const k = `${w}-${wd}`;
                return <div key={k} onMouseEnter={() => setHover(cell ? k : null)} onMouseLeave={() => setHover(null)}
                  className={cn("size-3.5 rounded-[3px] transition-transform", cell && "hover:scale-125 cursor-default", hover === k && "ring-2 ring-fg/40")}
                  style={{ background: ramp[cell ? step(cell.value) : 0] }} aria-label={cell ? `${cell.date}: ${money(cell.value, currency)}` : undefined} />;
              })}
            </div>
          ))}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 text-[11px] text-faint">
        <span className="min-h-4 text-muted">{hovered ? `${hovered.date} · ${money(hovered.value, currency)} · ${hovered.count} receipt${hovered.count === 1 ? "" : "s"}` : "Hover a day for details"}</span>
        <span className="flex items-center gap-1">Less {ramp.map((c) => <span key={c} className="size-3 rounded-[3px]" style={{ background: c }} />)} More</span>
      </div>
    </div>
  );
}

/** Chart for chat answers: data come from verified tool rows, never model text. */
export function ChatChart({ chart }: { chart: { type: "bar" | "line" | "donut"; title: string; currency: string | null; data: { label: string; value: number }[] } }) {
  const { colors } = useApp();
  const cur = chart.currency ?? "USD";
  const known = chart.data.every((d) => colors[d.label]);
  return (
    <div className="mt-3 rounded-lg border bg-background/50 p-3">
      <div className="mb-2 text-xs font-medium text-muted">{chart.title}</div>
      {chart.type === "donut" ? (
        <CategoryDonut rows={chart.data.map((d) => ({ category: d.label, value: d.value }))} currency={cur} height={170} />
      ) : chart.type === "line" ? (
        <SimpleLine data={chart.data} currency={cur} height={180} />
      ) : (
        <Bars data={chart.data} currency={cur} height={190} colorFor={known ? (l) => categoryColor(colors, l, isDark()) : undefined} />
      )}
    </div>
  );
}
