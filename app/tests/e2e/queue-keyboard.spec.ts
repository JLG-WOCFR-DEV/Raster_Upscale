import { expect, test } from "@playwright/test";

test("reaches import, settings, launch and stop from the keyboard", async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    let rejectRun: ((reason: Error) => void) | null = null;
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
        invoke: async (command: string, args?: Record<string, unknown>) => {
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
            const options =
              args && typeof args.options === "object" && args.options
                ? (args.options as Record<string, unknown>)
                : (args ?? {});
            if (options.directory) return "/mock/outputs";
            return ["/mock/affiche.png"];
          }
          if (command === "prepare_image") {
            const path = String(args?.path ?? "");
            return {
              path,
              fileName: path.split("/").at(-1) ?? path,
              extension: "png",
              sizeBytes: 1024,
              width: 160,
              height: 120,
            };
          }
          if (command === "assign_batch_item_ids") {
            const paths = Array.isArray(args?.paths) ? (args.paths as string[]) : [];
            return paths.map((path, index) => ({
              path,
              itemId: `item-${String(index + 1).padStart(6, "0")}`,
            }));
          }
          if (command === "run_upscale_batch") {
            return await new Promise((_, reject) => {
              rejectRun = reject;
            });
          }
          if (command === "cancel_upscale") {
            rejectRun?.(new Error("Traitement local arrêté."));
            rejectRun = null;
            return true;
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
  await page.emulateMedia({ reducedMotion: "reduce" });
  const queueNav = page.getByRole("button", { name: "File d’attente" });
  await queueNav.focus();
  await page.keyboard.press("Enter");
  const add = page.getByRole("button", { name: "Ajouter" });
  await expect(add).toBeVisible({ timeout: 20_000 });
  await page.evaluate(() => {
    document.documentElement.style.zoom = "1.5";
  });
  await expect(add).toBeVisible();
  await page.evaluate(() => {
    document.documentElement.style.zoom = "1";
  });
  await add.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("checkbox", { name: "Sélectionner affiche.png" })).toBeVisible();

  const destination = page.getByRole("button", { name: "Choisir le dossier de destination" });
  await destination.focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("button", { name: "Dossier de destination : outputs" }),
  ).toBeVisible();

  const scaleFour = page.getByRole("button", { name: "4×" });
  await scaleFour.focus();
  await page.keyboard.press("Space");
  await expect(scaleFour).toHaveAttribute("aria-pressed", "true");

  await page.getByRole("button", { name: "Lancer 1 image" }).focus();
  await page.keyboard.press("Enter");
  const stop = page.getByRole("button", { name: "Arrêter" });
  await expect(stop).toBeFocused();
  await expect(page.getByRole("progressbar")).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(stop).toBeHidden();
});
