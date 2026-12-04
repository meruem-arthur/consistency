"use client";
import { useEffect, useState, useCallback } from "react";
import { LayoutDashboard, Package, Ticket, Receipt, Users, Router as RouterIcon, LogOut, Menu, Eye, EyeOff, Lock, Mail, Plus, Search, Copy, Wifi, TrendingUp, CreditCard, CheckCircle2, Clock } from "lucide-react";
import { api, money, dur, when } from "@/lib/api";
import { Btn, Pill, Modal, useToast } from "@/components/ui";

const NAV = [["Dashboard", LayoutDashboard], ["Packages", Package], ["Vouchers", Ticket], ["Transactions", Receipt], ["Customers", Users], ["Routers", RouterIcon]] as const;
const Panel = ({ title, right, children }: any) => <section className="animate-rise rounded-2xl border border-line bg-panel p-4"><div className="mb-3 flex items-center justify-between gap-2"><h2 className="font-bold">{title}</h2>{right}</div>{children}</section>;
const Empty = ({ t }: { t: string }) => <div className="py-10 text-center text-slate-500">{t}</div>;
const Table = ({ head, children }: any) => <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-slate-400">{head.map((h: string) => <th key={h} className="px-2 py-2 font-medium">{h}</th>)}</tr></thead><tbody className="[&_td]:border-t [&_td]:border-line [&_td]:px-2 [&_td]:py-2.5 [&_tr:hover]:bg-aqua/5">{children}</tbody></table></div>;

