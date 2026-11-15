import { defineConfig, devices } from "@playwright/test";

// Tests run against a deployed stack. Set BASE_URL to test another one.
const baseURL = process.env.BASE_URL || "https://4vc18fv229.execute-api.us-east-1.amazonaws.com";

export default defineConfig({
  testDir: "tests",
  outputDir: "test-results",
  timeout: 45_000,
  expect: { timeout: 10_000 },
  // The app limits reads per IP (90 a minute), so keep parallel load low.
  workers: 2,
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "report" }]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    // Browser tests with the JSON API mocked: fast, free, no rate-limit cost.
    { name: "mocked", testIgnore: [/live\.spec/, /layout\.spec/], use: { ...devices["Desktop Chrome"] } },
    { name: "layout-desktop", testMatch: /layout\.spec/, use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "layout-mobile", testMatch: /layout\.spec/, use: { ...devices["Pixel 7"] } },
    // Full runs on real AWS: Bedrock, Step Functions, DynamoDB. Each run creates 3 needs
    // (create limit is 3 per hour per IP) and sends 1 real email to the hero inbox.
    { name: "live", testMatch: /live\.spec/, fullyParallel: false, timeout: 300_000, use: { ...devices["Desktop Chrome"] } },
  ],
});
