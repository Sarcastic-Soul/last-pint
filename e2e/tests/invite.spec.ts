import { expect, test } from "@playwright/test";
import { InvitePage } from "../pages/InvitePage";

// Real server, but these never book anything.
test.describe("invite links", () => {
  test("bad invite link shows a friendly 404", async ({ page }) => {
    const res = await page.goto("/r/nope000001.aaaaaaaaaaaaaaaaaaaa");
    expect(res?.status()).toBe(404);
    await expect(new InvitePage(page).heading).toHaveText("This link is not valid");
  });

  test("malformed invite id is rejected", async ({ request }) => {
    expect((await request.post("/r/bad", { form: { answer: "yes" } })).status()).toBe(404);
    // Encoded slashes are refused before they reach the app (API Gateway answers 400).
    expect([400, 404]).toContain((await request.post("/r/..%2f..%2fetc", { form: { answer: "yes" } })).status());
  });

  test("answer other than yes or no is refused", async ({ request }) => {
    const res = await request.post("/r/nope000001.aaaaaaaaaaaaaaaaaaaa", { form: { answer: "maybe" } });
    expect(res.status()).toBe(400);
    expect(await res.text()).toContain("Please use the buttons");
  });

  test("GET never books (link scanners are safe)", async ({ request }) => {
    const res = await request.get("/r/nope000001.aaaaaaaaaaaaaaaaaaaa?answer=yes");
    expect(res.status()).toBe(404);
  });
});

test.describe("api", () => {
  test("pages and API send security headers", async ({ request }) => {
    for (const path of ["/", "/n/mock000001", "/api/needs/mock000001"]) {
      const h = (await request.get(path)).headers();
      expect(h["x-frame-options"], path).toBe("DENY");
      expect(h["x-content-type-options"], path).toBe("nosniff");
      expect(h["content-security-policy"], path).toContain("frame-ancestors 'none'");
      expect(h["cache-control"], path).toBe("no-store");
    }
  });

  test("unknown need id is 404 JSON", async ({ request }) => {
    const res = await request.get("/api/needs/mock000001");
    expect(res.status()).toBe(404);
    expect(await res.json()).toEqual({ error: "not_found" });
  });

  test("bad need id never reaches the database", async ({ request }) => {
    const res = await request.get("/api/needs/../../x");
    expect([400, 404]).toContain(res.status());
  });

  test("unknown route is 404", async ({ request }) => {
    expect((await request.get("/admin")).status()).toBe(404);
  });
});
