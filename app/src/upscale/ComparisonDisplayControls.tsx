import * as stylex from "@stylexjs/stylex";
import { Check, Download } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import type { ComparisonDisplayMode } from "./comparisonExport";
import type { ComparisonExportState } from "./useComparisonExport";
import { variantComparisonStyles as styles } from "./variantComparisonStyles";

const displayModes: Array<{ id: ComparisonDisplayMode; label: string }> = [
  { id: "versions", label: "Versions" },
  { id: "differences", label: "Différences" },
];

export function ComparisonDisplayControls({
  mode,
  onModeChange,
}: {
  mode: ComparisonDisplayMode;
  onModeChange: (mode: ComparisonDisplayMode) => void;
}) {
  return (
    <fieldset {...stylex.props(styles.displayModes)}>
      <legend {...stylex.props(styles.visuallyHidden)}>Affichage de la comparaison</legend>
      {displayModes.map((option) => (
        <button
          key={option.id}
          {...stylex.props(
            styles.displayModeButton,
            mode === option.id && styles.displayModeActive,
          )}
          type="button"
          aria-pressed={mode === option.id}
          onClick={() => onModeChange(option.id)}
        >
          {option.label}
        </button>
      ))}
    </fieldset>
  );
}

function exportStatusText(state: ComparisonExportState, disabledReason?: string): string {
  if (disabledReason && state.status !== "exporting") return disabledReason;
  if (state.status === "exporting") return "Préparation locale du PNG…";
  if (state.status === "cancelled") return "Export annulé. Aucun fichier créé.";
  if (state.status === "succeeded") return `Vue PNG enregistrée : ${state.fileName}`;
  if (state.status === "failed") return `Export impossible : ${state.message}`;
  return "";
}

export function ComparisonExportControl({
  disabled = false,
  disabledReason,
  onExport,
  state,
}: {
  disabled?: boolean;
  disabledReason?: string;
  onExport: () => void;
  state: ComparisonExportState;
}) {
  const exporting = state.status === "exporting";
  return (
    <div {...stylex.props(styles.exportControl)}>
      <button
        {...stylex.props(styles.exportButton, disabled && styles.exportButtonUnavailable)}
        type="button"
        aria-label="Exporter la vue comparative"
        aria-busy={exporting}
        disabled={exporting || disabled}
        onClick={onExport}
      >
        {exporting ? (
          <ActivitySpinner size={15} />
        ) : state.status === "succeeded" ? (
          <Check aria-hidden="true" size={15} />
        ) : (
          <Download aria-hidden="true" size={15} />
        )}
        Exporter la vue
      </button>
      <output
        {...stylex.props(
          styles.exportStatus,
          state.status === "failed" && styles.exportStatusFailed,
        )}
        aria-label="État de l’export comparatif"
        aria-live="polite"
      >
        {exportStatusText(state, disabledReason)}
      </output>
    </div>
  );
}
