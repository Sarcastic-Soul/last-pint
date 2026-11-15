import { expect, test, type Page } from "@playwright/test";
import { BoardPage } from "../pages/BoardPage";
import { HomePage } from "../pages/HomePage";
import { InvitePage } from "../pages/InvitePage";

/*
 * End to end on real AWS: Bedrock parses, Step Functions runs waves, the simulator
 * answers for synthetic people, and we answer as a hero donor through the invite page.
 * Uses 3 of the 3-per-hour create limit for this IP. To run again within the hour:
 *   python scripts/reset_limits.py
 */

const DONE = /Filled|Stopped short/;
const RESULT = /You're booked|All slots are filled|No longer needed|Thanks for letting us know/;

function dayName(daysAhead: number) {
  const d = new Date(Date.now() + daysAhead * 86_400_000);
  return d.toLocaleDateString("en-US", { weekday: "long" });
}

async function createNeed(page: Page, sentence: string) {
  const home = new HomePage(page);
  await home.goto();
  const created = page.waitForResponse((r) => r.url().endsWith("/api/needs") && r.request().method() === "POST", { timeout: 40_000 });
  await home.ask(sentence);
  await expect(home.submit).toBeDisabled(); // loader is up while the model reads
  const res = await created;
  expect(res.status(), "create should succeed (429 means the hourly limit: run scripts/reset_limits.py)").toBe(201);
  await expect(page).toHaveURL(/\/n\/[A-Za-z0-9]{6,20}$/);
  return new BoardPage(page);
}

/** Open the first hero invite from the board in a new tab and answer it. */
async function answerHeroInvite(page: Page, b: BoardPage, answer: "yes" | "no") {
  const link = b.outbox.getByRole("link", { name: "Open invite" }).first();
  await expect(link, "a hero donor should be in an early wave").toBeVisible({ timeout: 90_000 });
  // Read name and link in one go: the board re-renders every 2 s.
  const { name, href } = await link.evaluate((a) => ({
    name: a.closest("tr")!.querySelector("td")!.textContent!.trim().split(/\s+/).slice(0, 2).join(" "),
    href: a.getAttribute("href")!,
  }));

  const [tab] = await Promise.all([page.waitForEvent("popup"), b.outbox.locator(`a[href="${href}"]`).click()]);
  const invite = new InvitePage(tab);
  await expect(invite.heading).toContainText(`${name.split(" ")[0]}, can you come by`);

  // Loader and double-tap lock are covered in invite-form.spec.ts; here the answer is real.
  const posted = tab.waitForRequest((r) => r.method() === "POST");
  await (answer === "yes" ? invite.yes : invite.no).click();
  expect((await posted).postData()).toBe(`answer=${answer}`);
  await expect(invite.heading).toHaveText(RESULT);
  const result = await invite.heading.innerText();
  await tab.close();
  return { name, href, result };
}

test.describe("live AWS run", () => {
  test("vague request gets a clarifying question", async ({ page }) => {
    const home = new HomePage(page);
    await home.goto();
    await home.ask("need some donors soon");
    await expect(home.submit).toBeDisabled();
    await expect(home.message).toHaveText(/\?$/, { timeout: 40_000 });
    await expect(home.submit).toBeEnabled();
    await expect(page).toHaveURL(/\/$/);
  });

  test("blood need fills through waves; hero says yes", async ({ page }) => {
    const b = await createNeed(page, `short on O-negative, need 4 donors by ${dayName(3)} 5pm`);
    await b.expectLoaded();
    await expect(b.title).toContainText("4 O- donors");
    await expect(page.locator("#type")).toContainText("O−");
    await expect(b.waves.locator("article").first()).toBeVisible({ timeout: 60_000 });
    await expect(b.waves).toContainText(/planned by|rule-based/);

    const { name, href, result } = await answerHeroInvite(page, b, "yes");
    const status = { "You're booked": "CONFIRMED", "All slots are filled": "TOO LATE", "No longer needed": "CLOSED" }[result]!;
    await expect(b.row(name).locator(".s")).toHaveText(status, { timeout: 10_000 });

    await expect(b.statusPill).toHaveText(DONE, { timeout: 240_000 });
    await expect(b.outbox.locator(".s-SENT")).toHaveCount(0); // finish closes everyone still waiting
    await expect(b.log).toContainText(/booked|short/i);
    await expect(b.cost).toHaveText(/^\$0\.\d{4}$/);
    const [filled, count] = (await b.booked.innerText()).split("/").map(Number);
    expect(filled).toBeLessThanOrEqual(count); // never overbooked
    if ((await b.statusPill.innerText()) === "Filled") expect(filled).toBe(count);

    // The same link now shows the outcome and cannot be answered again.
    await page.goto(href);
    await expect(new InvitePage(page).heading).toHaveText(RESULT);
    await expect(page.getByRole("button")).toHaveCount(0);
  });

  test("volunteer need runs; hero says no", async ({ page }) => {
    const b = await createNeed(page, `Food bank needs 3 Spanish-speaking volunteers with a truck ${dayName(4)} 8am`);
    await b.expectLoaded();
    await expect(page.locator("#type")).toContainText("volunteers");
    await expect(page.locator("#org")).not.toContainText("Blood Bank");
    await expect(b.title).toContainText("volunteers");

    const { name, result } = await answerHeroInvite(page, b, "no");
    if (result === "Thanks for letting us know") {
      await expect(b.row(name).locator(".s")).toHaveText("DECLINED", { timeout: 10_000 });
    }
    await expect(b.statusPill).toHaveText(DONE, { timeout: 240_000 });
    await expect(b.outbox.locator(".s-SENT")).toHaveCount(0);
  });
});
