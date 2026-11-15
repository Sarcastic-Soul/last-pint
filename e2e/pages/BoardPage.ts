import { expect, type Locator, type Page } from "@playwright/test";

export class BoardPage {
  readonly wrap: Locator;
  readonly title: Locator;
  readonly booked: Locator;
  readonly statusPill: Locator;
  readonly waves: Locator;
  readonly log: Locator;
  readonly outbox: Locator;
  readonly notice: Locator;
  readonly skeletons: Locator;
  readonly cost: Locator;

  constructor(readonly page: Page) {
    this.wrap = page.locator("#wrap");
    this.title = page.getByRole("heading", { level: 1 });
    this.booked = page.locator("#num");
    this.statusPill = page.locator("#status .pill");
    this.waves = page.locator("#waves");
    this.log = page.locator("#log");
    this.outbox = page.locator("#invites");
    this.notice = page.locator("#err");
    this.skeletons = page.locator(".sk");
    this.cost = page.locator("#cost");
  }

  async goto(id: string) {
    await this.page.goto(`/n/${id}`);
  }

  async expectLoaded() {
    await expect(this.wrap).toHaveAttribute("aria-busy", "false");
    await expect(this.skeletons).toHaveCount(0);
  }

  row(name: string) {
    return this.outbox.getByRole("row").filter({ hasText: name });
  }
}
