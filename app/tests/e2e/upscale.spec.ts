import { expect, test, type Page } from "@playwright/test";
import path from "node:path";
import { skipFirstRunGuide } from "./helpers";

test("guides the first local upscale and stays available from the toolbar", async ({ page }) => {
  await page.goto("/");

  const guide = page.getByRole("dialog", { name: "De l’image au résultat, sans quitter ce Mac" });
  await expect(guide).toBeVisible();
  await expect(guide.getByText("4 repères · moins d’une minute")).toBeVisible();
  await expect(guide.getByText("L’aperçu écran n’est pas cette preuve.")).toBeVisible();
  await expect(guide.getByRole("listitem")).toHaveCount(4);
  await expect(guide.getByText(/Fidèle rééchantillonne et n’invente rien/)).toBeVisible();
  await expect(guide.getByText(/pas une restauration OCR/)).toBeVisible();
  await expect(guide.getByText(/Rouvrir le résultat retrouve le fichier vérifié/)).toBeVisible();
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
  await expect(page.getByText("Challenge externe", { exact: true })).toBeHidden();
  await expect(
    page.getByText("Image et résultat restent sur ce Mac. Aucun envoi réseau."),
  ).toBeHidden();
  await expect(
    page.getByRole("button", { name: "Déposer ou choisir une image à agrandir" }),
  ).toBeVisible();
  await expect(
    page.getByText("2× ou 4×, dossier local. L’original n’est pas remplacé."),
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
  await expect(page.getByRole("heading", { name: "Upscale terminé" })).toBeHidden();
  await expect(page.getByRole("button", { name: "2×", exact: true })).toBeVisible();
  await expect(settingsTitle).toBeFocused();
  await expect(page.getByText("output-preview-upscaled-2x.png")).toBeVisible();
  await expect(page.getByText(/320 × 240 px/).first()).toBeVisible();
  await expect(page.getByText("Rééchantillonne. N’invente aucun détail.")).toBeVisible();
  await expect(page.getByText(/Taille du fichier et durée non estimées/)).toBeVisible();
  await expect(page.getByText(/1 image ·/)).toBeVisible();
  await expect(page.getByText("Aucun score ne choisit à ta place.")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Choisir le dossier de destination" }),
  ).toBeVisible();
  await expect(page.getByText("Moteur exact", { exact: true })).toBeHidden();
  await labMode.focus();
  await page.keyboard.press("Space");
  await expect(labMode).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Moteur exact", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /^Texte \/ illustration\b/ }).click();
  await expect(page.locator("[data-over-restore-reading]")).toBeVisible();
  await expect(page.getByText(/Aucun pré-downscale/)).toBeVisible();
  await simpleMode.click();
  await expect(page.locator("[data-over-restore-reading]")).toHaveCount(0);
  await labMode.click();
  await page.getByRole("button", { name: /^Fidèle\b/ }).click();
  await expect(page.locator("[data-over-restore-reading]")).toHaveCount(0);
  await expect(
    page.getByText("Image et résultat restent sur ce Mac. Aucun envoi réseau."),
  ).toBeVisible();
  await page.getByText("Diagnostic local", { exact: true }).click();
  await expect(page.getByText("Le traitement réel s’exécute dans l’app macOS.")).toBeVisible();
  await expect(page.locator("[data-app-build-identity='outside-app']")).toHaveText(
    "Disponible dans l’app macOS",
  );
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
  await expect(page.getByText(/^PNG · [^·]+ · 16 bits$/)).toBeVisible();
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
  await expect(page.getByRole("button", { name: /SeedVR2 · MLX/ })).toBeDisabled();
  await expect(page.getByText("Refusé sur une source 16 bits")).toBeVisible();
});

test("refuses a big-endian BigTIFF before any preview with its dedicated code", async ({
  page,
}) => {
  const refusal =
    "input.unsupported-tiff-variant : BigTIFF big-endian (ordre des octets Motorola) non pris en charge : archive-be.tif. Réenregistrez l’image en TIFF classique ou en BigTIFF little-endian, puis réessayez.";
  await page.addInitScript((message) => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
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
          if (command === "discover_latest_upscale_run") return null;
          if (command === "plugin:event|listen") return 1;
          if (command === "plugin:event|unlisten") return null;
          if (command === "plugin:dialog|open") return "/mock/source/archive-be.tif";
          if (command === "prepare_image") throw new Error(message);
          throw new Error(`Commande Tauri inattendue : ${command}`);
        },
      },
    });
    Object.defineProperty(window, "__TAURI_EVENT_PLUGIN_INTERNALS__", {
      configurable: true,
      value: { unregisterListener: () => {} },
    });
  }, refusal);

  await page.goto("/");
  await page.getByRole("button", { name: "Déposer ou choisir une image à agrandir" }).click();
  await expect(page.getByText(refusal, { exact: false })).toBeVisible();
  await expect(page.getByText(/batch\.configuration/)).toHaveCount(0);
  await expect(page.locator("img[src='/mock/source/archive-be.tif']")).toHaveCount(0);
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
          if (command === "app_build_identity") {
            return {
              version: "0.2.0",
              revision: "0123456789abcdef0123456789abcdef01234567",
              treeState: "clean",
              buildDateUtc: "2026-10-28T14:03:09Z",
              label: "0.2.0 · 0123456789ab · 2026-10-28 14:03 UTC",
            };
          }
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
  await expect(
    page.getByText("0.2.0 · 0123456789ab · 2026-10-28 14:03 UTC", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText("0.5.0-test", { exact: true })).toBeVisible();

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

for (const duration of [
  { caseName: "recorded duration", milliseconds: 148_630, expected: "149 s" },
  { caseName: "missing duration", milliseconds: 0, expected: "non enregistrée" },
]) {
  test(`discovers and reopens the last verified macOS result without selecting a root (${duration.caseName})`, async ({
    page,
  }) => {
    const fixtureUrl =
      "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png";
    await page.addInitScript(
      ({ assetUrl, recordedDurationMs }) => {
        window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
        let discoveryAvailable = false;
        let releaseDiscovery = () => {};
        const discoveryReady = new Promise<void>((resolve) => {
          releaseDiscovery = resolve;
        });
        window.addEventListener("test:release-latest-discovery", () => releaseDiscovery());
        window.addEventListener("test:verify-latest-result", () => {
          discoveryAvailable = true;
        });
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
                await discoveryReady;
                if (!discoveryAvailable) {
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
                    durationMs: recordedDurationMs,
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
                    createdFileFacts: {
                      color: "same",
                      sourceIccProfileSha256: "ab".repeat(32),
                      outputIccProfileSha256: "ab".repeat(32),
                      orientation: "reading-order",
                      sourceOrientation: 1,
                    },
                    auditionLab: {
                      planSha256: "f".repeat(64),
                      sourceSha256: "a".repeat(64),
                      scale: 4,
                      roi: { x: 8, y: 12, width: 32, height: 32 },
                      crop: { x: 0, y: 0, width: 48, height: 48 },
                      outputRoi: { x: 32, y: 48, width: 128, height: 128 },
                      contextPixels: 16,
                      cropCacheHit: true,
                      cropSha256: "1".repeat(64),
                      sourceRoiSha256: "2".repeat(64),
                      candidates: [
                        {
                          candidateId: "candidate-1",
                          label: "Fidèle",
                          modelId: "lanczos",
                          recipeSha256: "b".repeat(64),
                          treatmentSha256: "c".repeat(64),
                          status: "succeeded",
                          cacheHit: true,
                          runtimeId: "pillow-lanczos",
                          device: "cpu",
                          dtype: "uint8",
                        },
                        {
                          candidateId: "candidate-2",
                          label: "Net",
                          modelId: "lanczos",
                          recipeSha256: "d".repeat(64),
                          treatmentSha256: "e".repeat(64),
                          status: "succeeded",
                          cacheHit: false,
                          runtimeId: "pillow-lanczos",
                          device: "cpu",
                          dtype: "uint8",
                        },
                      ],
                    },
                    difficultyMap: {
                      signals: [
                        {
                          signalId: "clipping_total_delta_from_input",
                          category: "clipping",
                          label: "Clipping fraction delta from input",
                          valueLabel: "0.02",
                          unit: "fraction",
                          protocol: "encoded-rgb-clipping-reference-free-v1",
                          calibration: "uncalibrated",
                          availability: "observed",
                          limitation: "Les extrema RGB encodés peuvent être intentionnels.",
                        },
                        {
                          signalId: "face_art_residual_hf",
                          category: "face_art",
                          label: "Haute fréquence / artefact portrait",
                          valueLabel: "0.42",
                          unit: "code-value",
                          protocol: "portrait-artifact-v1",
                          calibration: "uncalibrated",
                          availability: "observed",
                          limitation: "Proxy structurel de ROI, pas un verdict.",
                        },
                      ],
                      rois: [
                        {
                          roiId: "lashes",
                          label: "Cils",
                          x: 48,
                          y: 12,
                          width: 64,
                          height: 48,
                          readings: [{ signalId: "face_art_residual_hf", valueLabel: "0.51" }],
                        },
                      ],
                    },
                    tileSeams: {
                      verticalPx: [160, 320],
                      horizontalPx: [240],
                      tileCount: 6,
                      protocol: "recorded-tile-boundaries-v1",
                      limitation:
                        "Frontières enregistrées par l’adapteur. Pas un verdict de couture calibré.",
                    },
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
      },
      { assetUrl: fixtureUrl, recordedDurationMs: duration.milliseconds },
    );

    await page.goto("/");
    const unavailable = page.getByRole("heading", { name: "Dernier résultat indisponible" });
    await expect(page.locator("[data-activity-spinner='true']").last()).toBeVisible();
    await page.evaluate(() => window.dispatchEvent(new Event("test:release-latest-discovery")));
    await expect(unavailable).toBeVisible();
    await expect(page.getByText(/ne correspond plus à son empreinte de preuve/)).toBeVisible();

    await page.evaluate(() => window.dispatchEvent(new Event("test:verify-latest-result")));
    await page.getByRole("button", { name: "Réessayer" }).click();
    await expect(page.getByRole("heading", { name: "Dernier résultat vérifié" })).toBeVisible();
    await expect(
      page.getByText(/poster-upscaled-4x\.png · 4× · 640 × 480 px · empreintes SHA-256 conformes/),
    ).toBeVisible();

    await page.getByRole("button", { name: "Rouvrir le résultat" }).click();
    await expect(page.getByRole("heading", { name: "Upscale terminé" })).toBeVisible();
    await expect(page.getByText("poster-upscaled-4x.png").first()).toBeVisible();
    await expect(page.getByText("Fichier vérifié")).toBeVisible();
    const durationTerm = page.getByText("Durée du traitement", { exact: true });
    await expect(durationTerm).toBeVisible();
    await expect(durationTerm.locator("xpath=following-sibling::dd[1]")).toHaveText(
      duration.expected,
    );
    await expect(
      page.getByText(
        "Empreinte locale du fichier. Ce n’est pas une fidélité ni une qualité certifiée.",
      ),
    ).toBeVisible();
    await expect(
      page.getByText("Profil couleur conservé. Empreinte abababab, identique à la source."),
    ).toBeVisible();
    await expect(
      page.getByText(
        "Pixels dans le sens de lecture. Le fichier créé n’a pas de balise d’orientation.",
      ),
    ).toBeVisible();
    await expect(page.getByText("verified · verified")).toHaveCount(0);
    await expect(page.getByText("Lecture haute fréquence")).toHaveCount(0);
    await expect(page.getByText("Frontières de tuiles", { exact: true })).toHaveCount(0);

    await page.getByRole("button", { name: "Lab", exact: true }).click();
    await expect(page.getByText("verified · verified")).toBeVisible();
    await expect(page.getByText("8, 12 · 32 × 32 px source")).toBeVisible();
    await expect(page.getByText(/crop cache/)).toBeVisible();
    await expect(page.getByText(/Fidèle · cache · pillow-lanczos · cpu · uint8/)).toBeVisible();
    await expect(
      page.getByText(/Netteté douce · recalculé · pillow-lanczos · cpu · uint8/),
    ).toBeVisible();
    await page.getByText("Lecture haute fréquence").click();
    await expect(
      page.getByText(/lecture seule, non calibrée, pas un masque de mixage/i),
    ).toBeVisible();
    await expect(page.getByText("Clipping fraction delta from input")).toBeVisible();
    await expect(page.getByText("Cils · 48, 12 · 64 × 48 px sortie")).toBeVisible();
    await page.getByText("Frontières de tuiles", { exact: true }).click();
    await expect(page.getByText(/pas un verdict de couture/i)).toBeVisible();
    await expect(
      page.getByText(/2 verticales · 1 horizontale · 6 tuiles enregistrées/),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: /lancer|recommander|advisor/i })).toHaveCount(0);
  });
}

