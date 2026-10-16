import { expect, test } from "@playwright/test";
import { skipFirstRunGuide } from "./helpers";

test("keeps the essential activity wheel moving with reduced motion", async ({ page }) => {
  let releaseManifest = () => {};
  const manifestGate = new Promise<void>((resolve) => {
    releaseManifest = resolve;
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/fixtures/evidence-root/manifest.json", async (route) => {
    await manifestGate;
    await route.continue();
  });

  await page.goto("/");
  await skipFirstRunGuide(page);
  await page.getByRole("button", { name: "Bibliothèque", exact: true }).click();

  const spinner = page.locator('[data-activity-spinner="true"]').first();
  await expect(spinner).toBeVisible();
  const animation = await spinner.evaluate((element) => {
    const style = window.getComputedStyle(element);
    return { duration: style.animationDuration, name: style.animationName };
  });
  expect(animation.name).not.toBe("none");
  expect(Number.parseFloat(animation.duration)).toBeGreaterThanOrEqual(1.5);

  releaseManifest();
  await expect(page.getByText("Fixture macOS", { exact: false })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Résultat", exact: true })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Source", exact: true })).toBeVisible();
});

test("reopens or prepares a verified local treatment from history without auto-running", async ({
  page,
}) => {
  const fixtureUrl =
    "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png";
  await page.addInitScript((assetUrl) => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    const root = "/mock/evidence";
    const batchPath = `${root}/batch-local`;
    const runPath = `${batchPath}/runs/run-local`;
    const files: Record<string, string> = {
      [`${batchPath}/batch.json`]: JSON.stringify({
        schema_version: 5,
        batch_id: "batch-local",
        created_at: "2026-08-30T12:00:00Z",
        status: "succeeded",
        model_id: "lanczos",
        device: "cpu",
        dtype: "uint8",
        items: [{ status: "succeeded" }],
      }),
      [`${runPath}/run.json`]: JSON.stringify({
        schema_version: 6,
        run_id: "run-local",
        created_at: "2026-08-30T11:59:00Z",
        status: "succeeded",
        request: { model_id: "lanczos", device: "cpu", dtype: "uint8" },
      }),
    };
    const directories: Record<
      string,
      Array<{ name: string; isFile: boolean; isDirectory: boolean; isSymlink: boolean }>
    > = {
      [root]: [{ name: "batch-local", isFile: false, isDirectory: true, isSymlink: false }],
      [batchPath]: [
        { name: "batch.json", isFile: true, isDirectory: false, isSymlink: false },
        { name: "runs", isFile: false, isDirectory: true, isSymlink: false },
      ],
      [`${batchPath}/runs`]: [
        { name: "run-local", isFile: false, isDirectory: true, isSymlink: false },
      ],
      [runPath]: [{ name: "run.json", isFile: true, isDirectory: false, isSymlink: false }],
    };
    const inspection = {
      source: {
        path: "/mock/source/affiche.png",
        fileName: "affiche.png",
        extension: "png",
        sizeBytes: 12_345,
      },
      outputRoot: "/mock/output",
      result: {
        runId: "run-local",
        runDirectory: batchPath,
        outputPath: "/mock/output/affiche-upscaled-4x.webp",
        jobJournal: `${batchPath}/job.json`,
        status: "succeeded",
        scale: 4,
        durationMs: 1_250,
        reproducibilityStatus: "verified",
        qualityMetrics: {},
        runtime: {
          status: "verified",
          runtimeId: "pillow-cpu",
          framework: "Pillow",
          provider: "Pillow",
          device: "cpu",
          dtype: "uint8",
        },
        outputFormat: "webp",
        outputWidth: 640,
        outputHeight: 480,
        outputSizeBytes: 24_690,
        conflictAction: "use",
        deliveryVerificationStatus: "verified",
        engineId: "lanczos",
        intent: "faithful",
        domain: "illustration-screen",
      },
    };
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
        invoke: async (
          command: string,
          args?: { options?: { directory?: boolean }; path?: string; paths?: string[] },
        ) => {
          if (command === "discover_latest_upscale_run") return null;
          if (command === "plugin:event|listen") return 1;
          if (command === "plugin:event|unlisten") return null;
          if (command === "plugin:dialog|open") return root;
          if (command === "plugin:path|join") {
            return (args?.paths ?? []).join("/").replaceAll(/\/{2,}/g, "/");
          }
          if (command === "plugin:fs|read_dir") return directories[args?.path ?? ""] ?? [];
          if (command === "plugin:fs|read_text_file") {
            return Array.from(new TextEncoder().encode(files[args?.path ?? ""] ?? ""));
          }
          if (command === "plugin:fs|stat") {
            return {
              isFile: true,
              isDirectory: false,
              isSymlink: false,
              size: files[args?.path ?? ""]?.length ?? 0,
              mtime: null,
              atime: null,
              birthtime: null,
              readonly: true,
              fileAttributes: null,
              dev: 0,
              ino: 0,
              mode: 0,
              nlink: 1,
              uid: 0,
              gid: 0,
              rdev: 0,
              blksize: 0,
              blocks: 0,
            };
          }
          if (command === "inspect_upscale_run") {
            window.localStorage.setItem("raster-upscale:history-inspected-path", args?.path ?? "");
            await new Promise((resolve) => window.setTimeout(resolve, 450));
            return inspection;
          }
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
                  device: "cpu",
                  dtype: "uint8",
                  detail: "Disponible",
                },
              ],
            };
          }
          if (command === "run_upscale") {
            window.localStorage.setItem("raster-upscale:history-auto-ran", "true");
            throw new Error("Le test ne doit pas lancer de traitement.");
          }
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
  await page.getByRole("button", { name: "Bibliothèque", exact: true }).click();
  await page.getByRole("button", { name: "Choisir un dossier" }).click();
  await page
    .getByRole("button", { name: /batch-local/ })
    .first()
    .click();
  const reopen = page.getByRole("button", { name: "Rouvrir le résultat" });
  await expect(reopen).toBeEnabled();
  await expect(page.getByText("Aucun traitement ne démarre automatiquement.")).toBeVisible();
  await reopen.click();
  await expect(page.getByText("Vérification des preuves locales…")).toBeVisible();
  await expect(reopen.locator("[data-activity-spinner='true']")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Upscale", exact: true })).toBeVisible();
  await expect(
    page.getByText(
      "Résultat rouvert depuis l’historique après vérification de la source, de la sortie et des empreintes.",
    ),
  ).toBeVisible();
  await expect(page.getByText("affiche-upscaled-4x.webp").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Afficher dans le Finder" })).toBeVisible();
  expect(
    await page.evaluate(() => localStorage.getItem("raster-upscale:history-inspected-path")),
  ).toBe("/mock/evidence/batch-local");
  expect(
    await page.evaluate(() => localStorage.getItem("raster-upscale:history-auto-ran")),
  ).toBeNull();

  await page.getByRole("button", { name: "Bibliothèque", exact: true }).click();
  await page
    .getByRole("button", { name: /batch-local/ })
    .first()
    .click();
  await page.getByRole("button", { name: "Préparer à nouveau" }).click();
  await expect(
    page.getByText(
      "Recette préparée depuis l’historique. Vérifie les réglages puis lance le traitement manuellement.",
    ),
  ).toBeVisible();
  await expect(page.getByText("affiche-upscaled-4x.webp").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Créer la version 4×" })).toBeVisible();
  expect(
    await page.evaluate(() => localStorage.getItem("raster-upscale:history-auto-ran")),
  ).toBeNull();
});

test("opens the committed macOS evidence fixture", async ({ page }) => {
  await page.goto("/");
  await skipFirstRunGuide(page);

  await page
    .getByRole("group", { name: "Niveau d’interface" })
    .getByRole("button", { name: "Lab", exact: true })
    .click();
  await page.getByRole("button", { name: "Sessions" }).click();
  await expect(page.getByRole("heading", { name: "Sessions", level: 1 })).toBeVisible();
  await expect(page.getByText("Fixture macOS", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: /macos-text-01/ })).toBeVisible();

  await page.getByRole("button", { name: /macos-text-01/ }).click();
  await expect(page.getByRole("heading", { name: "macos-text-01" })).toBeVisible();
  await expect(page.getByText("metrics.psnr_db")).toBeVisible();
  await page.getByRole("button", { name: "output_preview" }).click();
  await expect(page.getByRole("img", { name: /output_preview/ })).toBeVisible();

  await page.getByRole("button", { name: "Comparaisons" }).click();
  await expect(page.getByText(/compare uniquement la qualité des sorties/)).toBeVisible();
  await expect(page.getByRole("button", { name: /macos-output-compare/ })).toBeVisible();

  await page.getByRole("button", { name: "Journaux" }).click();
  await expect(page.getByRole("button", { name: /macos-review/ })).toBeVisible();
  await expect(page.getByText("Interrompu").first()).toBeVisible();
});
