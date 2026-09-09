import { expect, test } from "@playwright/test";

test("applies overlays only to the current selection, including a filtered view", async ({
  page,
}) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    const paths = ["/mock/alpha.png", "/mock/bravo.png", "/mock/charlie.png", "/mock/delta.png"];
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
  await expect(page.getByText("4 images dans la file d’attente")).toBeVisible();

  await page.getByRole("checkbox", { name: "Sélectionner alpha.png" }).click();
  await page
    .getByRole("checkbox", { name: "Sélectionner bravo.png" })
    .click({ modifiers: ["Shift"] });
  await expect(page.getByText("2 images visées · facteur du lot · PNG")).toBeVisible();

  await page.getByLabel("Format pour la sélection").selectOption("jpeg");
  await expect(page.getByText("2 images visées · JPEG")).toBeVisible();
  await expect(page.getByLabel("Format pour alpha.png")).toHaveValue("jpeg");
  await expect(page.getByLabel("Format pour bravo.png")).toHaveValue("jpeg");
  await expect(page.getByLabel("Format pour charlie.png")).toHaveValue("");
  await expect(page.getByLabel("Format pour delta.png")).toHaveValue("");

  await page.getByRole("button", { name: "Aucune" }).click();
  await page.getByLabel("Filtrer la file affichée").fill("delta");
  await page.getByRole("checkbox", { name: "Sélectionner les images visibles" }).click();
  await expect(page.getByText("1 image visée · facteur du lot · PNG")).toBeVisible();
  await page.getByRole("button", { name: "4 ×" }).click();
  await expect(page.getByText("1 image visée · 4 ×", { exact: true })).toBeVisible();

  await page.getByLabel("Filtrer la file affichée").fill("");
  await expect(page.getByRole("checkbox", { name: "4 × pour delta.png" })).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "4 × pour alpha.png" })).not.toBeChecked();
  await expect(page.getByLabel("Format pour alpha.png")).toHaveValue("jpeg");
  await expect(page.getByLabel("Format pour charlie.png")).toHaveValue("");

  await page.getByRole("checkbox", { name: "Sélectionner alpha.png" }).focus();
  await page.keyboard.press("ControlOrMeta+a");
  await expect(page.getByText("4 images visées · facteur mixte · formats mixtes")).toBeVisible();
});
