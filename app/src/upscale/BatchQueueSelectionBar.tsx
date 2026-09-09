import { Button } from "@base-ui/react/button";
import { Checkbox } from "@base-ui/react/checkbox";
import * as stylex from "@stylexjs/stylex";
import { Check, Minus } from "lucide-react";
import type { KeyboardEvent } from "react";

import { itemFormatLabel, PRODUCT_OUTPUT_FORMATS } from "./batchItemIdentity";
import type { FormatSelectionState, OverlayTriState } from "./batchItemSelection";
import { batchQueueStyles as styles } from "./batchQueueStyles";
import { formatFrenchCount } from "./format";
import type { OutputFormat } from "./types";

export function BatchQueueSelectionBar({
  busy,
  visibleCount,
  selectedCount,
  hiddenCount,
  visibleState,
  summary,
  notice,
  geometry,
  overlayScaleLabel,
  format,
  batchFormat,
  sharpening,
  sharpeningLabel,
  onSelectVisible,
  onDeselectVisible,
  onDeselectAll,
  onApplyGeometry,
  onApplyFormat,
  onApplySharpening,
  onRevertInheritance,
  onRemoveSelected,
  onKeyDown,
}: {
  busy: boolean;
  visibleCount: number;
  selectedCount: number;
  hiddenCount: number;
  visibleState: boolean | "mixed";
  summary: string;
  notice: string | null;
  geometry: OverlayTriState;
  overlayScaleLabel: string;
  format: FormatSelectionState;
  batchFormat: OutputFormat;
  sharpening: OverlayTriState | "hidden";
  sharpeningLabel: string | null;
  onSelectVisible: () => void;
  onDeselectVisible: () => void;
  onDeselectAll: () => void;
  onApplyGeometry: (enabled: boolean) => void;
  onApplyFormat: (format: OutputFormat | null) => void;
  onApplySharpening: (enabled: boolean) => void;
  onRevertInheritance: () => void;
  onRemoveSelected: () => void;
  onKeyDown: (event: KeyboardEvent<HTMLElement>) => void;
}) {
  const actionsDisabled = busy || selectedCount === 0;
  const formatValue =
    format.kind === "override" ? format.format : format.kind === "mixed" ? "mixed" : "";
  return (
    <div
      {...stylex.props(styles.selectionBar)}
      role="toolbar"
      tabIndex={0}
      aria-label="Actions de sélection"
      onKeyDown={onKeyDown}
    >
      <Checkbox.Root
        {...stylex.props(styles.itemOverride)}
        checked={visibleState === true}
        indeterminate={visibleState === "mixed"}
        disabled={busy || visibleCount === 0}
        aria-label="Sélectionner les images visibles"
        title="Tout sélectionne uniquement les images actuellement filtrées. Les images hors filtre restent dans la sélection."
        onCheckedChange={(checked) => {
          if (checked) onSelectVisible();
          else onDeselectVisible();
        }}
      >
        <span
          {...stylex.props(
            styles.itemOverrideBox,
            visibleState === true ? styles.itemOverrideBoxOn : null,
            visibleState === "mixed" ? styles.itemOverrideBoxMixed : null,
          )}
        >
          <Checkbox.Indicator {...stylex.props(styles.itemOverrideMark)}>
            {visibleState === "mixed" ? (
              <Minus aria-hidden="true" size={11} />
            ) : (
              <Check aria-hidden="true" size={11} />
            )}
          </Checkbox.Indicator>
        </span>
        <span>Tout</span>
      </Checkbox.Root>
      <p {...stylex.props(styles.selectionSummary)} aria-live="polite">
        {summary}
        {hiddenCount
          ? ` · ${formatFrenchCount(hiddenCount, "image hors filtre", "images hors filtre")}`
          : ""}
      </p>
      {selectedCount ? (
        <Button {...stylex.props(styles.smallButton)} disabled={busy} onClick={onDeselectAll}>
          Aucune
        </Button>
      ) : null}
      <Button
        {...stylex.props(
          styles.smallButton,
          geometry === "override" ? styles.smallButtonPressed : null,
        )}
        aria-pressed={geometry === "override"}
        disabled={actionsDisabled}
        title={`Appliquer ${overlayScaleLabel} aux images visées seulement.`}
        onClick={() => onApplyGeometry(true)}
      >
        {overlayScaleLabel}
      </Button>
      <Button
        {...stylex.props(
          styles.smallButton,
          geometry === "inherit" && selectedCount ? styles.smallButtonPressed : null,
        )}
        aria-pressed={geometry === "inherit" && selectedCount > 0}
        disabled={actionsDisabled}
        title="Revenir au facteur du lot pour les images visées."
        onClick={() => onApplyGeometry(false)}
      >
        Facteur du lot
      </Button>
      <label {...stylex.props(styles.itemFormat)} title="Format pour les images visées seulement.">
        <select
          {...stylex.props(styles.itemFormatSelect)}
          aria-label="Format pour la sélection"
          disabled={actionsDisabled}
          value={formatValue}
          onChange={(event) => {
            const value = event.target.value;
            if (value === "mixed") return;
            onApplyFormat(value === "" ? null : (value as OutputFormat));
          }}
        >
          {format.kind === "mixed" ? <option value="mixed">Plusieurs valeurs</option> : null}
          <option value="">{itemFormatLabel(batchFormat)} · lot</option>
          {PRODUCT_OUTPUT_FORMATS.filter((entry) => entry !== batchFormat).map((entry) => (
            <option key={entry} value={entry}>
              {itemFormatLabel(entry)}
            </option>
          ))}
        </select>
      </label>
      {sharpening !== "hidden" && sharpeningLabel ? (
        <>
          <Button
            {...stylex.props(
              styles.smallButton,
              sharpening === "override" ? styles.smallButtonPressed : null,
            )}
            aria-pressed={sharpening === "override"}
            disabled={actionsDisabled}
            title={`${sharpeningLabel} pour les images visées seulement.`}
            onClick={() => onApplySharpening(true)}
          >
            {sharpeningLabel}
          </Button>
          <Button
            {...stylex.props(
              styles.smallButton,
              sharpening === "inherit" && selectedCount ? styles.smallButtonPressed : null,
            )}
            aria-pressed={sharpening === "inherit" && selectedCount > 0}
            disabled={actionsDisabled}
            title="Revenir à l’accentuation du lot pour les images visées."
            onClick={() => onApplySharpening(false)}
          >
            Accentuation du lot
          </Button>
        </>
      ) : null}
      <Button
        {...stylex.props(styles.smallButton)}
        disabled={actionsDisabled}
        title="Retirer les overlays des images visées. Les autres images ne changent pas."
        onClick={onRevertInheritance}
      >
        Hériter du lot
      </Button>
      <Button
        {...stylex.props(styles.smallButton)}
        disabled={actionsDisabled}
        title="Retirer les images visées de la file. Les autres restent préparées."
        onClick={onRemoveSelected}
      >
        Retirer
      </Button>
      {notice ? (
        <output {...stylex.props(styles.selectionNotice)} aria-live="polite">
          {notice}
        </output>
      ) : null}
    </div>
  );
}
