import {
  applyMasterCrops,
  masterCropNotice,
  type MasterCrop,
  type MasterCropRequest,
} from "./masterCrop";
import type { UpscaleVariant } from "./types";

export type MasterCropPublication =
  | { status: "idle" }
  | { status: "preparing" }
  | { status: "failed"; message: string }
  | {
      status: "ready";
      crops: MasterCrop[];
      notice: string;
      variants: UpscaleVariant[];
    };

export interface MasterCropTransport {
  imageUrl: (path: string) => string;
  prepare: (request: {
    centerX: number;
    centerY: number;
    height: number;
    paths: string[];
    width: number;
  }) => Promise<readonly MasterCrop[]>;
}

export type MasterCropPublisher = (publication: MasterCropPublication, contextKey: string) => void;

export interface MasterCropSession {
  inspect(
    variants: readonly UpscaleVariant[],
    request: MasterCropRequest,
    transport: MasterCropTransport,
    contextKey: string,
  ): Promise<void>;
  invalidate(): void;
  restore(contextKey: string): void;
}

export type PublishedMasterCrop = {
  contextKey: string;
  publication: MasterCropPublication;
};

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

/**
 * Identity of the compared masters. Order, run, path and hash when present.
 * Preview URL generation must not change this key.
 */
export function masterCropContextKey(variants: readonly UpscaleVariant[]): string {
  return variants
    .map((variant) => {
      const hash = variant.result.outputSha256 ?? "";
      return `${variant.result.runId}\0${variant.result.outputPath}\0${hash}`;
    })
    .join("\n");
}

export function idleMasterCropPublication(contextKey: string): PublishedMasterCrop {
  return { contextKey, publication: { status: "idle" } };
}

export function visibleMasterCropPublication(
  published: PublishedMasterCrop,
  contextKey: string,
): MasterCropPublication {
  return published.contextKey === contextKey ? published.publication : { status: "idle" };
}

export function applyMasterCropPublication(
  current: PublishedMasterCrop,
  publication: MasterCropPublication,
  contextKey: string,
): PublishedMasterCrop {
  if (current.contextKey !== contextKey) return current;
  return { contextKey: current.contextKey, publication };
}

export function createMasterCropSession(publish: MasterCropPublisher): MasterCropSession {
  let ticket = 0;

  const invalidate = () => {
    ticket += 1;
  };

  return {
    invalidate,
    restore(contextKey) {
      invalidate();
      publish({ status: "idle" }, contextKey);
    },
    async inspect(variants, request, transport, contextKey) {
      const current = (ticket += 1);
      const snapshot = variants.slice();
      publish({ status: "preparing" }, contextKey);
      try {
        const crops = await transport.prepare({
          paths: snapshot.map((variant) => variant.result.outputPath),
          centerX: request.centerX,
          centerY: request.centerY,
          width: request.width,
          height: request.height,
        });
        if (current !== ticket) return;
        const applied = applyMasterCrops(snapshot, crops, transport.imageUrl);
        if (current !== ticket) return;
        publish(
          {
            status: "ready",
            crops: [...crops],
            notice: masterCropNotice(crops),
            variants: applied,
          },
          contextKey,
        );
      } catch (error) {
        if (current !== ticket) return;
        publish({ status: "failed", message: errorMessage(error) }, contextKey);
      }
    },
  };
}
