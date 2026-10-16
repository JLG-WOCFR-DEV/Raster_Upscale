import { expect, test } from "@playwright/test";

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
  await expect(page.getByRole("heading", { name: "Modèles", exact: true, level: 1 })).toBeVisible();
  await expect(page.getByText("Lecture des manifestes et du cache local…")).toBeVisible();
  await expect(page.locator("[data-activity-spinner='true']")).toBeVisible();
  await expect(page.getByText("Lanczos reference").first()).toBeVisible();
  await expect(page.getByText("Inclus, aucun téléchargement").first()).toBeVisible();
  await expect(page.getByText("Inclus dans l’app. Aucun téléchargement de poids.")).toBeVisible();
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
