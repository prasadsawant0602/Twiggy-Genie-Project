import { useEffect, useState } from "react";
import { Check, Clock3, ShieldAlert, Sparkles, Activity } from "lucide-react";
import { invalid, type Cart, type Order, type Turn } from "./api";
const labels: Record<string, string> = {
  search_restaurants: "Find dishes",
  get_menu: "Check menu",
  view_cart: "Check cart",
  add_to_cart: "Update cart",
  preview_order: "Review order",
  place_order: "Submit approval",
  track_order: "Track order",
  cancel_order: "Cancel order",
};
export const money = (x: number) =>
  "₹" + x.toLocaleString("en-IN", { maximumFractionDigits: 2 });
export const readable = (s: string) => s.toLowerCase().replaceAll("_", " ");
export function Summary({ cart: c }: { cart: Cart }) {
  return (
    <div className="summary">
      <strong>{c.restaurant_name}</strong>
      {c.items.map((x) => (
        <div className="row" key={x.dish_id}>
          <span>
            {x.quantity} × {x.name ?? x.dish_id}
          </span>
          {x.price != null && <span>{money(x.price * x.quantity)}</span>}
        </div>
      ))}
      {c.code ? (
        <p role="alert">Cart needs attention · {readable(c.code)}</p>
      ) : (
        <>
          {c.total != null && (
            <div className="row total">
              <b>Total</b>
              <b>{money(c.total)}</b>
            </div>
          )}
          {c.eta_minutes != null && (
            <small>
              <Clock3 size={15} /> Estimated delivery · {c.eta_minutes} min
            </small>
          )}
          {c.constraints?.max_total && (
            <small>Cart limit · {money(c.constraints.max_total)}</small>
          )}
        </>
      )}
    </div>
  );
}
export function Timeline({ order: o }: { order: Order }) {
  return (
    <ol>
      {(o.status === "CANCELED"
        ? o.history.map((h) => h.status)
        : ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
      ).map((s) => {
        const event = o.history.find((x) => x.status === s);
        return (
          <li className={event ? "done" : ""} key={s}>
            {event && <Check size={16} />} {readable(s)}{" "}
            <small>{event && new Date(event.at).toLocaleString()}</small>
          </li>
        );
      })}
    </ol>
  );
}
export function Diagnostics({ turns }: { turns: Turn[] }) {
  const events = turns.flatMap((t) => t.events);
  const tools = events.filter((e) => e.event === "tool-completed");
  const usage = events
    .filter((e) => e.event === "model")
    .flatMap((e) =>
      typeof e.data.total_tokens === "number" ? [e.data.total_tokens] : [],
    );
  if (!events.length) return null;
  return (
    <details className="checks">
      <summary>Chat diagnostics</summary>
      <small>
        {turns.length} loaded turns · {tools.length} tool results
      </small>
      <small>
        {tools.reduce((sum, t) => sum + t.data.duration_ms, 0)} ms cumulative
        tool time
      </small>
      <small>
        {events.filter((e) => e.event === "guardrail").length} guardrail events
      </small>
      {usage.length > 0 && (
        <small>
          {usage.reduce((a, b) => a + b, 0)} tokens reported across{" "}
          {usage.length} calls
        </small>
      )}
    </details>
  );
}
type Props = {
  turn: Turn;
  recent: Order[];
  latest: boolean;
  busy: boolean;
  cart?: Cart;
  send: (s: string) => void;
  track: (id: string) => void;
};
export function Reply({
  turn,
  latest,
  cart,
  send,
  track,
  busy,
  recent,
}: Props) {
  const [, tick] = useState(0);
  const events = turn.events;
  const completion = events.find((e) => e.event === "completion")?.data.outcome;
  const preview = events.find((e) => e.event === "preview")?.data;
  useEffect(() => {
    if (latest && preview) {
      const timer = setTimeout(
        () => tick((n) => n + 1),
        Math.max(0, Date.parse(preview.expires_at) - Date.now() + 50),
      );
      return () => clearTimeout(timer);
    }
  }, [latest, preview]);
  const tools = events.filter((e) => e.event === "tool-start");
  const decision =
    latest &&
    (completion === "budget_approval" || (completion === "preview" && preview));
  const stale = preview && invalid(preview, cart);
  return (
    <article>
      <div className="bubble">{turn.message}</div>
      <b className="identity">
        <Sparkles size={18} />
        Genie
      </b>
      {!!tools.length && (
        <details open={!completion}>
          <summary>
            <Activity size={15} /> Tool activity · {tools.length}
          </summary>
          {tools.map(({ data: t }) => {
            const result = events
              .filter((e) => e.event === "tool-completed")
              .find((e) => e.data.index === t.index)?.data;
            const failed =
              result &&
              ![
                "OK",
                "CONFIRMATION_REQUIRED",
                "HIGH_VALUE_CONFIRMATION_REQUIRED",
              ].includes(result.code);
            return (
              <div className="tool" key={t.index}>
                <span>
                  {labels[t.name] ?? "Tool"} <code>{t.name}</code>
                </span>
                <span className={failed ? "bad" : ""}>
                  {result
                    ? readable(result.code) + " · " + result.duration_ms + " ms"
                    : completion
                      ? "Interrupted"
                      : "Running…"}
                </span>
              </div>
            );
          })}
        </details>
      )}
      {events.map((e, i) => {
        switch (e.event) {
          case "message":
            return <p key={i}>{e.data.text}</p>;
          case "guardrail":
          case "error":
            return (
              <p className="bad" key={i}>
                <ShieldAlert size={17} />{" "}
                {e.event === "error" ? "Couldn’t finish" : "Guardrail"} ·{" "}
                {readable(e.data.code)}
              </p>
            );
          case "candidates":
            return (
              <div key={i}>
                <small>{e.data.items.length} shortlisted after filtering</small>
                <div className="matches">
                  {e.data.items.map((x) => (
                    <div className="card" key={x.dish_id}>
                      <strong>{x.dish_name}</strong>
                      <p>{x.restaurant_name}</p>
                      <small>
                        {x.veg_type} · Spice {x.spice_level}/5 · ~
                        {x.eta_minutes} min
                      </small>
                      <small>
                        Listed allergens ·{" "}
                        {x.allergens.map(readable).join(", ") || "None listed"}
                      </small>
                      <div className="row">
                        <b>{money(x.price)}</b>
                        {latest &&
                          [
                            "suggestions",
                            "clarification",
                            "unavailable",
                          ].includes(completion ?? "") && (
                            <button
                              className="link"
                              onClick={() => send("order " + x.dish_id)}
                            >
                              Choose
                            </button>
                          )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          case "meals":
            return (
              <div key={i}>
                {e.data.options.map((o, n) => (
                  <section className="card meal" key={n}>
                    <div className="row">
                      <b className="eyebrow">{o.label}</b>
                      <strong>{money(o.total)}</strong>
                    </div>
                    <h3>{o.items[0].restaurant_name}</h3>
                    <small>
                      {o.items[0].cuisine} · {o.rating}/5 average dish rating ·
                      ~{o.eta_minutes} min
                    </small>
                    {o.items.map((item) => (
                      <div key={item.dish_id}>
                        {o.quantity} × {item.dish_name} · {money(item.price)}{" "}
                        each
                        <small>
                          Spice {item.spice_level}/5 · Declared allergens ·{" "}
                          {item.allergens.map(readable).join(", ") ||
                            "none listed"}
                        </small>
                      </div>
                    ))}
                    <small>
                      {money(e.data.cap - o.total)} left under{" "}
                      {money(e.data.cap)}
                    </small>
                    {o.visits > 0 && (
                      <small>
                        {o.visits} delivered here · {o.cuisine_orders} in this
                        cuisine
                      </small>
                    )}
                    {o.repeated.length > 0 && (
                      <small>Order again · {o.repeated.join(", ")}</small>
                    )}
                    {latest &&
                      completion === "meals" &&
                      !cart?.items.length && (
                        <button
                          className="outlineBtn"
                          onClick={() => send("add meal " + (n + 1))}
                        >
                          Add pair & preview
                        </button>
                      )}
                  </section>
                ))}
              </div>
            );
          case "preview":
            return (
              <div key={i} className="card">
                <div className="eyebrow">
                  {e.data.stage === "second"
                    ? "Second approval · Above ₹2,000"
                    : "Simulated order preview"}
                </div>
                <Summary cart={e.data.quote} />
                <small>
                  Valid until {new Date(e.data.expires_at).toLocaleTimeString()}
                </small>
              </div>
            );
          case "order":
            return (
              <button
                className="card row"
                key={i}
                disabled={busy}
                onClick={() => track(e.data.order_id)}
              >
                Simulated ·{" "}
                {readable(
                  recent.find(
                    (r) =>
                      r.order_id === e.data.order_id &&
                      r.history.length >= e.data.history.length,
                  )?.status ?? e.data.status,
                )}{" "}
                <span className="link">View order</span>
              </button>
            );
        }
      })}
      {decision && !stale && (
        <div className="flex flex-wrap gap-3">
          <button className="primary" onClick={() => send("yes")}>
            {completion === "budget_approval"
              ? "Approve budget change"
              : preview?.stage === "second"
                ? "Confirm again"
                : "Confirm order"}
          </button>
          <button className="outlineBtn" onClick={() => send("no")}>
            Decline
          </button>
        </div>
      )}
      {latest && (completion === "stale" || (decision && stale)) && (
        <div className="card">
          Preview expired or changed.{" "}
          <button className="link" onClick={() => send("preview")}>
            Request fresh preview
          </button>
        </div>
      )}
    </article>
  );
}
