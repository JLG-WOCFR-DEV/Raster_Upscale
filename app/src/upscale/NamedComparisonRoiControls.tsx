import * as stylex from "@stylexjs/stylex";
import { Crosshair, X } from "lucide-react";
import type { FormEvent } from "react";

import {
  MAX_COMPARISON_ROI_LABEL_LENGTH,
  MAX_NAMED_COMPARISON_ROIS,
  type NamedComparisonRoi,
} from "./comparisonRois";
import { variantComparisonStyles as styles } from "./variantComparisonStyles";

export function NamedRoiTrigger({
  disabled,
  onBeginNaming,
  triggerRef,
}: {
  disabled: boolean;
  onBeginNaming: () => void;
  triggerRef: (element: HTMLButtonElement | null) => void;
}) {
  return (
    <button
      ref={triggerRef}
      {...stylex.props(styles.roiAddButton)}
      type="button"
      aria-label="Nommer la zone actuelle"
      disabled={disabled}
      onClick={onBeginNaming}
    >
      <Crosshair aria-hidden="true" size={15} />
      Nommer la zone
    </button>
  );
}

export function NamedRoiShelf({
  activeRoiId,
  error,
  errorId,
  helpId,
  inputRef,
  label,
  namedRois,
  naming,
  onApply,
  onAttachRoiButton,
  onCancel,
  onLabelChange,
  onRemove,
  onSave,
  titleId,
}: {
  activeRoiId: string | null;
  error: string | null;
  errorId: string;
  helpId: string;
  inputRef: (element: HTMLInputElement | null) => void;
  label: string;
  namedRois: readonly NamedComparisonRoi[];
  naming: boolean;
  onApply: (roi: NamedComparisonRoi) => void;
  onAttachRoiButton: (index: number, element: HTMLButtonElement | null) => void;
  onCancel: () => void;
  onLabelChange: (label: string) => void;
  onRemove: (index: number) => void;
  onSave: (event: FormEvent<HTMLFormElement>) => void;
  titleId: string;
}) {
  if (!namedRois.length && !naming) return null;

  return (
    <section {...stylex.props(styles.roiShelf)} aria-labelledby={titleId}>
      <div {...stylex.props(styles.roiShelfHeader)}>
        <strong id={titleId}>Zones nommées</strong>
        <span id={helpId} {...stylex.props(styles.roiShelfMeta)}>
          {namedRois.length}/{MAX_NAMED_COMPARISON_ROIS} · repères locaux, preuves inchangées
        </span>
      </div>
      {namedRois.length ? (
        <ul {...stylex.props(styles.roiList)}>
          {namedRois.map((roi, index) => (
            <li key={roi.id} {...stylex.props(styles.roiItem)}>
              <button
                ref={(element) => onAttachRoiButton(index, element)}
                {...stylex.props(
                  styles.roiRecallButton,
                  activeRoiId === roi.id && styles.roiRecallActive,
                )}
                type="button"
                aria-label={`Afficher la zone ${roi.label}, zoom ${roi.zoom} %`}
                aria-pressed={activeRoiId === roi.id}
                onClick={() => onApply(roi)}
              >
                <span>{roi.label}</span>
                <small {...stylex.props(styles.roiRecallMeta)}>{roi.zoom} %</small>
              </button>
              <button
                {...stylex.props(styles.roiRemoveButton)}
                type="button"
                aria-label={`Supprimer la zone ${roi.label}`}
                onClick={() => onRemove(index)}
              >
                <X aria-hidden="true" size={14} />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      {naming ? (
        <form {...stylex.props(styles.roiForm)} onSubmit={onSave}>
          <label {...stylex.props(styles.roiFieldLabel)} htmlFor={`${helpId}-name`}>
            Nom de la zone
          </label>
          <input
            ref={inputRef}
            id={`${helpId}-name`}
            {...stylex.props(styles.roiInput)}
            type="text"
            name="comparison-roi-label"
            autoComplete="off"
            maxLength={MAX_COMPARISON_ROI_LABEL_LENGTH}
            value={label}
            aria-describedby={error ? errorId : helpId}
            aria-invalid={Boolean(error)}
            onChange={(event) => onLabelChange(event.currentTarget.value)}
          />
          <button {...stylex.props(styles.roiSaveButton)} type="submit">
            Enregistrer la zone
          </button>
          <button {...stylex.props(styles.roiCancelButton)} type="button" onClick={onCancel}>
            Annuler
          </button>
          {error ? (
            <span id={errorId} {...stylex.props(styles.roiError)} role="alert">
              {error}
            </span>
          ) : null}
        </form>
      ) : null}
    </section>
  );
}
