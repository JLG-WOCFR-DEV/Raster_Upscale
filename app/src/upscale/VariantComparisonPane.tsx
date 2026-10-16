import * as stylex from "@stylexjs/stylex";
import { type UIEvent } from "react";

import type { WorkspaceMode } from "../workspaceMode";
import type { ComparisonDisplayMode } from "./comparisonExport";
import { comparisonPaneLabel } from "./comparisonExport";
import { fileName, formatDuration } from "./format";
import type { InspectorZoom } from "./imageInspector";
import { imageInspectorStyles } from "./imageInspectorStyles";
import { ImageInspectorViewport } from "./ImageInspectorViewport";
import {
  difficultyOverlayVisible,
  difficultyRoiOverlayStyle,
  verifiedDifficultyMap,
} from "./difficultyMap";
import {
  tileSeamLineStyle,
  tileSeamLinesForView,
  tileSeamOverlayVisible,
  verifiedTileSeams,
} from "./tileSeams";
import { comparisonRecipeLabel, isFaithfulIntermediateVariant } from "./faithfulIntermediate";
import { masterCropCaption } from "./masterCrop";
import type { DifficultyRoi, TileSeams, UpscaleVariant } from "./types";
import { variantComparisonStyles as styles } from "./variantComparisonStyles";

function technicalLabel(variant: UpscaleVariant): string {
  if (isFaithfulIntermediateVariant(variant)) {
    return "Lanczos · déterministe · non relancé";
  }
  const runtime = variant.result.runtime;
  return [runtime.runtimeId ?? runtime.provider ?? "runtime local", runtime.device]
    .filter(Boolean)
    .join(" · ");
}

function TileSeamOverlay({
  seams,
  view,
}: {
  seams: TileSeams;
  view: { height: number; width: number; x: number; y: number };
}) {
  const lines = tileSeamLinesForView(seams, view);
  if (!lines.length) return null;
  return (
    <div
      {...stylex.props(styles.difficultyOverlay)}
      aria-hidden="true"
      data-tile-seam-overlay="true"
    >
      {lines.map((line) => (
        <span
          key={line.key}
          {...stylex.props(
            line.axis === "vertical" ? styles.tileSeamVertical : styles.tileSeamHorizontal,
          )}
          data-tile-seam={line.axis}
          style={tileSeamLineStyle(line)}
        />
      ))}
    </div>
  );
}

function DifficultyRoiOverlay({
  image,
  rois,
}: {
  image: { height: number; width: number };
  rois: DifficultyRoi[];
}) {
  if (!rois.length) return null;
  return (
    <div {...stylex.props(styles.difficultyOverlay)} aria-hidden="true">
      {rois.map((roi) => {
        const box = difficultyRoiOverlayStyle(roi, image);
        if (!box) return null;
        return (
          <span
            key={roi.roiId}
            {...stylex.props(styles.difficultyRoi)}
            data-difficulty-roi={roi.roiId}
            style={box}
          >
            <span {...stylex.props(styles.difficultyRoiLabel)}>{roi.label}</span>
          </span>
        );
      })}
    </div>
  );
}

function formatMetricValue(value: number): string {
  const absolute = Math.abs(value);
  if ((absolute > 0 && absolute < 0.0001) || absolute >= 100_000) {
    return value.toExponential(3);
  }
  return value.toLocaleString("fr-FR", { maximumFractionDigits: 6 });
}

