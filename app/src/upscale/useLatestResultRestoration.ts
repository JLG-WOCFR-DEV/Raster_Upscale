import { useCallback } from "react";

import { localImageUrl } from "./io";
import type { PreparedImage, UpscaleVariant } from "./types";
import { useLatestResultDiscovery } from "./useLatestResultDiscovery";
import type { RestoredComparison } from "./useStoredComparisonRestoration";

export function useLatestResultRestoration({
  applyRestoredComparison,
  candidatePath,
  enabled,
  onForgotten,
  restoreVariants,
}: {
  applyRestoredComparison: (comparison: RestoredComparison) => void;
  candidatePath: string | null;
  enabled: boolean;
  onForgotten: () => void;
  restoreVariants: (source: PreparedImage, variants: UpscaleVariant[]) => void;
}) {
  const discovery = useLatestResultDiscovery({ candidatePath, enabled, onForgotten });
  const open = useCallback(() => {
    if (discovery.state.status !== "ready") return;
    const { inspection } = discovery.state;
    restoreVariants(inspection.source, [
      {
        result: inspection.result,
        previewUrl: localImageUrl(inspection.result.outputPath),
      },
    ]);
    applyRestoredComparison({
      outputRoot: inspection.outputRoot,
      result: inspection.result,
      source: inspection.source,
    });
  }, [applyRestoredComparison, discovery.state, restoreVariants]);

  return { ...discovery, open };
}
