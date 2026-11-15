import { expect, test, type Page } from "@playwright/test";
import { board } from "../fixtures";

// Runs at 1440px and on a phone (see playwright.config.ts).
async function noSideScroll(page: Page) {
  const [scroll, client] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  expect(scroll).toBeLessThanOrEqual(client);
}

test("home page fits the screen", async ({ page }, info) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Start filling" })).toBeVisible();
  await noSideScroll(page);
  const box = await page.getByRole("button", { name: "Start filling" }).boundingBox();
  expect(box!.height).toBeGreaterThanOrEqual(44);
  await page.screenshot({ path: `shots/home-${info.project.name}.png`, fullPage: true });
});

test("board fits the screen", async ({ page }, info) => {
  await page.route("**/api/needs/mock000001", (r) => r.fulfill({ json: board() }));
  await page.goto("/n/mock000001");
  await expect(page.locator("#wrap")).toHaveAttribute("aria-busy", "false");
  await noSideScroll(page);
  await page.screenshot({ path: `shots/board-${info.project.name}.png`, fullPage: true });
});

test("board skeleton fits the screen", async ({ page }, info) => {
  await page.route("**/api/needs/mock000001", () => new Promise(() => {})); // never answers
  await page.goto("/n/mock000001");
  await expect(page.locator(".sk").first()).toBeVisible();
  await noSideScroll(page);
  await page.screenshot({ path: `shots/skeleton-${info.project.name}.png`, fullPage: true });
});

test("keyboard users see a focus ring", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("What do you need?").focus();
  await page.keyboard.press("Tab");
  const outline = await page.evaluate(() => getComputedStyle(document.activeElement!).outlineStyle);
  expect(outline).not.toBe("none");
});
