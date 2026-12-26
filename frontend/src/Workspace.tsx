import { useState, useEffect, useRef, type ReactNode } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  Clock3,
  History,
  LogOut,
  MapPin,
  Menu,
  MessageCircle,
  Plus,
  ReceiptText,
  RefreshCw,
  ShoppingBag,
  Soup,
  Sparkles,
  UserRound,
  Wallet,
  X,
} from "lucide-react";
import {
  safeError,
  stream,
  type Api,
  type Cart,
  type Order,
  type Profile,
  type Turn,
} from "./api";
import { Summary, Timeline, Reply, readable, money } from "./Activity";
import { Fields, Logo, preferences } from "./Profile";
import feast from "./feast.jpg";

function Drawer({
  children,
  close,
  title,
}: {
  children: ReactNode;
  close: () => void;
  title: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog aria-label={title} ref={ref} onCancel={close}>
      <div className="row mb-5">
        <h2>{title}</h2>
        <button aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
const starters = [
  { icon: Soup, text: "Suggest a comforting dinner" },
  { icon: Wallet, text: "Find lunch under ₹400" },
  { icon: Clock3, text: "What can arrive in 30 minutes?" },
];
type Thread = { id: string; title: string };
type Panel = "Menu" | "Your cart" | "Profile" | "Orders" | "Order details";
export default function Workspace({
  api,
  end,
}: {
  api: Api;
  end: (message: string) => void;
}) {
  const [profile, update] = useState<Profile>(),
    [cart, sync] = useState<Cart>(),
    [threads, list] = useState<Thread[]>([]),
    [turns, display] = useState<Turn[]>([]);
  const [cid, select] = useState(sessionStorage.getItem("thread") ?? "");
  const [busy, wait] = useState(true),
    [error, warn] = useState(""),
    [panel, open] = useState<Panel>();
  const [orders, history] = useState<Order[]>([]),
    [order, detail] = useState<Order>();
  const [hasMore, setHasMore] = useState(false);
  const [draft, write] = useState("");
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [turns, busy]);
  useEffect(() => {
    const id = sessionStorage.getItem("thread");
    Promise.allSettled([
      api.json<Profile>("profile").then(update),
      api.json<Cart>("cart").then(sync),
      api.json<Thread[]>("chat").then(list),
      id && api.json<Turn[]>("chat/" + id).then(display),
    ])
      .then((results) => {
        const failure = results.find((r) => r.status === "rejected");
        if (failure) warn(safeError(failure.reason));
      })
      .finally(() => wait(false));
  }, [api]);
  async function run(job: () => Promise<void>) {
    if (busy) return;
    wait(true);
    warn("");
    try {
      await job();
    } catch (e) {
      warn(safeError(e));
    } finally {
      wait(false);
    }
  }
  function remember(id: string) {
    select(id);
    if (id) sessionStorage.setItem("thread", id);
    else sessionStorage.removeItem("thread");
  }
  function switchTo(id = "") {
    run(async () => {
      const rows = id ? await api.json<Turn[]>("chat/" + id) : [];
      const current = await api.json<Cart>("cart");
      remember(id);
      display(rows);
      sync(current);
      write("");
      open(undefined);
    });
  }
  async function refresh() {
    sync(undefined);
    sync(await api.json<Cart>("cart"));
  }
  function send(text: string) {
    if (!text.trim()) return;
    run(async () => {
      open(undefined);
      write("");
      const mid = crypto.randomUUID();
      const turn: Turn = { message: text, client_message_id: mid, events: [] };
      const add = () =>
        display([...turns, { ...turn, events: [...turn.events] }]);
      add();
      try {
        const response = await api.request("chat", {
          message: text,
          client_message_id: mid,
          conversation_id: cid || null,
        });
        await stream(response, (e) => {
          turn.events.push(e);
          if (e.event === "conversation") remember(e.data.conversation_id);
          if (e.event === "preview") sync(e.data.quote);
          if (
            e.event === "tool-completed" &&
            ["view_cart", "add_to_cart"].includes(e.data.name) &&
            e.data.result?.items &&
            e.data.result.cart_version
          )
            sync(e.data.result as Cart);
          if (e.event === "order") detail(e.data);
          add();
        });
      } finally {
        const results = await Promise.allSettled([
          refresh(),
          api.json<Thread[]>("chat").then(list),
        ]);
        const failure = results.find((r) => r.status === "rejected");
        if (failure) warn(safeError(failure.reason));
      }
    });
  }
  function track(id: string, cancel = false) {
    run(async () => {
      const result = await api.json<Order>(
        "orders/" + id + (cancel ? "/cancel" : ""),
        undefined,
        cancel ? "POST" : "GET",
      );
      detail(result);
      open("Order details");
    });
  }
  function past(more = false) {
    run(async () => {
      const rows = await api.json<Order[]>(
        "orders?limit=26&offset=" + (more ? orders.length : 0),
      );
      setHasMore(rows.length > 25);
      history([...(more ? orders : []), ...rows.slice(0, 25)]);
      open("Orders");
    });
  }
  const alert = error && <p role="alert">{error}</p>;
  if (!profile)
    return (
      <main className="loading">
        <Logo />
        {error ? (
          <>
            {alert}
            <button className="primary" onClick={() => location.reload()}>
              Retry
            </button>
            <button onClick={() => end("Signed out on this tab.")}>
              Clear session
            </button>
          </>
        ) : (
          <div className="skeleton" role="status">
            Loading your kitchen…
          </div>
        )}
      </main>
    );
  const nav = (
    <nav>
      <Logo />
      <button className="primary" disabled={busy} onClick={() => switchTo()}>
        <Plus size={19} /> New chat
      </button>
      <button disabled={busy} onClick={() => past()}>
        <ReceiptText />
        Orders
      </button>
      <div className="eyebrow">
        <History size={15} /> Recent chats
      </div>
      <div className="threads">
        {threads.length ? (
          threads.map((t) => (
            <button
              key={t.id}
              disabled={busy}
              className={cid === t.id ? "selected" : ""}
              onClick={() => switchTo(t.id)}
            >
              <MessageCircle />
              <span className="truncate">{t.title}</span>
            </button>
          ))
        ) : (
          <p>Your chats will appear here.</p>
        )}
      </div>
      <button disabled={busy} onClick={() => open("Profile")}>
        <UserRound />
        Profile
      </button>
      <button
        disabled={busy}
        onClick={() =>
          run(async () => {
            await api.request("auth/logout", undefined, "POST");
            end("");
          })
        }
      >
        <LogOut />
        Sign out
      </button>
    </nav>
  );
  const bag = (
    <div className="bag">
      <div className="row">
        <h2>
          <ShoppingBag /> Your cart
        </h2>
        <button
          aria-label="Refresh cart"
          disabled={busy}
          onClick={() => run(refresh)}
        >
          <RefreshCw size={17} />
        </button>
      </div>
      {!cart ? (
        busy ? (
          <div className="skeleton">Checking cart…</div>
        ) : (
          <p>Refresh to check your cart.</p>
        )
      ) : cart.items.length || cart.code ? (
        <>
          <Summary cart={cart} />
          <button
            disabled={busy || !!cart.code}
            className="primary"
            onClick={() => send("preview")}
          >
            Preview order <ArrowUpRight size={18} />
          </button>
          <p>Ask Genie to change quantities or swap a dish.</p>
        </>
      ) : (
        <div className="empty">
          <div>
            <ShoppingBag size={41} strokeWidth={1.4} />
            <Sparkles />
          </div>
          <h3>Your cart is empty</h3>
          <p>Chat with Genie to find a dish and add it here.</p>
        </div>
      )}
      {order && (
        <button
          className="card"
          disabled={busy}
          onClick={() => track(order.order_id)}
        >
          View order · {readable(order.status)}
        </button>
      )}
      <div className="foot">
        <b>Simulated ordering</b>
        <p>No payments or real deliveries.</p>
      </div>
    </div>
  );
  return (
    <main className="workspace">
      <aside className="left">{nav}</aside>
      <section className="conversation">
        <header>
          <button
            className="mobile"
            aria-label="Open menu"
            onClick={() => open("Menu")}
          >
            <Menu />
          </button>
          <button disabled={busy} onClick={() => open("Profile")}>
            <MapPin size={18} />
            {profile.city}
          </button>
          <small>
            {profile.diet} · {money(profile.budget)} budget
          </small>
          <button
            aria-label="Open cart"
            className="mobile"
            onClick={() => open("Your cart")}
          >
            <ShoppingBag />
            {cart?.items.length}
          </button>
        </header>
        <div className="scroll" ref={scroller}>
          <div className="inner">
            {!turns.length && !busy && (
              <div className="welcome">
                <img src={feast} alt="" />
                <div className="eyebrow">
                  <Sparkles size={16} /> Ask Genie
                </div>
                <h1>
                  What are you <i>craving?</i>
                </h1>
                <p>Tell me a dish, a budget or a little of both.</p>
                {starters.map(({ icon: Icon, text }) => (
                  <button key={text} onClick={() => send(text)}>
                    <Icon />
                    {text}
                    <ArrowUpRight />
                  </button>
                ))}
              </div>
            )}
            {turns.map((turn, i) => (
              <Reply
                key={turn.client_message_id}
                turn={turn}
                busy={busy}
                latest={!busy && i === turns.length - 1}
                cart={cart}
                send={send}
                track={track}
              />
            ))}
            {busy && (
              <div role="status" className="skeleton">
                Working…
              </div>
            )}
          </div>
        </div>
        <footer>
          {!panel && alert}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send(draft);
            }}
          >
            <textarea
              aria-label="Message Genie"
              rows={2}
              maxLength={1000}
              placeholder="Ask Genie for a meal…"
              value={draft}
              onChange={(e) => write(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  send(draft);
                }
              }}
            />
            <button
              className="primary"
              disabled={busy || !draft.trim()}
              aria-label="Send message"
            >
              <ArrowUp />
            </button>
          </form>
          <small>
            Simulated orders · Check ingredients and allergens before
            confirming.
          </small>
        </footer>
      </section>
      <aside className="right">{bag}</aside>
      {panel && (
        <Drawer title={panel} close={() => open(undefined)}>
          {alert}
          {busy && (
            <div role="status" className="skeleton">
              Working…
            </div>
          )}
          {panel === "Menu" && nav}
          {panel === "Your cart" && bag}
          {panel === "Profile" && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const body = preferences(new FormData(e.currentTarget));
                run(async () => {
                  update(await api.json<Profile>("profile", body, "PATCH"));
                  await refresh();
                  open(undefined);
                });
              }}
            >
              <Fields profile={profile} />
              <button className="primary" disabled={busy}>
                Save preferences
              </button>
            </form>
          )}
          {panel === "Orders" && (
            <>
              <p>Simulated orders only</p>
              {!orders.length && <p>No orders yet.</p>}
              {orders.map((o) => (
                <button
                  className="card"
                  key={o.order_id}
                  disabled={busy}
                  onClick={() => track(o.order_id)}
                >
                  <strong>{o.quote.restaurant_name}</strong>
                  <div className="row">
                    {readable(o.status)} · {money(o.quote.total!)}{" "}
                    <ArrowUpRight />
                  </div>
                  <small>{new Date(o.history[0].at).toLocaleString()}</small>
                </button>
              ))}
              {hasMore && (
                <button disabled={busy} onClick={() => past(true)}>
                  Load more
                </button>
              )}
            </>
          )}
          {panel === "Order details" && order && (
            <>
              <div className="eyebrow">
                Simulated · #{order.order_id.slice(0, 8)}
              </div>
              <Summary cart={order.quote} />
              <Timeline order={order} />
              <button
                className="outlineBtn"
                disabled={busy}
                onClick={() => track(order.order_id)}
              >
                Refresh status
              </button>
              {["PLACED", "ACCEPTED"].includes(order.status) && (
                <button
                  className="link mt-5"
                  disabled={busy}
                  onClick={() => track(order.order_id, true)}
                >
                  Cancel order
                </button>
              )}
            </>
          )}
        </Drawer>
      )}
    </main>
  );
}