export function VariantComparisonPane({
  attachDifferenceReference,
  attachImage,
  hintId,
  index,
  mode,
  onEffectiveZoomChange,
  onFit,
  onNavigationStart,
  onOneToOne,
  onScroll,
  onZoomChange,
  onZoomStep,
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
  onEffectiveZoomChange: (index: number, percent: number) => void;
  onFit: () => void;
  onNavigationStart: () => void;
  onOneToOne: () => void;
  onScroll: (event: UIEvent<HTMLElement>) => void;
  onZoomChange: (percent: number) => void;
  onZoomStep: (direction: -1 | 1, viewport: HTMLElement) => void;
  referenceVariant: UpscaleVariant;
  variant: UpscaleVariant;
  viewportRef: (element: HTMLElement | null) => void;
  workspaceMode: WorkspaceMode;
  zoom: InspectorZoom;
}) {
  const result = variant.result;
  const difference = mode === "differences" && index > 0;
  const metricRows = Object.entries(result.qualityMetrics).sort(([left], [right]) =>
    left.localeCompare(right),
  );
  const imageAlt = difference
    ? `Différence visuelle entre version 1 et version ${index + 1} : ${fileName(result.outputPath)}`
    : `${comparisonPaneLabel(index, mode)} : ${fileName(result.outputPath)}`;
  const cropCaption = masterCropCaption(variant);
  const previewDimensions = {
    width: variant.previewWidth ?? result.outputWidth,
    height: variant.previewHeight ?? result.outputHeight,
  };
  const difficultyMap = difficultyOverlayVisible({
    difference,
    previewMasterCrop: variant.previewMasterCrop,
    workspaceMode,
  })
    ? verifiedDifficultyMap(result.difficultyMap)
    : null;
  const tileSeams = tileSeamOverlayVisible({ difference, workspaceMode })
    ? verifiedTileSeams(result.tileSeams, {
        width: result.outputWidth,
        height: result.outputHeight,
      })
    : null;
  const tileSeamView = {
    x: variant.previewMasterCrop ? (variant.cropX ?? 0) : 0,
    y: variant.previewMasterCrop ? (variant.cropY ?? 0) : 0,
    width: variant.previewMasterCrop
      ? (variant.previewWidth ?? result.outputWidth)
      : result.outputWidth,
    height: variant.previewMasterCrop
      ? (variant.previewHeight ?? result.outputHeight)
      : result.outputHeight,
  };

  return (
    <figure {...stylex.props(styles.pane)}>
      <figcaption {...stylex.props(styles.caption)}>
        <span {...stylex.props(styles.variantName)}>{comparisonPaneLabel(index, mode)}</span>
        <span {...stylex.props(styles.variantMeta)}>
          {comparisonRecipeLabel(variant)}
          {result.scale ? ` · ${result.scale}×` : ""} · {result.outputWidth} × {result.outputHeight}{" "}
          px
          {isFaithfulIntermediateVariant(variant)
            ? " · non relancé"
            : ` · traitement : ${formatDuration(result.durationMs)}`}
          {cropCaption ? ` · ${cropCaption}` : ""}
        </span>
        <span {...stylex.props(styles.variantRuntime)}>{technicalLabel(variant)}</span>
      </figcaption>
      <div {...stylex.props(styles.viewportFrame)}>
        <ImageInspectorViewport
          ariaLabel={`Déplacer la version ${index + 1}`}
          describedBy={hintId}
          dimensions={previewDimensions}
          difference={difference}
          imagePath={variant.previewPath ?? result.outputPath}
          imageUrl={variant.previewUrl}
          index={index}
          onEffectiveZoomChange={onEffectiveZoomChange}
          onFit={onFit}
          onNavigationStart={onNavigationStart}
          onOneToOne={onOneToOne}
          onScroll={onScroll}
          onViewportRef={viewportRef}
          onZoomChange={onZoomChange}
          onZoomStep={onZoomStep}
          sampleOrigin={
            variant.previewMasterCrop ? { x: variant.cropX ?? 0, y: variant.cropY ?? 0 } : undefined
          }
          coordinateSpace={variant.previewMasterCrop ? "master" : "aperçu"}
          zoom={zoom}
        >
          {difference ? (
            <img
              ref={(image) => attachDifferenceReference(index, image)}
              {...stylex.props(imageInspectorStyles.image, styles.differenceReference)}
              src={referenceVariant.previewUrl}
              alt=""
              aria-hidden="true"
              draggable={false}
            />
          ) : null}
          <img
            ref={(image) => attachImage(index, image)}
            {...stylex.props(imageInspectorStyles.image, difference && styles.differenceLayer)}
            src={variant.previewUrl}
            alt={imageAlt}
            draggable={false}
            data-inspector-probe-image="true"
            data-comparison-difference-layer={difference ? "true" : undefined}
          />
          {difficultyMap ? (
            <DifficultyRoiOverlay
              image={{ width: result.outputWidth, height: result.outputHeight }}
              rois={difficultyMap.rois}
            />
          ) : null}
          {tileSeams ? <TileSeamOverlay seams={tileSeams} view={tileSeamView} /> : null}
        </ImageInspectorViewport>
      </div>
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