async function installVariantComparisonMock(page: Page) {
  const fixtureUrl =
    "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png";
  await page.addInitScript((assetUrl) => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    let runIndex = 0;
    let releasePreviews = () => {};
    const previewsReady = new Promise<void>((resolve) => {
      releasePreviews = resolve;
    });
    window.addEventListener("test:release-comparison-previews", () => {
      window.localStorage.setItem("test:comparison-previews-released", "true");
      releasePreviews();
    });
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
          const difficultyMap = {
            signals: [
              {
                signalId: "face_art_residual_hf",
                category: "face_art",
                label: "Haute fréquence / artefact portrait",
                valueLabel: "0.42",
                unit: "code-value",
                protocol: "portrait-artifact-v1",
                calibration: "uncalibrated",
                availability: "observed",
                limitation: "Proxy structurel de ROI, pas un verdict.",
              },
            ],
            rois: [
              {
                roiId: "lashes",
                label: "Cils",
                x: 48,
                y: 12,
                width: 64,
                height: 48,
                readings: [{ signalId: "face_art_residual_hf", valueLabel: "0.51" }],
              },
            ],
          };
          const tileSeams = {
            verticalPx: [80, 160],
            horizontalPx: [60],
            tileCount: 6,
            protocol: "recorded-tile-boundaries-v1",
            limitation:
              "Frontières enregistrées par l’adapteur. Pas un verdict de couture calibré.",
          };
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
              difficultyMap,
              tileSeams,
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
                difficultyMap,
                tileSeams,
              },
            };
          }
          if (command === "prepare_comparison_previews") {
            if (!window.localStorage.getItem("test:comparison-previews-released")) {
              await previewsReady;
            }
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
          if (command === "prepare_master_crops") {
            const width = Math.min(args?.width ?? 1024, 1024);
            const height = Math.min(args?.height ?? 1024, 1024);
            const cropX = Math.max(0, Math.round((args?.centerX ?? 0.5) * 8_000 - width / 2));
            const cropY = Math.max(0, Math.round((args?.centerY ?? 0.5) * 6_000 - height / 2));
            window.localStorage.setItem(
              "raster-upscale:last-master-crop-test",
              JSON.stringify({
                centerX: args?.centerX,
                centerY: args?.centerY,
                height: args?.height,
                pathCount: args?.paths?.length ?? 0,
                width: args?.width,
              }),
            );
            return (args?.paths ?? []).map((path, index) => ({
              cacheHit: index > 0,
              cropHeight: height,
              cropPath: `/mock/cache/master-crop-${index + 1}.png`,
              cropWidth: width,
              cropX,
              cropY,
              masterBitDepth: 8,
              masterColorSpace: "RGB",
              masterHasAlpha: false,
              masterHeight: 6_000,
              masterWidth: 8_000,
              previewBitDepth: 8,
              previewColorSpace: "RGB",
              previewHasAlpha: false,
              sourcePath: path,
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
}

async function prepareFirstComparisonVersion(page: Page) {
  await installVariantComparisonMock(page);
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
}

test("inspects the before-after image with pan, zoom and keyboard", async ({ page }) => {
  await prepareFirstComparisonVersion(page);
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
  const panX = beforeAfterBox!.x + beforeAfterBox!.width / 2;
  const panY = beforeAfterBox!.y + beforeAfterBox!.height * 0.72;
  await page.mouse.move(panX, panY);
  await page.mouse.down();
  await page.mouse.move(panX - 80, panY - 45, { steps: 4 });
  await expect
    .poll(() => beforeAfterViewport.evaluate((element) => element.scrollLeft))
    .toBeGreaterThan(30);
  const probePoint = await beforeAfterViewport.evaluate((viewport) => {
    const image = viewport.querySelector("[data-inspector-probe-image='true']");
    if (!(image instanceof HTMLElement)) return null;
    const view = viewport.getBoundingClientRect();
    const bitmap = image.getBoundingClientRect();
    const left = Math.max(view.left, bitmap.left) + 4;
    const right = Math.min(view.right, bitmap.right) - 4;
    const top = Math.max(view.top, bitmap.top) + 4;
    const bottom = Math.min(view.bottom, bitmap.bottom) - 4;
    if (right - left < 8 || bottom - top < 8) return null;
    const wipeY = view.top + view.height / 2;
    const x = left + (right - left) * 0.35;
    let y = top + (bottom - top) * 0.82;
    if (Math.abs(y - wipeY) < 28) y = top + (bottom - top) * 0.18;
    if (Math.abs(y - wipeY) < 28) return null;
    return { x, y };
  });
  expect(probePoint).not.toBeNull();
  await page.mouse.move(probePoint!.x, probePoint!.y);
  await expect(
    beforeAfter.getByRole("status", { name: "Sonde du pixel sous le pointeur" }),
  ).toContainText(/x \d+ · y \d+ · RGBA/);
  await page.keyboard.press("Escape");
  await expect(beforeAfterViewport).toHaveCSS("cursor", "grab");
  const cancelledPanLeft = await beforeAfterViewport.evaluate((element) => element.scrollLeft);
  await page.mouse.move(panX - 140, panY - 80, { steps: 3 });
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
  await beforeAfterZoom.press("Enter");
  await expect(beforeAfterViewport).toHaveAttribute("data-inspector-zoom-percent", "600.000");
  await expect(
    beforeAfter.getByText("Flèches : 1 px de l’image. Maj : 10 px. Option : pas large."),
  ).toBeVisible();
  await beforeAfterViewport.focus();
  await beforeAfterViewport.evaluate((element) => {
    element.scrollLeft = 0;
    element.scrollTop = 0;
  });
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => beforeAfterViewport.evaluate((element) => element.scrollLeft)).toBe(6);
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
});

async function prepareTwoComparisonVersions(page: Page) {
  await prepareFirstComparisonVersion(page);
  await page.getByRole("button", { name: "Créer une autre version" }).click();
  await page.getByRole("button", { name: "4×", exact: true }).click();
  await page.getByRole("button", { name: "Créer la version 4×" }).click();
  await expect(page.getByText("2 versions conservées pour cette image.")).toBeVisible();
}

test("keeps two local versions and compares the same relative zone", async ({ page }) => {
  await prepareTwoComparisonVersions(page);
  const compare = page.getByRole("button", { name: "Comparer les 2 versions" });
  await compare.click();
  const dialog = page.getByRole("dialog", { name: "Comparer 2 versions" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText("Préparation des aperçus locaux…", { exact: true })).toBeVisible();
  await expect(dialog.locator("[data-activity-spinner='true']")).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Exporter la vue comparative" })).toBeDisabled();
  await page.evaluate(() => window.dispatchEvent(new Event("test:release-comparison-previews")));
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

  await dialog.getByRole("button", { name: "Lire le master 1:1" }).click();
  await expect(dialog.getByRole("status", { name: "État des aperçus comparatifs" })).toContainText(
    /Crop master 1:1/,
  );
  await expect(dialog.getByText(/1:1 = 1 pixel master/)).toBeVisible();
  await expect(dialog.getByText(/crop master \d+, \d+/)).toHaveCount(2);
  await expect(dialog.getByText(/3 072 px max/)).toHaveCount(0);
  await expect(
    dialog.getByText(/ni un score qualité ni une mesure native16|sans score global/),
  ).toBeVisible();
  expect(
    await page.evaluate(() =>
      JSON.parse(window.localStorage.getItem("raster-upscale:last-master-crop-test") ?? "null"),
    ),
  ).toEqual(
    expect.objectContaining({
      pathCount: 2,
      width: expect.any(Number),
      height: expect.any(Number),
    }),
  );
  const cropRequest = await page.evaluate(() =>
    JSON.parse(window.localStorage.getItem("raster-upscale:last-master-crop-test") ?? "null"),
  );
  expect(cropRequest.width).toBeLessThanOrEqual(1024);
  expect(cropRequest.height).toBeLessThanOrEqual(1024);
  expect(cropRequest.centerX).toBeGreaterThan(0);
  expect(cropRequest.centerX).toBeLessThan(1);
  await displayMode.getByRole("button", { name: "Différences" }).click();
  await expect(dialog.getByText(/ni un score qualité/)).toBeVisible();
  await displayMode.getByRole("button", { name: "Versions" }).click();
  await dialog.getByRole("button", { name: "Revenir à l’aperçu" }).click();
  await expect(dialog.getByRole("status", { name: "État des aperçus comparatifs" })).toContainText(
    "Aperçus optimisés · 3 072 px max · originaux et preuves inchangés",
  );
  await expect(dialog.getByText(/1:1 = 1 pixel aperçu/)).toBeVisible();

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
});

test("restores the saved comparison zone and recorded durations", async ({ page }) => {
  await prepareTwoComparisonVersions(page);
  await page.getByRole("button", { name: "Lab", exact: true }).click();
  await page.getByRole("button", { name: "Comparer les 2 versions" }).click();
  const dialog = page.getByRole("dialog", { name: "Comparer 2 versions" });
  await expect(dialog).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("test:release-comparison-previews")));
  await expect(dialog.getByRole("status", { name: "État des aperçus comparatifs" })).toContainText(
    "Aperçus optimisés",
  );
  await dialog.getByRole("spinbutton", { name: "Zoom personnalisé en pourcentage" }).fill("200");
  await dialog.getByRole("button", { name: "Nommer la zone actuelle" }).click();
  await dialog.getByRole("textbox", { name: "Nom de la zone" }).fill("Texte fin");
  await dialog.getByRole("button", { name: "Enregistrer la zone" }).click();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await page.reload();
  await expect(page.getByText("2 versions précédentes")).toBeVisible();
  const reopen = page.getByRole("button", { name: "Rouvrir la comparaison" });
  await reopen.click();
  await expect(dialog).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Afficher la zone Texte fin, zoom 200 %" }),
  ).toBeVisible();
  await expect(dialog.getByText(/traitement : [12]\.0 s/)).toHaveCount(2);
  await expect(dialog.getByText("Axes bruts enregistrés · 2")).toHaveCount(2);
  await dialog.getByText("Axes bruts enregistrés · 2").first().click();
  await expect(dialog.getByText("reference_psnr_db").first()).toBeVisible();
  await expect(dialog.getByText(/sans score global/)).toBeVisible();
  await expect(dialog.locator("[data-difficulty-roi='lashes']")).toHaveCount(2);
  await expect(dialog.locator("[data-tile-seam='vertical']")).toHaveCount(4);
  await expect(dialog.getByText("Cils").first()).toBeVisible();
  await dialog.getByRole("button", { name: "Supprimer la zone Texte fin" }).click();
  await expect(dialog.getByText("Texte fin", { exact: true })).toBeHidden();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("button", { name: "Comparer les 2 versions" })).toBeFocused();
});

