import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

async function skipFirstRunGuide(page: Page) {
  const guide = page.getByRole("dialog", { name: "De l’image au résultat, sans quitter ce Mac" });
  await expect(guide).toBeVisible();
  await guide.getByRole("button", { name: "Passer le guide" }).click();
  await expect(guide).toBeHidden();
}

test("guides the first local upscale and stays available from the toolbar", async ({ page }) => {
  await page.goto("/");

  const guide = page.getByRole("dialog", { name: "De l’image au résultat, sans quitter ce Mac" });
  await expect(guide).toBeVisible();
  await expect(guide.getByText("3 repères · moins d’une minute")).toBeVisible();
  await expect(guide.getByRole("listitem")).toHaveCount(3);
  await guide.getByRole("button", { name: "Passer le guide" }).click();
  await expect(guide).toBeHidden();

  await page.reload();
  await expect(guide).toBeHidden();
  const guideTrigger = page.getByRole("button", { name: "Afficher le guide de démarrage" });
  await guideTrigger.click();
  await expect(guide).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(guide).toBeHidden();
  await expect(guideTrigger).toBeFocused();

  await guideTrigger.click();
  await expect(guide).toBeVisible();
  await guide.getByRole("button", { name: "Déposer ma première image" }).click();
  await expect(
    page.getByRole("button", { name: "Déposer ou choisir une image à agrandir" }),
  ).toBeFocused();
});

test("prepares an image through the practical upscale surface", async ({ page }) => {
  await page.goto("/");
  await skipFirstRunGuide(page);

  await expect(page.getByRole("heading", { name: "Upscale" })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Déposer ou choisir une image à agrandir" }),
  ).toBeVisible();
  await page.getByText("Diagnostic local", { exact: true }).click();
  await expect(page.getByText("Le traitement réel s’exécute dans l’app macOS.")).toBeVisible();

  await page
    .locator("#upscale-file-input")
    .setInputFiles(
      path.resolve(
        "public/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png",
      ),
    );

  await expect(page.getByText("output-preview.png").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Préparer l’upscale" })).toBeVisible();
  await expect(page.getByText("output-preview-upscaled-2x.png")).toBeVisible();
  await expect(page.getByText(/320 × 240 px/)).toBeVisible();
  const resourcePreflight = page.getByRole("region", {
    name: "Préflight des ressources de ce Mac",
  });
  await expect(resourcePreflight.getByText("Préflight Mac")).toBeVisible();
  await expect(resourcePreflight.getByText("900.0 Ko")).toBeVisible();
  await page.getByRole("button", { name: "4×", exact: true }).click();
  await expect(page.getByRole("button", { name: "4×", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(page.getByText("output-preview-upscaled-4x.png")).toBeVisible();
  await expect(page.getByText(/640 × 480 px/)).toBeVisible();
  await page.getByRole("button", { name: "JPEG", exact: true }).click();
  await expect(page.getByText("output-preview-upscaled-4x.jpg")).toBeVisible();
  await expect(page.getByText("Le traitement réel est disponible dans l’app macOS.")).toBeVisible();
});

test("opens the committed macOS evidence fixture", async ({ page }) => {
  await page.goto("/");
  await skipFirstRunGuide(page);

  await page.getByRole("button", { name: "Sessions" }).click();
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

  await page.getByRole("button", { name: "Journaux" }).click();
  await expect(page.getByRole("button", { name: /macos-review/ })).toBeVisible();
  await expect(page.getByText("Interrompu").first()).toBeVisible();
});