function Login({ onToken }: { onToken: (t: string) => void }) {
  const [em, setEm] = useState(""), [pw, setPw] = useState(""), [show, setShow] = useState(false), [err, setErr] = useState(""), [busy, setBusy] = useState(false);
  async function go(e: any) {
    e.preventDefault(); setBusy(true); setErr("");
    try { const r = await api("/api/admin/login", { method: "POST", body: JSON.stringify({ email: em, password: pw }) }); sessionStorage.setItem("t", r.token); onToken(r.token); }
    catch (x: any) { setErr(x.message.includes("check your details") ? "Invalid email or password." : x.message); }
    setBusy(false);
  }
  return (<div className="grid min-h-screen place-items-center bg-[radial-gradient(ellipse_at_top,#0d2a5c,#070d1c_60%)] p-4">
    <form onSubmit={go} className="animate-pop w-full max-w-sm rounded-3xl border border-line bg-panel/90 p-7 shadow-2xl backdrop-blur">
      <div className="mx-auto mb-4 grid h-14 w-14 place-items-center rounded-2xl bg-gradient-to-br from-brand to-aqua shadow-lg shadow-cyan-500/30"><Wifi className="text-white" /></div>
      <h1 className="text-center text-xl font-black tracking-[.15em]">CONSISTENCY</h1><p className="mb-5 text-center text-sm text-slate-400">Admin sign in</p>
      <label className="relative mb-3 block"><Mail size={18} className="absolute left-3 top-3.5 text-slate-500" /><input className="field pl-10" type="email" placeholder="Email" autoComplete="username" value={em} onChange={(e) => setEm(e.target.value)} required /></label>
      <label className="relative mb-3 block"><Lock size={18} className="absolute left-3 top-3.5 text-slate-500" />
        <input className="field px-10" type={show ? "text" : "password"} placeholder="Password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} required />
        <button type="button" aria-label={show ? "Hide password" : "Show password"} onClick={() => setShow(!show)} className="absolute right-2 top-2 rounded-lg p-1.5 text-slate-400 transition hover:bg-white/10 hover:text-aqua">{show ? <EyeOff size={20} /> : <Eye size={20} />}</button></label>
      {err && <div className="mb-3 rounded-xl bg-red-500/15 px-3 py-2 text-sm text-red-400">{err}</div>}
      <Btn className="w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Btn></form></div>);
}

function Bars({ data }: { data: { day: string; revenue: number }[] }) {
  const mx = Math.max(...data.map((d) => d.revenue), 1), w = 100 / data.length;
  return (<div className="flex h-48 items-end gap-1.5 pt-4">{data.map((d, i) => (
    <div key={i} className="group relative flex h-full flex-1 flex-col justify-end" style={{ minWidth: 0 }}>
      <div className="pointer-events-none absolute -top-1 left-1/2 z-10 -translate-x-1/2 -translate-y-full whitespace-nowrap rounded-md bg-black/80 px-2 py-1 text-xs opacity-0 transition group-hover:opacity-100">{money(d.revenue)}</div>
      <div className="w-full rounded-t-lg bg-gradient-to-t from-brand to-aqua shadow-[0_0_14px_rgba(34,211,238,.25)] transition group-hover:brightness-125" style={{ height: Math.max((d.revenue / mx) * 100, 2) + "%" }} />
      {data.length <= 14 && <div className="mt-1 text-center text-[11px] text-slate-400">{d.day}</div>}</div>))}</div>);
}
const Stat = ({ icon: I, label, value, tone }: any) => <div className="animate-rise rounded-2xl border border-line bg-panel p-4 transition duration-200 hover:-translate-y-1 hover:border-aqua/50 hover:shadow-lg hover:shadow-cyan-500/10"><div className={`mb-2 grid h-9 w-9 place-items-center rounded-xl ${tone}`}><I size={18} /></div><div className="text-sm text-slate-400">{label}</div><div className="text-2xl font-extrabold">{value}</div></div>;

function Dashboard({ T }: any) {
  const [o, setO] = useState<any>(null), [a, setA] = useState<any>(null), [days, setDays] = useState(7);
  useEffect(() => { api("/api/admin/overview", { token: T }).then(setO); }, [T]);
  useEffect(() => { api(`/api/admin/analytics?days=${days}`, { token: T }).then(setA); }, [T, days]);
  if (!o || !a) return <Empty t="Loading…" />;
  return (<div className="space-y-4">
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <Stat icon={TrendingUp} label="Total revenue" value={money(o.revenue)} tone="bg-emerald-500/15 text-emerald-400" /><Stat icon={CreditCard} label="Today" value={money(a.today)} tone="bg-sky-500/15 text-sky-400" />
      <Stat icon={CheckCircle2} label="Paid / Pending" value={`${o.payments.success} / ${o.payments.pending}`} tone="bg-violet-500/15 text-violet-400" /><Stat icon={Ticket} label="Active vouchers" value={o.vouchers.active} tone="bg-amber-500/15 text-amber-400" /></div>
    <div className="grid gap-4 lg:grid-cols-3">
      <div className="lg:col-span-2"><Panel title="Earnings" right={<div className="flex gap-1">{[7, 30, 90].map((d) => <button key={d} onClick={() => setDays(d)} className={`rounded-lg px-3 py-1 text-xs font-semibold transition ${days === d ? "bg-brand text-white" : "bg-white/5 text-slate-400 hover:bg-white/10"}`}>{d}d</button>)}</div>}><Bars data={a.daily} /></Panel></div>
      <Panel title="Revenue by package">{a.by_package.length ? a.by_package.map((p: any) => <div key={p.name} className="flex justify-between border-b border-line py-2 last:border-0"><span>{p.name}</span><b>{money(p.revenue)}</b></div>) : <Empty t="No sales yet." />}</Panel></div>
    <div className="flex flex-wrap gap-2 text-xs"><span className="rounded-full bg-amber-500/15 px-3 py-1 text-amber-400">payments: {o.payment_mode}</span><span className="rounded-full bg-amber-500/15 px-3 py-1 text-amber-400">router: {o.router_mode}</span></div></div>);
}

function Packages({ T, toast }: any) {
  const [list, setList] = useState<any[] | null>(null), [ed, setEd] = useState<any>(null);
  const load = useCallback(() => api("/api/admin/packages", { token: T }).then(setList), [T]);
  useEffect(() => { load(); }, [load]);
  async function save(e: any) {
    e.preventDefault(); const n = (v: any) => (v === "" || v == null ? null : +v);
    const body = { name: ed.name, description: ed.description || "", price: +ed.price, duration_minutes: +ed.duration_minutes, down_kbps: n(ed.down_kbps), up_kbps: n(ed.up_kbps), max_devices: +ed.max_devices || 1, active: ed.active ?? true };
    try { await api(ed.id ? `/api/admin/packages/${ed.id}` : "/api/admin/packages", { method: ed.id ? "PUT" : "POST", token: T, body: JSON.stringify(body) }); toast("Package saved"); setEd(null); load(); } catch (x: any) { toast(x.message, true); }
  }
  const F = ({ k, label, type = "text", ...r }: any) => <label className="block text-sm text-slate-300">{label}<input className="field mt-1" type={type} value={ed[k] ?? ""} onChange={(e) => setEd({ ...ed, [k]: e.target.value })} {...r} /></label>;
  return (<><Panel title="Packages" right={<Btn sm onClick={() => setEd({ max_devices: 1, active: true })}><Plus size={16} />Add package</Btn>}>
    {!list ? <Empty t="Loading…" /> : <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{list.map((p) => (
      <div key={p.id} className={`rounded-xl border border-line bg-ink/60 p-4 transition hover:-translate-y-1 hover:border-aqua/50 ${p.active ? "" : "opacity-50"}`}>
        <div className="flex items-start justify-between"><b>{p.name}</b>{!p.active && <Pill s="off" />}</div>
        <div className="mt-1 text-2xl font-extrabold text-aqua">{money(p.price)}</div>
        <div className="text-sm text-slate-400">{dur(p.duration_minutes)} · {p.max_devices} device{p.max_devices > 1 ? "s" : ""}{p.down_kbps ? ` · ${p.down_kbps / 1000}Mbps` : ""}</div>
        <div className="mt-3 flex gap-2"><Btn sm onClick={() => setEd(p)}>Edit</Btn><Btn sm v="ghost" onClick={async () => { try { await api(`/api/admin/packages/${p.id}`, { method: "PUT", token: T, body: JSON.stringify({ ...p, active: !p.active }) }); load(); } catch (x: any) { toast(x.message, true); } }}>{p.active ? "Disable" : "Enable"}</Btn></div></div>))}</div>}</Panel>
    {ed && <Modal title={ed.id ? "Edit package" : "New package"} onClose={() => setEd(null)}><form onSubmit={save} className="space-y-3">
      <F k="name" label="Name" required /><F k="description" label="Description" /><div className="grid grid-cols-2 gap-3"><F k="price" label="Price (GH₵)" type="number" step="0.01" min="0.01" required /><F k="duration_minutes" label="Duration (minutes)" type="number" min="1" required /></div>
      <div className="grid grid-cols-3 gap-3"><F k="down_kbps" label="Down kbps" type="number" /><F k="up_kbps" label="Up kbps" type="number" /><F k="max_devices" label="Devices" type="number" min="1" /></div>
      <p className="text-xs text-slate-500">Speed and device limits are saved but only enforced once a real router is connected.</p><Btn className="w-full">Save</Btn></form></Modal>}</>);
}

function Vouchers({ T, toast }: any) {
  const [v, setV] = useState<any[] | null>(null), [pk, setPk] = useState<any[]>([]), [q, setQ] = useState(""), [st, setSt] = useState(""), [gp, setGp] = useState(""), [gn, setGn] = useState(1), [conf, setConf] = useState<any>(null);
  const load = useCallback(() => api(`/api/admin/vouchers?q=${encodeURIComponent(q)}${st ? "&status=" + st : ""}`, { token: T }).then(setV), [T, q, st]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { api("/api/admin/packages", { token: T }).then((p) => { setPk(p.filter((x: any) => x.active)); setGp(String(p.find((x: any) => x.active)?.id ?? "")); }); }, [T]);
  const act = async () => { try { await api(`/api/admin/vouchers/${conf.v.id}/${conf.a}`, { method: "POST", token: T }); toast(`Voucher ${conf.a}d`); setConf(null); load(); } catch (x: any) { toast(x.message, true); } };
  return (<div className="space-y-4">
    <Panel title="Generate vouchers"><div className="flex flex-wrap gap-2"><select className="field !w-auto flex-1" value={gp} onChange={(e) => setGp(e.target.value)}>{pk.map((p) => <option key={p.id} value={p.id}>{p.name} ({money(p.price)})</option>)}</select>
      <input className="field !w-24" type="number" min={1} max={100} value={gn} onChange={(e) => setGn(+e.target.value)} />
      <Btn v="cyan" onClick={async () => { try { await api("/api/admin/vouchers/generate", { method: "POST", token: T, body: JSON.stringify({ package_id: +gp, count: gn }) }); toast(`${gn} voucher(s) generated`); load(); } catch (x: any) { toast(x.message, true); } }}>Generate</Btn></div></Panel>
    <Panel title="Vouchers" right={<div className="flex gap-1 overflow-x-auto">{["", "active", "used", "revoked", "disabled", "provisioning_failed"].map((s) => <button key={s} onClick={() => setSt(s)} className={`whitespace-nowrap rounded-lg px-2.5 py-1 text-xs font-semibold ${st === s ? "bg-brand text-white" : "bg-white/5 text-slate-400 hover:bg-white/10"}`}>{s ? s.replace("_", " ") : "all"}</button>)}</div>}>
      <div className="relative mb-3"><Search size={16} className="absolute left-3 top-3.5 text-slate-500" /><input className="field pl-9" placeholder="Search code or phone" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      {!v ? <Empty t="Loading…" /> : v.length === 0 ? <Empty t="No vouchers found." /> : <Table head={["Code", "Status", "Phone", "Created", ""]}>{v.map((x) => (<tr key={x.id}>
        <td><button className="inline-flex items-center gap-1.5 font-mono font-bold hover:text-aqua" onClick={() => { navigator.clipboard.writeText(x.code); toast("Copied " + x.code); }}>{x.code}<Copy size={13} /></button></td>
        <td><Pill s={x.status} />{x.provisioned_simulated && <span className="ml-1 rounded bg-amber-500/15 px-1.5 text-xs text-amber-400">sim</span>}</td><td>{x.phone || "-"}</td><td className="text-slate-400">{when(x.created_at)}</td>
        <td className="whitespace-nowrap"><Btn sm v="red" onClick={() => setConf({ v: x, a: "revoke" })}>Revoke</Btn> <Btn sm v="ghost" onClick={() => setConf({ v: x, a: "disable" })}>Disable</Btn></td></tr>))}</Table>}</Panel>
    {conf && <Modal title={`${conf.a === "revoke" ? "Revoke" : "Disable"} voucher?`} onClose={() => setConf(null)}><p className="mb-4 text-slate-300"><b className="font-mono">{conf.v.code}</b> will stop working immediately.</p><div className="flex gap-2"><Btn v="red" onClick={act}>Yes, {conf.a}</Btn><Btn v="ghost" onClick={() => setConf(null)}>Cancel</Btn></div></Modal>}</div>);
}

function Simple({ T, path, cols, row, empty }: any) {
  const [d, setD] = useState<any[] | null>(null), [q, setQ] = useState("");
  useEffect(() => { api(path, { token: T }).then(setD); }, [T, path]);
  const rows = d?.filter((r) => JSON.stringify(r).toLowerCase().includes(q.toLowerCase()));
  return <Panel title="" right={null}><div className="relative mb-3"><Search size={16} className="absolute left-3 top-3.5 text-slate-500" /><input className="field pl-9" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} /></div>
    {!rows ? <Empty t="Loading…" /> : rows.length === 0 ? <Empty t={empty} /> : <Table head={cols}>{rows.map(row)}</Table>}</Panel>;
}

