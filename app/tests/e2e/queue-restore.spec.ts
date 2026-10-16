import { expect, test, type Page } from "@playwright/test";

const mixedBatch = {
  batchId: "batch-restore-mixed",
  batchDirectory: "/mock/relocated-batch",
  jobJournal: "/mock/relocated-batch/job.json",
  status: "succeeded",
  scale: 2,
  outputFormat: "png",
  outputRoot: "/mock/outputs",
  engineId: "lanczos",
  intent: "faithful",
  domain: "photo",
  durationMs: 800,
  reproducibilityStatus: "verified",
  runtime: {
    status: "ready",
    runtimeId: "pillow-cpu",
    framework: "Pillow",
    provider: "Pillow",
    device: "CPU",
    dtype: "uint8",
  },
  succeeded: 2,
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
    {
      itemId: "item-000002",
      sourcePath: "/mock/source/photo.png",
      fileName: "photo.png",
      sourceWidth: 160,
      sourceHeight: 120,
      targetWidth: 320,
      targetHeight: 240,
      status: "succeeded",
      outputPath: "/mock/outputs/photo-upscaled-2x.jpg",
      outputSizeBytes: 2048,
      outputWidth: 320,
      outputHeight: 240,
      outputFormat: "jpeg",
      deliverySource: "override",
      conflictAction: "use",
      deliveryVerificationStatus: "verified",
      error: null,
      attemptCount: 1,
    },
  ],
};

async function installRestoreMock(page: Page, result: typeof mixedBatch) {
  await page.addInitScript((nextResult) => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    window.localStorage.setItem("raster-upscale:last-batch", "/mock/missing-batch");
    const commands: string[] = [];
    let dialogCalls = 0;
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
          commands.push(command);
          window.localStorage.setItem("batch-restore:commands", JSON.stringify(commands));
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
          if (command === "plugin:dialog|open") {
            dialogCalls += 1;
            return dialogCalls === 1 ? null : "/mock/relocated-batch";
          }
          if (command === "inspect_upscale_batch") {
            if (args?.path === "/mock/relocated-batch") return nextResult;
            throw new Error(
              "file d’attente locale inaccessible : No such file or directory (os error 2)",
            );
          }
          throw new Error(`Commande Tauri inattendue : ${command}`);
        },
      },
    });
    Object.defineProperty(window, "__TAURI_EVENT_PLUGIN_INTERNALS__", {
      configurable: true,
      value: { unregisterListener: () => {} },
    });
  }, result);
}

async function openQueue(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "File d’attente" }).click();
  await expect(page.getByRole("button", { name: "Reprendre une file" })).toBeVisible({
    timeout: 20_000,
  });
}

test("explains a missing last batch and restores a mixed queue without launching", async ({
  page,
}) => {
  await installRestoreMock(page, mixedBatch);
  await openQueue(page);
  await expect(
    page.getByRole("heading", { name: "File introuvable à l’emplacement précédent" }),
  ).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => window.localStorage.getItem("raster-upscale:last-batch")))
    .toBe("/mock/missing-batch");

  await page.getByRole("button", { name: "Réessayer" }).click();
  await expect(
    page.getByRole("heading", { name: "File introuvable à l’emplacement précédent" }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Relocaliser…" }).click();
  await expect(
    page.getByRole("heading", { name: "File introuvable à l’emplacement précédent" }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Relocaliser…" }).click();
  await expect(page.getByText("formats mixtes")).toBeVisible();
  const durationTerm = page.getByText("Durée de la tentative", { exact: true });
  await expect(durationTerm.locator("xpath=following-sibling::dd[1]")).toHaveText("800 ms");
  await expect(page.getByText("affiche.png")).toBeVisible();
  await expect(page.getByText("photo.png")).toBeVisible();
  await expect(page.getByText(/320 × 240 · PNG/)).toBeVisible();
  await expect(page.getByText(/320 × 240 · JPEG/)).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "File introuvable à l’emplacement précédent" }),
  ).toBeHidden();
  await expect
    .poll(() => page.evaluate(() => window.localStorage.getItem("raster-upscale:last-batch")))
    .toBe("/mock/relocated-batch");

  const commands = await page.evaluate(() =>
    JSON.parse(localStorage.getItem("batch-restore:commands") ?? "[]"),
  );
  expect(commands).not.toContain("run_upscale_batch");
  expect(commands).not.toContain("run_upscale");
  expect(commands).toContain("inspect_upscale_batch");
});

test("forgets only the last-batch shortcut without launching", async ({ page }) => {
  await installRestoreMock(page, mixedBatch);
  await openQueue(page);
  await expect(
    page.getByRole("heading", { name: "File introuvable à l’emplacement précédent" }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Oublier le raccourci vers la dernière file" }).click();
  await expect(
    page.getByRole("heading", { name: "File introuvable à l’emplacement précédent" }),
  ).toBeHidden();
  await expect
    .poll(() => page.evaluate(() => window.localStorage.getItem("raster-upscale:last-batch")))
    .toBeNull();

  const commands = await page.evaluate(() =>
    JSON.parse(localStorage.getItem("batch-restore:commands") ?? "[]"),
  );
  expect(commands).not.toContain("run_upscale_batch");
  expect(commands).not.toContain("run_upscale");
  expect(commands).toContain("inspect_upscale_batch");
});

test("labels an unrecorded attempt duration when restoring a legacy queue", async ({ page }) => {
  await installRestoreMock(page, { ...mixedBatch, durationMs: 0 });
  await openQueue(page);
  await page.getByRole("button", { name: "Relocaliser…" }).click();
  await page.getByRole("button", { name: "Relocaliser…" }).click();
  const durationTerm = page.getByText("Durée de la tentative", { exact: true });
  await expect(durationTerm.locator("xpath=following-sibling::dd[1]")).toHaveText(
    "non enregistrée",
  );
});
