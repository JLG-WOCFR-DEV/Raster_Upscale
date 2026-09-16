import * as stylex from "@stylexjs/stylex";
import { Crop } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import type { MasterCropState } from "./useMasterCrops";
import { variantComparisonStyles as styles } from "./variantComparisonStyles";

export function MasterCropControl({
  available,
  onInspect,
  onRestore,
  state,
}: {
  available: boolean;
  onInspect: () => void;
  onRestore: () => void;
  state: MasterCropState;
}) {
  if (!available) return null;
  const preparing = state.status === "preparing";
  const ready = state.status === "ready";
  return (
    <div {...stylex.props(styles.masterCropControl)}>
      <button
        {...stylex.props(styles.roiAddButton)}
        type="button"
        disabled={preparing}
        onClick={ready ? onRestore : onInspect}
      >
        {preparing ? <ActivitySpinner size={15} /> : <Crop aria-hidden="true" size={15} />}
        {preparing ? "Extraction du master…" : ready ? "Revenir à l’aperçu" : "Lire le master 1:1"}
      </button>
      {state.status === "failed" ? (
        <output {...stylex.props(styles.masterCropError)} role="alert">
          {state.message}
        </output>
      ) : null}
    </div>
  );
}
