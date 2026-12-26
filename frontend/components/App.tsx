"use client";
import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, restoreToken, setToken, Cart, Chat, Dish, Menu, Order, Preview, Profile, Restaurant } from "@/lib/api";
import { getDishImage } from "@/lib/dish-image-map";

type Msg = { me?: boolean; text: string; trace?: Chat["trace"] };
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish", "fish"];
const CUISINES = ["South Indian", "North Indian", "Chinese", "Street Food", "Biryani", "Seafood", "Healthy", "Desserts"];
const rs = (n: number) => `₹${n.toLocaleString("en-IN")}`;
const Photo = ({ name }: { name: string }) => <div className="photo"><Image src={getDishImage(name)} alt={name} fill sizes="(max-width:640px) 45vw, 260px" /></div>;

export default function App() {
  const path = usePathname(), router = useRouter(), [, page = "home", id] = path.split("/").map((s) => s || undefined);
  const [user, setUser] = useState(""), [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null), [drawer, setDrawer] = useState(false);
  const [toast, setToast] = useState(""), [thread, setThread] = useState<Msg[]>([]), [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);

  const signOut = () => { setToken(""); setUser(""); setProfile(null); setCart(null); setThread([]); };
  async function run(task: () => Promise<unknown>) {
    setBusy(true);
    try { await task(); }
    catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
      setToast(e instanceof Error ? e.message : "Request failed");
    } finally { setBusy(false); }
  }
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(""), 4000); return () => clearTimeout(t); }, [toast]);
  const refreshCart = async () => setCart(await api<Cart>("/cart"));

  async function setQty(dish_id: string, quantity: number) {
    await run(async () => {
      const body = { dish_id, quantity };
      try { setCart(await api<Cart>("/cart/items", "PUT", body)); }
      catch (e) {
        if (!(e instanceof ApiError && e.code === "other_restaurant" && confirm(`${e.message} Replace your cart?`))) throw e;
        setCart(await api<Cart>("/cart/items", "PUT", { ...body, replace_cart: true }));
      }
    });
  }
  async function loadSession() {
    setUser((await api<{ id: string }>("/auth/me")).id);
    try { setProfile(await api<Profile>("/profile")); await refreshCart(); }
    catch (e) { if (!(e instanceof ApiError && e.code === "profile_required")) throw e; }
  }
  useEffect(() => { if (!restoreToken()) return setReady(true); run(loadSession).finally(() => setReady(true)); }, []);
  async function auth(form: FormData, register: boolean) {
    await run(async () => {
      const t = await api<{ access_token: string }>(`/auth/${register ? "register" : "login"}`, "POST", { email: form.get("email"), password: form.get("password") });
      setToken(t.access_token);
      await loadSession();
    });
  }
  const saveProfile = (p: Profile) => run(async () => { setProfile(await api<Profile>("/profile", "PUT", p)); await refreshCart(); setToast("Preferences saved"); });

  const toastEl = toast && <div className="toast" role="status">{toast}</div>;
  if (!ready) return <p className="page dots">Loading</p>;
  if (!user) return (
    <main className="welcome">
      <section><h1>Twiggy Genie</h1><p>Cravings understood. Food, figured out.</p></section>
      <form className="card" onSubmit={(e) => { e.preventDefault(); const s = (e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement; auth(new FormData(e.currentTarget), s.value === "register"); }}>
        <input name="email" type="email" placeholder="Email" required />
        <input name="password" type="password" placeholder="Password (8+ characters)" required />
        <button disabled={busy}>Log in</button><button value="register" className="ghost" disabled={busy}>Create account</button>
      </form>{toastEl}
    </main>
  );
  if (!profile) return <main className="page"><h2>Tell Genie how you eat</h2><ProfileForm onSave={saveProfile} />{toastEl}</main>;

  const count = cart?.items.reduce((n, i) => n + i.quantity, 0) ?? 0;
  return (
    <>
      <nav>{[["/genie", "✦ Genie"], ["/", "Discover"], ["/orders", "Orders"], ["/profile", "Profile"]].map(([href, label]) => <Link key={href} href={href} className={path === href ? "on" : ""}>{label}</Link>)}
        <button onClick={() => setDrawer(true)}>Cart <b key={count} className="pop">{count}</b></button></nav>
      <main className="page" key={path}>
        {!["home","restaurants","genie","checkout","orders","profile"].includes(page) && <h2>Page not found</h2>}
        {(page === "home" || (page === "restaurants" && !id)) && <Discover add={(d) => setQty(d, (cart?.items.find((i) => i.dish_id === d)?.quantity ?? 0) + 1)} run={run} />}
        {page === "restaurants" && id && <MenuPage id={id} run={run} add={(d) => setQty(d, (cart?.items.find((i) => i.dish_id === d)?.quantity ?? 0) + 1)} />}
        {page === "genie" && <Genie thread={thread} busy={busy} send={(message) => { setThread((t) => [...t, { me: true, text: message }]); run(async () => { const r = await api<Chat>("/chat", "POST", { message }); setThread((t) => [...t, { text: r.reply, trace: r.trace }]); await refreshCart(); }); }} />}
        {page === "checkout" && <Checkout run={run} busy={busy} done={async (o) => { localStorage.setItem(`orders:${user}`, JSON.stringify([o.order_id, ...saved(user)])); await refreshCart(); router.push(`/orders/${o.order_id}`); setToast("Order placed"); }} />}
        {page === "orders" && (id ? <Tracking id={id} run={run} /> : <><h2>Orders saved on this device</h2>{saved(user).length ? saved(user).map((o) => <Link className="card" key={o} href={`/orders/${o}`}>Order {o.slice(0, 8)}</Link>) : <p>No orders yet.</p>}</>)}
        {page === "profile" && <><h2>Preferences</h2><ProfileForm value={profile} onSave={saveProfile} /><button className="ghost" onClick={() => run(async () => { await api("/auth/logout", "POST"); signOut(); })}>Log out</button></>}
      </main>
      {drawer && <div className="shade" onClick={() => setDrawer(false)}><aside onClick={(e) => e.stopPropagation()}>
        <h2>{cart?.restaurant_name ?? "Your cart is empty"}</h2>
        {cart?.items.map((i) => <div className="line" key={i.dish_id}><Photo name={i.name} /><div>{i.name}<small>{rs(i.unit_price)}</small>{i.problem && <em>{i.problem}</em>}</div>
          <span><button aria-label="Less" onClick={() => setQty(i.dish_id, i.quantity - 1)}>−</button><b key={i.quantity} className="pop">{i.quantity}</b><button aria-label="More" onClick={() => setQty(i.dish_id, i.quantity + 1)}>+</button></span></div>)}
        {!!count && <><h3 key={cart!.total} className="pop">Total {rs(cart!.total)}</h3><button disabled={cart!.items.some((i) => i.problem)} onClick={() => { setDrawer(false); router.push("/checkout"); }}>Review order</button></>}
        <button className="ghost" onClick={() => setDrawer(false)}>Close</button>
      </aside></div>}
      {toastEl}
    </>
  );
}

