"use client";
import { useEffect, useState } from "react";
import {
  Wifi,
  Smartphone,
  Ticket,
  Copy,
  Check,
  ShieldCheck,
  Loader2,
  Clock,
  Zap,
  Search,
} from "lucide-react";
import { api, money, dur } from "@/lib/api";
import { Btn } from "@/components/ui";

const NETS = [
  { id: "", label: "Auto" },
  { id: "mtn", label: "MTN", c: "bg-yellow-400 text-black" },
  { id: "vod", label: "Telecel", c: "bg-red-600 text-white" },
  { id: "atl", label: "AT", c: "bg-blue-600 text-white" },
];
const Note = ({ k, children }: any) => (
  <div
    className={`animate-rise my-2 rounded-xl px-4 py-3 text-sm ${k === "err" ? "bg-red-50 text-red-700" : k === "ok" ? "bg-emerald-50 text-emerald-700" : "bg-blue-50 text-blue-800"}`}
  >
    {children}
  </div>
);

function Voucher({ code, note }: { code: string; note?: any }) {
  const [ok, setOk] = useState(false);
  return (
    <div className="animate-pop">
      <div className="my-3 rounded-2xl bg-gradient-to-br from-navy to-cyan-700 p-5 text-center font-mono text-3xl font-extrabold tracking-widest text-white shadow-lg shadow-cyan-900/30">
        {code}
      </div>
      <Btn
        sm
        onClick={() => {
          navigator.clipboard.writeText(code);
          setOk(true);
        }}
      >
        {ok ? (
          <>
            <Check size={16} />
            Copied
          </>
        ) : (
          <>
            <Copy size={16} />
            Copy code
          </>
        )}
      </Btn>
      {note}
    </div>
  );
}

