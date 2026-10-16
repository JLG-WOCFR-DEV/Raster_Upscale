import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

interface Scenario {
  prepared?: boolean;
  installed?: boolean;
  incompatible?: boolean;
  external?: boolean;
  invalidOverride?: boolean;
  interrupted?: boolean;
  weights?: boolean;
  metal?: boolean;
  cancelPreparation?: boolean;
  lostInstallResponse?: boolean;
  busyRemoval?: boolean;
}

declare global {
  interface Window {
    __seedvr2Test: {
      calls: Array<{ command: string; acceptedLicenseSet?: string; removeDownloads?: boolean }>;
      hash: string;
      release: () => void;
      statusReads: number;
    };
  }
}

async function openRuntime(page: Page, scenario: Scenario = {}) {
  await page.addInitScript((scenario) => {
    localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    let prepared = scenario.prepared ?? false;
    let installed = scenario.installed ?? false;
    let cancelled = false;
    let callbackId = 0;
    const callbacks = new Map<number, (payload: unknown) => void>();
    let release = () => {};
    let gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    window.__seedvr2Test = {
      calls: [],
      hash: "a".repeat(64),
      release: () => release(),
      statusReads: 0,
    };
    const licenses = {
      code: [],
      weights: [],
      baseModels: [],
      vae: [],
      tokenizer: [],
      data: [],
      other: [],
    };
    const plan = () => ({
      schema_version: 1,
      prepared,
      download_bytes: prepared ? 0 : 100_000,
      unpacked_bytes: prepared ? 200_000 : null,
      required_free_bytes: prepared ? 300_000 : null,
      license_set_sha256: prepared ? window.__seedvr2Test.hash : null,
      notices: prepared
        ? [
            {
              artifact: "python-runtime.tar.gz",
              sha256: "b".repeat(64),
              documents: [
                { path: "LICENSE-PYTHON", text: "Texte intégral licence Python fixture" },
                { path: "LICENSE-MLX", text: "Texte intégral licence MLX fixture" },
              ],
            },
          ]
        : [],
    });
    const status = () => ({
      schema_version: 1,
      managed: {
        state: installed ? "verified" : scenario.interrupted ? "interrupted" : "missing",
        runtime_ready: installed,
        last_operation: scenario.interrupted
          ? { state: "interrupted", error: "Tentative arrêtée" }
          : null,
      },
      selection: {
        source: scenario.invalidOverride
          ? null
          : scenario.external
            ? "environment"
            : installed
              ? "managed"
              : null,
        ...(scenario.invalidOverride
          ? { error: "RASTER_UPSCALE_MFLUX_PYTHON explicite invalide ; aucun repli" }
          : {}),
      },
    });
    const catalog = () => ({
      count: 1,
      cache: "/mock/cache",
      cacheSizeBytes: 0,
      freeSpaceBytes: 20 * 1024 ** 3,
      models: [
        {
          id: "mflux-seedvr2-3b",
          displayName: "SeedVR2 3B",
          status: "experimental",
          adapter: "mflux-seedvr2-3b",
          appSupported: true,
          runtimeAvailable: scenario.metal ?? false,
          runtimeDetail: scenario.metal ? "Metal disponible" : "Sonde Metal indisponible",
          modelContract: {
            family: "SeedVR2",
            domains: ["photo"],
            nativeScales: [2, 4],
            arbitraryTargetSize: false,
            channels: { input: ["rgb"], output: ["rgb"], alpha: "preserve" },
            tiling: { pixel: true, latent: false, vae: true },
            controls: [],
          },
          runtimeContract: {
            id: "seedvr2",
            framework: "MLX",
            execution: "local",
            providers: [{ id: "mlx", device: "Metal", dtypes: ["fp16"] }],
            conversion: { mode: "none", format: null, cacheable: false },
            cache: { mode: "local", scope: "model", keyFields: [] },
          },
          readiness: {
            schemaVersion: 1,
            modelId: "mflux-seedvr2-3b",
            conditions: [],
            installed: scenario.weights ?? false,
            verified: scenario.weights ?? false,
            runtimeReady: installed && scenario.weights && scenario.metal,
            runtimeAvailable: scenario.metal ?? false,
            runtimeDetail: "Sonde distincte",
            licenseResolved: true,
            assets: [],
            licenses,
            storage: {
              cacheRoot: "/mock/cache",
              cacheSizeBytes: 0,
              freeSpaceBytes: 20 * 1024 ** 3,
              requiredDownloadBytes: 7_000_000_000,
              fitsAvailableSpace: true,
            },
          },
        },
      ],
    });
    Object.defineProperty(window, "__TAURI_INTERNALS__", {
      value: {
        metadata: { currentWindow: { label: "main" }, currentWebview: { label: "main" } },
        transformCallback: (callback: (payload: unknown) => void) => {
          callbacks.set(++callbackId, callback);
          return callbackId;
        },
        unregisterCallback: (id: number) => callbacks.delete(id),
        invoke: async (
          command: string,
          args?: {
            onEvent?: { id?: number };
            operationId?: string;
            acceptedLicenseSet?: string;
            removeDownloads?: boolean;
          },
        ) => {
          window.__seedvr2Test.calls.push({
            command,
            ...(args?.acceptedLicenseSet ? { acceptedLicenseSet: args.acceptedLicenseSet } : {}),
            ...(args?.removeDownloads !== undefined
              ? { removeDownloads: args.removeDownloads }
              : {}),
          });
          if (command === "discover_latest_upscale_run") return null;
          if (command === "plugin:event|listen") return 1;
          if (command === "plugin:event|unlisten") return null;
          if (command === "probe_upscale_runtime")
            return { available: false, detail: "Fixture sans traitement" };
          if (command === "list_model_catalog") return catalog();
          if (command === "seedvr2_runtime_status") {
            window.__seedvr2Test.statusReads += 1;
            return status();
          }
          if (command === "seedvr2_runtime_plan") {
            if (scenario.incompatible)
              throw new Error("SeedVR2 demande macOS 14.0 ou plus récent, en arm64 natif");
            return plan();
          }
          if (command === "cancel_upscale") {
            cancelled = true;
            release();
            return true;
          }
          if (command === "prepare_seedvr2_runtime" || command === "install_seedvr2_runtime") {
            const callback = args?.onEvent?.id ? callbacks.get(args.onEvent.id) : undefined;
            callback?.({
              index: 0,
              message: {
                operationId: args?.operationId,
                event: "progress",
                phase: command === "prepare_seedvr2_runtime" ? "download" : "verify",
                current: command === "prepare_seedvr2_runtime" ? 40_000 : 1,
                total: command === "prepare_seedvr2_runtime" ? 100_000 : 1,
                unit: "bytes",
                elapsedSeconds: 1,
                phaseElapsedSeconds: 1,
                etaSeconds: null,
                etaIsEstimate: false,
                message:
                  command === "prepare_seedvr2_runtime"
                    ? "python-runtime.tar.gz"
                    : "Vérification complète, activation en attente",
              },
            });
            if (command === "prepare_seedvr2_runtime" && scenario.cancelPreparation && !cancelled)
              await gate;
            if (cancelled) {
              cancelled = false;
              gate = Promise.resolve();
              throw new Error("Préparation annulée ; reprendre les archives partielles");
            }
            if (command === "prepare_seedvr2_runtime") {
              prepared = true;
              return plan();
            }
            if (args?.acceptedLicenseSet !== window.__seedvr2Test.hash)
              throw new Error("Dossier accepté différent du dossier courant");
            await gate;
            installed = true;
            if (scenario.lostInstallResponse) throw new Error("Réponse perdue après activation");
            return status();
          }
          if (command === "remove_seedvr2_runtime") {
            if (scenario.busyRemoval) throw new Error("Runtime occupé par une inférence");
            installed = false;
            return status();
          }
          throw new Error(`Commande inattendue : ${command}`);
        },
      },
    });
    Object.defineProperty(window, "__TAURI_EVENT_PLUGIN_INTERNALS__", {
      value: { unregisterListener: () => {} },
    });
  }, scenario);
  await page.goto("/");
  await page.getByRole("button", { name: "Modèles", exact: true }).click();
  const panel = page.getByRole("region", { name: "Installation du runtime SeedVR2" });
  await expect(panel.getByRole("button", { name: "Relire l’état du runtime" })).toBeEnabled();
  return panel;
}

