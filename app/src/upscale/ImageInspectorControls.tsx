import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { Link2, Unlink2 } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import {
  clampCustomZoom,
  MAX_INSPECTOR_ZOOM,
  MIN_CUSTOM_ZOOM,
  type InspectorZoom,
} from "./imageInspector";
import { imageInspectorStyles as styles } from "./imageInspectorStyles";

const visibleSteps = [25, 50, 200, 400] as const;

function CustomZoomInput({
  displayedZoom,
  id,
  onZoomChange,
}: {
  displayedZoom: number;
  id: string;
  onZoomChange: (percent: number) => void;
}) {
  const [draft, setDraft] = useState(String(displayedZoom));
  const editingInvalidValue = useRef(false);
  const focused = useRef(false);
  const skipBlurCommit = useRef(false);

  useEffect(() => {
    if (!focused.current || !editingInvalidValue.current) setDraft(String(displayedZoom));
  }, [displayedZoom]);

  const commit = (rawValue: string) => {
    const numericValue = Number(rawValue);
    const nextZoom =
      rawValue.trim() && Number.isFinite(numericValue)
        ? clampCustomZoom(numericValue)
        : displayedZoom;
    editingInvalidValue.current = false;
    setDraft(String(nextZoom));
    onZoomChange(nextZoom);
  };

  return (
    <input
      {...stylex.props(styles.customZoomInput)}
      id={id}
      type="number"
      min={MIN_CUSTOM_ZOOM}
      max={MAX_INSPECTOR_ZOOM}
      step="1"
      value={draft}
      data-space-pan-control="true"
      aria-label="Zoom personnalisé en pourcentage"
      onBlur={(event) => {
        focused.current = false;
        if (skipBlurCommit.current) {
          skipBlurCommit.current = false;
          return;
        }
        commit(event.currentTarget.value);
      }}
      onChange={(event) => {
        const rawValue = event.currentTarget.value;
        setDraft(rawValue);
        const numericValue = Number(rawValue);
        const valid =
          rawValue !== "" &&
          Number.isFinite(numericValue) &&
          numericValue >= MIN_CUSTOM_ZOOM &&
          numericValue <= MAX_INSPECTOR_ZOOM;
        editingInvalidValue.current = !valid;
        if (valid) {
          onZoomChange(numericValue);
        }
      }}
      onFocus={(event) => {
        focused.current = true;
        event.currentTarget.select();
      }}
      onKeyDown={(event) => {
        if (event.key === "Enter") {
          commit(event.currentTarget.value);
          skipBlurCommit.current = true;
          event.currentTarget.blur();
        } else if (event.key === "Escape") {
          skipBlurCommit.current = true;
          editingInvalidValue.current = false;
          setDraft(String(displayedZoom));
          event.currentTarget.blur();
        }
      }}
    />
  );
}

export function ImageInspectorControls({
  effectiveZoom,
  oneToOneScope = "image",
  onFit,
  onOneToOne,
  onSyncChange,
  onZoomChange,
  synchronized,
  zoom,
}: {
  effectiveZoom: number;
  oneToOneScope?: "aperçu" | "image" | "master" | "résultat";
  onFit: () => void;
  onOneToOne: () => void;
  onSyncChange?: (synchronized: boolean) => void;
  onZoomChange: (percent: number) => void;
  synchronized?: boolean;
  zoom: InspectorZoom;
}) {
  const displayedZoom = Math.max(1, Math.round(effectiveZoom));
  const customZoomId = useId();
  return (
    <div {...stylex.props(styles.controls)} aria-label="Échelle d’inspection">
      <fieldset {...stylex.props(styles.zoomModes)}>
        <legend hidden>Mode de zoom</legend>
        <Button
          {...stylex.props(styles.zoomMode, zoom.mode === "fit" && styles.zoomModeActive)}
          aria-pressed={zoom.mode === "fit"}
          onClick={onFit}
        >
          Adapter
        </Button>
        <Button
          {...stylex.props(styles.zoomMode, zoom.mode === "one-to-one" && styles.zoomModeActive)}
          aria-pressed={zoom.mode === "one-to-one"}
          onClick={onOneToOne}
        >
          1:1
        </Button>
      </fieldset>
      <fieldset {...stylex.props(styles.steps)} aria-label="Paliers de zoom">
        <legend hidden>Paliers de zoom</legend>
        {visibleSteps.map((step) => (
          <Button
            key={step}
            {...stylex.props(
              styles.stepButton,
              zoom.mode === "custom" && zoom.percent === step && styles.stepActive,
            )}
            aria-pressed={zoom.mode === "custom" && zoom.percent === step}
            onClick={() => onZoomChange(step)}
          >
            {step} %
          </Button>
        ))}
      </fieldset>
      <label {...stylex.props(styles.customZoom)} htmlFor={customZoomId}>
        Zoom
        <CustomZoomInput
          displayedZoom={displayedZoom}
          id={customZoomId}
          onZoomChange={onZoomChange}
        />
        %
      </label>
      {onSyncChange && synchronized !== undefined ? (
        <Button
          {...stylex.props(styles.syncButton, synchronized && styles.syncButtonActive)}
          aria-pressed={synchronized}
          onClick={() => onSyncChange(!synchronized)}
        >
          {synchronized ? (
            <Link2 aria-hidden="true" size={14} />
          ) : (
            <Unlink2 aria-hidden="true" size={14} />
          )}
          {synchronized ? "Synchronisées" : "Indépendantes"}
        </Button>
      ) : null}
      <p {...stylex.props(styles.mappingNote)}>
        1:1 = 1 pixel {oneToOneScope} pour 1 pixel logique. Retina conserve ce rapport et utilise
        davantage de pixels physiques.
      </p>
    </div>
  );
}
