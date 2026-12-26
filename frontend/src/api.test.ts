import { it, expect } from "vitest";
import { invalid, problem, stream, type Frame } from "./api";
it("separates login failure and expired credentials", () => {
  expect(problem(401, false)).toContain("password");
  expect(problem(401, true)).toContain("expired");
});
it("decodes fragmented UTF-8, CRLF, comments and a final frame", async () => {
  const bytes = new TextEncoder().encode(
    ':ping\r\n\r\nevent: message\r\ndata: {"text":\r\ndata:"₹500"}\r\n\r\nevent: completion\ndata: {"outcome":"preview"}',
  );
  const body = new ReadableStream({
    start(c) {
      for (const byte of bytes) c.enqueue(Uint8Array.of(byte));
      c.close();
    },
  });
  const events: Frame[] = [];
  await stream(
    new Response(body, { headers: { "content-type": "text/event-stream" } }),
    (e) => events.push(e),
  );
  expect(events.map((e) => e.data)).toEqual([
    { text: "₹500" },
    { outcome: "preview" },
  ]);
});
it("rejects interrupted turns", async () => {
  await expect(
    stream(
      new Response("event: message\ndata: {}\n\n", {
        headers: { "content-type": "text/event-stream" },
      }),
      () => {},
    ),
  ).rejects.toThrow();
});
it("blocks stale cart, profile, missing state and expired approvals", () => {
  const quote = {
    cart_version: 1,
    profile_version: 2,
    items: [],
    constraints: {},
  };
  const p = {
    quote,
    stage: "first" as const,
    expires_at: new Date(Date.now() + 60000).toISOString(),
  };
  expect(invalid(p, quote)).toBe(false);
  expect(invalid(p)).toBe(true);
  expect(invalid(p, { ...quote, profile_version: 3 })).toBe(true);
  expect(invalid(p, { ...quote, cart_version: 2 })).toBe(true);
  expect(invalid({ ...p, expires_at: "2020-01-01" }, quote)).toBe(true);
});
