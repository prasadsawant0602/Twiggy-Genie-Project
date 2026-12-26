import { chromium, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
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
    p.screenshot({ path: "../docs/screenshots/" + name + ".png" });
  const email = randomUUID() + "@example.org",
    password = randomUUID();
  await p.goto("http://127.0.0.1:" + Number(process.argv[2]) + "/workspace");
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
