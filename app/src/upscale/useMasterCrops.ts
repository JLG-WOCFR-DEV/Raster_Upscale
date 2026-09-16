import { useCallback, useEffect, useState } from "react";

import { isTauriRuntime } from "../tauriRuntime";
import { localImageUrl, prepareMasterCrops } from "./io";
import {
  applyMasterCrops,
  masterCropNotice,
  type MasterCrop,
  type MasterCropRequest,
} from "./masterCrop";
import type { UpscaleVariant } from "./types";

export type MasterCropState =
  | { status: "idle" }
  | { status: "preparing" }
  | { status: "failed"; message: string }
  | {
      status: "ready";
      crops: MasterCrop[];
      notice: string;
      variants: UpscaleVariant[];
    };

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function variantIdentity(variants: readonly UpscaleVariant[]): string {
  return variants.map((variant) => variant.result.outputPath).join("\0");
}

export function useMasterCrops(baseVariants: readonly UpscaleVariant[]) {
  const tauri = isTauriRuntime();
  const [state, setState] = useState<MasterCropState>({ status: "idle" });
  const identity = variantIdentity(baseVariants);

  useEffect(() => {
    setState({ status: "idle" });
  }, [identity]);

  const inspect = useCallback(
    async (request: MasterCropRequest) => {
      setState({ status: "preparing" });
      try {
        if (!tauri) {
          throw new Error("Le crop master 1:1 est disponible dans l’app macOS.");
        }
        const crops = await prepareMasterCrops({
          paths: baseVariants.map((variant) => variant.result.outputPath),
          centerX: request.centerX,
          centerY: request.centerY,
          width: request.width,
          height: request.height,
        });
        setState({
          status: "ready",
          crops,
          notice: masterCropNotice(crops),
          variants: applyMasterCrops(baseVariants, crops, localImageUrl),
        });
      } catch (error) {
        setState({ status: "failed", message: errorMessage(error) });
      }
    },
    [baseVariants, tauri],
  );

  const restore = useCallback(() => {
    setState({ status: "idle" });
  }, []);

  return { inspect, restore, state };
}
