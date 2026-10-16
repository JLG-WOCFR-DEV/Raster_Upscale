import { expect, test } from "@playwright/test";

test("keeps valid images when a bounded local queue preparation is partial", async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    const paths = [
      "/mock/01.png",
      "/mock/02.png",
      "/mock/03.png",
      "/mock/broken.png",
      "/mock/05.png",
      "/mock/06.png",
    ];
    let activePreparations = 0;
    let peakPreparations = 0;
    let brokenAttempts = 0;
    Object.defineProperty(window, "__TAURI_INTERNALS__", {
      configurable: true,
      value: {
        metadata: {
          currentWindow: { label: "main" },
          currentWebview: { label: "main" },
        },
        convertFileSrc: (path: string) => path,
        transformCallback: () => 1,
        unregisterCallback: () => {},
        invoke: async (command: string, args?: { path?: string }) => {
          if (command === "discover_latest_upscale_run") return null;
          if (command === "plugin:event|listen") return 1;
          if (command === "plugin:event|unlisten") return null;
          if (command === "probe_upscale_runtime") {
            return {
              available: true,
              version: "0.1.0-test",
              interpreter: "/mock/python",
              source: "fixture Playwright",
              totalMemoryBytes: 16 * 1024 ** 3,
              detail: "Runtime local simulé.",
              engines: [
                {
                  engineId: "lanczos",
                  label: "Lanczos local",
                  available: true,
                  experimental: false,
                  runtimeId: "pillow-cpu",
                  provider: "Pillow",
                  device: "CPU",
                  dtype: "uint8",
                  detail: "Disponible",
                },
              ],
            };
          }
          if (command === "plugin:dialog|open") return paths;
          if (command === "prepare_image") {
            const path = args?.path ?? "";
            activePreparations += 1;
            peakPreparations = Math.max(peakPreparations, activePreparations);
            window.localStorage.setItem("batch-preparation:peak", String(peakPreparations));
            await new Promise((resolve) => window.setTimeout(resolve, 350));
            activePreparations -= 1;
            if (path.endsWith("broken.png")) {
              brokenAttempts += 1;
              if (brokenAttempts === 1) throw new Error("Décodage local refusé.");
            }
            const fileName = path.split("/").at(-1) ?? path;
            return {
              path,
              fileName,
              extension: "png",
              sizeBytes: 1024,
              width: 160,
              height: 120,
            };
          }
          throw new Error(`Commande Tauri inattendue : ${command}`);
        },
      },
    });
    Object.defineProperty(window, "__TAURI_EVENT_PLUGIN_INTERNALS__", {
      configurable: true,
      value: { unregisterListener: () => {} },
    });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "File d’attente" }).click();
  await page.getByRole("button", { name: "Ajouter" }).click();
  await expect(page.getByText(/Préparation \d\/6/)).toBeVisible();
  await expect(page.locator("[data-activity-spinner='true']").first()).toBeVisible();
  await expect(page.getByText("5 images ajoutées · 1 ignorée")).toBeVisible();
  await expect(page.getByText(/broken.png.*Décodage local refusé/)).toBeVisible();
  await expect(page.getByText("5 images dans la file d’attente")).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => localStorage.getItem("batch-preparation:peak")))
    .toBe("4");

  await page.getByRole("button", { name: "Réessayer 1 fichier" }).click();
  await expect(page.getByText("6 images dans la file d’attente")).toBeVisible();
  await expect(page.getByText(/images? ignorées?/)).toBeHidden();
  await expect(page.getByText("6 images · 2× · PNG · destination à choisir")).toBeVisible();
});

