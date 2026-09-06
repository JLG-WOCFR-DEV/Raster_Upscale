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

  await expect(page.getByRole("heading", { name: "Upscale", exact: true })).toBeVisible();
  const modeSwitch = page.getByRole("group", { name: "Niveau d’interface" });
  const simpleMode = modeSwitch.getByRole("button", { name: "Simple", exact: true });
  const labMode = modeSwitch.getByRole("button", { name: "Lab", exact: true });
  await expect(simpleMode).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Diagnostic local", { exact: true })).toBeHidden();
  await expect(
    page.getByRole("button", { name: "Déposer ou choisir une image à agrandir" }),
  ).toBeVisible();

  await page
    .locator("#upscale-file-input")
    .setInputFiles(
      path.resolve(
        "public/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png",
      ),
    );

  await expect(page.getByText("output-preview.png").first()).toBeVisible();
  const settingsTitle = page.getByRole("heading", { name: "Préparer l’upscale" });
  await expect(settingsTitle).toBeVisible();
  await expect(settingsTitle).toBeFocused();
  await expect(page.getByText("output-preview-upscaled-2x.png")).toBeVisible();
  await expect(page.getByText(/320 × 240 px/)).toBeVisible();
  await expect(page.getByText("Moteur exact", { exact: true })).toBeHidden();
  await labMode.focus();
  await page.keyboard.press("Space");
  await expect(labMode).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Moteur exact", { exact: true })).toBeVisible();
  await page.getByText("Diagnostic local", { exact: true }).click();
  await expect(page.getByText("Le traitement réel s’exécute dans l’app macOS.")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Exporter un diagnostic expurgé…" }),
  ).toBeDisabled();
  await expect(
    page
      .getByRole("region", { name: "Diagnostic support expurgé" })
      .getByText(/Disponible dans l’app macOS/),
  ).toBeVisible();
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

  await page.setViewportSize({ width: 760, height: 900 });
  await page.getByRole("button", { name: "Dimensions personnalisées", exact: true }).click();
  const width = page.getByRole("textbox", { name: "Largeur en pixels (facultative)", exact: true });
  await width.fill("600");
  await expect(width).toHaveCSS("font-size", "15px");
  await width.scrollIntoViewIfNeeded();
  const run = page.getByRole("button", { name: "Choisir le dossier et vérifier", exact: true });
  await expect(run).toBeDisabled();
  await expect
    .poll(() =>
      run.evaluate((element) => {
        const bounds = element.getBoundingClientRect();
        return element.contains(
          document.elementFromPoint(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2),
        );
      }),
    )
    .toBe(true);
  await width.press("Enter");
  await expect(run).toBeDisabled();
  await expect(page.getByRole("heading", { name: "Préparer l’upscale" })).toBeVisible();
  await page.locator("summary").filter({ hasText: "Nommage et presets de livraison" }).click();
  await page
    .getByRole("combobox", { name: "Nommage du fichier", exact: true })
    .selectOption("custom");
  const naming = page.getByRole("textbox", { name: "Règle de nommage", exact: true });
  await expect(naming).toHaveCSS("font-size", "16px");
  await expect(naming).toHaveValue("{name}-{width}x{height}");
});

