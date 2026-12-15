import * as React from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { BarChart3, Bot, ChevronsLeft, FlaskConical, LayoutDashboard, Menu, Moon, Receipt, Settings, Sun, Upload, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { useApp } from "@/lib/store";
import { ReceiptDrawer } from "./ReceiptDrawer";

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/upload", label: "Upload Receipts", icon: Upload },
  { to: "/expenses", label: "All Expenses", icon: Receipt },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/assistant", label: "AI Assistant", icon: Bot },
  { to: "/evaluation", label: "AI Evaluation", icon: FlaskConical },
  { to: "/settings", label: "Settings", icon: Settings },
];

function Logo({ collapsed }: { collapsed: boolean }) {
  return (
    <div className="flex items-center gap-2.5 px-1">
      <div className="grid size-8 shrink-0 place-items-center rounded-lg bg-slate-900 dark:bg-emerald-500/10">
        <svg viewBox="0 0 32 32" className="size-5"><circle cx="14" cy="14" r="6.5" fill="none" stroke="#10b981" strokeWidth="3" /><path d="M19 19l6 6" stroke="#14b8a6" strokeWidth="3" strokeLinecap="round" /></svg>
      </div>
      {!collapsed && <div className="leading-tight"><div className="text-sm font-semibold tracking-tight">SpendLens <span className="text-primary">AI</span></div><div className="text-[11px] text-faint">Expense intelligence</div></div>}
    </div>
  );
}

function NavItems({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  return (
    <nav className="mt-6 flex flex-col gap-0.5">
      {NAV.map(({ to, label, icon: Icon }) => (
        <NavLink key={to} to={to} end={to === "/"} onClick={onNavigate} title={collapsed ? label : undefined}
          className={({ isActive }) => cn("group flex items-center gap-3 rounded-lg px-2.5 py-2 text-sm transition-colors",
            isActive ? "bg-primary-soft text-primary font-medium" : "text-muted hover:bg-surface-2 hover:text-fg", collapsed && "justify-center px-0")}>
          <Icon className="size-[18px] shrink-0" />
          {!collapsed && <span>{label}</span>}
        </NavLink>
      ))}
    </nav>
  );
}

function StatusDot() {
  const { health } = useApp();
  if (!health) return null;
  const ok = health.openai_configured;
  return (
    <div className="hidden items-center gap-2 rounded-full border px-2.5 py-1 text-[11px] text-muted md:flex" title={`Model ${health.model} · OCR ${health.tesseract_available ? "Tesseract on" : "Tesseract off"}`}>
      <span className={cn("size-1.5 rounded-full", ok ? "bg-emerald-500" : "bg-red-500")} />
      {ok ? health.model : "API key missing"}
      {!health.tesseract_available && <span className="text-warning">· Tesseract not installed</span>}
    </div>
  );
}

export function Layout() {
  const [collapsed, setCollapsed] = React.useState(localStorage.getItem("sidebar") === "collapsed");
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const { theme, toggleTheme } = useApp();
  const location = useLocation();

  const toggle = () => {
    localStorage.setItem("sidebar", collapsed ? "open" : "collapsed");
    setCollapsed(!collapsed);
  };

  return (
    <div className="flex h-full">
      <aside className={cn("sticky top-0 hidden h-screen shrink-0 flex-col border-r bg-surface px-3 py-4 transition-[width] duration-200 lg:flex", collapsed ? "w-[68px]" : "w-60")}>
        <Logo collapsed={collapsed} />
        <NavItems collapsed={collapsed} />
        <button onClick={toggle} className="mt-auto flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-faint hover:bg-surface-2 hover:text-fg" aria-label="Collapse sidebar">
          <ChevronsLeft className={cn("size-4 transition-transform", collapsed && "rotate-180")} />{!collapsed && "Collapse"}
        </button>
      </aside>

      <AnimatePresence>
        {mobileOpen && (
          <>
            <motion.div className="fixed inset-0 z-40 bg-slate-950/40 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setMobileOpen(false)} />
            <motion.aside className="fixed inset-y-0 left-0 z-50 w-64 border-r bg-surface px-3 py-4 lg:hidden" initial={{ x: -280 }} animate={{ x: 0 }} exit={{ x: -280 }} transition={{ type: "spring", damping: 30, stiffness: 300 }}>
              <div className="flex items-center justify-between"><Logo collapsed={false} /><button onClick={() => setMobileOpen(false)} className="p-1 text-muted" aria-label="Close menu"><X className="size-4" /></button></div>
              <NavItems collapsed={false} onNavigate={() => setMobileOpen(false)} />
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b bg-background/85 px-4 backdrop-blur md:px-6">
          <button className="rounded-md p-1.5 text-muted hover:bg-surface-2 lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu className="size-5" /></button>
          <div className="text-sm font-medium text-muted">{NAV.find((n) => (n.to === "/" ? location.pathname === "/" : location.pathname.startsWith(n.to)))?.label ?? "Review receipt"}</div>
          <div className="ml-auto flex items-center gap-2">
            <StatusDot />
            <button onClick={toggleTheme} className="rounded-lg p-2 text-muted hover:bg-surface-2 hover:text-fg" aria-label="Toggle theme">
              {theme === "dark" ? <Sun className="size-4" /> : <Moon className="size-4" />}
            </button>
          </div>
        </header>
        <main className="flex-1">
          <motion.div key={location.pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.18 }} className="mx-auto w-full max-w-[1400px] px-4 py-6 md:px-6">
            <Outlet />
          </motion.div>
        </main>
      </div>
      <ReceiptDrawer />
    </div>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function EmptyState({ icon: Icon, title, description, action }: { icon: React.ElementType; title: string; description: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed bg-surface px-6 py-14 text-center">
      <div className="grid size-11 place-items-center rounded-full bg-primary-soft text-primary"><Icon className="size-5" /></div>
      <h3 className="mt-4 text-sm font-semibold">{title}</h3>
      <div className="mt-1 max-w-md text-sm text-muted">{description}</div>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}