test("compares a durable batch result and restores focus to its row", async ({ page }) => {
  const fixtureUrl =
    "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png";
  await page.addInitScript((assetUrl) => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    window.localStorage.setItem("raster-upscale:last-batch", "/mock/batch-compare");
    Object.defineProperty(window, "__TAURI_INTERNALS__", {
      configurable: true,
      value: {
        metadata: {
          currentWindow: { label: "main" },
          currentWebview: { label: "main" },
        },
        convertFileSrc: () => assetUrl,
        transformCallback: () => 1,
        unregisterCallback: () => {},
        invoke: async (command: string) => {
          if (command === "probe_upscale_runtime") {
            return {
              available: true,
              version: "0.1.0-test",
              interpreter: "/mock/python",
              source: "fixture Playwright",
              totalMemoryBytes: 16 * 1024 ** 3,
              detail: "Runtime local simulé pour le test navigateur.",
              engines: [
                {
                  engineId: "lanczos",
                  label: "Lanczos local",
                  available: true,
                  experimental: false,
                  runtimeId: "pillow-cpu",
                  provider: "Pillow",
                  device: "CPU",
                  dtype: "uint8",
                  detail: "Disponible",
                },
              ],
            };
          }
          if (command === "inspect_upscale_batch") {
            return {
              batchId: "batch-compare",
              batchDirectory: "/mock/batch-compare",
              jobJournal: "/mock/batch-compare/job.json",
              status: "succeeded",
              scale: 2,
              outputFormat: "png",
              outputRoot: "/mock/outputs",
              engineId: "lanczos",
              intent: "faithful",
              domain: "photo",
              durationMs: 1250,
              reproducibilityStatus: "verified",
              runtime: {
                status: "ready",
                runtimeId: "pillow-cpu",
                framework: "Pillow",
                provider: "Pillow",
                device: "CPU",
                dtype: "uint8",
              },
              succeeded: 1,
              failed: 0,
              skipped: 0,
              attempts: 1,
              items: [
                {
                  itemId: "item-000001",
                  sourcePath: "/mock/source/affiche.png",
                  fileName: "affiche.png",
                  sourceWidth: 160,
                  sourceHeight: 120,
                  targetWidth: 320,
                  targetHeight: 240,
                  status: "succeeded",
                  outputPath: "/mock/outputs/affiche-upscaled-2x.png",
                  outputSizeBytes: 4096,
                  outputWidth: 320,
                  outputHeight: 240,
                  outputFormat: "png",
                  deliverySource: "inherit",
                  conflictAction: "use",
                  deliveryVerificationStatus: "verified",
                  error: null,
                  attemptCount: 1,
                },
              ],
            };
          }
          if (command === "discover_latest_upscale_run") return null;
          if (command === "plugin:event|listen") return 1;
          if (command === "plugin:event|unlisten") return null;
          throw new Error(`Commande Tauri inattendue : ${command}`);
        },
      },
    });
    Object.defineProperty(window, "__TAURI_EVENT_PLUGIN_INTERNALS__", {
      configurable: true,
      value: { unregisterListener: () => {} },
    });
  }, fixtureUrl);

  await page.goto("/");
  await page.getByRole("button", { name: "File d’attente" }).click();
  await expect(page.getByText("1 image terminée").first()).toBeVisible();

  const compare = page.getByRole("button", { name: "Comparer" });
  await compare.click();
  const dialog = page.getByRole("dialog", { name: "Comparer affiche.png" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText(/Original 160 × 120 px/)).toBeVisible();
  await expect(dialog.getByRole("region", { name: "Comparateur avant et après" })).toBeVisible();
  await expect(dialog.getByRole("heading", { name: "Comparer affiche.png" })).toBeFocused();
  await expect(dialog.getByText("Maintenez Espace", { exact: true })).toBeVisible();
  await page.keyboard.down("Space");
  await expect(dialog.getByText("Main active", { exact: true })).toBeVisible();
  await page.keyboard.up("Space");

  const split = dialog.getByRole("button", { name: "Côte à côte" });
  await split.click();
  await expect(split).toHaveAttribute("aria-pressed", "true");
  await expect(dialog.getByRole("img", { name: "Avant : affiche.png" })).toBeVisible();
  await expect(dialog.getByRole("img", { name: "Après 2× : affiche.png" })).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(compare).toBeFocused();
});