test("prepares notices explicitly, requires their acceptance, and waits past verify 100%", async ({
  page,
}) => {
  const panel = await openRuntime(page);
  await expect(panel.getByText(/Manquants ou non vérifiés/)).toBeVisible();
  expect(
    await page.evaluate(() =>
      window.__seedvr2Test.calls.some(
        ({ command }) => command.includes("prepare_seedvr2") || command.includes("install_seedvr2"),
      ),
    ),
  ).toBe(false);
  await panel.getByRole("button", { name: /Préparer ou reprendre/ }).click();
  const acceptance = panel.getByRole("checkbox", { name: /J’accepte les licences/ });
  await expect(acceptance).not.toBeChecked();
  await expect(panel.getByRole("button", { name: "Installer le runtime accepté" })).toBeDisabled();
  await panel.getByText("Consulter toutes les notices du runtime").click();
  await panel.getByText("python-runtime.tar.gz · 2 notices").click();
  await panel.getByText("LICENSE-MLX", { exact: true }).click();
  await expect(panel.getByRole("textbox", { name: "Notice LICENSE-MLX" })).toHaveValue(
    "Texte intégral licence MLX fixture",
  );
  await acceptance.check();
  await panel.getByRole("button", { name: "Installer le runtime accepté" }).click();
  await expect(panel.getByText("Vérification complète, activation en attente")).toBeVisible();
  await expect(panel.getByText("Installé, intégrité vérifiée.", { exact: true })).toBeHidden();
  await page.evaluate(() => window.__seedvr2Test.release());
  await expect(panel.getByText("Installé, intégrité vérifiée.", { exact: true })).toBeVisible();
  await expect(panel.getByText(/Manquants ou non vérifiés/)).toBeVisible();
  expect(
    await page.evaluate(() =>
      window.__seedvr2Test.calls
        .filter(({ command }) => command === "install_seedvr2_runtime")
        .map(({ acceptedLicenseSet }) => acceptedLicenseSet),
    ),
  ).toEqual(["a".repeat(64)]);
  expect(
    await page.evaluate(() =>
      window.__seedvr2Test.calls.some(
        ({ command }) => command === "download_model_asset" || command === "execute_upscale",
      ),
    ),
  ).toBe(false);
});

