import { expect, type Locator, type Page } from "@playwright/test";

export class HomePage {
  readonly text: Locator;
  readonly submit: Locator;
  readonly message: Locator;
  readonly counter: Locator;
  readonly keyField: Locator;
  readonly form: Locator;

  constructor(readonly page: Page) {
    this.text = page.getByLabel("What do you need?");
    this.submit = page.getByRole("button", { name: /Start filling|Reading/ });
    this.message = page.getByRole("status");
    this.counter = page.getByText(/^\d+ \/ 280$/);
    this.keyField = page.getByLabel("Create key");
    this.form = page.locator("form#f");
  }

  async goto() {
    await this.page.goto("/");
    await expect(this.page.getByRole("heading", { level: 1 })).toContainText("Short on blood?");
  }

  async ask(sentence: string) {
    await this.text.fill(sentence);
    await this.submit.click();
  }

  example(text: string) {
    return this.page.getByRole("button", { name: text });
  }
}
