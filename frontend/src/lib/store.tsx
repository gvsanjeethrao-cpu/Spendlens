import * as React from "react";
import { api, type Category, type Health } from "./api";

type Filters = { start_date?: string; end_date?: string; category?: string; vendor?: string; currency?: string };

type AppState = {
  categories: Category[];
  colors: Record<string, string>;
  vendors: string[];
  currencies: string[];
  health: Health | null;
  refresh: () => Promise<void>;
  filters: Filters;
  setFilters: (f: Filters) => void;
  theme: "light" | "dark";
  toggleTheme: () => void;
  version: number;           // bump to make pages refetch after data changes
  bump: () => void;
  openReceipt: (id: number | null) => void;
  openReceiptId: number | null;
};

const Ctx = React.createContext<AppState | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [categories, setCategories] = React.useState<Category[]>([]);
  const [vendors, setVendors] = React.useState<string[]>([]);
  const [currencies, setCurrencies] = React.useState<string[]>([]);
  const [health, setHealth] = React.useState<Health | null>(null);
  const [filters, setFilters] = React.useState<Filters>({});
  const [version, setVersion] = React.useState(0);
  const [openReceiptId, openReceipt] = React.useState<number | null>(null);
  const [theme, setTheme] = React.useState<"light" | "dark">(document.documentElement.classList.contains("dark") ? "dark" : "light");

  const refresh = React.useCallback(async () => {
    const [f, h] = await Promise.allSettled([api.filters(), api.health()]);
    if (f.status === "fulfilled") {
      setCategories(f.value.categories);
      setVendors(f.value.vendors);
      setCurrencies(f.value.currencies);
    }
    if (h.status === "fulfilled") setHealth(h.value);
  }, []);

  React.useEffect(() => { refresh(); }, [refresh, version]);

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    document.documentElement.classList.toggle("dark", next === "dark");
    localStorage.setItem("theme", next);
    setTheme(next);
  };

  const colors = React.useMemo(() => Object.fromEntries(categories.map((c) => [c.name, c.color])), [categories]);

  return (
    <Ctx.Provider value={{ categories, colors, vendors, currencies, health, refresh, filters, setFilters, theme, toggleTheme,
      version, bump: () => setVersion((v) => v + 1), openReceipt, openReceiptId }}>
      {children}
    </Ctx.Provider>
  );
}

export function useApp() {
  const v = React.useContext(Ctx);
  if (!v) throw new Error("useApp outside AppProvider");
  return v;
}

/** Fetch helper with loading / error state that refetches when deps change. */
export function useAsync<T>(fn: () => Promise<T>, deps: React.DependencyList) {
  const [data, setData] = React.useState<T | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [loading, setLoading] = React.useState(true);
  const run = React.useCallback(() => {
    setLoading(true);
    fn().then((d) => { setData(d); setError(null); }).catch((e: Error) => setError(e.message)).finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  React.useEffect(() => { run(); }, [run]);
  return { data, error, loading, reload: run, setData };
}