test("invalidates acceptance when the displayed license fingerprint changes", async ({ page }) => {
  const panel = await openRuntime(page, { prepared: true });
  const checkbox = panel.getByRole("checkbox", { name: /J’accepte les licences/ });
  await checkbox.check();
  await page.evaluate(() => {
    window.__seedvr2Test.hash = "c".repeat(64);
  });
  await panel.getByRole("button", { name: "Relire l’état du runtime" }).click();
  await expect(checkbox).not.toBeChecked();
  await expect(panel.getByRole("button", { name: "Installer le runtime accepté" })).toBeDisabled();
  await expect(panel.getByText(new RegExp("c".repeat(64)))).toBeVisible();
  expect(
    await page.evaluate(() =>
      window.__seedvr2Test.calls.some(({ command }) => command === "install_seedvr2_runtime"),
    ),
  ).toBe(false);
});

test("refreshes the processing probe after reading the model inventory", async ({ page }) => {
  await openRuntime(page, { installed: true, weights: true, metal: true });
  expect(
    await page.evaluate(
      () =>
        window.__seedvr2Test.calls.filter(({ command }) => command === "probe_upscale_runtime")
          .length,
    ),
  ).toBe(1);
  await page.getByRole("button", { name: "Upscale", exact: true }).click();
  await expect
    .poll(() =>
      page.evaluate(
        () =>
          window.__seedvr2Test.calls.filter(({ command }) => command === "probe_upscale_runtime")
            .length,
      ),
    )
    .toBe(2);
});

test("cancels preparation and resumes verified partial archives on explicit action", async ({
  page,
}) => {
  const panel = await openRuntime(page, { cancelPreparation: true });
  await panel.getByRole("button", { name: /Préparer ou reprendre/ }).click();
  await expect(panel.getByText("python-runtime.tar.gz", { exact: true })).toBeVisible();
  await expect(panel.getByText(/Fichier courant :/)).toBeVisible();
  await panel.getByRole("button", { name: "Annuler l’opération runtime" }).click();
  await expect(panel.getByRole("alert")).toContainText("Préparation annulée");
  await panel.getByRole("button", { name: /Préparer ou reprendre/ }).click();
  await expect(panel.getByRole("checkbox", { name: /J’accepte les licences/ })).not.toBeChecked();
});