function Routers({ T, toast }: any) {
  const [r, setR] = useState<any[] | null>(null), [n, setN] = useState(""), [h, setH] = useState(""), [res, setRes] = useState<any>({});
  const load = useCallback(() => api("/api/admin/routers", { token: T }).then(setR), [T]);
  useEffect(() => { load(); }, [load]);
  return (<div className="space-y-4"><Panel title="Routers">{!r ? <Empty t="Loading…" /> : r.length === 0 ? <Empty t="No routers registered." /> : <div className="grid gap-3 sm:grid-cols-2">{r.map((x) => (
    <div key={x.id} className="rounded-xl border border-line bg-ink/60 p-4"><div className="flex justify-between"><b>{x.name}</b><Pill s={x.mode === "simulator" ? "pending" : "active"} /></div><div className="text-sm text-slate-400">{x.host || "no host"} · {x.mode}</div>
      <Btn sm className="mt-3" onClick={async () => setRes({ ...res, [x.id]: await api(`/api/admin/routers/${x.id}/test`, { method: "POST", token: T }) })}>Test connection</Btn>
      {res[x.id] && <div className={`mt-2 rounded-lg px-3 py-2 text-sm ${res[x.id].ok ? "bg-emerald-500/15 text-emerald-400" : "bg-red-500/15 text-red-400"}`}>{res[x.id].ok ? "Reachable" : "Failed: " + res[x.id].error}{res[x.id].simulated && " (SIMULATED: no real router contacted)"}</div>}</div>))}</div>}</Panel>
    <Panel title="Add router"><div className="flex flex-wrap gap-2"><input className="field !w-auto flex-1" placeholder="Name" value={n} onChange={(e) => setN(e.target.value)} /><input className="field !w-auto flex-1" placeholder="Host / IP" value={h} onChange={(e) => setH(e.target.value)} />
      <Btn v="cyan" onClick={async () => { try { await api("/api/admin/routers", { method: "POST", token: T, body: JSON.stringify({ name: n, host: h }) }); setN(""); setH(""); toast("Router added"); load(); } catch (x: any) { toast(x.message, true); } }}>Add</Btn></div></Panel></div>);
}

