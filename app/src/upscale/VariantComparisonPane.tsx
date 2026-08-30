import * as stylex from "@stylexjs/stylex";
import { type ReactNode, type UIEvent } from "react";

import type { WorkspaceMode } from "../workspaceMode";
import type { ComparisonDisplayMode } from "./comparisonExport";
import { comparisonPaneLabel } from "./comparisonExport";
import { fileName, formatDuration } from "./format";
import { presetLabelForRecipe } from "./presets";
import type { UpscaleVariant } from "./types";
import { useDragToPan } from "./useDragToPan";
import { variantComparisonStyles as styles } from "./variantComparisonStyles";

function technicalLabel(variant: UpscaleVariant): string {
  const runtime = variant.result.runtime;
  return [runtime.runtimeId ?? runtime.provider ?? "runtime local", runtime.device]
    .filter(Boolean)
    .join(" · ");
}

function formatMetricValue(value: number): string {
  const absolute = Math.abs(value);
  if ((absolute > 0 && absolute < 0.0001) || absolute >= 100_000) {
    return value.toExponential(3);
  }
  return value.toLocaleString("fr-FR", { maximumFractionDigits: 6 });
}

function VariantViewport({
  children,
  hintId,
  index,
  onScroll,
  viewportRef,
}: {
  children: ReactNode;
  hintId: string;
  index: number;
  onScroll: (event: UIEvent<HTMLElement>) => void;
  viewportRef: (element: HTMLElement | null) => void;
}) {
  const { dragging, panProps } = useDragToPan({ enabled: true });
  return (
    <section
      ref={viewportRef}
      {...stylex.props(
        styles.imageViewport,
        styles.pannableViewport,
        dragging && styles.draggingViewport,
      )}
      {...panProps}
      aria-label={`Déplacer la version ${index + 1}`}
      aria-describedby={hintId}
      onScroll={onScroll}
    >
      {children}
    </section>
  );
}

export function VariantComparisonPane({
  attachDifferenceReference,
  attachImage,
  hintId,
  index,
  mode,
  onScroll,
  referenceVariant,
  variant,
  viewportRef,
  workspaceMode,
  zoom,
}: {
  attachDifferenceReference: (index: number, image: HTMLImageElement | null) => void;
  attachImage: (index: number, image: HTMLImageElement | null) => void;
  hintId: string;
  index: number;
  mode: ComparisonDisplayMode;
  onScroll: (event: UIEvent<HTMLElement>) => void;
  referenceVariant: UpscaleVariant;
  variant: UpscaleVariant;
  viewportRef: (element: HTMLElement | null) => void;
  workspaceMode: WorkspaceMode;
  zoom: number;
}) {
  const result = variant.result;
  const difference = mode === "differences" && index > 0;
  const metricRows = Object.entries(result.qualityMetrics).sort(([left], [right]) =>
    left.localeCompare(right),
  );
  const imageAlt = difference
    ? `Différence visuelle entre version 1 et version ${index + 1} : ${fileName(result.outputPath)}`
    : `${comparisonPaneLabel(index, mode)} : ${fileName(result.outputPath)}`;

  return (
    <figure {...stylex.props(styles.pane)}>
      <figcaption {...stylex.props(styles.caption)}>
        <span {...stylex.props(styles.variantName)}>{comparisonPaneLabel(index, mode)}</span>
        <span {...stylex.props(styles.variantMeta)}>
          {presetLabelForRecipe(result.engineId, result.domain)} · {result.scale}× ·{" "}
          {result.outputWidth} × {result.outputHeight} px · {formatDuration(result.durationMs)}
        </span>
        <span {...stylex.props(styles.variantRuntime)}>{technicalLabel(variant)}</span>
      </figcaption>
      <VariantViewport viewportRef={viewportRef} index={index} hintId={hintId} onScroll={onScroll}>
        <div
          {...stylex.props(styles.imagePlane, difference && styles.differencePlane)}
          style={{ width: `${zoom}%` }}
        >
          {difference ? (
            <img
              ref={(image) => attachDifferenceReference(index, image)}
              {...stylex.props(styles.image, styles.differenceReference)}
              src={referenceVariant.previewUrl}
              alt=""
              aria-hidden="true"
              draggable={false}
            />
          ) : null}
          <img
            ref={(image) => attachImage(index, image)}
            {...stylex.props(styles.image, difference && styles.differenceLayer)}
            src={variant.previewUrl}
            alt={imageAlt}
            draggable={false}
            data-comparison-difference-layer={difference ? "true" : undefined}
          />
        </div>
      </VariantViewport>
      {workspaceMode === "lab" ? (
        <details {...stylex.props(styles.qualityDetails)}>
          <summary {...stylex.props(styles.qualitySummary)}>
            Axes bruts enregistrés · {metricRows.length || "aucun"}
          </summary>
          {metricRows.length ? (
            <dl {...stylex.props(styles.qualityList)}>
              {metricRows.map(([name, value]) => (
                <div key={name} {...stylex.props(styles.qualityRow)}>
                  <dt {...stylex.props(styles.qualityTerm)}>{name}</dt>
                  <dd {...stylex.props(styles.qualityValue)}>{formatMetricValue(value)}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <p {...stylex.props(styles.qualityEmpty)}>
              Aucun axe scalaire n’a été calculé pour ce run.
            </p>
          )}
        </details>
      ) : null}
    </figure>
  );
}