test("announces an 8-bit screen preview for a 16-bit Lanczos source", async ({ page }) => {
  const fixtureUrl =
    "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png";
  await page.addInitScript((assetUrl) => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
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
        invoke: async (command: string, args?: { options?: { directory?: boolean } }) => {
          if (command === "probe_upscale_runtime") {
            return {
              available: true,
              version: "0.5.0-test",
              interpreter: "/mock/python",
              source: "fixture Playwright",
              totalMemoryBytes: 24 * 1024 ** 3,
              detail: "Runtime local simulé.",
              engines: [
                {
                  engineId: "lanczos",
                  label: "Lanczos local",
                  available: true,
                  experimental: false,
                  runtimeId: "pillow-lanczos",
                  provider: "pillow-cpu",
                  device: "cpu",
                  dtype: "uint8",
                  detail: "Disponible",
                },
                {
                  engineId: "mflux-seedvr2-3b",
                  label: "SeedVR2 expérimental",
                  available: true,
                  experimental: true,
                  runtimeId: "mlx",
                  provider: "mlx",
                  device: "mlx",
                  dtype: "fp16",
                  detail: "Disponible",
                },
              ],
            };
          }
          if (command === "discover_latest_upscale_run") return null;
          if (command === "plugin:event|listen") return 1;
          if (command === "plugin:event|unlisten") return null;
          if (command === "plugin:dialog|open") {
            return args?.options?.directory ? "/mock/output" : "/mock/source/chart16.png";
          }
          if (command === "prepare_image") {
            return {
              path: "/mock/source/chart16.png",
              fileName: "chart16.png",
              extension: "png",
              sizeBytes: 48_000,
              width: 160,
              height: 120,
              bitDepth: 16,
              mode: "RGB",
              native16Admissible: true,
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
  }, fixtureUrl);

  await page.goto("/");
  await page.getByRole("button", { name: "Déposer ou choisir une image à agrandir" }).click();
  await expect(page.getByText("chart16.png").first()).toBeVisible();
  await expect(page.getByText(/PNG · .+ · 16 bits/)).toBeVisible();
  await expect(
    page.getByText(
      "Aperçu écran 8 bits. Le master reste 16 bits pour Lanczos PNG/TIFF ; ce n’est ni une preuve HDR ni une mesure native16.",
    ),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "JPEG", exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: "WEBP", exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: "PNG", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page.getByRole("button", { name: "Lab", exact: true }).click();
  await page.locator("summary").filter({ hasText: "Moteur exact" }).click();
  await expect(
    page.getByText(
      "Source 16 bits : SeedVR2 reste refusé. Lanczos native16 produit un master PNG/TIFF uint16.",
    ),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: /Détails IA/ })).toBeDisabled();
  await expect(page.getByText("Refusé sur une source 16 bits")).toBeVisible();
});

test("manages verified macOS model downloads and local files", async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    let verifiedAttempt = 0;
    let verifiedLab = false;
    let pickerAttempt = 0;
    let installAttempt = 0;
    let installedLocal = false;
    let removalAttempt = 0;
    let repairedLocal = false;
    let modelDownloadAttempt = 0;
    let modelDownloaded = false;
    let downloadCancelled = false;
    let callbackId = 0;
    const callbacks = new Map<number, (payload: unknown) => void>();
    const emptyLicenses = {
      code: [],
      weights: [],
      baseModels: [],
      vae: [],
      tokenizer: [],
      data: [],
      other: [],
    };
    const model = (
      id: string,
      displayName: string,
      appSupported: boolean,
      runtimeReady: boolean,
      assetState: "corrupt" | "missing" | "installed-unverified" | "verified" = "missing",
    ) => ({
      id,
      displayName,
      status: runtimeReady ? "ready" : "experimental",
      adapter: id,
      modelContract: {
        family: id,
        domains: ["photo"],
        nativeScales: [2, 4],
        arbitraryTargetSize: false,
        channels: { input: ["rgb"], output: ["rgb"], alpha: "preserve" },
        tiling: { pixel: true, latent: false, vae: false },
        controls: [],
      },
      runtimeContract: {
        id: `${id}-runtime`,
        framework: appSupported ? "Pillow" : "PyTorch",
        execution: "local",
        providers: [
          {
            id: appSupported ? "pillow-cpu" : "mps",
            device: appSupported ? "cpu" : "mps",
            dtypes: [appSupported ? "uint8" : "float16"],
          },
        ],
        conversion: { mode: "none", format: null, cacheable: false },
        cache: { mode: "shared", scope: "model", keyFields: ["revision"] },
      },
      runtimeAvailable: runtimeReady,
      runtimeDetail: runtimeReady ? "Runtime local disponible." : "Adaptateur non intégré.",
      readiness: {
        schemaVersion: 1,
        modelId: id,
        conditions: [],
        installed: appSupported ? runtimeReady : assetState !== "missing",
        verified: appSupported ? runtimeReady : assetState === "verified",
        runtimeReady,
        runtimeAvailable: runtimeReady,
        runtimeDetail: runtimeReady ? "Runtime local disponible." : "Adaptateur non intégré.",
        licenseResolved: true,
        assets: appSupported
          ? []
          : [
              {
                id: "weights",
                role: "weights",
                required: true,
                state: assetState,
                source: "https://example.invalid/model",
                revision: "commit-test",
                sha256: "a".repeat(64),
                filename: "model.safetensors",
                sizeBytes: 1024,
                installedSizeBytes: assetState === "missing" ? null : 1024,
                serialization: "safetensors",
                trust: "preferred",
                license: "MIT",
                licenseUrl: null,
                licenseStatus: "resolved",
                redistributable: true,
                commercialUse: true,
                verificationBasis: "manifest",
                reason: assetState === "missing" ? "Asset absent du cache local." : null,
              },
            ],
        licenses: {
          ...emptyLicenses,
          code: [
            {
              id: `${id}-code`,
              license: "MIT",
              status: "resolved",
              repository: null,
              revision: null,
              licenseUrl: null,
              redistributable: true,
              commercialUse: true,
            },
          ],
        },
        storage: {
          cacheRoot: "/Users/alice/.cache/raster-upscale",
          cacheSizeBytes: 4096,
          freeSpaceBytes: 20 * 1024 ** 3,
          requiredDownloadBytes: appSupported || assetState !== "missing" ? 0 : 1024,
          fitsAvailableSpace: true,
        },
      },
      appSupported,
    });

    Object.defineProperty(window, "__TAURI_INTERNALS__", {
      configurable: true,
      value: {
        metadata: {
          currentWindow: { label: "main" },
          currentWebview: { label: "main" },
        },
        convertFileSrc: (path: string) => path,
        transformCallback: (callback: (payload: unknown) => void) => {
          callbackId += 1;
          callbacks.set(callbackId, callback);
          return callbackId;
        },
        unregisterCallback: (id: number) => callbacks.delete(id),
        invoke: async (
          command: string,
          args?: {
            assetId?: string;
            modelId?: string;
            onEvent?: { id?: number };
            operationId?: string;
            replaceExisting?: boolean;
          },
        ) => {
          if (command === "discover_latest_upscale_run") return null;
          if (command === "plugin:event|listen") return 1;
          if (command === "plugin:event|unlisten") return null;
          if (command === "probe_upscale_runtime") {
            return {
              available: true,
              version: "0.5.0-test",
              interpreter: "/mock/python",
              source: "fixture Playwright",
              totalMemoryBytes: 24 * 1024 ** 3,
              detail: "Runtime local simulé.",
              engines: [],
            };
          }
          if (command === "list_model_catalog") {
            await new Promise((resolve) => window.setTimeout(resolve, 500));
            if (window.localStorage.getItem("model-catalog:fail-next") === "true") {
              window.localStorage.removeItem("model-catalog:fail-next");
              throw new Error("Cache momentanément indisponible.");
            }
            const mflux = model(
              "mflux-seedvr2-3b",
              "MFLUX SeedVR2 3B",
              true,
              modelDownloaded,
              modelDownloaded ? "verified" : "missing",
            );
            mflux.runtimeAvailable = true;
            mflux.runtimeDetail = "MLX local disponible.";
            mflux.readiness.installed = modelDownloaded;
            mflux.readiness.verified = modelDownloaded;
            mflux.readiness.runtimeReady = modelDownloaded;
            mflux.readiness.runtimeAvailable = true;
            mflux.readiness.runtimeDetail = "MLX local disponible.";
            mflux.readiness.assets = [
              {
                id: "seedvr2-transformer",
                role: "checkpoint",
                required: true,
                state: modelDownloaded ? "verified" : "missing",
                source: "https://huggingface.co/numz/SeedVR2_comfyUI",
                revision: "09ced71023636e9bc8cdf9cdecfb2625d1e691e8",
                sha256: "b".repeat(64),
                filename: "seedvr2_ema_3b_fp16.safetensors",
                sizeBytes: 10 * 1024,
                installedSizeBytes: modelDownloaded ? 10 * 1024 : null,
                serialization: "safetensors",
                trust: "preferred",
                license: "Apache-2.0",
                licenseUrl: "https://example.invalid/license",
                licenseStatus: "resolved",
                redistributable: true,
                commercialUse: true,
                verificationBasis: "manifest",
                reason: modelDownloaded ? null : "Asset absent du cache local.",
              },
            ];
            mflux.readiness.storage.requiredDownloadBytes = modelDownloaded ? 0 : 10 * 1024;
            const models = [
              model("lanczos", "Lanczos reference", true, true),
              mflux,
              model(
                "realplksr-x4",
                "Real-PLKSR ×4",
                false,
                false,
                installedLocal ? "verified" : "missing",
              ),
              model(
                "hash-fixture",
                "Hash fixture",
                false,
                false,
                verifiedLab ? "verified" : "installed-unverified",
              ),
              model(
                "repair-fixture",
                "Repair fixture",
                false,
                false,
                repairedLocal ? "verified" : "corrupt",
              ),
            ];
            return {
              models,
              count: models.length,
              cache: "/Users/alice/.cache/raster-upscale",
              cacheSizeBytes: 4096,
              freeSpaceBytes: 20 * 1024 ** 3,
            };
          }
          if (command === "plugin:dialog|open") {
            pickerAttempt += 1;
            return pickerAttempt === 1
              ? null
              : pickerAttempt === 2
                ? "/mock/wrong.safetensors"
                : "/mock/good.safetensors";
          }
          if (command === "install_local_model_asset") {
            installAttempt += 1;
            await new Promise((resolve) => window.setTimeout(resolve, 700));
            if (args?.modelId === "realplksr-x4" && installAttempt === 1) {
              throw new Error("SHA-256 does not match the manifest");
            }
            if (args?.modelId === "repair-fixture") {
              if (args.replaceExisting !== true) {
                throw new Error("Le remplacement explicite est absent.");
              }
              repairedLocal = true;
            } else {
              if (args?.replaceExisting !== false) {
                throw new Error("Une installation absente ne doit pas forcer le remplacement.");
              }
              installedLocal = true;
            }
            return {
              modelId: args?.modelId,
              assetId: args?.assetId,
              status: {
                modelId: args?.modelId,
                assetId: args?.assetId,
                state: "valid",
                expectedSha256: "a".repeat(64),
                actualSha256: "a".repeat(64),
                expectedSizeBytes: 1024,
                actualSizeBytes: 1024,
                reason: null,
              },
            };
          }
          if (command === "download_model_asset") {
            modelDownloadAttempt += 1;
            downloadCancelled = false;
            const callback = args?.onEvent?.id ? callbacks.get(args.onEvent.id) : undefined;
            const event = (index: number, current: number) =>
              callback?.({
                index,
                message: {
                  operationId: args?.operationId,
                  event: index === 0 ? "started" : "progress",
                  phase: "download",
                  current: index === 0 ? null : current,
                  total: index === 0 ? null : 10 * 1024,
                  unit: index === 0 ? null : "bytes",
                  elapsedSeconds: index === 0 ? null : index,
                  phaseElapsedSeconds: index === 0 ? null : index,
                  etaSeconds: index === 0 ? null : 2,
                  etaIsEstimate: index !== 0,
                  message: "Téléchargement simulé",
                },
              });
            event(0, 0);
            await new Promise((resolve) => window.setTimeout(resolve, 150));
            event(1, 4 * 1024);
            if (modelDownloadAttempt === 1) {
              for (let poll = 0; poll < 20 && !downloadCancelled; poll += 1) {
                await new Promise((resolve) => window.setTimeout(resolve, 50));
              }
              throw new Error("models.fetch-asset.interrupted");
            }
            await new Promise((resolve) => window.setTimeout(resolve, 150));
            event(2, 10 * 1024);
            modelDownloaded = true;
            return {
              modelId: args?.modelId,
              assetId: args?.assetId,
              status: {
                modelId: args?.modelId,
                assetId: args?.assetId,
                state: "valid",
                expectedSha256: "b".repeat(64),
                actualSha256: "b".repeat(64),
                expectedSizeBytes: 10 * 1024,
                actualSizeBytes: 10 * 1024,
                reason: null,
              },
            };
          }
          if (command === "cancel_upscale") {
            downloadCancelled = true;
            return true;
          }
          if (command === "remove_local_model") {
            removalAttempt += 1;
            await new Promise((resolve) => window.setTimeout(resolve, 700));
            if (removalAttempt === 1) throw new Error("Cache momentanément verrouillé.");
            installedLocal = false;
            return { modelId: args?.modelId, removed: true };
          }
          if (command === "verify_model_assets") {
            await new Promise((resolve) => window.setTimeout(resolve, 2000));
            if (args?.modelId === "realplksr-x4") {
              return {
                modelId: "realplksr-x4",
                valid: false,
                statuses: [
                  {
                    modelId: "realplksr-x4",
                    assetId: "weights",
                    state: "missing",
                    expectedSha256: "a".repeat(64),
                    actualSha256: null,
                    expectedSizeBytes: 1024,
                    actualSizeBytes: null,
                    reason: null,
                  },
                ],
              };
            }
            if (args?.modelId === "hash-fixture") {
              verifiedAttempt += 1;
              if (verifiedAttempt === 1) throw new Error("Lecture locale interrompue.");
              verifiedLab = true;
              return {
                modelId: "hash-fixture",
                valid: true,
                statuses: [
                  {
                    modelId: "hash-fixture",
                    assetId: "weights",
                    state: "valid",
                    expectedSha256: "a".repeat(64),
                    actualSha256: "a".repeat(64),
                    expectedSizeBytes: 1024,
                    actualSizeBytes: 1024,
                    reason: null,
                  },
                ],
              };
            }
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
  await page.getByRole("button", { name: "Modèles", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Modèles", exact: true })).toBeVisible();
  await expect(page.getByText("Lecture des manifestes et du cache local…")).toBeVisible();
  await expect(page.locator("[data-activity-spinner='true']")).toBeVisible();
  await expect(page.getByText("Lanczos reference").first()).toBeVisible();
  await expect(page.getByText("1 / 2", { exact: true })).toBeVisible();
  await expect(page.getByText(/réseau uniquement sur demande pour les poids/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Vérifier les assets" })).toBeDisabled();
  await expect(page.getByText(/aucun asset local verrouillé par SHA-256/i)).toBeVisible();

  await page.getByRole("button", { name: /MFLUX SeedVR2 3B/ }).click();
  await page.getByRole("button", { name: "Installer…" }).click();
  const downloadDialog = page.getByRole("dialog", {
    name: "Installer seedvr2_ema_3b_fp16.safetensors",
  });
  await downloadDialog.getByRole("checkbox", { name: /licence Apache-2.0/ }).check();
  await downloadDialog.getByRole("button", { name: "Télécharger et vérifier" }).click();
  await expect(downloadDialog.getByText("Téléchargement · 40 %")).toBeVisible();
  await expect(downloadDialog.getByText(/4.0 Ko sur 10.0 Ko/)).toBeVisible();
  await downloadDialog.getByRole("button", { name: "Interrompre" }).click();
  await expect(downloadDialog.getByText(/partie valide est conservée/)).toBeVisible();
  await downloadDialog.getByRole("button", { name: "Reprendre le téléchargement" }).click();
  await expect(downloadDialog.getByText(/Asset installé et SHA-256 vérifié/)).toBeVisible();
  await downloadDialog.getByRole("button", { name: "Terminer" }).click();

  await page.getByRole("button", { name: "Catalogue Lab", exact: true }).click();
  await expect(page.getByText("Real-PLKSR ×4").first()).toBeVisible();
  await expect(
    page.getByText(/Catalogue Lab uniquement. Ce modèle n’est pas sélectionnable/),
  ).toBeVisible();
  await expect(page.getByText("model.safetensors")).toBeVisible();
  const verification = page.getByRole("region", { name: "Vérification d’intégrité locale" });
  let verifyButton = verification.getByRole("button", { name: "Vérifier les assets" });
  await expect(verifyButton).toBeEnabled();
  await verifyButton.focus();
  await expect(verifyButton).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(verification.getByText(/Calcul des empreintes locales/)).toBeVisible();
  await expect(verification.locator("[data-activity-spinner='true']").first()).toBeVisible();
  await expect(verification.getByText(/assets signalés restent inutilisables/)).toBeVisible();
  await expect(verification.getByText("Absent", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Installer…" }).click();
  const installDialog = page.getByRole("dialog", { name: "Installer model.safetensors" });
  await expect(installDialog).toBeVisible();
  const acceptLicense = installDialog.getByRole("checkbox", {
    name: /J’accepte explicitement la licence MIT/,
  });
  const chooseAsset = installDialog.getByRole("button", { name: "Choisir un fichier…" });
  await expect(chooseAsset).toBeDisabled();
  await acceptLicense.check();
  await chooseAsset.click();
  await expect(installDialog.getByText(/Aucun fichier choisi/)).toBeVisible();

  let retryAsset = installDialog.getByRole("button", { name: "Choisir un fichier…" });
  await retryAsset.focus();
  await page.keyboard.press("Enter");
  await page.waitForTimeout(300);
  await expect(installDialog.locator("[data-activity-spinner='true']").first()).toBeVisible();
  await expect(installDialog.getByRole("alert")).toContainText("SHA-256 does not match");
  retryAsset = installDialog.getByRole("button", { name: "Choisir un fichier…" });
  await retryAsset.click();
  await expect(installDialog.getByText(/Asset installé et SHA-256 vérifié/)).toBeVisible();
  await installDialog.getByRole("button", { name: "Terminer" }).click();
  await expect(installDialog).toBeHidden();

  await page.getByRole("button", { name: "Retirer les assets locaux…" }).click();
  const removalDialog = page.getByRole("dialog", {
    name: "Retirer les assets de Real-PLKSR ×4 ?",
  });
  await expect(removalDialog).toContainText("Cette action n’est pas annulable");
  await removalDialog.getByRole("button", { name: "Retirer définitivement" }).click();
  await page.waitForTimeout(300);
  await expect(removalDialog.locator("[data-activity-spinner='true']").first()).toBeVisible();
  await expect(removalDialog.getByRole("alert")).toContainText("Cache momentanément verrouillé");
  await removalDialog.getByRole("button", { name: "Réessayer la suppression" }).click();
  await expect(removalDialog.getByText(/Assets retirés/)).toBeVisible();
  await removalDialog.getByRole("button", { name: "Terminer" }).click();
  await expect(removalDialog).toBeHidden();
  await expect(page.getByRole("button", { name: "Installer…" })).toBeVisible();

  await page.getByRole("button", { name: /Repair fixture/ }).click();
  await page.getByRole("button", { name: "Réparer…" }).click();
  const repairDialog = page.getByRole("dialog", { name: "Réparer model.safetensors" });
  await repairDialog.getByRole("checkbox", { name: /J’accepte explicitement/ }).check();
  await repairDialog.getByRole("button", { name: "Choisir un fichier…" }).click();
  await expect(repairDialog.getByText(/Asset remplacé et SHA-256 vérifié/)).toBeVisible();
  await repairDialog.getByRole("button", { name: "Terminer" }).click();

  await page.getByRole("button", { name: /Hash fixture/ }).click();
  verifyButton = verification.getByRole("button", { name: "Vérifier les assets" });
  await expect(verifyButton).toBeEnabled();
  await verifyButton.click();
  await expect(verification.getByRole("alert")).toContainText("Lecture locale interrompue");
  await verifyButton.click();
  await expect(verification.getByText(/1 asset\(s\) conforme\(s\)/)).toBeVisible();
  await expect(verification.getByText("Empreinte vérifiée", { exact: true })).toBeVisible();

  const refresh = page.getByRole("button", { name: "Actualiser l’inventaire local" });
  await expect(refresh).toBeEnabled();
  await expect(refresh).toHaveAttribute("aria-busy", "false");
  await page.evaluate(() => window.localStorage.setItem("model-catalog:fail-next", "true"));
  await refresh.click();
  await expect(refresh).toHaveAttribute("aria-busy", "true");
  await expect(refresh.locator("[data-activity-spinner='true']")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("Cache momentanément indisponible");
  await expect(page.getByText("Real-PLKSR ×4").first()).toBeVisible();
  await page.getByRole("button", { name: "Réessayer" }).click();
  await expect(page.getByText("Moteurs dans l’app")).toBeVisible();
});

test("exports a redacted local support diagnostic with retryable privacy states", async ({
  page,
}) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    let exportAttempt = 0;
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
        invoke: async (command: string) => {
          if (command === "probe_upscale_runtime") {
            return {
              available: true,
              version: "0.5.0-test",
              interpreter: "/Users/alice/private/.venv/bin/python",
              source: "environnement du projet",
              totalMemoryBytes: 32 * 1024 ** 3,
              detail: "Runtime local simulé.",
              controller: {
                available: true,
                protocolVersion: 1,
                coreVersion: "0.5.0-test",
                generation: 2,
                restartCount: 1,
                recovered: true,
              },
              engines: [
                {
                  engineId: "lanczos",
                  label: "Fidèle · Lanczos",
                  available: true,
                  experimental: false,
                  runtimeId: "pillow-lanczos",
                  provider: "pillow-cpu",
                  device: "cpu",
                  dtype: "uint8",
                  detail: "CPU local.",
                },
              ],
            };
          }
          if (command === "export_support_diagnostic") {
            exportAttempt += 1;
            await new Promise((resolve) => window.setTimeout(resolve, 500));
            if (exportAttempt === 1) {
              throw new Error(
                "Le contrôle de confidentialité a bloqué une valeur sensible ; aucun fichier n’a été créé.",
              );
            }
            return {
              path: "/Users/alice/private/raster-upscale-diagnostic.json",
              fileName: "raster-upscale-diagnostic.json",
              diagnosticId: "a".repeat(64),
              privacyProfile: "support-safe-v1",
              omittedFieldCount: 8,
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
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Lab", exact: true }).click();
  await page.getByText("Diagnostic local", { exact: true }).click();
  await expect(
    page.getByText("Relancé automatiquement · protocole v1 · génération 2", { exact: true }),
  ).toBeVisible();

  const diagnostic = page.getByRole("region", { name: "Diagnostic support expurgé" });
  await expect(diagnostic.getByText("support-safe-v1", { exact: true })).toBeVisible();
  await expect(diagnostic.getByText(/Images, chemins, nom de machine/)).toBeVisible();
  await expect(diagnostic.getByText(/Rien n’est envoyé ni ajouté aux preuves/)).toBeVisible();
  const exportButton = diagnostic.getByRole("button", {
    name: "Exporter un diagnostic expurgé…",
  });

  await exportButton.click();
  await expect(exportButton).toHaveAttribute("aria-busy", "true");
  await expect(diagnostic.getByText("Création et contrôle du diagnostic expurgé…")).toBeVisible();
  await expect(diagnostic.locator("[data-activity-spinner='true']")).toBeVisible();
  await expect(
    diagnostic.getByText(/Diagnostic non créé : Le contrôle de confidentialité/),
  ).toBeVisible();
  await expect(diagnostic.getByText(/Vous pouvez réessayer/)).toBeVisible();

  await exportButton.click();
  await expect(
    diagnostic.getByText(
      /Diagnostic créé localement : raster-upscale-diagnostic.json · ID a{12}… · 8 catégories exclues/,
    ),
  ).toBeVisible();
  await expect(diagnostic.getByText(/\/Users\/alice\/private/)).toBeHidden();
});

test("prepares a portable external challenge with complete local states", async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    let exportAttempt = 0;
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
        invoke: async (command: string, args?: Record<string, string>) => {
          if (command === "probe_upscale_runtime") {
            return {
              available: true,
              version: "0.5.0-test",
              interpreter: "/mock/python",
              source: "fixture Playwright",
              totalMemoryBytes: 24 * 1024 ** 3,
              detail: "Runtime local simulé.",
              engines: [
                {
                  engineId: "lanczos",
                  label: "Fidèle · Lanczos",
                  available: true,
                  experimental: false,
                  runtimeId: "pillow-lanczos",
                  provider: "pillow-cpu",
                  device: "cpu",
                  dtype: "uint8",
                  detail: "CPU local.",
                },
              ],
            };
          }
          if (command === "export_commercial_challenge") {
            exportAttempt += 1;
            await new Promise((resolve) => window.setTimeout(resolve, 500));
            if (exportAttempt === 1) return null;
            if (exportAttempt === 2) {
              throw new Error("Le corpus intégré ne correspond pas à son empreinte.");
            }
            return {
              path: "/Users/alice/Desktop/Raster Upscale - challenge externe",
              folderName: "Raster Upscale - challenge externe",
              manifestPath:
                "/Users/alice/Desktop/Raster Upscale - challenge externe/challenge.json",
              caseCount: 8,
              corpusId: "smoke-v0-2",
              challengeId: "a".repeat(64),
              corpusSha256: "b".repeat(64),
              conflictAction: "use",
            };
          }
          if (command === "reveal_commercial_challenge") {
            window.localStorage.setItem("challenge-revealed", "true");
            return null;
          }
          if (command === "import_commercial_challenge") {
            window.localStorage.setItem("challenge-import-request", JSON.stringify(args));
            await new Promise((resolve) => window.setTimeout(resolve, 1_500));
            return {
              sessionId: "20260904T210000Z_external-standard_1234abcd",
              sessionPath:
                "/Users/alice/Library/Application Support/Raster Upscale/commercial-challenge-imports-v1/20260904T210000Z_external-standard_1234abcd",
              folderName: "20260904T210000Z_external-standard_1234abcd",
              modelId: "external-standard",
              challengeId: "a".repeat(64),
              application: args?.application,
              applicationVersion: args?.applicationVersion,
              modelName: args?.modelName,
              preset: args?.preset,
              executionMode: args?.executionMode,
              outputColorSpace: args?.outputColorSpace,
              caseCount: 8,
              receiptPath:
                "/Users/alice/Library/Application Support/Raster Upscale/commercial-challenge-imports-v1/20260904T210000Z_external-standard_1234abcd/commercial-import-v1.json",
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
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Lab", exact: true }).click();
  await page.getByText("Challenge externe", { exact: true }).click();
  const challengePanel = page.locator("details").filter({
    has: page.getByText("Comparer la qualité avec une app tierce", { exact: true }),
  });

  await expect(challengePanel.getByText("challenge-v2", { exact: true })).toBeVisible();
  await expect(challengePanel.getByText(/8 images synthétiques verrouillées/)).toBeVisible();
  await expect(
    challengePanel.getByText(/ne démontre pas une équité de performances/),
  ).toBeVisible();
  const exportButton = challengePanel.locator("button").first();
  await expect(exportButton).toHaveAccessibleName("Préparer le challenge externe…");

  await exportButton.click();
  await expect(exportButton).toHaveAttribute("aria-busy", "true");
  await expect(
    challengePanel.getByText("Copie et contrôle des huit cas du protocole…"),
  ).toBeVisible();
  await expect(challengePanel.locator("[data-activity-spinner='true']")).toBeVisible();
  await expect(
    challengePanel.getByText("Export annulé. Aucun dossier n’a été créé."),
  ).toBeVisible();

  await exportButton.click();
  await expect(challengePanel.getByText(/Challenge non créé : Le corpus intégré/)).toBeVisible();
  const retryButton = challengePanel.getByRole("button", { name: "Réessayer l’export…" });
  await expect(retryButton).toBeVisible();
  await retryButton.click();
  await expect(
    challengePanel.getByText(
      "Challenge créé : Raster Upscale - challenge externe · 8 cas · protocole smoke-v0-2.",
    ),
  ).toBeVisible();
  await expect(challengePanel.getByText(/\/Users\/alice\/Desktop/)).toBeHidden();

  await challengePanel.getByRole("button", { name: "Afficher dans le Finder" }).click();
  await expect
    .poll(() => page.evaluate(() => window.localStorage.getItem("challenge-revealed")))
    .toBe("true");

  const importButton = challengePanel.getByRole("button", {
    name: "Choisir et importer le challenge…",
  });
  await expect(importButton).toBeDisabled();
  await challengePanel.getByLabel("Application").fill("Topaz Gigapixel");
  await challengePanel.getByLabel("Version exacte").fill("9.0.1");
  await challengePanel.getByLabel("Modèle").fill("Standard");
  await challengePanel.getByLabel("Preset et réglages").fill("Recover v2 · détail 12");
  await challengePanel.getByLabel("Lieu du calcul").selectOption("local");
  await challengePanel.getByLabel("Espace couleur de sortie").fill("sRGB IEC61966-2.1");
  await expect(importButton).toBeEnabled();
  await importButton.click();
  const busyImportButton = challengePanel.getByRole("button", {
    name: "Vérification et import…",
  });
  await expect(busyImportButton).toHaveAttribute("aria-busy", "true");
  await expect(
    challengePanel.getByText("Vérification du challenge, des huit sorties et de leur géométrie…"),
  ).toBeVisible();
  await expect(challengePanel.locator("[data-activity-spinner='true']")).toBeVisible();
  await expect(
    challengePanel.getByText(
      "Session importée : Topaz Gigapixel 9.0.1 · Standard · 8 cas vérifiés.",
    ),
  ).toBeVisible();
  await expect
    .poll(() =>
      page.evaluate(() => JSON.parse(window.localStorage.getItem("challenge-import-request")!)),
    )
    .toMatchObject({
      application: "Topaz Gigapixel",
      applicationVersion: "9.0.1",
      modelName: "Standard",
      preset: "Recover v2 · détail 12",
      executionMode: "local",
      outputColorSpace: "sRGB IEC61966-2.1",
    });
});

test("discovers and reopens the last verified macOS result without selecting a root", async ({
  page,
}) => {
  const fixtureUrl =
    "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png";
  await page.addInitScript((assetUrl) => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    let discoveryAttempt = 0;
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
              version: "0.5.0-test",
              interpreter: "/mock/python",
              source: "fixture Playwright",
              totalMemoryBytes: 24 * 1024 ** 3,
              detail: "Runtime local simulé.",
              engines: [
                {
                  engineId: "lanczos",
                  label: "Lanczos local",
                  available: true,
                  experimental: false,
                  runtimeId: "pillow-lanczos",
                  provider: "pillow-cpu",
                  device: "cpu",
                  dtype: "uint8",
                  detail: "Disponible",
                },
              ],
            };
          }
          if (command === "discover_latest_upscale_run") {
            discoveryAttempt += 1;
            await new Promise((resolve) => window.setTimeout(resolve, 500));
            // React Strict Mode remounts effects once in development.
            if (discoveryAttempt <= 2) {
              throw new Error(
                "Dernier résultat non restauré : la sortie locale ne correspond plus à son empreinte de preuve",
              );
            }
            return {
              source: {
                path: "/mock/source/poster.png",
                fileName: "poster.png",
                extension: "png",
                sizeBytes: 12_345,
                width: 160,
                height: 120,
              },
              outputRoot: "/mock/output",
              result: {
                runId: "latest-verified",
                runDirectory: "/mock/output/.raster-upscale-evidence/latest-verified",
                outputPath: "/mock/output/poster-upscaled-4x.png",
                jobJournal: "/mock/output/.raster-upscale-evidence/latest-verified/job.json",
                status: "succeeded",
                scale: 4,
                durationMs: 1_250,
                reproducibilityStatus: "verified",
                qualityMetrics: {},
                runtime: {
                  status: "ready",
                  runtimeId: "pillow-lanczos",
                  framework: "Pillow",
                  provider: "pillow-cpu",
                  device: "cpu",
                  dtype: "uint8",
                },
                outputFormat: "png",
                outputWidth: 640,
                outputHeight: 480,
                outputSizeBytes: 49_380,
                conflictAction: "use",
                deliveryVerificationStatus: "verified",
                engineId: "lanczos",
                intent: "faithful",
                domain: "illustration-screen",
              },
            };
          }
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
  const unavailable = page.getByRole("heading", { name: "Dernier résultat indisponible" });
  await expect(page.locator("[data-activity-spinner='true']").last()).toBeVisible();
  await expect(unavailable).toBeVisible();
  await expect(page.getByText(/ne correspond plus à son empreinte de preuve/)).toBeVisible();

  await page.getByRole("button", { name: "Réessayer" }).click();
  await expect(page.getByRole("heading", { name: "Dernier résultat vérifié" })).toBeVisible();
  await expect(
    page.getByText(/poster-upscaled-4x\.png · 4× · 640 × 480 px · empreintes SHA-256 conformes/),
  ).toBeVisible();

  await page.getByRole("button", { name: "Rouvrir le résultat" }).click();
  await expect(page.getByRole("heading", { name: "Upscale terminé" })).toBeVisible();
  await expect(page.getByText("poster-upscaled-4x.png").first()).toBeVisible();
  await expect(page.getByText("verified · verified")).toBeVisible();
});

test("keeps two local versions and compares the same relative zone", async ({ page }) => {
  const fixtureUrl =
    "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png";
  await page.addInitScript((assetUrl) => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    let runIndex = 0;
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
          args?: {
            options?: { directory?: boolean };
            path?: string;
            paths?: string[];
            pngBytes?: number[];
            request?: { scale?: 2 | 4; outputFormat?: string };
            suggestedName?: string;
          },
        ) => {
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
          if (command === "plugin:dialog|open") {
            return args?.options?.directory ? "/mock/output" : "/mock/source/affiche.png";
          }
          if (command === "prepare_image") {
            return {
              path: "/mock/source/affiche.png",
              fileName: "affiche.png",
              extension: "png",
              sizeBytes: 12_345,
              width: 160,
              height: 120,
            };
          }
          if (command === "run_upscale") {
            runIndex += 1;
            const scale = args?.request?.scale ?? 2;
            return {
              runId: `variant-${runIndex}`,
              runDirectory: `/mock/runs/variant-${runIndex}`,
              outputPath: `/mock/output/affiche-upscaled-${scale}x-${runIndex}.png`,
              jobJournal: `/mock/runs/variant-${runIndex}/job.json`,
              status: "succeeded",
              scale,
              durationMs: runIndex * 1_000,
              reproducibilityStatus: "verified",
              qualityMetrics: {
                reference_psnr_db: 30 + runIndex / 10,
                reference_ssim: 0.9 + runIndex / 100,
              },
              runtime: {
                status: "ready",
                runtimeId: "pillow-cpu",
                framework: "Pillow",
                provider: "Pillow",
                device: "CPU",
                dtype: "uint8",
              },
              outputFormat: args?.request?.outputFormat ?? "png",
              outputWidth: 160 * scale,
              outputHeight: 120 * scale,
              outputSizeBytes: 24_690 * scale,
              conflictAction: "use",
              deliveryVerificationStatus: "verified",
              engineId: "lanczos",
              intent: "faithful",
              domain: "photo",
            };
          }
          if (command === "inspect_upscale_run") {
            const match = args?.path?.match(/variant-(\d+)$/);
            const variantIndex = Number(match?.[1] ?? 1);
            const scale = variantIndex === 1 ? 2 : 4;
            return {
              source: {
                path: "/mock/source/affiche.png",
                fileName: "affiche.png",
                extension: "png",
                sizeBytes: 12_345,
                width: 160,
                height: 120,
              },
              outputRoot: "/mock/output",
              result: {
                runId: `variant-${variantIndex}`,
                runDirectory: `/mock/runs/variant-${variantIndex}`,
                outputPath: `/mock/output/affiche-upscaled-${scale}x-${variantIndex}.png`,
                jobJournal: `/mock/runs/variant-${variantIndex}/job.json`,
                status: "succeeded",
                scale,
                durationMs: variantIndex * 1_000,
                reproducibilityStatus: "verified",
                qualityMetrics: {
                  reference_psnr_db: 30 + variantIndex / 10,
                  reference_ssim: 0.9 + variantIndex / 100,
                },
                runtime: {
                  status: "ready",
                  runtimeId: "pillow-cpu",
                  framework: "Pillow",
                  provider: "Pillow",
                  device: "CPU",
                  dtype: "uint8",
                },
                outputFormat: "png",
                outputWidth: 160 * scale,
                outputHeight: 120 * scale,
                outputSizeBytes: 24_690 * scale,
                conflictAction: "use",
                deliveryVerificationStatus: "verified",
                engineId: "lanczos",
                intent: "faithful",
                domain: "photo",
              },
            };
          }
          if (command === "prepare_comparison_previews") {
            await new Promise((resolve) => window.setTimeout(resolve, 450));
            return (args?.paths ?? []).map((path, index) => ({
              cacheHit: index > 0,
              optimized: true,
              previewHeight: 2_304,
              previewPath: `/mock/cache/comparison-${index + 1}.png`,
              previewWidth: 3_072,
              sourceHeight: 6_000,
              sourcePath: path,
              sourceWidth: 8_000,
            }));
          }
          if (command === "read_comparison_image") {
            return fetch(assetUrl).then((response) => response.arrayBuffer());
          }
          if (command === "export_comparison_png") {
            window.localStorage.setItem(
              "raster-upscale:last-export-test",
              JSON.stringify({
                pngSignature: args?.pngBytes?.slice(0, 8),
                suggestedName: args?.suggestedName,
              }),
            );
            return `/mock/output/${args?.suggestedName ?? "comparaison.png"}`;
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
  await page.getByRole("button", { name: "Déposer ou choisir une image à agrandir" }).click();
  const settingsTitle = page.getByRole("heading", { name: "Préparer l’upscale" });
  await expect(settingsTitle).toBeVisible();
  await expect(settingsTitle).toBeFocused();
  const runAction = page.getByRole("button", { name: "Choisir le dossier et créer" });
  await expect
    .poll(() => runAction.evaluate((element) => getComputedStyle(element.parentElement!).position))
    .toBe("sticky");
  await expect
    .poll(() =>
      page
        .getByRole("complementary", { name: "Réglages de l’upscale" })
        .evaluate((element) => getComputedStyle(element).overflowY),
    )
    .toBe("visible");
  await runAction.click();
  await expect(page.getByText("1 version conservée pour cette image.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Upscale", exact: true })).toBeVisible();

  const beforeAfter = page.getByRole("region", { name: "Comparateur avant et après" });
  await expect(beforeAfter.getByText("Maintenez Espace", { exact: true })).toBeVisible();
  await expect(beforeAfter.getByRole("button", { name: "Adapter", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(
    beforeAfter.getByRole("button", { name: "Déplacer la vue avec le mini-navigateur" }),
  ).toBeVisible();
  await beforeAfter.getByRole("button", { name: "1:1", exact: true }).click();
  const oneToOneSurface = beforeAfter.locator("[data-inspector-surface='true']");
  await expect
    .poll(() => oneToOneSurface.evaluate((element) => element.getBoundingClientRect().width))
    .toBe(320);
  await beforeAfter.getByRole("button", { name: "400 %", exact: true }).click();
  const beforeAfterViewport = beforeAfter.getByRole("application", {
    name: "Déplacer la comparaison avant et après",
  });
  const beforeAfterBox = await beforeAfterViewport.boundingBox();
  expect(beforeAfterBox).not.toBeNull();
  await page.mouse.move(
    beforeAfterBox!.x + beforeAfterBox!.width / 2,
    beforeAfterBox!.y + beforeAfterBox!.height * 0.75,
  );
  await page.mouse.down();
  await page.mouse.move(
    beforeAfterBox!.x + beforeAfterBox!.width / 2 - 80,
    beforeAfterBox!.y + beforeAfterBox!.height * 0.75 - 45,
    { steps: 4 },
  );
  await expect
    .poll(() => beforeAfterViewport.evaluate((element) => element.scrollLeft))
    .toBeGreaterThan(30);
  await expect(
    beforeAfter.getByRole("status", { name: "Sonde du pixel sous le pointeur" }),
  ).toContainText(/x \d+ · y \d+ · RGBA/);
  await page.keyboard.press("Escape");
  await expect(beforeAfterViewport).toHaveCSS("cursor", "grab");
  const cancelledPanLeft = await beforeAfterViewport.evaluate((element) => element.scrollLeft);
  await page.mouse.move(
    beforeAfterBox!.x + beforeAfterBox!.width / 2 - 140,
    beforeAfterBox!.y + beforeAfterBox!.height * 0.75 - 80,
    { steps: 3 },
  );
  await expect
    .poll(() => beforeAfterViewport.evaluate((element) => element.scrollLeft))
    .toBe(cancelledPanLeft);
  await page.mouse.up();

  const normalizedCenter = await beforeAfterViewport.evaluate(
    (element) => (element.scrollLeft + element.clientWidth / 2) / element.scrollWidth,
  );
  const beforeAfterZoom = beforeAfter.getByRole("spinbutton", {
    name: "Zoom personnalisé en pourcentage",
  });
  await beforeAfterZoom.fill("600");
  await expect(beforeAfterViewport).toHaveAttribute("data-inspector-zoom-percent", "600.000");
  await expect
    .poll(() =>
      beforeAfterViewport.evaluate(
        (element) => (element.scrollLeft + element.clientWidth / 2) / element.scrollWidth,
      ),
    )
    .toBeCloseTo(normalizedCenter, 2);
  const zoomBeforePinch = Number(
    await beforeAfterViewport.getAttribute("data-inspector-zoom-percent"),
  );
  await beforeAfterViewport.dispatchEvent("wheel", { ctrlKey: true, deltaY: -30 });
  await expect
    .poll(async () => Number(await beforeAfterViewport.getAttribute("data-inspector-zoom-percent")))
    .toBeGreaterThan(zoomBeforePinch);
  await expect
    .poll(() => beforeAfterZoom.inputValue().then(Number))
    .toBeGreaterThan(zoomBeforePinch);
  await beforeAfterZoom.fill("600");

  await beforeAfterViewport.evaluate((element) => {
    element.scrollLeft = 0;
    element.scrollTop = 0;
  });
  await beforeAfterViewport.focus();
  await page.keyboard.press("ArrowRight");
  await expect
    .poll(() => beforeAfterViewport.evaluate((element) => element.scrollLeft))
    .toBeGreaterThan(30);
  await beforeAfterViewport.evaluate((element) => {
    element.scrollLeft = 0;
    element.scrollTop = 0;
  });
  await beforeAfterZoom.focus();
  await page.keyboard.down("Space");
  await expect(beforeAfter.getByText("Main active", { exact: true })).toBeVisible();
  await expect(beforeAfterViewport).toHaveCSS("cursor", "grab");
  await page.mouse.move(
    beforeAfterBox!.x + beforeAfterBox!.width / 2,
    beforeAfterBox!.y + beforeAfterBox!.height / 2,
  );
  await page.mouse.down();
  await page.mouse.move(
    beforeAfterBox!.x + beforeAfterBox!.width / 2 - 80,
    beforeAfterBox!.y + beforeAfterBox!.height / 2 - 45,
    { steps: 4 },
  );
  await page.mouse.up();
  await page.keyboard.up("Space");
  await expect
    .poll(() => beforeAfterViewport.evaluate((element) => element.scrollLeft))
    .toBeGreaterThan(30);

  await page.getByRole("button", { name: "Créer une autre version" }).click();
  await page.getByRole("button", { name: "4×", exact: true }).click();
  await page.getByRole("button", { name: "Créer la version 4×" }).click();
  await expect(page.getByText("2 versions conservées pour cette image.")).toBeVisible();

  const compare = page.getByRole("button", { name: "Comparer les 2 versions" });
  await compare.click();
  const dialog = page.getByRole("dialog", { name: "Comparer 2 versions" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText("Préparation des aperçus locaux…", { exact: true })).toBeVisible();
  await expect(dialog.locator("[data-activity-spinner='true']")).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Exporter la vue comparative" })).toBeDisabled();
  await expect(dialog.getByRole("status", { name: "État des aperçus comparatifs" })).toContainText(
    "Aperçus optimisés · 3 072 px max · originaux et preuves inchangés",
  );
  await expect(dialog.getByText("Zone commune", { exact: true })).toBeVisible();
  await expect(dialog.getByText("Maintenez Espace", { exact: true })).toBeVisible();
  await expect(dialog.getByText(/1:1 = 1 pixel aperçu/)).toBeVisible();
  await expect(
    dialog.getByText(/même zone relative, zoom et déplacement synchronisés/),
  ).toBeVisible();
  await expect(dialog.getByRole("heading", { name: "Comparer 2 versions" })).toBeFocused();
  await page.keyboard.down("Space");
  await expect(dialog.getByText("Main active", { exact: true })).toBeVisible();
  await page.keyboard.up("Space");
  await expect(dialog.getByText("Maintenez Espace", { exact: true })).toBeVisible();
  const displayMode = dialog.getByRole("group", { name: "Affichage de la comparaison" });
  await expect(displayMode.getByRole("button", { name: "Versions" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await displayMode.getByRole("button", { name: "Différences" }).click();
  await expect(dialog.getByText("Version 1 · Référence", { exact: true })).toBeVisible();
  await expect(
    dialog.getByText("Version 2 · Différence avec version 1", { exact: true }),
  ).toBeVisible();
  await expect(dialog.locator("[data-comparison-difference-layer='true']")).toHaveCount(1);
  await dialog.getByRole("button", { name: "Exporter la vue comparative" }).click();
  await expect(dialog.getByRole("status", { name: "État de l’export comparatif" })).toContainText(
    "Vue PNG enregistrée : affiche-comparaison-differences.png",
  );
  expect(
    await page.evaluate(() =>
      JSON.parse(window.localStorage.getItem("raster-upscale:last-export-test") ?? "null"),
    ),
  ).toEqual({
    pngSignature: [137, 80, 78, 71, 13, 10, 26, 10],
    suggestedName: "affiche-comparaison-differences.png",
  });
  await displayMode.getByRole("button", { name: "Versions" }).click();
  await expect(dialog.getByRole("img", { name: /Version 1/ })).toBeVisible();
  await expect(dialog.getByRole("img", { name: /Version 2/ })).toBeVisible();
  await expect(dialog.getByText(/jamais une équivalence avec un GPU NVIDIA/)).toBeVisible();

  const zoom = dialog.getByRole("spinbutton", { name: "Zoom personnalisé en pourcentage" });
  await dialog.getByRole("button", { name: "1:1", exact: true }).click();
  await zoom.fill("200");
  const firstViewport = dialog.getByRole("application", { name: "Déplacer la version 1" });
  const secondViewport = dialog.getByRole("application", { name: "Déplacer la version 2" });
  const viewportBox = await firstViewport.boundingBox();
  expect(viewportBox).not.toBeNull();
  await firstViewport.focus();
  await page.keyboard.down("Space");
  await expect(dialog.getByText("Main active", { exact: true })).toBeVisible();
  await page.mouse.move(viewportBox!.x + viewportBox!.width / 2, viewportBox!.y + 110);
  await page.mouse.down();
  await page.mouse.move(viewportBox!.x + viewportBox!.width / 2 - 90, viewportBox!.y + 55, {
    steps: 4,
  });
  await page.mouse.up();
  await page.keyboard.up("Space");
  await expect
    .poll(() => firstViewport.evaluate((element) => element.scrollLeft))
    .toBeGreaterThan(40);
  await expect
    .poll(() => secondViewport.evaluate((element) => element.scrollLeft))
    .toBeGreaterThan(40);

  const sharedCenter = await firstViewport.evaluate(
    (element) => (element.scrollLeft + element.clientWidth / 2) / element.scrollWidth,
  );
  await zoom.fill("400");
  await expect
    .poll(() =>
      firstViewport.evaluate(
        (element) => (element.scrollLeft + element.clientWidth / 2) / element.scrollWidth,
      ),
    )
    .toBeCloseTo(sharedCenter, 2);
  await zoom.fill("200");

  await dialog.getByRole("button", { name: "Synchronisées", exact: true }).click();
  await expect(dialog.getByRole("button", { name: "Indépendantes", exact: true })).toBeVisible();
  await secondViewport.evaluate((element) => {
    element.scrollLeft = 0;
    element.scrollTop = 0;
  });
  await firstViewport.focus();
  const independentLeft = await secondViewport.evaluate((element) => element.scrollLeft);
  await page.keyboard.press("ArrowRight");
  await expect
    .poll(() => secondViewport.evaluate((element) => element.scrollLeft))
    .toBe(independentLeft);
  await dialog.getByRole("button", { name: "Indépendantes", exact: true }).click();

  const namedZoneLeft = await firstViewport.evaluate((element) => element.scrollLeft);
  await dialog.getByRole("button", { name: "Nommer la zone actuelle" }).click();
  const zoneName = dialog.getByRole("textbox", { name: "Nom de la zone" });
  await expect(zoneName).toBeFocused();
  await zoneName.fill("Texte fin");
  await dialog.getByRole("button", { name: "Enregistrer la zone" }).click();
  const namedZone = dialog.getByRole("button", {
    name: "Afficher la zone Texte fin, zoom 200 %",
  });
  await expect(namedZone).toBeVisible();
  await firstViewport.evaluate((element) => {
    element.scrollLeft = 0;
    element.scrollTop = 0;
  });
  await expect.poll(() => firstViewport.evaluate((element) => element.scrollLeft)).toBe(0);
  await namedZone.click();
  await expect
    .poll(() => firstViewport.evaluate((element) => element.scrollLeft))
    .toBeGreaterThan(namedZoneLeft - 3);
  await expect
    .poll(() => secondViewport.evaluate((element) => element.scrollLeft))
    .toBeGreaterThan(namedZoneLeft - 3);

  const scrollBeforeProtectedSpace = await firstViewport.evaluate((element) => element.scrollLeft);
  await zoom.focus();
  await page.keyboard.press("Space");
  expect(await firstViewport.evaluate((element) => element.scrollLeft)).toBe(
    scrollBeforeProtectedSpace,
  );

  await firstViewport.evaluate((element) => {
    const editor = document.createElement("span");
    editor.contentEditable = "true";
    editor.dataset.testid = "nested-pan-editor";
    editor.textContent = "note";
    element.append(editor);
  });
  const nestedEditor = page.getByTestId("nested-pan-editor");
  await nestedEditor.focus();
  await page.keyboard.press("End");
  await page.keyboard.type(" ");
  await expect(nestedEditor).toHaveText("note ");

  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(compare).toBeFocused();

  await page.getByRole("button", { name: "Lab", exact: true }).click();
  await page.reload();
  await expect(page.getByText("2 versions précédentes")).toBeVisible();
  const reopen = page.getByRole("button", { name: "Rouvrir la comparaison" });
  await reopen.click();
  await expect(dialog).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Afficher la zone Texte fin, zoom 200 %" }),
  ).toBeVisible();
  await expect(dialog.getByText("Axes bruts enregistrés · 2")).toHaveCount(2);
  await dialog.getByText("Axes bruts enregistrés · 2").first().click();
  await expect(dialog.getByText("reference_psnr_db").first()).toBeVisible();
  await expect(dialog.getByText(/sans score global/)).toBeVisible();
  await dialog.getByRole("button", { name: "Supprimer la zone Texte fin" }).click();
  await expect(dialog.getByText("Texte fin", { exact: true })).toBeHidden();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("button", { name: "Comparer les 2 versions" })).toBeFocused();
});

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
});

test("imports and exports a canonical local recipe without starting a treatment", async ({
  page,
}) => {
  const fixtureUrl =
    "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png";
  await page.addInitScript((assetUrl) => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    const recipe = {
      path: "/mock/recipes/archive.recipe.json",
      recipeId: "recipe-archive",
      recipeHash: "a".repeat(64),
      intent: "faithful",
      domain: "archive",
      modelId: "lanczos",
      treatmentProfile: "lanczos-faithful",
      qualificationStatus: "unqualified",
      recommendationStatus: "not-evaluated",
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
        invoke: async (command: string, args?: { domain?: string; engineId?: string }) => {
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
          if (command === "import_upscale_recipe") {
            await new Promise((resolve) => setTimeout(resolve, 450));
            return recipe;
          }
          if (command === "export_upscale_recipe") {
            window.localStorage.setItem(
              "raster-upscale:last-recipe-export-test",
              JSON.stringify(args),
            );
            await new Promise((resolve) => setTimeout(resolve, 450));
            return {
              ...recipe,
              path: "/mock/recipes/archive-export.recipe.json",
            };
          }
          if (command === "run_upscale") {
            window.localStorage.setItem("raster-upscale:unexpected-run-test", "called");
            throw new Error("Le traitement ne devait pas démarrer.");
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
  await page
    .locator("#upscale-file-input")
    .setInputFiles(
      path.resolve(
        "public/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png",
      ),
    );
  const settings = page.getByRole("complementary", { name: "Réglages de l’upscale" });
  await settings.getByText("Recette locale", { exact: true }).click();
  await expect(settings.getByText(/ne lance aucun traitement/)).toBeVisible();

  const importButton = settings.getByRole("button", { name: "Importer…" });
  await importButton.click();
  await expect(
    settings.getByText("Validation de la recette locale…", { exact: true }),
  ).toBeVisible();
  await expect(importButton.locator("[data-activity-spinner='true']")).toBeVisible();
  await expect(settings.getByText(/Recette importée · archive\.recipe\.json/)).toBeVisible();
  await expect(settings.getByText("Archive", { exact: true })).toHaveCount(2);

  const exportButton = settings.getByRole("button", { name: "Exporter…" });
  await exportButton.click();
  await expect(
    settings.getByText("Création de la recette canonique…", { exact: true }),
  ).toBeVisible();
  await expect(exportButton.locator("[data-activity-spinner='true']")).toBeVisible();
  await expect(settings.getByText(/Recette exportée · archive-export\.recipe\.json/)).toBeVisible();

  expect(
    await page.evaluate(() =>
      JSON.parse(window.localStorage.getItem("raster-upscale:last-recipe-export-test") ?? "null"),
    ),
  ).toEqual({
    domain: "archive",
    engineId: "lanczos",
    treatmentProfile: "lanczos-faithful",
  });
  expect(
    await page.evaluate(() => window.localStorage.getItem("raster-upscale:unexpected-run-test")),
  ).toBeNull();
});

test("compares a local ROI blindly and only prepares the chosen full treatment", async ({
  page,
}) => {
  const fixtureUrl =
    "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png";
  await page.addInitScript((assetUrl) => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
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
          if (command === "prepare_image") {
            return {
              path: "/mock/source/affiche.png",
              fileName: "affiche.png",
              extension: "png",
              sizeBytes: 12_345,
              width: 160,
              height: 120,
            };
          }
          if (command === "run_audition") {
            return {
              schemaVersion: 1,
              documentType: "audition-roi-result",
              auditionId: "audition-0123456789abcdef",
              auditionDirectory: "/mock/cache/audition",
              status: "succeeded",
              plan: {
                scale: 2,
                roi: { x: 48, y: 28, width: 64, height: 64 },
                outputRoi: { x: 0, y: 0, width: 128, height: 128 },
                contextPixels: 64,
                planSha256: "a".repeat(64),
              },
              crop: {
                path: "/mock/cache/audition/crop.png",
                sourceRoiPath: "/mock/cache/audition/source-roi.png",
                sourceSha256: "b".repeat(64),
                planSha256: "a".repeat(64),
                cropSha256: "c".repeat(64),
                sourceRoiSha256: "d".repeat(64),
                width: 160,
                height: 120,
                hasAlpha: false,
                iccProfileSha256: null,
                orientationApplied: false,
                metadataPolicy: "icc-only-exif-stripped",
              },
              cropCacheHit: false,
              candidates: [
                {
                  candidateId: "candidate-1",
                  label: "Fidèle",
                  modelId: "lanczos",
                  recipeSha256: "e".repeat(64),
                  treatmentSha256: "f".repeat(64),
                  planSha256: "a".repeat(64),
                  status: "succeeded",
                  cacheHit: false,
                  cacheKey: "1".repeat(64),
                  outputPath: "/mock/cache/audition/faithful.png",
                  outputSha256: "2".repeat(64),
                  outputWidth: 128,
                  outputHeight: 128,
                  runDirectory: "/mock/cache/audition/faithful-run",
                  runtime: {
                    runtimeId: "pillow-cpu",
                    provider: "Pillow",
                    device: "cpu",
                    dtype: "uint8",
                    fingerprintSha256: "3".repeat(64),
                  },
                  reproducibilityStatus: "unqualified",
                  durationMs: 120,
                  error: null,
                },
                {
                  candidateId: "candidate-2",
                  label: "Net",
                  modelId: "lanczos",
                  recipeSha256: "4".repeat(64),
                  treatmentSha256: "5".repeat(64),
                  planSha256: "a".repeat(64),
                  status: "succeeded",
                  cacheHit: false,
                  cacheKey: "6".repeat(64),
                  outputPath: "/mock/cache/audition/crisp.png",
                  outputSha256: "7".repeat(64),
                  outputWidth: 128,
                  outputHeight: 128,
                  runDirectory: "/mock/cache/audition/crisp-run",
                  runtime: {
                    runtimeId: "pillow-cpu",
                    provider: "Pillow",
                    device: "cpu",
                    dtype: "uint8",
                    fingerprintSha256: "8".repeat(64),
                  },
                  reproducibilityStatus: "unqualified",
                  durationMs: 140,
                  error: null,
                },
              ],
              durationMs: 260,
              warnings: [],
            };
          }
          if (command === "run_upscale") {
            window.localStorage.setItem("raster-upscale:unexpected-audition-run", "called");
            throw new Error("Le rendu complet ne devait pas démarrer.");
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
  await page
    .locator("#upscale-file-input")
    .setInputFiles(
      path.resolve(
        "public/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png",
      ),
    );
  await page.getByRole("button", { name: "Tester une zone" }).click();
  const dialog = page.getByRole("dialog", { name: "Tester une zone" });
  await dialog.getByRole("button", { name: "Lancer 2 traitements locaux" }).click();
  await expect(dialog.getByRole("button", { name: "Révéler les noms" })).toBeVisible();
  await expect(dialog.getByText("Fidèle", { exact: true })).toBeHidden();
  await expect(dialog.getByRole("radio", { name: /Version A|Version B/ })).toHaveCount(2);

  await dialog.getByRole("button", { name: "Wipe" }).click();
  await expect(dialog.getByText(/Séparateur 50 %/)).toBeVisible();
  await dialog.getByRole("button", { name: "Différences" }).click();
  await expect(dialog.getByText("RVB écran · noir = identique")).toBeVisible();
  await dialog.getByRole("button", { name: "Révéler les noms" }).click();
  await dialog.getByRole("button", { name: "Côte à côte" }).click();
  await dialog.getByRole("radio", { name: "Net" }).check();
  await dialog.getByRole("button", { name: "Préparer ce traitement" }).click();

  await expect(dialog).toBeHidden();
  await expect(page.getByText(/Traitement « Net » préparé depuis la zone testée/)).toBeVisible();
  await expect(page.getByRole("button", { name: /Restauration/ })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(
    await page.evaluate(() =>
      window.localStorage.getItem("raster-upscale:unexpected-audition-run"),
    ),
  ).toBeNull();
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
  await page.getByRole("button", { name: "Choisir", exact: true }).click();
  await page.getByRole("button", { name: /batch-local/ }).click();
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
  await page.getByRole("button", { name: /batch-local/ }).click();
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
  await expect(page.getByRole("heading", { name: "Sessions" })).toBeVisible();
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