type Run = (task: () => Promise<unknown>) => Promise<void>;
const saved = (user: string): string[] => { try { return JSON.parse(localStorage.getItem(`orders:${user}`) ?? "[]"); } catch { return []; } };

function DishCard({ d, add, closed }: { d: Dish; add: (id: string) => void; closed?: boolean }) {
  return <article className="card dish"><Photo name={d.name} /><h3>{d.name}</h3>
    <span className={`badge ${d.veg_type}`}>● {d.veg_type}{d.jain_friendly && " · Jain"}</span>
    <small>★ {d.rating} · {d.eta_minutes} min · spice {d.spice_level}</small>
    <small>Listed allergens: {d.allergens.join(", ") || "none listed"}</small>
    <p><strong>{rs(d.price)}</strong><button disabled={closed} onClick={() => add(d.dish_id)}>Add</button></p></article>;
}

function Discover({ add, run }: { add: (id: string) => void; run: Run }) {
  const [q, setQ] = useState<Record<string, string>>({}), [list, setList] = useState<Restaurant[] | null>(null);
  useEffect(() => { const t = setTimeout(() => run(async () => setList((await api<{ restaurants: Restaurant[] }>(`/restaurants?${new URLSearchParams(q)}`)).restaurants)), 300); return () => clearTimeout(t); }, [q]);
  const toggle = (k: string, v: string) => setQ(({ [k]: old, ...rest }) => (old === v ? rest : { ...rest, [k]: v }));
  const chips = [["veg", "true", "Veg only"], ["min_spice", "3", "Spicy"], ["max_price", "200", "Under ₹200"], ["max_eta", "30", "30 min"], ["min_rating", "4", "Top rated"], ...CUISINES.map((c) => ["cuisine", c, c])];
  return <><h1>What are you craving?</h1>
    <input placeholder="Search a dish or restaurant" maxLength={80} onChange={(e) => { const v = e.target.value; setQ(({ query, ...r }) => (v ? { ...r, query: v } : r)); }} />
    <div className="chips">{chips.map(([k, v, label]) => <button key={label} className={q[k] === v ? "on" : "ghost"} onClick={() => toggle(k, v)}>{label}</button>)}</div>
    {!list ? <p className="dots">Loading</p> : !list.length ? <p>No matches. Remove a filter.</p> : <><small>Showing up to 10 matches</small>{list.map((r) => <section key={r.restaurant_id}>
      <Link href={`/restaurants/${r.restaurant_id}`}><h2>{r.name} →</h2></Link><small>{r.cuisine} · ★ {r.rating} · {r.eta_minutes} min</small>
      <div className="grid">{r.dishes.map((d) => <DishCard key={d.dish_id} d={d} add={add} />)}</div></section>)}</>}</>;
}

