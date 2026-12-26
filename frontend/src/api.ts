export type Profile = {
  version?: number;
  city: string;
  address: string;
  budget: number;
  diet: string;
  allergens: string[];
};
export type Cart = {
  cart_version: number;
  profile_version: number;
  items: { name?: string; dish_id: string; quantity: number; price?: number }[];
  restaurant_name?: string;
  total?: number;
  eta_minutes?: number;
  code?: string;
  constraints: { max_total?: number };
};
export type Order = {
  order_id: string;
  status: string;
  quote: Cart;
  history: { at: string; status: string }[];
};
export type Preview = {
  stage: "first" | "second";
  expires_at: string;
  quote: Cart;
};
export type Candidate = {
  dish_id: string;
  dish_name: string;
  restaurant_name: string;
  price: number;
  eta_minutes: number;
  allergens: string[];
  veg_type: string;
  spice_level: number;
};
export type Snapshot = {
  cart: Cart;
  checks: null | {
    diet: string;
    exclusions: string[];
    open: boolean;
    remaining: number | null;
    max_eta: number | null;
  };
  orders: Order[];
};
export type Meal = {
  items: (Candidate & { cuisine: string })[];
  quantity: number;
  total: number;
  eta_minutes: number;
  rating: number;
  repeated: string[];
  visits: number;
  cuisine_orders: number;
  label: string;
};
export type Frame =
  | { event: "model"; data: { total_tokens?: number | null } }
  | { event: "meals"; data: { options: Meal[]; cap: number } }
  | { event: "conversation"; data: { conversation_id: string } }
  | { event: "message"; data: { text: string } }
  | { event: "tool-start"; data: { index: number; name: string } }
  | {
      event: "tool-completed";
      data: {
        index: number;
        name: string;
        duration_ms: number;
        code: string;
        result?: Partial<Cart>;
      };
    }
  | { event: "error" | "guardrail"; data: { code: string } }
  | { event: "preview"; data: Preview }
  | { event: "order"; data: Order }
  | { event: "completion"; data: { outcome: string } }
  | { event: "candidates"; data: { items: Candidate[] } };
export type Turn = {
  message: string;
  client_message_id: string;
  events: Frame[];
};
export function problem(status: number, authenticated: boolean) {
  if (status === 401)
    return authenticated
      ? "Session expired. Please sign in again."
      : "Check your email and password.";
  if (status === 409)
    return authenticated
      ? "Something changed. Refresh and try again."
      : "This email is already registered.";
  if (status === 422) return "Check your entries and try again.";
  if (status === 429) return "Too many requests. Please wait a minute.";
  return "Request interrupted. Check your cart and orders before retrying.";
}
export function client(token: string, expire: () => void) {
  async function request(
    path: string,
    body?: object,
    method = body ? "POST" : "GET",
    signal?: AbortSignal,
  ) {
    const headers = new Headers();
    if (token) headers.set("Authorization", "Bearer " + token);
    if (body) headers.set("Content-Type", "application/json");
    const res = await fetch("/api/" + path, {
      headers,
      body: JSON.stringify(body),
      method,
      redirect: "error",
      cache: "no-store",
      signal: signal ?? AbortSignal.timeout(150000),
    });
    if (!res.ok) {
      if (res.status === 401 && token) expire();
      throw new Error(problem(res.status, !!token));
    }
    return res;
  }
  return {
    request,
    expire,
    async json<T>(path: string, body?: object, method?: string): Promise<T> {
      const r = await request(path, body, method);
      return r.json();
    },
  };
}
export type Api = ReturnType<typeof client>;
export async function stream(
  response: Response,
  receive: (event: Frame) => void,
) {
  let complete = false;
  await parseEvents(response, (event, data) => {
    receive({ event, data } as Frame);
    if (event === "completion") complete = true;
  });
  if (!complete) throw Error(problem(500, true));
}
export async function parseEvents(
  response: Response,
  receive: (event: string, data: unknown) => void,
  heartbeat?: () => void,
) {
  if (
    !response.body ||
    !response.headers.get("content-type")?.includes("text/event-stream")
  )
    throw Error(problem(500, true));
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    heartbeat?.();
    buffer += value ?? "";
    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = done ? "" : blocks.pop()!;
    for (const block of blocks) {
      const lines = block.split(/\r?\n/);
      const event = lines
        .find((s) => s.startsWith("event:"))
        ?.slice(6)
        .trim();
      if (!event) continue;
      const data = JSON.parse(
        lines
          .filter((s) => s.startsWith("data:"))
          .map((s) => s.slice(5))
          .join("\n"),
      );
      receive(event, data);
    }
    if (done) break;
  }
  reader.releaseLock();
}
export function invalid(p: Preview, c?: Cart) {
  return (
    !c ||
    !!c.code ||
    c.cart_version !== p.quote.cart_version ||
    c.profile_version !== p.quote.profile_version ||
    !(Date.parse(p.expires_at) > Date.now())
  );
}
export function safeError(e: unknown) {
  return e instanceof Error &&
    [401, 409, 422, 429, 500].some((n) =>
      [true, false].some((a) => problem(n, a) === e.message),
    )
    ? e.message
    : problem(500, true);
}
