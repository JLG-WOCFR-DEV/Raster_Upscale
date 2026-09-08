import { getCurrentWebview } from "@tauri-apps/api/webview";
import { useCallback, useEffect, useState } from "react";

import { prepareImage } from "./io";
import { inventoryPreparationPlan, type BatchFolderInventory } from "./batchInventory";
import {
  MAX_BATCH_IMAGES,
  prepareBatchImagePaths,
  uniqueBatchCandidates,
  type BatchPreparationIssue,
} from "./batchPreparation";
import type { PreparedImage } from "./types";

export interface BatchPreparationProgress {
  completed: number;
  total: number;
}

export interface BatchPreparationReport {
  acceptedCount: number;
  issues: BatchPreparationIssue[];
}

function retryablePaths(report: BatchPreparationReport | null): string[] {
  const paths: string[] = [];
  for (const issue of report?.issues ?? []) {
    if (issue.kind === "prepare") paths.push(issue.path);
  }
  return paths;
}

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
  const [preparationProgress, setPreparationProgress] = useState<BatchPreparationProgress | null>(
    null,
  );
  const [preparationReport, setPreparationReport] = useState<BatchPreparationReport | null>(null);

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
    async (
      paths: string[],
      extras?: {
        relativeSources?: ReadonlyMap<string, string>;
        extraIssues?: BatchPreparationIssue[];
      },
    ) => {
      if (!paths.length && !extras?.extraIssues?.length) return;
      onPreparingChange(true);
      onError(null);
      setPreparationReport(null);
      try {
        const existing = new Set(images.map((image) => image.path));
        const { candidates, overflow } = uniqueBatchCandidates(
          paths,
          existing,
          MAX_BATCH_IMAGES - images.length,
        );
        setPreparationProgress(
          candidates.length ? { completed: 0, total: candidates.length } : null,
        );
        const prepared = await prepareBatchImagePaths(
          candidates,
          async (path) => {
            const image = await prepareImage(path);
            const relativeSource = extras?.relativeSources?.get(path);
            return relativeSource ? { ...image, relativeSource } : image;
          },
          (completed, total) => setPreparationProgress({ completed, total }),
        );
        const issues: BatchPreparationIssue[] = [
          ...(extras?.extraIssues ?? []),
          ...prepared.issues,
          ...overflow.map((path) => ({
            kind: "limit" as const,
            message: `Limite de ${MAX_BATCH_IMAGES} images atteinte.`,
            path,
          })),
        ];
        if (prepared.accepted.length) {
          setImages((current) => [...current, ...prepared.accepted]);
          onResetResult();
        }
        setPreparationReport(
          issues.length ? { acceptedCount: prepared.accepted.length, issues } : null,
        );
      } catch (reason) {
        onError(selectionError(reason));
      } finally {
        setPreparationProgress(null);
        onPreparingChange(false);
      }
    },
    [images, onError, onPreparingChange, onResetResult],
  );

  const addFromInventory = useCallback(
    async (inventory: BatchFolderInventory) => {
      const plan = inventoryPreparationPlan(
        inventory,
        new Set(images.map((image) => image.path)),
        MAX_BATCH_IMAGES - images.length,
      );
      await addNativePaths(plan.paths, {
        relativeSources: plan.relativeSources,
        extraIssues: plan.issues,
      });
    },
    [addNativePaths, images],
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
      setPreparationReport(null);
      onError(
        files.length > MAX_BATCH_IMAGES
          ? `Seules les ${MAX_BATCH_IMAGES} premières images ont été ajoutées.`
          : null,
      );
    },
    [onError, onResetResult],
  );

  const clearPreparationReport = useCallback(() => setPreparationReport(null), []);
  const retryPreparationIssues = useCallback(
    () => addNativePaths(retryablePaths(preparationReport)),
    [addNativePaths, preparationReport],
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
    addFromInventory,
    addBrowserFiles,
    preparationProgress,
    preparationReport,
    clearPreparationReport,
    retryPreparationIssues,
  };
}
