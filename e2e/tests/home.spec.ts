import { expect, test } from "@playwright/test";
import { board } from "../fixtures";
import { HomePage } from "../pages/HomePage";

// POST /api/needs is mocked here; live.spec.ts covers the real thing.
test.describe("home page", () => {
  let home: HomePage;

  test.beforeEach(async ({ page }) => {
    home = new HomePage(page);
    await home.goto();
  });

  test("example buttons fill the box and update the counter", async () => {
    const text = "short on O-negative, need 12 donors by Friday";
    await home.example(text).click();
    await expect(home.text).toHaveValue(text);
    await expect(home.text).toBeFocused();
    await expect(home.counter).toHaveText(`${text.length} / 280`);
  });

  test("box stops at 280 characters", async () => {
    await home.text.fill("x".repeat(400));
    await expect(home.text).toHaveValue("x".repeat(280));
  });

  test("empty submit shows a hint and never calls the API", async ({ page }) => {
    let called = false;
    await page.route("**/api/needs", (r) => { called = true; return r.abort(); });
    await home.text.fill("   ");
    await home.submit.click();
    await expect(home.message).toHaveText("Describe what you need in one sentence.");
    expect(called).toBe(false);
  });

  test("shows a loader while the model reads, then the clarifying question", async ({ page }) => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    await page.route("**/api/needs", async (r) => {
      await gate;
      await r.fulfill({ status: 422, json: { error: "clarify", question: "How many donors are needed?" } });
    });
    await home.ask("need some donors soon");
    await expect(home.submit).toBeDisabled();
    await expect(home.submit).toHaveText(/Reading/);
    await expect(home.form).toHaveAttribute("aria-busy", "true");
    await expect(home.message).toContainText("reading your message");
    release();
    await expect(home.message).toHaveText("How many donors are needed?");
    await expect(home.submit).toBeEnabled();
    await expect(home.submit).toHaveText("Start filling");
    await expect(home.form).toHaveAttribute("aria-busy", "false");
  });

  test("double submit sends one request", async ({ page }) => {
    let calls = 0;
    await page.route("**/api/needs", async (r) => {
      calls++;
      await new Promise((ok) => setTimeout(ok, 500));
      await r.fulfill({ status: 422, json: { question: "By when?" } });
    });
    await home.text.fill("need 4 donors");
    await home.form.evaluate((f: HTMLFormElement) => { f.requestSubmit(); f.requestSubmit(); });
    await expect(home.message).toHaveText("By when?");
    expect(calls).toBe(1);
  });

  test("rate limit message uses retryAfter", async ({ page }) => {
    await page.route("**/api/needs", (r) => r.fulfill({ status: 429, json: { error: "rate_limited", retryAfter: 1500 } }));
    await home.ask("need 3 donors tomorrow");
    await expect(home.message).toHaveText("Too many needs from this connection. Try again in 25 min.");
  });

  test("daily budget message comes from the server", async ({ page }) => {
    await page.route("**/api/needs", (r) => r.fulfill({ status: 429, json: { error: "daily_budget", message: "The demo's daily limit is used up. Try again tomorrow." } }));
    await home.ask("need 3 donors tomorrow");
    await expect(home.message).toHaveText("The demo's daily limit is used up. Try again tomorrow.");
  });

  test("403 reveals the create key field and sends the key", async ({ page }) => {
    await expect(home.keyField).toBeHidden();
    let key: string | undefined;
    await page.route("**/api/needs", (r) => {
      key = r.request().headers()["x-create-key"];
      return r.fulfill({ status: 403, json: { error: "forbidden", message: "This deployment needs a create key." } });
    });
    await home.ask("need 3 donors tomorrow");
    await expect(home.message).toHaveText("This deployment needs a create key.");
    await expect(home.keyField).toBeVisible();
    await home.keyField.fill("s3cret");
    await home.submit.click();
    await expect.poll(() => key).toBe("s3cret");
  });

  test("network failure shows a retry message", async ({ page }) => {
    await page.route("**/api/needs", (r) => r.abort("connectionfailed"));
    await home.ask("need 3 donors tomorrow");
    await expect(home.message).toHaveText("Network error. Try again.");
    await expect(home.submit).toBeEnabled();
  });

  test("server error without a message falls back to a generic one", async ({ page }) => {
    await page.route("**/api/needs", (r) => r.fulfill({ status: 500, body: "oops" }));
    await home.ask("need 3 donors tomorrow");
    await expect(home.message).toHaveText("Something went wrong. Try again.");
  });

  test("201 opens the live board", async ({ page }) => {
    await page.route("**/api/needs", (r) => r.fulfill({ status: 201, json: { id: "mock000001", url: "/n/mock000001" } }));
    await page.route("**/api/needs/mock000001", (r) => r.fulfill({ json: board() }));
    await home.ask("short on O-negative, need 6 donors by Friday");
    await expect(page).toHaveURL(/\/n\/mock000001$/);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("6 O- donors");
  });
});
