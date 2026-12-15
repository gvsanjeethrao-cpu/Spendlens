import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const SYMBOLS: Record<string, string> = { USD: "$", EUR: "€", GBP: "£" };

/** Format a decimal string from the API (already exact) for display; never re-computed. */
export function money(value: string | number | null | undefined, currency: string | null = "USD", opts: { compact?: boolean } = {}) {
  if (value === null || value === undefined || value === "") return "—";
  const n = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(n)) return String(value);
  const cur = currency || "USD";
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency", currency: cur, notation: opts.compact ? "compact" : "standard",
      maximumFractionDigits: opts.compact ? 1 : 2, minimumFractionDigits: opts.compact ? 0 : 2,
    }).format(n);
  } catch {
    return `${SYMBOLS[cur] ?? ""}${n.toFixed(2)} ${SYMBOLS[cur] ? "" : cur}`.trim();
  }
}

export function fmtDate(iso: string | null | undefined, opts: Intl.DateTimeFormatOptions = { month: "short", day: "numeric", year: "numeric" }) {
  if (!iso) return "—";
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-US", opts);
}

export function monthLabel(ym: string) {
  const [y, m] = ym.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString("en-US", { month: "short", year: "2-digit" });
}

// Light → dark steps of the validated categorical palette (same hue, stepped for the dark surface).
const DARK_STEPS: Record<string, string> = {
  "#257de0": "#338ced", "#f47230": "#e76624", "#00b894": "#00a888", "#f2a600": "#d28e05",
  "#ee7fac": "#e24d8b", "#008a17": "#0aac23", "#6a4ce2": "#9887ef", "#ec4647": "#eb6263",
  "#0e7490": "#22a3c4", "#a16207": "#c58a2a", "#475569": "#8492a8", "#94a3b8": "#6b7890",
};
export const OTHER_COLOR = { light: "#b6bdc8", dark: "#4a556b" };

export function isDark() {
  return document.documentElement.classList.contains("dark");
}

export function categoryColor(colors: Record<string, string>, name: string | null | undefined, dark = isDark()) {
  if (!name || name === "Other") return dark ? OTHER_COLOR.dark : OTHER_COLOR.light;
  const c = (colors[name] ?? "#94a3b8").toLowerCase();
  return dark ? DARK_STEPS[c] ?? c : c;
}

export function num(v: unknown): number {
  const n = Number(v);
  return Number.isFinite(n) ? n : 0;
}
