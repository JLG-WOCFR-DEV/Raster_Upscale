import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, Gauge } from "lucide-react";

import { tokens } from "../tokens.stylex";
import type { WorkspaceMode } from "../workspaceMode";
import { formatMegapixels } from "./batchProjection";
import { formatBytes } from "./format";
import type { UpscaleResourceProjection } from "./resourceProjection";
import type { UpscaleEngineId } from "./types";

const styles = stylex.create({
  shell: {
    padding: "12px",
    display: "grid",
    gap: "10px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "10px",
    backgroundColor: tokens.sunken,
  },
  header: {
    display: "grid",
    gridTemplateColumns: "18px minmax(0, 1fr) auto",
    alignItems: "center",
    gap: "7px",
  },
  icon: { color: tokens.textSecondary },
  title: { color: tokens.textPrimary, fontSize: "11px", fontWeight: 680 },
  state: {
    color: tokens.textTertiary,
    fontFamily: tokens.fontData,
    fontSize: "9px",
    textAlign: "right",
  },
  stateElevated: { color: tokens.warning },
  facts: { margin: 0, display: "grid", gap: "7px" },
  fact: {
    display: "flex",
    alignItems: "baseline",
    justifyContent: "space-between",
    gap: "12px",
  },
  term: { color: tokens.textTertiary, fontSize: "9px" },
  value: {
    margin: 0,
    color: tokens.textPrimary,
    fontFamily: tokens.fontData,
    fontSize: "9px",
    textAlign: "right",
  },
  note: { margin: 0, color: tokens.textTertiary, fontSize: "9px", lineHeight: 1.45 },
  simpleFact: {
    margin: 0,
    color: tokens.textSecondary,
    fontSize: "10px",
    lineHeight: 1.45,
  },
  warning: {
    margin: 0,
    paddingTop: "9px",
    display: "flex",
    alignItems: "flex-start",
    gap: "7px",
    borderTopWidth: "1px",
    borderTopStyle: "solid",
    borderTopColor: tokens.lineDefault,
    color: tokens.warning,
    fontSize: "9px",
    lineHeight: 1.45,
  },
});

function pressureLabel(projection: UpscaleResourceProjection): string {
  if (projection.pressure === "high") return "Pression élevée";
  if (projection.pressure === "elevated") return "À surveiller";
  if (projection.pressure === "nominal") return "Plancher contenu";
  return "Capacité inconnue";
}

export function ResourcePreflight({
  context,
  engineId,
  plannedTiles = null,
  projection,
  workspaceMode,
}: {
  context: "single" | "batch";
  engineId: UpscaleEngineId;
  plannedTiles?: number | null;
  projection: UpscaleResourceProjection | null;
  workspaceMode: WorkspaceMode;
}) {
  if (!projection) return null;
  const warns = projection.pressure === "elevated" || projection.pressure === "high";
  const share = projection.memoryShare === null ? null : Math.ceil(projection.memoryShare * 100);

  return (
    <section {...stylex.props(styles.shell)} aria-label="Préflight des ressources de ce Mac">
      <div {...stylex.props(styles.header)}>
        <Gauge {...stylex.props(styles.icon)} aria-hidden="true" size={15} />
        <span {...stylex.props(styles.title)}>Préflight Mac</span>
        <span {...stylex.props(styles.state, warns && styles.stateElevated)} aria-live="polite">
          {pressureLabel(projection)}
        </span>
      </div>
      {workspaceMode === "lab" ? (
        <>
          <dl {...stylex.props(styles.facts)}>
            <div {...stylex.props(styles.fact)}>
              <dt {...stylex.props(styles.term)}>
                {context === "batch" ? "Plus grande sortie" : "Sortie prévue"}
              </dt>
              <dd {...stylex.props(styles.value)}>{formatMegapixels(projection.targetPixels)}</dd>
            </div>
            <div {...stylex.props(styles.fact)}>
              <dt {...stylex.props(styles.term)}>Plancher pixels</dt>
              <dd {...stylex.props(styles.value)}>
                {formatBytes(projection.pixelWorkingSetBytes)}
                {share === null ? "" : ` · ${share} % du Mac`}
              </dd>
            </div>
            <div {...stylex.props(styles.fact)}>
              <dt {...stylex.props(styles.term)}>Mémoire unifiée</dt>
              <dd {...stylex.props(styles.value)}>
                {projection.totalMemoryBytes === null
                  ? "non lisible"
                  : formatBytes(projection.totalMemoryBytes)}
              </dd>
            </div>
            {plannedTiles != null ? (
              <div {...stylex.props(styles.fact)}>
                <dt {...stylex.props(styles.term)}>Tuiles prévues</dt>
                <dd {...stylex.props(styles.value)}>{plannedTiles}</dd>
              </div>
            ) : null}
          </dl>
          <p {...stylex.props(styles.note)}>
            Plancher géométrique pour trois surfaces{" "}
            {engineId === "lanczos" ? "dont uint16 si la source est native16" : "RGBA"}. Il exclut
            le moteur, ses caches et les autres apps.
            {plannedTiles == null
              ? " Aucune taille de tuile pixel n’est imposée par ce plan."
              : " N tuiles vient de la taille de tuile du plan, pas d’un pic MLX."}
          </p>
          {engineId === "mflux-seedvr2-3b" ? (
            <p {...stylex.props(styles.note)}>
              MLX partage cette mémoire avec macOS. Le pic du modèle et des caches Metal n’est pas
              estimé.
            </p>
          ) : null}
        </>
      ) : (
        <p {...stylex.props(styles.simpleFact)}>
          {context === "batch" ? "Plus grande sortie" : "Sortie prévue"} :{" "}
          {formatMegapixels(projection.targetPixels)} · plancher pixels{" "}
          {formatBytes(projection.pixelWorkingSetBytes)}. Moteur et caches exclus.
        </p>
      )}
      {warns ? (
        <output {...stylex.props(styles.warning)}>
          <AlertTriangle aria-hidden="true" size={14} />
          <span>
            Ce plancher occupe déjà {share} % de la mémoire unifiée. Réduire le facteur est le
            levier le plus direct avant le lancement.
          </span>
        </output>
      ) : null}
    </section>
  );
}
