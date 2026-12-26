export type Profile = { diet: string; allergens: string[]; city: string; address: string; default_budget: number | null };
export type Dish = { dish_id: string; name: string; price: number; veg_type: string; jain_friendly: boolean; spice_level: number; allergens: string[]; rating: number; eta_minutes: number };
export type Restaurant = { restaurant_id: string; name: string; cuisine: string; rating: number; eta_minutes: number; dishes: Dish[] };
export type Menu = { restaurant_id: string; name: string; is_open: boolean; dishes: Dish[]; hidden_for_safety: number };
export type Line = { dish_id: string; name: string; unit_price: number; quantity: number; line_total?: number; problem?: string | null };
export type Cart = { restaurant_name: string | null; items: Line[]; total: number; eta_minutes: number | null };
export type Preview = { confirmation_id: string; expires_at: string; restaurant_name: string; items: Line[]; total: number; address: string; eta_minutes: number; warnings: string[] };
export type Order = { order_id: string; status: string; items: Line[]; total: number; address: string; eta_minutes: number; timeline: { status: string; at: string }[] };
export type Chat = { reply: string; trace: { tool: string; outcome: string }[] };

export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number, public details?: any) { super(message); }
}
let token = "";
// sessionStorage keeps the session across a refresh, for this tab only.
export const setToken = (t: string) => { token = t; if (t) sessionStorage.setItem("tg-token", t); else sessionStorage.removeItem("tg-token"); };
export const restoreToken = () => (token = sessionStorage.getItem("tg-token") ?? "");
export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, { method, headers: { "Content-Type": "application/json", ...(token && { Authorization: `Bearer ${token}` }) }, body: body === undefined ? undefined : JSON.stringify(body) });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(data?.error?.code ?? "server_error", data?.error?.message ?? "Something went wrong.", res.status, data?.error?.details);
  return data as T;
}
