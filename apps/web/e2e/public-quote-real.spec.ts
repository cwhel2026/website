import { test, expect, type Page } from "@playwright/test";

/** Real migrated API + database; no pricing mocks or customer photo uploads. */
async function openTarmacQuote(page: Page, condition: "good" | "minor") {
  await page.goto("/quote");
  const essential = page.getByRole("button", { name: "Essential only" });
  if (await essential.isVisible().catch(() => false)) await essential.click();
  await page.getByLabel("Postcode").fill("L39 2YG");
  await page.getByLabel("Town (optional)").fill("Ormskirk");
  await page.getByRole("button", { name: "Check coverage" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByPlaceholder("Length (m)").first().fill("10");
  await page.getByPlaceholder("Width (m)").first().fill("4");
  await page.getByRole("button", { name: "Continue" }).click();
  if (condition === "minor") {
    await page.getByRole("radio", { name: /Minor damage/ }).check();
  }
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("Your SurfaceCoat quotation", { exact: true })).toBeVisible({ timeout: 30_000 });
  await page.getByText("View price breakdown", { exact: true }).click();
  await expect(page.getByText("Original restoration price")).toBeVisible();
  await expect(page.getByText("Discounted restoration price")).toBeVisible();
  await expect(page.getByText("Total quotation")).toBeVisible();
  await expect(page.getByRole("button", { name: "Upload driveway photos" })).toHaveCount(0);
}

test("undamaged tarmac retains the existing booking request journey without photo friction", async ({ page }) => {
  await openTarmacQuote(page, "good");
  await expect(page.getByText("Included repair allowance")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Happy with my price" })).toBeVisible();
  await page.getByRole("button", { name: "Happy with my price" }).click();
  await page.getByLabel("Your name").fill("Good Driveway Test");
  await page.getByLabel("Email").fill("good.driveway@example.co.uk");
  await page.getByLabel("Telephone").fill("07123456789");
  await page.getByLabel("Property address").fill("1 Test Lane");
  await page.getByRole("button", { name: "Send my enquiry" }).click();
  const problem = page.locator("p.text-red-700");
  const heading = page.getByRole("heading", { name: "Thank you for choosing SurfaceCoat" });
  await expect(heading.or(problem)).toBeVisible({ timeout: 30_000 });
  if (await problem.isVisible()) throw new Error(await problem.innerText());
  await expect(page.getByText(/No appointment is confirmed/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Add photographs later" })).toHaveCount(0);
});

test("minor tarmac damage receives separate provisional repair estimate and human follow-up", async ({ page }) => {
  await openTarmacQuote(page, "minor");
  await expect(page.getByText("Included repair allowance", { exact: true })).toBeVisible();
  await expect(page.getByText(/Your quotation includes a repair allowance/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Happy with my price" })).toHaveCount(0);
  await page.getByRole("button", { name: "Confirm my repair costs" }).click();
  await page.getByLabel("Your name").fill("Repair Review Test");
  await page.getByLabel("Email").fill("repair.review@example.co.uk");
  await page.getByLabel("Telephone").fill("07123456789");
  await page.getByLabel("Property address").fill("2 Test Lane");
  await page.getByRole("button", { name: "Send my repair review request" }).click();
  const problem = page.locator("p.text-red-700");
  const heading = page.getByRole("heading", { name: "Thank you for choosing SurfaceCoat" });
  await expect(heading.or(problem)).toBeVisible({ timeout: 30_000 });
  if (await problem.isVisible()) throw new Error(await problem.innerText());
  await expect(page.getByText(/We review your photographs/i)).toBeVisible();
  await expect(page.getByText(/confirm whether any additional repair costs are necessary/i)).toBeVisible();
  await expect(page.getByRole("link", { name: "Add photographs later" })).toHaveCount(0);
});
