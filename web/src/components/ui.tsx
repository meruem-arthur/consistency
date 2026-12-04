"use client";
import { useState, useCallback, ReactNode } from "react";
import { X, CheckCircle2, AlertCircle } from "lucide-react";
export function Btn({ v, sm, className = "", ...p }: any) {
  return <button {...p} className={`btn ${v ? "btn-" + v : ""} ${sm ? "btn-sm" : ""} ${className}`} />;
}
const tone: any = { success: "bg-emerald-500/15 text-emerald-400", active: "bg-emerald-500/15 text-emerald-400", used: "bg-sky-500/15 text-sky-400", pending: "bg-amber-500/15 text-amber-400",
  failed: "bg-red-500/15 text-red-400", revoked: "bg-red-500/15 text-red-400", cancelled: "bg-red-500/15 text-red-400", timeout: "bg-red-500/15 text-red-400", provisioning_failed: "bg-red-500/15 text-red-400" };
export const Pill = ({ s }: { s: string }) => <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${tone[s] || "bg-slate-500/20 text-slate-300"}`}>{s.replace("_", " ")}</span>;
export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  return (<div className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4 backdrop-blur-sm" onClick={onClose}>
    <div className="dark animate-pop w-full max-w-md rounded-2xl border border-line bg-panel p-5 text-slate-100 shadow-2xl" onClick={(e) => e.stopPropagation()}>
      <div className="mb-3 flex items-center justify-between"><h3 className="text-lg font-bold">{title}</h3><button onClick={onClose} className="rounded-lg p-1 hover:bg-white/10"><X size={18} /></button></div>{children}</div></div>);
}
export function useToast(): [ReactNode, (m: string, bad?: boolean) => void] {
  const [t, set] = useState<{ m: string; bad?: boolean } | null>(null);
  const push = useCallback((m: string, bad?: boolean) => { set({ m, bad }); setTimeout(() => set(null), 3500); }, []);
  const node = t && (<div className={`animate-rise fixed bottom-5 right-5 z-[60] flex max-w-[90vw] items-center gap-2 rounded-xl px-4 py-3 text-sm font-medium shadow-2xl ${t.bad ? "bg-red-600" : "bg-emerald-600"} text-white`}>
    {t.bad ? <AlertCircle size={18} /> : <CheckCircle2 size={18} />}{t.m}</div>);
  return [node, push];
}