test("compares the hashed faithful intermediate after a single Photo IA run", async ({ page }) => {
  const fixtureUrl =
    "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png";
  const intermediateHash = "a".repeat(64);
  const recipeHash = "c".repeat(64);
  const outputHash = "d".repeat(64);
  await page.addInitScript(
    ({ assetUrl, hash, recipe, output }) => {
      window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
      const revealedPaths: string[] = [];
      Object.defineProperty(window, "__revealedPaths", {
        configurable: true,
        get: () => revealedPaths,
      });
      const photoResult = {
        runId: "photo-1",
        runDirectory: "/mock/runs/photo-1",
        outputPath: "/mock/output/affiche-upscaled-2x.png",
        jobJournal: "/mock/runs/photo-1/job.json",
        status: "succeeded",
        scale: 2,
        durationMs: 4_200,
        reproducibilityStatus: "verified",
        qualityMetrics: {},
        runtime: {
          status: "ready",
          runtimeId: "mlx",
          framework: "MLX",
          provider: "mlx",
          device: "mlx",
          dtype: "fp16",
        },
        outputFormat: "png",
        outputWidth: 320,
        outputHeight: 240,
        outputSizeBytes: 24_690,
        conflictAction: "use",
        deliveryVerificationStatus: "verified",
        engineId: "mflux-seedvr2-3b",
        intent: "creative-experimental",
        domain: "photo",
        recipeHash: recipe,
        outputSha256: output,
        inventionAllowed: true,
        faithfulIntermediate: {
          path: "/mock/runs/photo-1/artifacts/faithful-intermediate.png",
          sha256: hash,
          width: 320,
          height: 240,
          sizeBytes: 12_000,
        },
      };
      const photoInspection = {
        source: {
          path: "/mock/source/affiche.png",
          fileName: "affiche.png",
          extension: "png",
          sizeBytes: 12_345,
          width: 160,
          height: 120,
        },
        outputRoot: "/mock/output",
        result: photoResult,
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
            args?: {
              candidatePath?: string | null;
              options?: { directory?: boolean };
              path?: string;
              paths?: string[];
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
            if (command === "plugin:dialog|open") {
              return args?.options?.directory ? "/mock/output" : "/mock/source/affiche.png";
            }
            if (command === "prepare_image") {
              return photoInspection.source;
            }
            if (command === "run_upscale") return photoResult;
            if (command === "inspect_upscale_run") return photoInspection;
            if (command === "discover_latest_upscale_run") {
              return args?.candidatePath ? photoInspection : null;
            }
            if (command === "prepare_comparison_previews") {
              return (args?.paths ?? []).map((path, index) => ({
                cacheHit: index > 0,
                optimized: true,
                previewHeight: 240,
                previewPath: `/mock/cache/comparison-${index + 1}.png`,
                previewWidth: 320,
                sourceHeight: 240,
                sourcePath: path,
                sourceWidth: 320,
              }));
            }
            if (command === "read_comparison_image") {
              return fetch(assetUrl).then((response) => response.arrayBuffer());
            }
            if (command === "reveal_output") {
              if (args?.path) revealedPaths.push(args.path);
              return null;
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
    },
    { assetUrl: fixtureUrl, hash: intermediateHash, recipe: recipeHash, output: outputHash },
  );

  await page.goto("/");
  await page.getByRole("button", { name: "Déposer ou choisir une image à agrandir" }).click();
  await expect(page.getByRole("heading", { name: "Préparer l’upscale" })).toBeVisible();
  await page.getByRole("button", { name: /^Créatif IA\b/ }).click();
  await page.getByRole("button", { name: "Choisir le dossier et créer" }).click();
  await expect(page.getByText("1 version conservée pour cette image.")).toBeVisible();
  await expect(page.getByText("2 passes · intermédiaire fidèle conservé")).toBeVisible();
  await expect(
    page.getByText("Empreinte dddddddddddd…. Ce n’est pas une fidélité ni une qualité certifiée."),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Créer une autre version" })).toBeVisible();
  await page.getByRole("button", { name: "Afficher dans le Finder" }).click();
  await page.getByRole("button", { name: "Afficher l’intermédiaire fidèle" }).click();
  await expect
    .poll(() =>
      page.evaluate(() => (window as unknown as { __revealedPaths: string[] }).__revealedPaths),
    )
    .toEqual([
      "/mock/output/affiche-upscaled-2x.png",
      "/mock/runs/photo-1/artifacts/faithful-intermediate.png",
    ]);

  const compare = page.getByRole("button", { name: "Comparer les 2 versions" });
  await compare.click();
  const dialog = page.getByRole("dialog", { name: "Comparer 2 versions" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText("Fidèle (intermédiaire)")).toBeVisible();
  await expect(dialog.getByText("Créatif IA")).toBeVisible();
  await expect(dialog.getByText("Lanczos · déterministe · non relancé")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();

  await page.getByRole("button", { name: "Lab", exact: true }).click();
  await expect(page.getByText(recipeHash)).toBeVisible();
  await expect(page.getByText(outputHash)).toBeVisible();
  await expect(page.getByText(intermediateHash).first()).toBeVisible();
  await expect(page.getByText("autorisée")).toBeVisible();
  await expect(
    page.getByText("/mock/runs/photo-1/artifacts/faithful-intermediate.png"),
  ).toBeVisible();
  await expect(page.getByText("/mock/output/affiche-upscaled-2x.png").first()).toBeVisible();

  await page.reload();
  await expect(page.getByRole("heading", { name: "Dernier résultat vérifié" })).toBeVisible();
  await page.getByRole("button", { name: "Rouvrir le résultat" }).click();
  await expect(page.getByRole("heading", { name: "Upscale terminé" })).toBeVisible();
  await expect(page.getByText("1 version conservée pour cette image.")).toBeVisible();
  await expect(page.getByText("2 passes · intermédiaire fidèle conservé")).toBeVisible();
  await page.getByRole("button", { name: "Comparer les 2 versions" }).click();
  const reopened = page.getByRole("dialog", { name: "Comparer 2 versions" });
  await expect(reopened).toBeVisible();
  await expect(reopened.getByText("Fidèle (intermédiaire)")).toBeVisible();
  await expect(reopened.getByText("Créatif IA")).toBeVisible();
});

test("retains a blind audition ROI as Zone testée at 100% in the comparison", async ({ page }) => {
  const fixtureUrl =
    "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png";
  const intermediateHash = "a".repeat(64);
  await page.addInitScript(
    ({ assetUrl, hash }) => {
      window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
      const photoResult = {
        runId: "photo-1",
        runDirectory: "/mock/runs/photo-1",
        outputPath: "/mock/output/affiche-upscaled-2x.png",
        jobJournal: "/mock/runs/photo-1/job.json",
        status: "succeeded",
        scale: 2,
        durationMs: 4_200,
        reproducibilityStatus: "verified",
        qualityMetrics: {},
        runtime: {
          status: "ready",
          runtimeId: "mlx",
          framework: "MLX",
          provider: "mlx",
          device: "mlx",
          dtype: "fp16",
        },
        outputFormat: "png",
        outputWidth: 320,
        outputHeight: 240,
        outputSizeBytes: 24_690,
        conflictAction: "use",
        deliveryVerificationStatus: "verified",
        engineId: "mflux-seedvr2-3b",
        intent: "creative-experimental",
        domain: "photo",
        faithfulIntermediate: {
          path: "/mock/runs/photo-1/artifacts/faithful-intermediate.png",
          sha256: hash,
          width: 320,
          height: 240,
          sizeBytes: 12_000,
        },
      };
      const photoInspection = {
        source: {
          path: "/mock/source/affiche.png",
          fileName: "affiche.png",
          extension: "png",
          sizeBytes: 12_345,
          width: 160,
          height: 120,
        },
        outputRoot: "/mock/output",
        result: photoResult,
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
            args?: {
              options?: { directory?: boolean };
              paths?: string[];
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
            if (command === "plugin:dialog|open") {
              return args?.options?.directory ? "/mock/output" : "/mock/source/affiche.png";
            }
            if (command === "prepare_image") return photoInspection.source;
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
            if (command === "run_upscale") return photoResult;
            if (command === "inspect_upscale_run") return photoInspection;
            if (command === "discover_latest_upscale_run") return null;
            if (command === "prepare_comparison_previews") {
              return (args?.paths ?? []).map((path, index) => ({
                cacheHit: index > 0,
                optimized: true,
                previewHeight: 240,
                previewPath: `/mock/cache/comparison-${index + 1}.png`,
                previewWidth: 320,
                sourceHeight: 240,
                sourcePath: path,
                sourceWidth: 320,
              }));
            }
            if (command === "read_comparison_image") {
              return fetch(assetUrl).then((response) => response.arrayBuffer());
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
    },
    { assetUrl: fixtureUrl, hash: intermediateHash },
  );

  await page.goto("/");
  await page.getByRole("button", { name: "Déposer ou choisir une image à agrandir" }).click();
  await expect(page.getByRole("heading", { name: "Préparer l’upscale" })).toBeVisible();
  await page.getByRole("button", { name: "Tester une zone" }).click();
  const audition = page.getByRole("dialog", { name: "Tester une zone" });
  await audition.getByRole("button", { name: "Lancer 2 traitements locaux" }).click();
  await expect(audition.getByRole("button", { name: "Révéler les noms" })).toBeVisible();
  await expect(audition.getByText("Fidèle", { exact: true })).toBeHidden();
  await expect(audition.getByRole("radio", { name: /Version A|Version B/ })).toHaveCount(2);

  const zoneName = audition.getByRole("textbox", { name: "Nom de la zone" });
  await expect(zoneName).toHaveValue("Zone testée");
  expect(await zoneName.inputValue()).not.toMatch(/cils|Fidèle|Net|Version/);
  await zoneName.focus();
  await page.keyboard.press("Enter");
  await expect(audition.getByRole("status")).toContainText(
    "Zone testée · retenue pour le comparateur 1:1",
  );

  await page.keyboard.press("Escape");
  await expect(audition).toBeHidden();

  await page.getByRole("button", { name: /^Créatif IA\b/ }).click();
  await page.getByRole("button", { name: "Choisir le dossier et créer" }).click();
  await expect(page.getByText("1 version conservée pour cette image.")).toBeVisible();

  const stored = await page.evaluate(() =>
    JSON.parse(window.localStorage.getItem("raster-upscale:last-comparison:v1") ?? "null"),
  );
  expect(stored?.rois?.[0]?.label).toBe("Zone testée");
  expect(stored?.rois?.[0]?.zoom).toBe(100);

  await page.getByRole("button", { name: "Comparer les 2 versions" }).click();
  const comparison = page.getByRole("dialog", { name: "Comparer 2 versions" });
  await expect(comparison).toBeVisible();
  await expect(
    comparison.getByRole("button", { name: "Afficher la zone Zone testée, zoom 100 %" }),
  ).toBeVisible();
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
  await dialog.getByRole("radio", { name: "Netteté douce" }).check();
  await dialog.getByRole("button", { name: "Préparer ce traitement" }).click();

  await expect(dialog).toBeHidden();
  await expect(
    page.getByText(/Traitement « Netteté douce » préparé depuis la zone testée/),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: /Netteté douce/ })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(
    await page.evaluate(() =>
      window.localStorage.getItem("raster-upscale:unexpected-audition-run"),
    ),
  ).toBeNull();
});
