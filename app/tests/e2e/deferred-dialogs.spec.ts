import { expect, test, type Page } from "@playwright/test";

async function prepareAudition(page: Page) {
  await page.addInitScript(() => {
    localStorage.setItem("raster-upscale:first-run-guide:v1", "completed");
    Object.defineProperty(window, "__TAURI_INTERNALS__", {
      value: {
        metadata: { currentWindow: { label: "main" }, currentWebview: { label: "main" } },
        convertFileSrc: () =>
          "/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png",
        transformCallback: () => 1,
        unregisterCallback: () => {},
        invoke: async (command: string) => {
          if (command === "plugin:dialog|open") return "/mock/image.png";
          if (command === "discover_latest_upscale_run") return null;
          if (command === "probe_upscale_runtime")
            return {
              available: true,
              engines: [{ engineId: "lanczos", available: true }],
              detail: "Fixture locale",
            };
          if (command === "prepare_image")
            return {
              path: "/mock/image.png",
              fileName: "image.png",
              extension: "png",
              width: 160,
              height: 120,
              sizeBytes: 1234,
            };
          if (command === "plugin:event|listen") return 1;
          if (command === "plugin:event|unlisten") return null;
          throw new Error(`Commande inattendue : ${command}`);
        },
      },
    });
    Object.defineProperty(window, "__TAURI_EVENT_PLUGIN_INTERNALS__", {
      value: { unregisterListener: () => {} },
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Déposer ou choisir une image à agrandir" }).click();
  await expect(page.getByRole("heading", { name: "Préparer l’upscale" })).toBeVisible();
}

test("loads the audition on demand and preserves keyboard dismissal while loading", async ({
  page,
}) => {
  let release = () => {};
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  let requests = 0;
  await page.route("**/assets/AuditionDialog-*.js*", async (route) => {
    requests += 1;
    await gate;
    await route.continue();
  });
  await prepareAudition(page);
  expect(requests).toBe(0);
  const trigger = page.getByRole("button", { name: "Tester une zone" });
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "Tester une zone" });
  await expect(dialog.getByText("Chargement du dialogue local…")).toBeVisible();
  await expect(dialog.getByRole("heading")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(dialog.getByRole("button", { name: "Fermer", exact: true })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
  release();
  await trigger.click();
  await expect(dialog.getByRole("button", { name: "Lancer 2 traitements locaux" })).toBeVisible();
  await expect(dialog.getByRole("heading", { name: "Tester une zone" })).toBeFocused();
  expect(requests).toBe(1);
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
});

test("contains a failed dialog import and offers retry without losing the image", async ({
  page,
}) => {
  let requests = 0;
  await page.route("**/assets/AuditionDialog-*.js*", async (route) => {
    requests += 1;
    if (requests === 1) await route.fulfill({ status: 503, body: "Unavailable" });
    else await route.continue();
  });
  await prepareAudition(page);
  const trigger = page.getByRole("button", { name: "Tester une zone" });
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "Tester une zone" });
  await expect(dialog.getByRole("alert")).toHaveText("Dialogue indisponible");
  await dialog.getByRole("button", { name: "Réessayer" }).click();
  await expect(dialog.getByRole("button", { name: "Lancer 2 traitements locaux" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await expect(page.getByRole("heading", { name: "Préparer l’upscale" })).toBeVisible();
});
