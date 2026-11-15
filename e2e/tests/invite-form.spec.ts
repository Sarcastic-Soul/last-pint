import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { InvitePage } from "../pages/InvitePage";

// Serves the real invite template (filled like the server does) and answers the POST,
// so the loader and the double-tap lock can be checked without booking anyone.
const URL = "/r/mock000001.abcdefghijklmnop";
const template = readFileSync(join(__dirname, "../../src/lastpint/web/invite.html"), "utf8");
const values: Record<string, string> = {
  org: "City Blood Bank", first: "Asha", when: "Fri 20 Nov, 17:00", where: "City Blood Bank",
  label: "6 O- donors", note: "Our records say you can give again.", invite: "mock000001.abcdefghijklmnop",
};
const html = template.replace(/\{\{(\w+)\}\}/g, (_, k) => values[k]);

type Snapshot = { text: string; disabled: boolean }[];

async function setup(page: Page) {
  const posts: string[] = [];
  const snaps: Snapshot[] = [];
  // Locators and evaluate() wait while a navigation is pending, so snapshot the buttons
  // from inside the page right after the app's own submit handler has run.
  await page.exposeFunction("snap", (s: Snapshot) => snaps.push(s));
  await page.addInitScript(() => {
    window.addEventListener("submit", () => {
      (window as unknown as { snap: (s: unknown) => void }).snap(
        [...document.querySelectorAll("button")].map((b) => ({ text: b.textContent!.trim(), disabled: b.disabled })));
    });
  });
  await page.route(`**${URL}`, async (r) => {
    if (r.request().method() === "GET") return r.fulfill({ contentType: "text/html", body: html });
    posts.push(r.request().postData() || "");
    return r.fulfill({ contentType: "text/html", body: "<h1>You're booked</h1>" });
  });
  await page.goto(URL);
  return { posts, snaps };
}

test.describe("invite form", () => {
  test("yes shows a loader, locks both buttons, sends one answer", async ({ page }) => {
    const { posts, snaps } = await setup(page);
    const invite = new InvitePage(page);
    await expect(invite.heading).toHaveText("Asha, can you come by Fri 20 Nov, 17:00?");
    await invite.yes.evaluate((b: HTMLElement) => { b.click(); b.click(); }); // fast double tap
    await expect(page.getByRole("heading")).toHaveText("You're booked");
    expect(snaps).toEqual([[
      { text: "Booking your slot", disabled: true },
      { text: "Not this time", disabled: true },
    ]]);
    expect(posts).toEqual(["answer=yes"]);
  });

  test("no shows its own loader", async ({ page }) => {
    const { posts, snaps } = await setup(page);
    await new InvitePage(page).no.evaluate((b: HTMLElement) => b.click());
    await expect(page.getByRole("heading")).toHaveText("You're booked");
    expect(snaps).toEqual([[
      { text: "Yes, I can come", disabled: true },
      { text: "Saving", disabled: true },
    ]]);
    expect(posts).toEqual(["answer=no"]);
  });

  test.describe("without JavaScript", () => {
    test.use({ javaScriptEnabled: false });
    test("the plain form still sends the answer", async ({ page }) => {
      const posts: string[] = [];
      await page.route(`**${URL}`, async (r) => {
        if (r.request().method() === "GET") return r.fulfill({ contentType: "text/html", body: html });
        posts.push(r.request().postData() || "");
        return r.fulfill({ contentType: "text/html", body: "<h1>You're booked</h1>" });
      });
      await page.goto(URL);
      await new InvitePage(page).yes.click();
      await expect(page.getByRole("heading")).toHaveText("You're booked");
      expect(posts).toEqual(["answer=yes"]);
    });
  });
});