export default function Admin() {
  const [T, setT] = useState<string | null>(null), [ready, setReady] = useState(false), [v, setV] = useState("Dashboard"), [open, setOpen] = useState(false);
  const [toastNode, toast] = useToast();
  useEffect(() => { setT(sessionStorage.getItem("t")); setReady(true); }, []);
  if (!ready) return null;
  if (!T) return <div className="dark min-h-screen bg-ink text-slate-100"><Login onToken={setT} /></div>;
  const view = v === "Dashboard" ? <Dashboard T={T} /> : v === "Packages" ? <Packages T={T} toast={toast} /> : v === "Vouchers" ? <Vouchers T={T} toast={toast} /> : v === "Routers" ? <Routers T={T} toast={toast} /> :
    v === "Transactions" ? <Simple T={T} path="/api/admin/payments" cols={["Reference", "Phone", "Package", "Amount", "Provider", "Status", "Time"]} empty="No transactions yet." row={(x: any) => <tr key={x.reference}><td className="font-mono text-xs">{x.reference}</td><td>{x.phone}</td><td>{x.package}</td><td>{money(x.amount)}</td><td>{x.provider}</td><td><Pill s={x.status} /></td><td className="text-slate-400">{when(x.created_at)}</td></tr>} /> :
    <Simple T={T} path="/api/admin/customers" cols={["Phone", "Purchases", "Total spent", "Joined"]} empty="No customers yet." row={(x: any) => <tr key={x.phone}><td>{x.phone}</td><td>{x.purchases}</td><td>{money(x.spent)}</td><td className="text-slate-400">{new Date(x.joined + "Z").toLocaleDateString()}</td></tr>} />;
  return (<div className="dark flex min-h-screen bg-ink text-slate-100">
    <aside className={`fixed inset-y-0 left-0 z-40 w-60 border-r border-line bg-[#0a1329] p-3 transition-transform lg:sticky lg:top-0 lg:h-screen lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
      <div className="mb-5 flex items-center gap-2 px-2 pt-2 font-black tracking-widest"><span className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-brand to-aqua"><Wifi size={16} /></span>CONSISTENCY</div>
      {NAV.map(([n, I]) => <button key={n} onClick={() => { setV(n); setOpen(false); }} className={`mb-1 flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-[15px] transition hover:translate-x-1 ${v === n ? "bg-gradient-to-r from-brand/40 to-aqua/10 text-white shadow-[inset_3px_0_0_#22d3ee]" : "text-slate-400 hover:bg-aqua/10 hover:text-white"}`}><I size={18} />{n}</button>)}
      <button onClick={() => { sessionStorage.removeItem("t"); setT(null); }} className="mt-6 flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-slate-400 hover:bg-red-500/10 hover:text-red-400"><LogOut size={18} />Logout</button></aside>
    {open && <div className="fixed inset-0 z-30 bg-black/50 lg:hidden" onClick={() => setOpen(false)} />}
    <main className="min-w-0 flex-1 p-4 lg:p-6"><div className="mb-4 flex items-center gap-3"><button className="rounded-lg bg-white/5 p-2 lg:hidden" onClick={() => setOpen(true)}><Menu size={20} /></button><h1 className="text-2xl font-bold">{v}</h1></div>{view}</main>{toastNode}</div>);
}