test("refuses an incompatible host without starting a preparation", async ({ page }) => {
  const panel = await openRuntime(page, { incompatible: true });
  await expect(panel.getByRole("alert")).toContainText("arm64 natif");
  await expect(panel.getByRole("button", { name: /Préparer ou reprendre/ })).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Installer le runtime accepté" })).toHaveCount(0);
});

test("retains a prior active installation after a lost response and reports a blocked removal", async ({
  page,
}) => {
  const panel = await openRuntime(page, {
    prepared: true,
    installed: true,
    interrupted: true,
    weights: true,
    metal: false,
    lostInstallResponse: true,
    busyRemoval: true,
  });
  await expect(panel.getByText(/Dernière tentative : interrompue/)).toBeVisible();
  await expect(panel.getByText("Installé, intégrité vérifiée.", { exact: true })).toBeVisible();
  await expect(panel.getByText("Vérifiés dans le catalogue local.", { exact: true })).toBeVisible();
  await expect(panel.getByText(/Sonde Metal indisponible/)).toBeVisible();
  await panel.getByRole("checkbox", { name: /J’accepte les licences/ }).check();
  await panel.getByRole("button", { name: "Installer le runtime accepté" }).click();
  await page.evaluate(() => window.__seedvr2Test.release());
  await expect(panel.getByRole("alert")).toContainText("Réponse perdue");
  await expect(panel.getByText("Installé, intégrité vérifiée.", { exact: true })).toBeVisible();
  await panel.getByText("Retirer le runtime géré…", { exact: true }).click();
  await panel.getByRole("checkbox", { name: /Je confirme le retrait/ }).check();
  await panel.getByRole("button", { name: "Confirmer le retrait du runtime" }).click();
  await expect(panel.getByRole("alert")).toContainText("Runtime occupé");
  await expect(panel.getByText("Installé, intégrité vérifiée.", { exact: true })).toBeVisible();
});

test("confirms managed removal separately and preserves external selection and weights", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const panel = await openRuntime(page, {
    prepared: true,
    installed: true,
    external: true,
    weights: true,
    metal: true,
  });
  await page.screenshot({ path: path.resolve("../output/r16-03c/runtime-desktop.png") });
  await page.setViewportSize({ width: 760, height: 900 });
  await panel
    .getByRole("heading", { name: "Installer Créatif IA sur ce Mac" })
    .evaluate((heading) => heading.scrollIntoView({ block: "start" }));
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: path.resolve("../output/r16-03c/runtime-narrow.png") });
  await panel.getByText("Retirer le runtime géré…", { exact: true }).click();
  const removal = panel.getByRole("button", { name: "Confirmer le retrait du runtime" });
  await expect(removal).toBeDisabled();
  await panel.getByRole("checkbox", { name: /Je confirme le retrait/ }).check();
  await removal.click();
  await expect(panel.getByText("Non prêt · absent", { exact: true })).toBeVisible();
  await expect(panel.getByText("Interpréteur externe explicite", { exact: true })).toBeVisible();
  await expect(panel.getByText("Vérifiés dans le catalogue local.", { exact: true })).toBeVisible();
  expect(
    await page.evaluate(() =>
      window.__seedvr2Test.calls
        .filter(({ command }) => command === "remove_seedvr2_runtime")
        .map(({ removeDownloads }) => removeDownloads),
    ),
  ).toEqual([false]);
});

for (const scenario of [{ external: true }, { installed: true, invalidOverride: true }]) {
  test(`keeps external selection explicit without silent fallback ${JSON.stringify(scenario)}`, async ({
    page,
  }) => {
    const panel = await openRuntime(page, scenario);
    await expect(
      panel.getByText(
        scenario.external
          ? "Interpréteur externe explicite"
          : /RASTER_UPSCALE_MFLUX_PYTHON explicite invalide/,
      ),
    ).toBeVisible();
    const reads = await page.evaluate(() => window.__seedvr2Test.statusReads);
    await page.getByRole("button", { name: "Bibliothèque", exact: true }).click();
    await page.getByRole("button", { name: "Modèles", exact: true }).click();
    await expect(panel.getByRole("button", { name: "Relire l’état du runtime" })).toBeEnabled();
    expect(await page.evaluate(() => window.__seedvr2Test.statusReads)).toBe(reads + 1);
  });
}
