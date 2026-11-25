import { expect, test, type Page } from "@playwright/test";
import { board, invite, wave } from "../fixtures";
import { BoardPage } from "../pages/BoardPage";

// The board HTML comes from the real app; its JSON API is mocked.
const ID = "mock000001";
const API = `**/api/needs/${ID}`;

async function serve(page: Page, data: object) {
  await page.route(API, (r) => r.fulfill({ json: data }));
}

test.describe("live board", () => {
  test("shows skeletons until the first data arrives", async ({ page }) => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    await page.route(API, async (r) => { await gate; await r.fulfill({ json: board() }); });
    const b = new BoardPage(page);
    await b.goto(ID);
    await expect(b.wrap).toHaveAttribute("aria-busy", "true");
    await expect(b.skeletons.first()).toBeVisible();
    expect(await b.skeletons.count()).toBeGreaterThan(8);
    release();
    await b.expectLoaded();
    await expect(b.title).toHaveText("6 O- donors, by Fri 20 Nov, 17:00");
  });

  test("renders need, waves, log, outbox and cost", async ({ page }) => {
    await serve(page, board());
    const b = new BoardPage(page);
    await b.goto(ID);
    await b.expectLoaded();
    await expect(page).toHaveTitle("2/6 6 O- donors | Last Pint");
    await expect(page.locator("#type")).toContainText("O−");
    await expect(page.locator("#org")).toHaveText(`City Blood Bank · need ${ID}`);
    await expect(b.booked).toHaveText("2/6");
    await expect(page.locator(".pint")).toHaveCount(6);
    await expect(page.locator(".pint.f")).toHaveCount(2);
    await expect(b.statusPill).toHaveText("Working");
    await expect(b.waves).toContainText("safety factor 1.3");
    await expect(b.waves).toContainText("fast repliers first");
    await expect(b.waves).toContainText("Plenty of time");
    await expect(b.log.getByRole("listitem")).toHaveCount(3);
    await expect(b.log.getByRole("listitem").first()).toContainText("Ken T. said yes");
    await expect(page.locator("#outcount")).toHaveText("3 invites · 2 simulated · 1 real email");
    await expect(b.row("Asha R.")).toContainText("real inbox");
    await expect(b.row("Asha R.").getByRole("link", { name: "Open invite" })).toHaveAttribute("href", `/r/${ID}.abcdefghijklmnop`);
    await expect(b.row("Ken T.")).toContainText("CONFIRMED");
    await expect(b.cost).toHaveText("$0.0004");
  });

  test("shows a planning loader before the first wave", async ({ page }) => {
    await serve(page, board({ need: { waveNo: 0, filled: 0 }, waves: [], invites: [], events: [] }));
    const b = new BoardPage(page);
    await b.goto(ID);
    await b.expectLoaded();
    await expect(b.waves.getByRole("status")).toHaveText("The model is planning wave 1.");
    await expect(b.outbox).toContainText("No invites yet.");
  });

  test("volunteer need shows the place, not the blood bank", async ({ page }) => {
    await serve(page, board({ need: { kind: "volunteer", bloodType: null, component: null, skills: ["spanish", "truck"],
      location: "Food bank", label: "5 volunteers (spanish, truck)", count: 5, filled: 1 } }));
    const b = new BoardPage(page);
    await b.goto(ID);
    await b.expectLoaded();
    await expect(page.locator("#org")).toHaveText(`Food bank · need ${ID}`);
    await expect(page.locator("#type")).toContainText("volunteers");
  });

  test("finished need shows the result and slows polling", async ({ page }) => {
    let calls = 0;
    await page.route(API, (r) => { calls++; return r.fulfill({ json: board({ need: { status: "FILLED", filled: 6, finishedAt: Date.now() / 1000, hoursLeft: 100 } }) }); });
    await page.clock.install();
    const b = new BoardPage(page);
    await b.goto(ID);
    await b.expectLoaded();
    await expect(b.statusPill).toHaveText("Filled");
    await expect(page.locator(".pint.f")).toHaveCount(6);
    await expect(page.locator("#meta")).toContainText("finished with 100 h to spare");
    // An open board refreshes every 2 s; a finished one every 15 s.
    await page.clock.runFor(4000);
    expect(calls).toBe(1);
    await page.clock.runFor(12_000);
    await expect.poll(() => calls).toBe(2);
  });

  test("short need shows a stopped pill", async ({ page }) => {
    await serve(page, board({ need: { status: "SHORT", filled: 4, waveNo: 3 } }));
    const b = new BoardPage(page);
    await b.goto(ID);
    await expect(b.statusPill).toHaveText("Stopped short");
  });

  test("failed need says system fault, not shortage", async ({ page }) => {
    await serve(page, board({
      need: { status: "FAILED", filled: 2, waveNo: 1, failedStep: "SendInvites" },
      events: [{ text: "Stopped by a system fault in SendInvites (AccessDeniedException) at 2/6 booked. This is not a donor shortage.", kind: "fail", at: Date.now() }],
    }));
    const b = new BoardPage(page);
    await b.goto(ID);
    await b.expectLoaded();
    await expect(b.statusPill).toHaveText("Failed: system fault");
    await expect(b.statusPill).toHaveClass(/p-failed/);
    await expect(page.locator("#meta")).toContainText("stopped by a system fault in SendInvites");
    await expect(b.log.locator("li.k-fail")).toContainText("not a donor shortage");
    await expect(b.log.locator("li.k-fail i")).toHaveClass(/ph-warning-octagon/);
  });

  test("unknown need swaps skeletons for a message", async ({ page }) => {
    await page.route(API, (r) => r.fulfill({ status: 404, json: { error: "not_found" } }));
    const b = new BoardPage(page);
    await b.goto(ID);
    await b.expectLoaded();
    await expect(b.title).toHaveText("Need not found");
    await expect(b.notice).toContainText("does not exist or has expired");
  });

  test("429 shows a slow-down note and recovers", async ({ page }) => {
    let n = 0;
    await page.route(API, (r) => (++n === 1 ? r.fulfill({ status: 429, json: { error: "rate_limited" } }) : r.fulfill({ json: board() })));
    await page.clock.install();
    const b = new BoardPage(page);
    await b.goto(ID);
    await expect(b.notice).toHaveText("Refreshing too fast. Slowing down.");
    await page.clock.runFor(10_500);
    await b.expectLoaded();
    await expect(b.notice).toBeHidden();
  });

  test("repeated network errors show a retry note", async ({ page }) => {
    await page.route(API, (r) => r.abort("connectionfailed"));
    await page.clock.install();
    const b = new BoardPage(page);
    await b.goto(ID);
    await page.clock.runFor(6_000);
    await expect(b.notice).toHaveText("Connection problem. Retrying.");
    await expect(b.wrap).toHaveAttribute("aria-busy", "true");
  });

  test("user text is shown as text, never as HTML", async ({ page }) => {
    const evil = `<img src=x onerror="window.pwned=1">`;
    await serve(page, board({
      need: { text: evil, location: evil },
      waves: [wave({ policy: { ...wave().policy, reasoning: evil }, notes: [evil] })],
      invites: [invite({ name: evil, subject: evil, message: evil })],
      events: [{ text: evil, kind: "<b>x</b>", at: Date.now() }],
    }));
    const b = new BoardPage(page);
    await b.goto(ID);
    await b.expectLoaded();
    await expect(page.locator("#quote")).toHaveText(`“${evil}”`);
    expect(await page.locator("img").count()).toBe(0);
    expect(await page.evaluate(() => (window as unknown as { pwned?: number }).pwned)).toBeUndefined();
  });

  test("big needs fold the pint row in two", async ({ page }) => {
    await serve(page, board({ need: { count: 20, filled: 7, label: "20 O- donors" } }));
    const b = new BoardPage(page);
    await b.goto(ID);
    await expect(page.locator(".pint")).toHaveCount(20);
    expect(await page.locator("#pints").evaluate((el) => getComputedStyle(el).getPropertyValue("--n").trim())).toBe("10");
  });
});
