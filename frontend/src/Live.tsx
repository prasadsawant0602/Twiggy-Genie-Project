import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import {
  parseEvents,
  type Api,
  type Snapshot,
  type Cart,
  type Order,
} from "./api";
import { money, readable } from "./Activity";

export function newer(current: Cart | undefined, next: Cart) {
  if (
    current &&
    (current.cart_version > next.cart_version ||
      current.profile_version > next.profile_version)
  )
    return current;
  return next;
}
export function latestOrder(order: Order, rows: Order[]) {
  const next = rows.find((row) => row.order_id === order.order_id);
  return next &&
    next.history.length >= order.history.length &&
    order.status !== "CANCELED"
    ? next
    : order;
}

export function useLive(api: Api) {
  const [state, set] = useState<Snapshot>();
  const [connected, online] = useState(false);
  useEffect(() => {
    let controller: AbortController | undefined;
    let retry: number | undefined,
      watchdog: number | undefined,
      delay = 1000;
    function stop() {
      clearTimeout(retry);
      clearTimeout(watchdog);
      controller?.abort();
      controller = undefined;
    }
    async function connect() {
      stop();
      online(false);
      if (document.hidden) return;
      const active = new AbortController();
      controller = active;
      function heartbeat() {
        clearTimeout(watchdog);
        watchdog = window.setTimeout(() => active.abort(), 45000);
      }
      heartbeat();
      try {
        const response = await api.request(
          "events",
          undefined,
          "GET",
          active.signal,
        );
        if (controller !== active) return;
        await parseEvents(
          response,
          (kind, data) => {
            if (active.signal.aborted) return;
            if (kind === "expired") {
              stop();
              api.expire();
              return;
            }
            if (kind === "state") {
              delay = 1000;
              const snapshot = data as Snapshot;
              set((prev) =>
                prev && newer(prev.cart, snapshot.cart) === prev.cart
                  ? prev
                  : snapshot,
              );
              online(true);
            }
          },
          heartbeat,
        );
      } catch {
        // A broken connection never retries a cart edit or approval.
      } finally {
        if (controller === active) {
          stop();
          online(false);
          retry = window.setTimeout(connect, delay + Math.random() * 300);
          delay = Math.min(delay * 2, 30000);
        }
      }
    }
    document.addEventListener("visibilitychange", connect);
    window.addEventListener("pagehide", stop);
    window.addEventListener("pageshow", connect);
    void connect();
    return () => {
      stop();
      document.removeEventListener("visibilitychange", connect);
      window.removeEventListener("pagehide", stop);
      window.removeEventListener("pageshow", connect);
    };
  }, [api]);
  return { state, connected };
}

export function Checks({ cart, state }: { cart: Cart; state?: Snapshot }) {
  const c = state?.checks;
  if (
    !c ||
    state.cart.cart_version !== cart.cart_version ||
    state.cart.profile_version !== cart.profile_version ||
    cart.code
  )
    return null;
  return (
    <section className="checks">
      <b>
        <ShieldCheck size={17} /> Cart checks
      </b>
      <p>
        {readable(c.diet)} compatible · {c.open ? "Open" : "Closed"} at last
        check
      </p>
      <p>
        {c.exclusions.length
          ? "No declared matches for " + c.exclusions.map(readable).join(", ")
          : "No exclusions set"}
      </p>
      <p>
        {c.remaining == null ? "Budget override" : money(c.remaining) + " left"}{" "}
        · {cart.eta_minutes} min
        {c.max_eta ? " / " + c.max_eta + " min limit" : ""}
      </p>
      <small>Catalogue declarations only. Cross-contact is unknown.</small>
    </section>
  );
}
