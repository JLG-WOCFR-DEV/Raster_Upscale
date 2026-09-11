import { expect, test } from "@playwright/test";
import { skipFirstRunGuide } from "./helpers";

test("persists the workspace depth across local processing screens", async ({ page }) => {
  await page.goto("/");
  await skipFirstRunGuide(page);

  let modeSwitch = page.getByRole("group", { name: "Niveau d’interface" });
  await modeSwitch.getByRole("button", { name: "Lab", exact: true }).click();
  await expect(page.getByText("Diagnostic local", { exact: true })).toBeVisible();

  await page.reload();
  await expect(
    page.getByRole("dialog", { name: "De l’image au résultat, sans quitter ce Mac" }),
  ).toBeHidden();
  modeSwitch = page.getByRole("group", { name: "Niveau d’interface" });
  await expect(modeSwitch.getByRole("button", { name: "Lab", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );

  await page.getByRole("button", { name: "File d’attente" }).click();
  await expect(page.getByText("Chargement de l’écran local…")).toBeHidden({ timeout: 15_000 });
  await expect(page.getByText("Diagnostic local", { exact: true })).toBeVisible();
  modeSwitch = page.getByRole("group", { name: "Niveau d’interface" });
  await modeSwitch.getByRole("button", { name: "Simple", exact: true }).click();
  await expect(page.getByText("Diagnostic local", { exact: true })).toBeHidden();

  await page.reload();
  modeSwitch = page.getByRole("group", { name: "Niveau d’interface" });
  await expect(modeSwitch.getByRole("button", { name: "Simple", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});

test("groups evidence in a four-destination Simple navigation at narrow width", async ({
  page,
}) => {
  await page.setViewportSize({ width: 760, height: 800 });
  await page.goto("/");
  await skipFirstRunGuide(page);

  const navigation = page.getByRole("navigation", { name: "Navigation principale" });
  await expect(navigation.getByRole("button")).toHaveCount(4);
  await expect(navigation.getByRole("button", { name: "Upscale", exact: true })).toBeVisible();
  await expect(
    navigation.getByRole("button", { name: "File d’attente", exact: true }),
  ).toBeVisible();
  const library = navigation.getByRole("button", { name: "Bibliothèque", exact: true });
  await expect(library).toBeVisible();
  await expect(navigation.getByRole("button", { name: "Modèles", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "Sessions", exact: true })).toHaveCount(0);

  await library.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Chargement de l’écran local…")).toBeHidden({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "Bibliothèque", exact: true })).toBeVisible();

  const modeSwitch = page.getByRole("group", { name: "Niveau d’interface" });
  await modeSwitch.getByRole("button", { name: "Lab", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Historique", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button")).toHaveCount(7);
  await expect(navigation.getByRole("button", { name: "Sessions", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "Comparaisons", exact: true })).toBeVisible();
  await expect(library).toHaveCount(0);

  await modeSwitch.getByRole("button", { name: "Simple", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Bibliothèque", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button")).toHaveCount(4);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
});