function MenuPage({ id, add, run }: { id: string; add: (id: string) => void; run: Run }) {
  const [m, setM] = useState<Menu | null>(null), [failed, setFailed] = useState(false);
  useEffect(() => { setFailed(false); run(() => api<Menu>(`/restaurants/${encodeURIComponent(id)}/menu`).then(setM, (e) => { setFailed(true); throw e; })); }, [id]);
  if (failed) return <p>This menu is not available. <Link href="/">Back to Discover</Link></p>;
  if (!m) return <p className="dots">Loading menu</p>;
  return <><h1>{m.name}</h1><p>{m.is_open ? "Open" : "Closed"}{m.hidden_for_safety > 0 && ` · ${m.hidden_for_safety} dishes hidden to match your profile`}</p>
    <div className="grid">{m.dishes.map((d) => <DishCard key={d.dish_id} d={d} add={add} closed={!m.is_open} />)}</div></>;
}

function Genie({ thread, busy, send }: { thread: Msg[]; busy: boolean; send: (m: string) => void }) {
  const [text, setText] = useState("");
  useEffect(() => { document.getElementById("end")?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); }, [thread, busy]);
  const last = thread.at(-1);
  const confirmable = !busy && last?.trace && ((last.trace.some((t) => t.tool === "preview_order" && t.outcome === "ok") && last.text.trim().endsWith(`Reply "yes" to place it.`)) || last.trace.some((t) => t.outcome === "high_value_confirmation_required"));
  return <div className="genie"><h1>✦ Genie</h1>
    {!thread.length && <div className="chips">{["Something spicy under ₹300", "A light lunch in 30 minutes", "Dessert for two", "What's in my cart?"].map((p) => <button className="ghost" key={p} onClick={() => send(p)}>{p}</button>)}</div>}
    {thread.map((m, i) => <div key={i} className={`bubble ${m.me ? "me" : ""}`}>{m.text}{!!m.trace?.length && <details><summary>What Genie did ({m.trace.length})</summary>{m.trace.map((t, j) => <div key={j}>{t.tool.replaceAll("_", " ")}: {t.outcome}</div>)}</details>}</div>)}
    {busy && <div className="bubble dots">Genie is working</div>}
    {confirmable && <div className="card cream"><b>Not placed yet</b><button onClick={() => send("yes")}>Confirm order</button></div>}
    <div id="end" />
    <form onSubmit={(e) => { e.preventDefault(); if (text.trim() && !busy) { send(text.trim()); setText(""); } }}><input value={text} maxLength={500} onChange={(e) => setText(e.target.value)} placeholder="Ask Genie" /><button disabled={busy}>Send</button></form></div>;
}

