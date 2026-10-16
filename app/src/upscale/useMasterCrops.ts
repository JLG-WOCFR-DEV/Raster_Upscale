import { useCallback, useEffect, useState } from "react";

import { isTauriRuntime } from "../tauriRuntime";
import { localImageUrl, prepareMasterCrops } from "./io";
import type { MasterCropRequest } from "./masterCrop";
import {
  applyMasterCropPublication,
  createMasterCropSession,
  idleMasterCropPublication,
  masterCropContextKey,
  visibleMasterCropPublication,
  type MasterCropPublication,
  type PublishedMasterCrop,
} from "./masterCropSession";
import type { UpscaleVariant } from "./types";

export type MasterCropState = MasterCropPublication;

function unavailableTransport(): never {
  throw new Error("Le crop master 1:1 est disponible dans l’app macOS.");
}

export function useMasterCrops(baseVariants: readonly UpscaleVariant[]) {
  const tauri = isTauriRuntime();
  const contextKey = masterCropContextKey(baseVariants);
  const [published, setPublished] = useState<PublishedMasterCrop>(() =>
    idleMasterCropPublication(contextKey),
  );
  const [session] = useState(() =>
    createMasterCropSession((publication, inspectContextKey) => {
      setPublished((current) =>
        applyMasterCropPublication(current, publication, inspectContextKey),
      );
    }),
  );

  // Reset at render, not in an effect: an old ready crop must not paint on a new context.
  if (published.contextKey !== contextKey) {
    setPublished(idleMasterCropPublication(contextKey));
  }

  useEffect(() => {
    return () => {
      session.invalidate();
    };
  }, [contextKey, session]);

  const inspect = useCallback(
    async (request: MasterCropRequest) => {
      await session.inspect(
        baseVariants,
        request,
        {
          imageUrl: localImageUrl,
          prepare: tauri ? prepareMasterCrops : unavailableTransport,
        },
        contextKey,
      );
    },
    [baseVariants, contextKey, session, tauri],
  );

  const restore = useCallback(() => {
    session.restore(contextKey);
  }, [contextKey, session]);

  return {
    inspect,
    restore,
    state: visibleMasterCropPublication(published, contextKey),
  };
}
