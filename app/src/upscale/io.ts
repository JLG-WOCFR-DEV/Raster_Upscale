import { convertFileSrc, invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";

import type { PreparedImage, RuntimeProbe, UpscaleRequest, UpscaleResult } from "./types";

const imageFilters = [
  {
    name: "Images",
    extensions: ["bmp", "jpeg", "jpg", "png", "tif", "tiff", "webp"],
  },
];

export async function chooseInputImage(): Promise<string | null> {
  const selected = await open({
    title: "Choisir une image à agrandir",
    directory: false,
    multiple: false,
    filters: imageFilters,
  });
  return typeof selected === "string" ? selected : null;
}

export async function chooseOutputDirectory(): Promise<string | null> {
  const selected = await open({
    title: "Choisir le dossier de destination",
    directory: true,
    multiple: false,
    recursive: true,
  });
  return typeof selected === "string" ? selected : null;
}

export async function prepareImage(path: string): Promise<PreparedImage> {
  return invoke<PreparedImage>("prepare_image", { path });
}

export async function probeRuntime(): Promise<RuntimeProbe> {
  return invoke<RuntimeProbe>("probe_upscale_runtime");
}

export async function executeUpscale(request: UpscaleRequest): Promise<UpscaleResult> {
  return invoke<UpscaleResult>("run_upscale", { request });
}

export async function revealOutput(path: string): Promise<void> {
  await invoke("reveal_output", { path });
}

export function localImageUrl(path: string): string {
  return convertFileSrc(path);
}
