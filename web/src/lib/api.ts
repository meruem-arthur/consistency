export const API = process.env.NEXT_PUBLIC_API_URL ?? "";
export async function api<T = any>(path: string, opts: RequestInit & { token?: string | null } = {}): Promise<T> {
  const { token, ...init } = opts;
  const headers: Record<string, string> = { "Content-Type": "application/json", ...(init.headers as any) };
  if (token) headers.Authorization = "Bearer " + token;
  let r: Response;
  try { r = await fetch(API + path, { ...init, headers }); } catch { throw new Error("Can't reach the server. Check your connection."); }
  const d = await r.json().catch(() => ({}));
  if (r.status === 401 && token) { sessionStorage.removeItem("t"); location.reload(); }
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Please check your details and try again.");
  return d;
}
export const money = (n: number) => "GH₵" + Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 2 });
export const dur = (m: number) => m >= 1440 ? `${m / 1440} ${m === 1440 ? "day" : "days"}` : m >= 60 ? `${m / 60} ${m === 60 ? "hour" : "hours"}` : `${m} min`;
export const when = (s: string) => new Date(s + "Z").toLocaleString();
