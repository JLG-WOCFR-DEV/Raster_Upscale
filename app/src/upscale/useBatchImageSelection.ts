import { getCurrentWebview } from "@tauri-apps/api/webview";
import { useCallback, useEffect, useState } from "react";

import { prepareImage } from "./io";
import type { PreparedImage } from "./types";

const MAX_BATCH_IMAGES = 200;

function selectionError(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === "string") return reason;
  return "La sélection d’images a échoué sans détail exploitable.";
}

export function useBatchImageSelection({
  tauri,
  busy,
  onPreparingChange,
  onResetResult,
  onError,
}: {
  tauri: boolean;
  busy: boolean;
  onPreparingChange: (preparing: boolean) => void;
  onResetResult: () => void;
  onError: (message: string | null) => void;
}) {
  const [images, setImages] = useState<PreparedImage[]>([]);
  const [dragging, setDragging] = useState(false);

  const rememberDimensions = useCallback((path: string, width: number, height: number) => {
    if (!width || !height) return;
    setImages((current) =>
      current.map((image) =>
        image.path === path && (image.width !== width || image.height !== height)
          ? { ...image, width, height }
          : image,
      ),
    );
  }, []);

  const addNativePaths = useCallback(
    async (paths: string[]) => {
      if (!paths.length) return;
      onPreparingChange(true);
      onError(null);
      try {
        const existing = new Set(images.map((image) => image.path));
        const candidates = paths.filter((path) => !existing.has(path));
        if (images.length + candidates.length > MAX_BATCH_IMAGES) {
          throw new Error(`La file d’attente accepte au maximum ${MAX_BATCH_IMAGES} images.`);
        }
        const prepared = await Promise.allSettled(candidates.map((path) => prepareImage(path)));
        const accepted = prepared.flatMap((entry) =>
          entry.status === "fulfilled" ? [entry.value] : [],
        );
        const rejected = prepared.length - accepted.length;
        setImages((current) => [...current, ...accepted]);
        onResetResult();
        if (rejected) onError(`${rejected} élément(s) ignoré(s) : format ou fichier non reconnu.`);
      } catch (reason) {
        onError(selectionError(reason));
      } finally {
        onPreparingChange(false);
      }
    },
    [images, onError, onPreparingChange, onResetResult],
  );

  const addBrowserFiles = useCallback(
    (files: FileList | null) => {
      if (!files?.length) return;
      const next = [...files].slice(0, MAX_BATCH_IMAGES).map<PreparedImage>((file) => ({
        path: file.name,
        fileName: file.name,
        extension: file.name.split(".").pop()?.toLowerCase() ?? "",
        sizeBytes: file.size,
      }));
      setImages(next);
      onResetResult();
      onError(null);
    },
    [onError, onResetResult],
  );

  useEffect(() => {
    if (!tauri) return;
    let disposed = false;
    let unlisten: (() => void) | null = null;
    getCurrentWebview()
      .onDragDropEvent((event) => {
        if (event.payload.type === "enter" || event.payload.type === "over") setDragging(true);
        if (event.payload.type === "leave") setDragging(false);
        if (event.payload.type === "drop") {
          setDragging(false);
          if (!busy) void addNativePaths(event.payload.paths);
        }
      })
      .then((stop) => {
        if (disposed) stop();
        else unlisten = stop;
      })
      .catch((reason: unknown) => onError(selectionError(reason)));
    return () => {
      disposed = true;
      unlisten?.();
    };
  }, [addNativePaths, busy, onError, tauri]);

  return {
    images,
    setImages,
    dragging,
    setDragging,
    rememberDimensions,
    addNativePaths,
    addBrowserFiles,
  };
}
