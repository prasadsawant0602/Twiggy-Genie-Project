import { test, expect, type Page } from "@playwright/test";
const profile = {
  city: "Pune",
  diet: "veg",
  allergens: [],
  budget: 3000,
  address: "Test",
};
const quote = {
  cart_version: 2,
  profile_version: 1,
  items: [{ dish_id: "D0001", name: "Test meal", price: 1100, quantity: 2 }],
  total: 2200,
  eta_minutes: 15,
  constraints: {},
};
const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
async function mock(p: Page, mode = "") {
  const sent: string[] = [];
  let expired = false;
  let attempts = 0;
  await p.route("**/api/**", async (r) => {
    const path = new URL(r.request().url()).pathname.slice(5);
    if (expired || mode === "login") return r.fulfill({ status: 401 });
    if (path === "events" && mode === "reconnect") {
      attempts++;
      const cart = {
        ...quote,
        cart_version: attempts === 2 ? 4 : 3,
        total: attempts === 2 ? 2300 : 2200,
      };
      return r.fulfill({
        contentType: "text/event-stream",
        body:
          "event: state\ndata: " +
          JSON.stringify({ cart, checks: null, orders: [] }) +
          "\n\n",
      });
    }
    if (path === "events")
      return r.fulfill({
        contentType: "text/event-stream",
        body: ": heartbeat\n\n",
      });
    if (path === "chat" && r.request().method() === "POST") {
      sent.push(r.request().postDataJSON().message);
      const n = sent.length;
      const events: [string, object][] = [
        ["conversation", { conversation_id: "thread1" }],
      ];
      if (mode === "failure")
        events.push(
          ["tool-start", { name: "view_cart", index: 1 }],
          [
            "tool-completed",
            {
              name: "view_cart",
              index: 1,
              code: "TRANSPORT_ERROR",
              duration_ms: 45,
              result: { secret: "never show" },
            },
          ],
          ["guardrail", { code: "TRANSPORT_ERROR" }],
        );
      else if (n < 3)
        events.push([
          "preview",
          {
            stage: n === 1 ? "first" : "second",
            quote,
            expires_at: new Date(
              Date.now() + (mode === "expired" && n === 1 ? -5000 : 60000),
            ).toISOString(),
          },
        ]);
      events.push([
        "completion",
        {
          outcome: mode === "failure" ? "error" : n < 3 ? "preview" : "placed",
        },
      ]);
      return r.fulfill({
        contentType: "text/event-stream",
        body: events
          .map(
            ([e, d]) => "event: " + e + "\ndata: " + JSON.stringify(d) + "\n\n",
          )
          .join(""),
      });
    }
    const responses: Record<string, unknown> = {
      "auth/login": { token: "fixture" },
      profile,
      cart: sent.length ? quote : { ...quote, items: [], total: 0 },
      chat: [],
      "chat/thread1": [
        { message: "Restored message", client_message_id: "test", events: [] },
      ],
    };
    return r.fulfill({ json: responses[path] });
  });
  await p.goto("/");
  await p.locator("[name=email]").fill("test@example.org");
  await p.locator("[name=password]").fill("fixture-password");
  await button(p, "Sign in").click();
  if (mode !== "login") await expect(p.locator(".welcome")).toBeVisible();
  return {
    sent,
    expire: () => {
      expired = true;
    },
  };
}
test("automatic reconnect restores a missed revision and ignores older snapshots", async ({
  page: p,
}) => {
  let connections = 0;
  p.on("request", (req) => {
    if (req.url().endsWith("/api/events")) connections++;
  });
  await mock(p, "reconnect");
  await expect(p.locator(".right")).toContainText("₹2,300", { timeout: 10000 });
  await expect.poll(() => connections).toBeGreaterThanOrEqual(3);
  await expect(p.locator(".right")).toContainText("₹2,300");
  await p.evaluate(() => {
    Object.defineProperty(document, "hidden", {
      value: true,
      configurable: true,
    });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  const hidden = connections;
  await p.waitForTimeout(1500);
  expect(connections).toBe(hidden);
  await p.evaluate(() => {
    Object.defineProperty(document, "hidden", { value: false });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await expect.poll(() => connections).toBeGreaterThan(hidden);
});
test("microphone permission denial leaves composer enabled", async ({
  page: p,
}) => {
  await p.addInitScript(() =>
    Object.defineProperty(window, "SpeechRecognition", {
      value: class {
        onerror!: (e: unknown) => void;
        onend!: () => void;
        start() {
          this.onerror({ error: "not-allowed" });
          this.onend();
        }
      },
    }),
  );
  await mock(p);
  await button(p, "Dictate").click();
  await expect(p.locator(".voice")).toContainText("Microphone blocked");
  await expect(p.getByLabel("Message Genie")).toBeEditable();
});
test("unsupported voice keeps text input usable", async ({ page: p }) => {
  await p.addInitScript(() => {
    Object.defineProperty(window, "SpeechRecognition", { value: undefined });
    Object.defineProperty(window, "webkitSpeechRecognition", {
      value: undefined,
    });
  });
  await mock(p);
  await button(p, "Dictate").click();
  await expect(p.locator(".voice")).toContainText("unavailable");
  await p.getByLabel("Message Genie").fill("dosa");
  await expect(button(p, "Send message")).toBeEnabled();
});
test("dictated approvals stay in the draft", async ({ page: p }) => {
  await p.addInitScript(() =>
    Object.defineProperty(window, "SpeechRecognition", {
      value: class {
        onresult!: (e: unknown) => void;
        onend!: () => void;
        start() {
          this.onresult({ results: [[{ transcript: "yes" }]] });
          this.onend();
        }
      },
    }),
  );
  const { sent } = await mock(p);
  await button(p, "Dictate").click();
  await expect(p.getByLabel("Message Genie")).toHaveValue("yes");
  expect(sent).toHaveLength(0);
});
test("invalid login", async ({ page: p }) => {
  await mock(p, "login");
  await expect(p.getByRole("alert")).toContainText("password");
});
test("decline sends only an explicit no", async ({ page: p }) => {
  const { sent } = await mock(p);
  await p.locator(".welcome button").first().click();
  await button(p, "Decline").click();
  await expect.poll(() => sent.slice(1)).toEqual(["no"]);
});
test("delivered order shows all recorded stages with no cancellation", async ({
  page: p,
}) => {
  await mock(p);
  const history = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
  ].map((status, i) => ({ status, at: new Date(i * 30000).toISOString() }));
  const receipt = { history, status: "DELIVERED", order_id: "sample", quote };
  await p.route("**/api/orders**", (r) =>
    r.fulfill({
      json: r.request().url().endsWith("/sample") ? receipt : [receipt],
    }),
  );
  await button(p, "Orders").click();
  await p.locator("dialog button.card").click();
  await expect(p.locator("li.done")).toHaveCount(5);
  await expect(button(p, "Cancel order")).toHaveCount(0);
});
test("expired session clears private view", async ({ page: p }) => {
  const { expire } = await mock(p);
  expire();
  await button(p, "Refresh cart").click();
  await expect(p.getByRole("alert")).toContainText("expired");
  expect(await p.evaluate(() => sessionStorage.length)).toBe(0);
});
test("cart sync and two explicit approvals", async ({ page: p }) => {
  const { sent } = await mock(p);
  await p.locator(".welcome button").first().click();
  await expect(p.locator(".right")).toContainText("₹2,200");
  expect(sent).toHaveLength(1);
  await button(p, "Confirm order").click();
  await expect(button(p, "Confirm again")).toBeVisible();
  expect(sent.slice(1)).toEqual(["yes"]);
  await button(p, "Confirm again").click();
  await expect.poll(() => sent.slice(1)).toEqual(["yes", "yes"]);
});
test("expired preview needs a new request", async ({ page: p }) => {
  const { sent } = await mock(p, "expired");
  await p.locator(".welcome button").first().click();
  await button(p, "Request fresh preview").click();
  await expect.poll(() => sent[1]).toBe("preview");
});
test("failed tool, guardrail and conversation restore", async ({ page: p }) => {
  await mock(p, "failure");
  await p.locator(".welcome button").first().click();
  await expect(p.locator(".bad").last()).toContainText("transport error");
  await p.locator("article summary").click();
  await p.getByText("Chat diagnostics").click();
  await expect(p.locator("nav details")).toContainText("45 ms cumulative tool time");
  await expect(p.locator("nav details")).toContainText("1 guardrail events");
  await expect(p.locator(".tool")).toContainText("45 ms");
  await expect(p.locator("body")).not.toContainText("never show");
  await p.reload();
  await expect(p.locator(".bubble")).toHaveText("Restored message");
});
test("mobile drawer, keyboard dismissal and composer", async ({ page: p }) => {
  await p.setViewportSize({ width: 360, height: 740 });
  await mock(p);
  await button(p, "Open cart").click();
  await expect(p.getByRole("dialog")).toContainText("Your cart is empty");
  await p.keyboard.press("Escape");
  await expect(p.getByRole("dialog")).toBeHidden();
  await expect(p.getByLabel("Message Genie")).toBeInViewport();
  expect(await p.evaluate(() => document.documentElement.scrollWidth)).toBe(
    360,
  );
});