export default function Portal() {
  const [pk, setPk] = useState<any[] | null>(null),
    [err, setErr] = useState(false);
  const [sel, setSel] = useState<number | null>(null),
    [phone, setPhone] = useState(""),
    [net, setNet] = useState("");
  const [busy, setBusy] = useState(false),
    [pay, setPay] = useState<any>(null),
    [ref, setRef] = useState(""),
    [lookup, setLookup] = useState<any>(null);
  const [code, setCode] = useState(""),
    [rmsg, setRmsg] = useState<any>(null),
    [sandbox, setSandbox] = useState(false);
  const [simErr, setSimErr] = useState("");
  const chosen = pk?.find((p) => p.id === sel);

  useEffect(() => {
    api("/api/packages")
      .then(setPk)
      .catch(() => setErr(true));
  }, []);

  async function poll(r: string, n = 0) {
    try {
      const s = await api(`/api/payments/${r}`);
      if (s.status === "success" && s.voucher) {
        setPay({ done: s });
        setCode(s.voucher);
        return;
      }
      if (["failed", "cancelled"].includes(s.status)) {
        setPay({
          fail: `Payment ${s.status}. Nothing was issued. Please try again.`,
        });
        return;
      }
    } catch {}
    if (n < 60) setTimeout(() => poll(r, n + 1), 3000);
    else
      setPay({
        fail: "Payment timed out. If you were charged, paste your reference below.",
      });
  }
  async function simulate() {
    setSimErr("");
    try {
      await api(`/api/payments/sandbox/confirm/${pay.wait.reference}`, {
        method: "POST",
      });
      const s = await api(`/api/payments/${pay.wait.reference}`);
      if (s.status === "success" && s.voucher) {
        setPay({ done: s });
        setCode(s.voucher);
      } else setSimErr("Approved, but status is still: " + s.status);
    } catch (e: any) {
      setSimErr(e.message);
    }
  }
  async function buy() {
    if (!sel) return;
    setBusy(true);
    setPay(null);
    try {
      const p = await api("/api/payments/initiate", {
        method: "POST",
        body: JSON.stringify({ package_id: sel, phone, network: net || null }),
      });
      setRef(p.reference);
      setSandbox(p.sandbox);
      setPay({ wait: p });
      poll(p.reference);
    } catch (e: any) {
      setPay({
        fail: e.message.includes("check your details")
          ? "Enter a valid 10-digit number starting with 0."
          : e.message,
      });
    }
    setBusy(false);
  }
  async function otp(v: string) {
    try {
      const d = await api(`/api/payments/${ref}/otp`, {
        method: "POST",
        body: JSON.stringify({ otp: v }),
      });
      setPay({ wait: { ...pay.wait, message: d.message, state: d.state } });
    } catch (e: any) {
      setPay({ fail: e.message });
    }
  }
  async function check() {
    try {
      const s = await api(`/api/payments/${ref.trim()}`);
      setLookup(s.voucher ? { s } : { msg: "Payment status: " + s.status });
      if (s.voucher) setCode(s.voucher);
    } catch {
      setLookup({ msg: "Reference not found." });
    }
  }
  async function redeem() {
    try {
      const d = await api("/api/vouchers/redeem", {
        method: "POST",
        body: JSON.stringify({ code }),
      });
      setRmsg({
        ok: `${d.package} active until ${new Date(d.expires_at + "Z").toLocaleString()}.`,
        sim: d.simulated,
      });
    } catch (e: any) {
      setRmsg({ err: e.message });
    }
  }

  return (
    <>
      <header className="relative overflow-hidden bg-gradient-to-br from-navy via-navy2 to-cyan-800 px-4 pb-20 pt-10 text-center text-white">
        <div className="pointer-events-none absolute -left-10 top-0 h-56 w-56 rounded-full bg-aqua/20 blur-3xl" />
        <div className="pointer-events-none absolute -right-10 bottom-0 h-56 w-56 rounded-full bg-brand/30 blur-3xl" />
        <div className="relative mx-auto mb-3 grid h-20 w-20 place-items-center rounded-3xl bg-white/10 shadow-xl ring-1 ring-white/25 backdrop-blur">
          <Wifi size={42} className="text-cyan-200" />
        </div>
        <h1 className="relative text-3xl font-black tracking-[.2em]">
          CONSISTENCY
        </h1>
        <p className="relative mt-1 text-cyan-200">
          Reliable Internet. Seamless Connection.
        </p>
      </header>
      <main className="relative z-10 mx-auto -mt-12 max-w-xl space-y-4 px-4 pb-32">
        <section className="rounded-3xl bg-white p-5 shadow-xl shadow-slate-900/10">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Ticket size={20} className="text-brand" />I have a code
          </h2>
          <p className="mb-3 text-sm text-slate-500">
            Enter your voucher code to connect
          </p>
          <div className="flex gap-2">
            <input
              className="field font-mono uppercase"
              placeholder="CONS-XXXX-XXXX"
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
            <Btn v="cyan" onClick={redeem}>
              Connect
            </Btn>
          </div>
          {rmsg?.ok && (
            <Note k="ok">
              {rmsg.ok}{" "}
              {rmsg.sim && (
                <b className="ml-1 rounded bg-amber-100 px-1.5 text-xs text-amber-700">
                  SIMULATED router
                </b>
              )}
            </Note>
          )}
          {rmsg?.err && <Note k="err">{rmsg.err}</Note>}
        </section>

        <section className="rounded-3xl bg-white p-5 shadow-xl shadow-slate-900/10">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Zap size={20} className="text-brand" />
            Choose a package
          </h2>
          <p className="mb-3 text-sm text-slate-500">
            Select a plan to get online
          </p>
          {err && (
            <Note k="err">
              Couldn&apos;t load packages. Check your connection and refresh.
            </Note>
          )}
          {!pk && !err && (
            <div className="grid grid-cols-2 gap-3">
              {[1, 2, 3, 4].map((i) => (
                <div
                  key={i}
                  className="h-28 animate-pulse rounded-2xl bg-slate-100"
                />
              ))}
            </div>
          )}
          {pk?.length === 0 && <Note>No packages available right now.</Note>}
          <div className="grid grid-cols-2 gap-3">
            {pk?.map((p) => (
              <button
                key={p.id}
                onClick={() => setSel(p.id)}
                className={`group relative rounded-2xl border-2 p-4 text-left transition duration-200 hover:-translate-y-1 hover:border-aqua hover:shadow-lg hover:shadow-cyan-500/20 ${sel === p.id ? "border-brand bg-gradient-to-b from-blue-50 to-white shadow-lg shadow-blue-500/20" : "border-slate-200 bg-white"}`}
              >
                <span
                  className={`absolute right-3 top-3 grid h-5 w-5 place-items-center rounded-full border-2 transition ${sel === p.id ? "border-brand bg-brand" : "border-slate-300"}`}
                >
                  {sel === p.id && <Check size={12} className="text-white" />}
                </span>
                <div className="pr-6 text-[15px] font-semibold leading-tight">
                  {p.name}
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5 text-xs text-slate-600">
                  <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5">
                    <Clock size={11} />
                    {dur(p.duration_minutes)}
                  </span>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5">
                    {p.max_devices} device
                  </span>
                </div>
                <div className="mt-3 text-2xl font-black text-navy2">
                  {money(p.price)}
                </div>
              </button>
            ))}
          </div>
        </section>

        <section className="rounded-3xl bg-white p-5 shadow-xl shadow-slate-900/10">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Smartphone size={20} className="text-brand" />
            Pay with Mobile Money
          </h2>
          <p className="mb-3 text-sm text-slate-500">
            You&apos;ll get an approval prompt on your phone
          </p>
          <div className="mb-3 grid grid-cols-4 gap-2">
            {NETS.map((n) => (
              <button
                key={n.id}
                onClick={() => setNet(n.id)}
                className={`rounded-xl py-2 text-sm font-bold transition hover:-translate-y-0.5 ${net === n.id ? (n.c || "bg-navy text-white") + " ring-2 ring-offset-2 ring-brand" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`}
              >
                {n.label}
              </button>
            ))}
          </div>
          <input
            className="field"
            inputMode="numeric"
            maxLength={10}
            placeholder="Mobile Money number e.g. 0241234567"
            value={phone}
            onChange={(e) => setPhone(e.target.value.replace(/\D/g, ""))}
          />
          {pay?.fail && <Note k="err">{pay.fail}</Note>}
          {pay?.wait && (
            <div className="animate-rise mt-3 rounded-2xl bg-blue-50 p-4 text-sm text-blue-900">
              <div className="flex items-center gap-2 font-semibold">
                <Loader2 className="animate-spin" size={18} />
                Waiting for approval
              </div>
              <p className="mt-1">{pay.wait.message}</p>
              <p className="mt-1 text-xs text-blue-700">
                Ref: {pay.wait.reference}
              </p>
              {pay.wait.state === "send_otp" && <OtpBox onSubmit={otp} />}
              {sandbox && (
                <div className="mt-3 flex items-center gap-2">
                  <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-bold text-amber-700">
                    SANDBOX
                  </span>
                  <Btn v="cyan" sm onClick={simulate}>
                    Simulate approval
                  </Btn>
                </div>
              )}
              {sandbox && simErr && (
                <p className="mt-2 text-xs text-red-600">{simErr}</p>
              )}
            </div>
          )}
          {pay?.done && (
            <div className="mt-3">
              <Note k="ok">Payment confirmed. Your voucher is ready.</Note>
              <Voucher
                code={pay.done.voucher}
                note={
                  pay.done.voucher_status === "provisioning_failed" && (
                    <Note k="err">
                      Your payment is safe, but router setup failed. Contact
                      support.
                    </Note>
                  )
                }
              />
            </div>
          )}
        </section>

        <section className="rounded-3xl bg-white p-5 shadow-xl shadow-slate-900/10">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Search size={20} className="text-brand" />
            Already paid?
          </h2>
          <p className="mb-3 text-sm text-slate-500">
            Paste your payment reference to get your voucher
          </p>
          <div className="flex gap-2">
            <input
              className="field font-mono"
              placeholder="CNS-XXXXXXXXXXXXXXXX"
              value={ref}
              onChange={(e) => setRef(e.target.value)}
            />
            <Btn v="ghost" onClick={check}>
              Check
            </Btn>
          </div>
          {lookup?.msg && <Note>{lookup.msg}</Note>}
          {lookup?.s && <Voucher code={lookup.s.voucher} />}
        </section>
        <p className="flex items-center justify-center gap-2 pt-2 text-xs text-slate-500">
          <ShieldCheck size={14} />
          Secure Mobile Money payments. Vouchers are issued only after verified
          payment.
        </p>
      </main>
      <div
        className={`fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white/90 p-3 backdrop-blur-lg transition duration-300 ${chosen ? "translate-y-0" : "translate-y-full"}`}
      >
        <div className="mx-auto flex max-w-xl items-center justify-between gap-3">
          <div>
            <div className="font-bold">{chosen?.name}</div>
            <div className="text-sm text-slate-500">
              {chosen &&
                `${money(chosen.price)} · ${dur(chosen.duration_minutes)}`}
            </div>
          </div>
          <Btn onClick={buy} disabled={busy || phone.length !== 10}>
            {busy ? (
              <Loader2 className="animate-spin" size={18} />
            ) : (
              "Pay now →"
            )}
          </Btn>
        </div>
      </div>
    </>
  );
}
function OtpBox({ onSubmit }: { onSubmit: (v: string) => void }) {
  const [v, setV] = useState("");
  return (
    <div className="mt-3 flex gap-2">
      <input
        className="field"
        placeholder="Enter OTP"
        value={v}
        onChange={(e) => setV(e.target.value)}
      />
      <Btn sm onClick={() => onSubmit(v)}>
        Submit
      </Btn>
    </div>
  );
}
