import { test, expect } from "@playwright/test";

// CI installs Chromium; preserve each project’s mobile viewport and touch settings.
test.use({ browserName: "chromium" });

test("homepage hero and quote CTA", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Bring your driveway back to life." })).toBeVisible();
  await expect(page.getByRole("link", { name: "Get my instant estimate" }).first()).toBeVisible();
  const comparison = page.getByTestId("hero-comparison").getByRole("slider");
  await expect(comparison).toBeVisible();
  const imageBox = await comparison.boundingBox();
  expect(imageBox).not.toBeNull();
  expect(imageBox!.y + imageBox!.height).toBeLessThan(page.viewportSize()!.height);
  await comparison.focus();
  await comparison.press("ArrowRight");
  await expect(comparison).toHaveAttribute("aria-valuenow", "55");
  const box = await page.getByRole("link", { name: "Get my instant estimate" }).first().boundingBox();
  const viewport = page.viewportSize();
  expect(box).not.toBeNull();
  expect(viewport).not.toBeNull();
  expect(box!.y + box!.height).toBeLessThan(viewport!.height);
});

test("public navigation reaches each section", async ({ page }) => {
  await page.goto("/");
  const essential = page.getByRole("button", { name: "Essential only" });
  if (await essential.isVisible().catch(() => false)) await essential.click();
  for (const label of ["Our services", "Transformations", "How it works", "Areas we cover", "Contact"]) {
    const menu = page.getByRole("button", { name: "Menu" });
    const mobile = await menu.isVisible();
    if (mobile) await menu.click();
    const nav = mobile
      ? page.getByRole("navigation", { name: "Mobile" })
      : page.getByRole("navigation", { name: "Primary" });
    await nav.getByRole("link", { name: label }).click();
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.goto("/");
  }
});

test("quote wizard starts with surface and postcode", async ({ page }) => {
  await page.goto("/quote");
  await expect(page.getByRole("heading", { name: "Your instant estimate" })).toBeVisible();
  await expect(page.getByText("Your surface", { exact: true }).first()).toBeVisible();
  await expect(page.getByLabel("Postcode", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue", exact: true })).toBeDisabled();
});

test("commercial enquiry form", async ({ page }) => {
  await page.goto("/commercial");
  await expect(page.getByRole("heading", { name: "Commercial surface restoration" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Submit commercial enquiry" })).toBeVisible();
});


test("public launch pages have no obsolete March launch notice", async ({ page }) => {
  for (const path of ["/", "/quote", "/contact", "/commercial"]) {
    const response = await page.goto(path);
    expect(response?.status()).toBe(200);
    await expect(page.getByText(/March 2027/i)).toHaveCount(0);
  }
});

test("savings preview follows enabled service policy", async ({ page }) => {
  await page.route("**/api/v1/volume-discounts/public", route => route.fulfill({ json: { services: [
    { service_slug: "tarmac-driveway-restoration", enabled: true, tiers: [{ from_sqm: "0", percent: "0" }, { from_sqm: "100", percent: "5" }] },
    { service_slug: "block-paving-cleaning-sealing", enabled: false, tiers: [{ from_sqm: "0", percent: "0" }] },
  ] } }));
  await page.goto("/#savings");
  const savings = page.locator("#savings");
  await expect(savings.getByText("5% off", { exact: true })).toBeVisible();
  await page.getByLabel("Choose your surface").selectOption("block-paving-cleaning-sealing");
  await expect(savings.getByText(/No size-based discount applies/)).toBeVisible();
  await expect(savings.getByText("5% off", { exact: true })).toHaveCount(0);
});

test("unavailable savings do not advertise invented discounts", async ({ page }) => {
  await page.route("**/api/v1/volume-discounts/public", route => route.fulfill({ status: 503, body: "Unavailable" }));
  await page.goto("/#savings");
  await expect(page.locator("#savings").getByText(/preview is temporarily unavailable/)).toBeVisible();
});

test("contact offers direct email and public pages fit the viewport", async ({ page }) => {
  await page.goto("/contact");
  await expect(page.getByRole("link", { name: "bookings@surfacecoat.co.uk" }).first()).toHaveAttribute("href", "mailto:bookings@surfacecoat.co.uk");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.goto("/");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
});
