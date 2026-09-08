import { expect, type Page } from "@playwright/test";

export async function skipFirstRunGuide(page: Page) {
  const guide = page.getByRole("dialog", { name: "De l’image au résultat, sans quitter ce Mac" });
  await expect(guide).toBeVisible();
  await guide.getByRole("button", { name: "Passer le guide" }).click();
  await expect(guide).toBeHidden();
}
