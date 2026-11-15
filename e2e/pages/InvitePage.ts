import { type Locator, type Page } from "@playwright/test";

export class InvitePage {
  readonly heading: Locator;
  readonly yes: Locator;
  readonly no: Locator;

  constructor(readonly page: Page) {
    this.heading = page.getByRole("heading", { level: 1 });
    this.yes = page.getByRole("button", { name: /Yes, I can come|Booking/ });
    this.no = page.getByRole("button", { name: /Not this time|Saving/ });
  }
}