function Checkout({ run, busy, done }: { run: Run; busy: boolean; done: (o: Order) => void }) {
  const [p, setP] = useState<Preview | null>(null), [second, setSecond] = useState<{ confirmation_id: string; total: number } | null>(null);
  const load = () => { setP(null); setSecond(null); run(async () => setP(await api<Preview>("/orders/preview", "POST", {}))); };
  useEffect(load, []);
  const place = (confirmation_id: string) => run(async () => {
    try { done(await api<Order>("/orders", "POST", { confirmation_id })); }
    catch (e) {
      if (e instanceof ApiError && e.code === "high_value_confirmation_required") return setSecond(e.details);
      setP(null); setSecond(null); throw e;
    }
  });
  if (!p) return <><h2>Checkout</h2><button disabled={busy} onClick={load}>Refresh preview</button></>;
  return <div className="card cream"><h2>{p.restaurant_name}</h2>
    {p.items.map((i) => <div className="line" key={i.dish_id}><Photo name={i.name} /><div>{i.name} × {i.quantity}</div><span>{rs(i.unit_price * i.quantity)}</span></div>)}
    <h3>Total {rs(p.total)}</h3><p>{p.address} · {p.eta_minutes} min</p>{p.warnings.map((w) => <em key={w}>{w}</em>)}
    <small>Valid until {new Date(p.expires_at).toLocaleTimeString()}</small>
    <button disabled={busy} onClick={() => place(p.confirmation_id)}>Place order · {rs(p.total)}</button>
    {second && <div className="shade"><div className="card modal" role="dialog" aria-modal="true"><h3>Large order: confirm {rs(second.total)}</h3><button disabled={busy} onClick={() => place(second.confirmation_id)}>Yes, place it</button><button className="ghost" onClick={load}>Go back</button></div></div>}
  </div>;
}

function Tracking({ id, run }: { id: string; run: Run }) {
  const [o, setO] = useState<Order | null>(null);
  const load = () => run(async () => setO(await api<Order>(`/orders/${encodeURIComponent(id)}`)));
  const over = o?.status === "DELIVERED" || o?.status === "CANCELLED";
  useEffect(() => { load(); }, [id]);
  useEffect(() => { if (over) return; const t = setInterval(load, 15000); return () => clearInterval(t); }, [id, over]);
  if (!o) return <p className="dots">Loading order</p>;
  return <><h2 key={o.status} className="pop">{o.status.replaceAll("_", " ")}</h2><small>Simulated status · ETA {o.eta_minutes} min · Order {o.order_id}</small>
    <ol>{o.timeline.map((s) => <li key={s.status}>{s.status.replaceAll("_", " ")} <small>{new Date(s.at).toLocaleTimeString()}</small></li>)}</ol>
    {o.items.map((i) => <div className="line" key={i.dish_id}><Photo name={i.name} /><div>{i.name} × {i.quantity}</div></div>)}<p>{rs(o.total)} · {o.address}</p>
    {(o.status === "PLACED" || o.status === "ACCEPTED") && <button className="ghost" onClick={() => confirm("Cancel this order?") && run(async () => setO(await api<Order>(`/orders/${o.order_id}/cancel`, "POST")))}>Cancel order</button>}</>;
}

function ProfileForm({ value, onSave }: { value?: Profile; onSave: (p: Profile) => void }) {
  return <form className="card" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); onSave({ diet: String(f.get("diet")), allergens: f.getAll("allergens").map(String), city: String(f.get("city")), address: String(f.get("address")), default_budget: Number(f.get("budget")) || null }); }}>
    <label>Diet<select name="diet" defaultValue={value?.diet ?? "veg"}>{["veg", "jain", "eggetarian", "nonveg"].map((d) => <option key={d}>{d}</option>)}</select></label>
    <fieldset><legend>Allergens</legend>{ALLERGENS.map((a) => <label key={a}><input type="checkbox" name="allergens" value={a} defaultChecked={value?.allergens.includes(a)} />{a.replace("_", " ")}</label>)}</fieldset>
    <label>City<select name="city" defaultValue={value?.city}>{CITIES.map((c) => <option key={c}>{c}</option>)}</select></label>
    <label>Address<input name="address" minLength={5} maxLength={300} required defaultValue={value?.address} /></label>
    <label>Budget (₹, optional)<input name="budget" type="number" min={1} max={1000000} defaultValue={value?.default_budget ?? ""} /></label>
    <button>Save</button></form>;
}
