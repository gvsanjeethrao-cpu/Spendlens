import * as React from "react";
import { toast } from "sonner";
import { Database, Download, Moon, Plus, RefreshCcw, Sun, Trash2, Check, X, Pencil } from "lucide-react";
import { api } from "@/lib/api";
import { useApp, useAsync } from "@/lib/store";
import { PageHeader } from "@/components/Layout";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";

function Row({ title, desc, children }: { title: string; desc: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 py-3">
      <div><div className="text-sm font-medium">{title}</div><div className="text-xs text-muted">{desc}</div></div>
      <div className="flex gap-2">{children}</div>
    </div>
  );
}

export function SettingsPage() {
  const { categories, bump, theme, toggleTheme, health, version } = useApp();
  const s = useAsync(() => api.settings(), [version]);
  const [newCat, setNewCat] = React.useState({ name: "", color: "#64748b" });
  const [editing, setEditing] = React.useState<{ id: number; name: string; color: string } | null>(null);
  const [busy, setBusy] = React.useState<string | null>(null);
  const [currency, setCurrency] = React.useState("");

  React.useEffect(() => { if (s.data) setCurrency(s.data.default_currency); }, [s.data]);

  const run = async (key: string, fn: () => Promise<unknown>, ok: (r: never) => string) => {
    setBusy(key);
    try { const r = await fn(); toast.success(ok(r as never)); bump(); } catch (e) { toast.error((e as Error).message); } finally { setBusy(null); }
  };

  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader><div><CardTitle>Categories</CardTitle><CardDescription>Used by extraction, categorization, analytics and the assistant. Deleting moves receipts to Miscellaneous.</CardDescription></div></CardHeader>
          <CardContent>
            <div className="divide-y">
              {categories.map((c) => (
                <div key={c.id} className="flex items-center gap-3 py-2">
                  {editing?.id === c.id ? (
                    <>
                      <input type="color" value={editing.color} onChange={(e) => setEditing({ ...editing, color: e.target.value })} className="size-7 cursor-pointer rounded border bg-transparent" aria-label="Color" />
                      <Input value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} className="h-8" />
                      <Button size="icon" variant="ghost" aria-label="Save" onClick={() => run("cat", () => api.updateCategory(c.id, editing.name, editing.color), () => "Category updated").then(() => setEditing(null))}><Check /></Button>
                      <Button size="icon" variant="ghost" aria-label="Cancel" onClick={() => setEditing(null)}><X /></Button>
                    </>
                  ) : (
                    <>
                      <span className="size-3 rounded-full" style={{ background: c.color }} />
                      <span className="flex-1 text-sm">{c.name}</span>
                      <span className="text-xs text-faint">{c.receipt_count} receipts</span>
                      <Button size="icon" variant="ghost" aria-label={`Edit ${c.name}`} onClick={() => setEditing({ id: c.id, name: c.name, color: c.color })}><Pencil /></Button>
                      <Button size="icon" variant="ghost" aria-label={`Delete ${c.name}`} onClick={() => confirm(`Delete category "${c.name}"?`) && run("cat", () => api.deleteCategory(c.id), () => "Category deleted")}><Trash2 /></Button>
                    </>
                  )}
                </div>
              ))}
            </div>
            <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (newCat.name.trim()) run("cat", () => api.addCategory(newCat.name, newCat.color), () => "Category added").then(() => setNewCat({ name: "", color: "#64748b" })); }}>
              <input type="color" value={newCat.color} onChange={(e) => setNewCat({ ...newCat, color: e.target.value })} className="size-9 cursor-pointer rounded border bg-transparent" aria-label="New category color" />
              <Input placeholder="New category name" value={newCat.name} onChange={(e) => setNewCat({ ...newCat, name: e.target.value })} />
              <Button type="submit" variant="outline"><Plus />Add</Button>
            </form>
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader><div><CardTitle>Preferences</CardTitle></div></CardHeader>
            <CardContent className="divide-y">
              <Row title="Default currency" desc="Used when a receipt shows no currency. Amounts are never converted or summed across currencies.">
                <Input value={currency} maxLength={3} onChange={(e) => setCurrency(e.target.value.toUpperCase())} className="w-20" />
                <Button variant="outline" disabled={!s.data || currency === s.data.default_currency} onClick={() => run("cur", () => api.updateSettings({ default_currency: currency }), () => "Saved")}>Save</Button>
              </Row>
              <Row title="Appearance" desc="Light or dark theme.">
                <Button variant="outline" onClick={toggleTheme}>{theme === "dark" ? <><Sun />Light mode</> : <><Moon />Dark mode</>}</Button>
              </Row>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><div><CardTitle>Data management</CardTitle><CardDescription>SQLite holds all records; ChromaDB holds embeddings of confirmed receipts.</CardDescription></div><Database className="size-4 text-faint" /></CardHeader>
            <CardContent className="divide-y">
              <Row title="Export" desc="All receipts and line items as CSV.">
                <Button variant="outline" asChild><a href="/api/export/expenses.csv"><Download />Expenses</a></Button>
                <Button variant="outline" asChild><a href="/api/export/line_items.csv"><Download />Line items</a></Button>
              </Row>
              <Row title="Rebuild vector index" desc={`Re-embeds every confirmed receipt from SQLite. Currently ${health?.vector_chunks ?? "?"} chunks.`}>
                <Button variant="outline" disabled={busy === "idx"} onClick={() => run("idx", api.rebuildIndex, (r: { receipts: number; chunks: number }) => `Re-indexed ${r.receipts} receipts (${r.chunks} chunks)`)}><RefreshCcw className={busy === "idx" ? "animate-spin" : ""} />Rebuild</Button>
              </Row>
              <Row title="Demo data" desc="About 70 synthetic receipts, flagged is_demo and labeled 'demo' everywhere. Removable at any time.">
                {s.data?.has_demo_data ? (
                  <Button variant="outline" className="text-danger" disabled={busy === "demo"} onClick={() => confirm("Remove all demo receipts?") && run("demo", api.clearDemo, (r: { deleted: number }) => `Removed ${r.deleted} demo receipts`)}><Trash2 />Clear demo data</Button>
                ) : (
                  <Button variant="outline" disabled={busy === "demo"} onClick={() => run("demo", api.loadDemo, (r: { receipts: number }) => `Loaded ${r.receipts} demo receipts`)}>{busy === "demo" ? "Loading & embedding…" : "Load demo data"}</Button>
                )}
              </Row>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><div><CardTitle>System status</CardTitle></div></CardHeader>
            <CardContent className="grid grid-cols-2 gap-3 text-sm">
              {health ? ([
                ["OpenAI API key", health.openai_configured],
                ["Tesseract OCR", health.tesseract_available],
                ["TrOCR handwriting", health.trocr_enabled],
              ] as const).map(([k, ok]) => <div key={k} className="flex items-center justify-between rounded-lg bg-surface-2 px-3 py-2"><span className="text-muted">{k}</span><Badge variant={ok ? "success" : "warning"}>{ok ? "ready" : "unavailable"}</Badge></div>) : null}
              {health && <div className="flex items-center justify-between rounded-lg bg-surface-2 px-3 py-2"><span className="text-muted">Model</span><span className="text-xs">{health.model} · {health.reasoning_effort}</span></div>}
              {health && <div className="col-span-2 text-xs text-faint">Embeddings: {health.embedding_model} · server date {health.server_date}{health.tesseract_path ? ` · ${health.tesseract_path}` : ""}</div>}
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
