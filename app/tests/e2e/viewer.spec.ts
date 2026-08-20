import { expect, test } from "@playwright/test";

test("opens the committed macOS evidence fixture", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Sessions" })).toBeVisible();
  await expect(page.getByText("Fixture macOS", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: /macos-text-01/ })).toBeVisible();

  await page.getByRole("button", { name: /macos-text-01/ }).click();
  await expect(page.getByRole("heading", { name: "macos-text-01" })).toBeVisible();
  await expect(page.getByText("metrics.psnr_db")).toBeVisible();
  await page.getByRole("button", { name: "output_preview" }).click();
  await expect(page.getByRole("img", { name: /output_preview/ })).toBeVisible();

  await page.getByRole("button", { name: "Compare" }).click();
  await expect(page.getByText(/compare uniquement la qualité des sorties/)).toBeVisible();
  await expect(page.getByRole("button", { name: /macos-output-compare/ })).toBeVisible();

  await page.getByRole("button", { name: "Jobs" }).click();
  await expect(page.getByRole("button", { name: /macos-review/ })).toBeVisible();
  await expect(page.getByText("Interrompu").first()).toBeVisible();
});
