import { chromium, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
const deployed = process.argv[2] === "--render";
const base = deployed
  ? "https://twiggy-genie-okl7.onrender.com"
  : "http://127.0.0.1:" + Number(process.argv[2]);
const browser = await chromium.launch({ channel: "chrome" });
try {
  const p = await browser.newPage({ viewport: { width: 1366, height: 850 } });
  const errors = [];
  p.on("pageerror", () => errors.push("page"));
  p.on("console", (m) => {
    if (m.type() === "error") errors.push("console");
  });
  const button = (name) => p.getByRole("button", { name, exact: true });
  const snap = (name) =>
    p.screenshot({
      path:
        "../docs/screenshots/" + (deployed ? "render-" : "") + name + ".png",
    });
  const email = randomUUID() + "@example.org",
    password = randomUUID();
  await p.goto(base + "/workspace", { timeout: 120000 });
  if (new URL(p.url()).origin !== base) throw Error("Unexpected origin");
  await p.evaluate(() => document.fonts.ready);
  await snap("login");
  await button("Create account").click();
  const credentials = async () => {
    await p.locator("[name=email]").fill(email);
    await p.locator("[name=password]").fill(password);
  };
  await credentials();
  await p.locator("[name=address]").fill("Test building");
  await button("Create account").click();
  await p.locator(".welcome").waitFor();
  await snap("workspace");
  await button("Profile").click();
  await p.locator("[name=budget]").fill("5000");
  await button("Save preferences").click();
  await p.locator("dialog").waitFor({ state: "hidden" });
  await button("Sign out").click();
  await button("Sign in").waitFor();
  await credentials();
  await button("Sign in").click();
  await p.locator(".welcome").waitFor();
  await p
    .getByLabel("Message Genie")
    .fill("Order one Mysore Masala Dosa from Chaat Hub 1 under 500 rupees.");
  await button("Send message").click();
  await button("Confirm order").waitFor({ timeout: 150000 });
  await expect(p.locator(".right")).toContainText("Mysore Masala Dosa");
  await p.reload();
  await button("Confirm order").waitFor();
  await expect(p.getByLabel("Message Genie")).toBeInViewport();
  await snap("preview");
  await button("Confirm order").click();
  await p.locator("article button.card").last().click({ timeout: 80000 });
  await button("Cancel order").waitFor();
  await button("Cancel order").click();
  await expect(p.locator("li.done").last()).toContainText("canceled", {
    timeout: 20000,
  });
  await button("Close").click();
  await p.setViewportSize({ width: 390, height: 844 });
  await button("Open menu").click();
  await button("Orders").click();
  await expect(p.locator("dialog")).toContainText("canceled", {
    timeout: 20000,
  });
  await snap("mobile");
  await button("Close").click();
  await button("Open menu").click();
  await button("New chat").click();
  await button("Compare two-dish meals").click();
  await button("Add pair & preview").first().waitFor({ timeout: 120000 });
  await p.locator(".meal").first().scrollIntoViewIfNeeded();
  await snap("meal-mobile");
  await button("Add pair & preview").first().click({ timeout: 120000 });
  await button("Confirm order").waitFor({ timeout: 90000 });
  await p.setViewportSize({ width: 1366, height: 850 });
  await expect(p.locator(".right .checks")).toContainText("Cart checks", {
    timeout: 30000,
  });
  // A second HTTP client calls the existing stateless MCP endpoint directly.
  const session = await p.evaluate(() => sessionStorage.getItem("session"));
  const response = await fetch(base + "/mcp", {
    method: "POST",
    redirect: "error",
    headers: {
      Authorization: "Bearer " + session,
      Accept: "application/json, text/event-stream",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: { name: "view_cart", arguments: {} },
    }),
  });
  const cart = (await response.json()).result.structuredContent;
  expect(cart.items).toHaveLength(2);
  const external = await fetch(base + "/mcp", {
    method: "POST",
    redirect: "error",
    headers: {
      Authorization: "Bearer " + session,
      Accept: "application/json, text/event-stream",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      jsonrpc: "2.0",
      id: 2,
      method: "tools/call",
      params: {
        name: "add_to_cart",
        arguments: {
          operation: "remove",
          dish_id: cart.items[0].dish_id,
          expected_version: cart.cart_version,
        },
      },
    }),
  });
  expect((await external.json()).result.isError).toBe(false);
  await button("Request fresh preview").waitFor({ timeout: 30000 });
  await expect(button("Confirm order")).toHaveCount(0);
  await expect(p.locator(".right .summary")).not.toContainText(
    cart.items[0].name,
  );
  await snap("external-change");
  await p.setViewportSize({ width: 390, height: 844 });
  await button("Open cart").click();
  await expect(p.locator("dialog .checks")).toContainText("Cart checks");
  await button("Close").click();
  await button("Open menu").click();
  await button("Sign out").click();
  await button("Sign in").waitFor();
  console.log(
    "Order placed, canceled and verified in mobile history. Browser errors:",
    errors.length,
  );
  expect(errors).toHaveLength(0);
} finally {
  await browser.close();
}
