import { test, expect, type Page } from "@playwright/test";
import path from "node:path";
import { enforceReadOnly } from "./guard";

const ROUTES = [
  "/dashboard",
  "/dashboard/launch-readiness",
  "/dashboard/system-health",
  "/dashboard/tax-centre",
  "/dashboard/director-pay",
  "/dashboard/finance-hub",
  "/dashboard/expenses",
  "/dashboard/invoices",
  "/dashboard/marketing/overview",
  "/dashboard/marketing/growth-engine",
  "/dashboard/marketing/campaigns",
  "/dashboard/marketing/growth-fund",
  "/dashboard/advertising",
  "/dashboard/commercial-leads",
  "/dashboard/calendar",
  "/dashboard/field",
  "/dashboard/customers",
  "/dashboard/quotations",
  "/dashboard/approvals",
  "/dashboard/analytics",
] as const;

const OUT = path.join("test-results", "authenticated-screenshots");

/** 503 is the API's "not configured / disconnected" signal, which pages must render as such. */
function isServerFault(status: number) {
  return status >= 500 && status !== 503;
}

async function assertNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, "page should not overflow horizontally").toBeLessThanOrEqual(2);
}

for (const route of ROUTES) {
  test(`${route} renders real data without faults`, async ({ page }, testInfo) => {
    const blocked = await enforceReadOnly(page);
    const faults: string[] = [];
    page.on("response", (res) => {
      const url = new URL(res.url());
      if (url.pathname.startsWith("/api/v1/") && isServerFault(res.status())) {
        faults.push(`${res.status()} ${url.pathname}`);
      }
    });

    await page.goto(route, { waitUntil: "networkidle" });
    await expect(page).toHaveURL(new RegExp(`${route}/?$`), { timeout: 15_000 });

    const body = page.locator("main");
    await expect(body).toBeVisible();
    const text = await body.innerText();
    expect(text, "no NaN values").not.toMatch(/\bNaN\b/);
    expect(text, "no undefined values").not.toMatch(/£undefined|\bundefined\b/);
    expect(text, "no sample-data buttons").not.toMatch(/add sample|load sample|sample data/i);

    if ((page.viewportSize()?.width ?? 1280) < 768) {
      await expect(page.getByRole("navigation", { name: "Primary" })).toBeVisible();
    }
    await assertNoHorizontalOverflow(page);

    await page.screenshot({
      path: path.join(OUT, `${testInfo.project.name}${route.replace(/\//g, "_")}.png`),
      fullPage: true,
    });

    expect(faults, "API server errors while loading page").toEqual([]);
    expect(blocked, "page attempted to mutate data on load").toEqual([]);
  });
}

test("system health shows worker and schema status", async ({ page }) => {
  await enforceReadOnly(page);
  await page.goto("/dashboard/system-health", { waitUntil: "networkidle" });
  await expect(page.getByTestId("worker-overall")).toBeVisible();
  await expect(page.getByTestId("schema-status")).toBeVisible();
});

test("command centre links to launch readiness", async ({ page }) => {
  await enforceReadOnly(page);
  await page.goto("/dashboard", { waitUntil: "networkidle" });
  await page.getByRole("link", { name: /launch centre/i }).first().click();
  await expect(page.getByRole("heading", { name: "Launch centre", exact: true })).toBeVisible();
  await assertNoHorizontalOverflow(page);
});

 test("mobile workspace navigation is searchable and dismissible", async ({ page }) => {
  test.skip((page.viewportSize()?.width ?? 1280) >= 768, "Mobile navigation only");
  await enforceReadOnly(page);
  await page.goto("/dashboard", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", {name:"Business command centre"})).toBeVisible();
  await page.getByRole("navigation", {name:"Primary"}).getByRole("button", {name:"More"}).click();
  const menu = page.getByRole("dialog", {name:"Menu"});
  await expect(menu).toBeVisible();
  await menu.getByRole("textbox", {name:"Find a department"}).fill("quot");
  await expect(menu.getByRole("link").first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(menu).not.toBeVisible();
  await assertNoHorizontalOverflow(page);
});

test("Alex Growth Engine is approval-only, without fabricated financial ROI", async ({ page }) => {
  const blocked = await enforceReadOnly(page);
  await page.goto("/dashboard/marketing/growth-engine", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Growth Engine" })).toBeVisible();
  await expect(page.getByText(/Approval-only · no ad spend/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Save Alex's campaign plan" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Load live Meta insights" })).toBeVisible();
  const body = await page.locator("main").innerText();
  expect(body).not.toMatch(/Actual profit: £[0-9]|Guaranteed ROI/i);
  expect(blocked).toEqual([]);
});
