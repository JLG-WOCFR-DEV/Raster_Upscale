import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, CheckCircle2, Download, FileJson2, Upload } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import { tokens } from "../tokens.stylex";
import { fileName } from "./format";
import { presetLabelForRecipe } from "./presets";
import type { UpscaleDomain, UpscaleEngineId, UpscaleTreatmentProfile } from "./types";
import type { RecipePortabilityState } from "./useRecipePortability";

const hoverFine = "@media (hover: hover) and (pointer: fine)";

const styles = stylex.create({
  details: {
    borderTopWidth: "1px",
    borderTopStyle: "solid",
    borderTopColor: tokens.lineSubtle,
  },
  summary: {
    minHeight: "44px",
    padding: "9px 0",
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "10px",
    color: tokens.textPrimary,
    fontSize: "12px",
    fontWeight: 650,
    cursor: "pointer",
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "2px" },
  },
  summaryMeta: {
    color: tokens.textTertiary,
    fontFamily: tokens.fontData,
    fontSize: "9px",
    fontWeight: 500,
    textAlign: "right",
  },
  body: {
    padding: "2px 0 14px",
    display: "grid",
    gap: "10px",
  },
  intro: {
    margin: 0,
    color: tokens.textSecondary,
    fontSize: "11px",
    lineHeight: 1.5,
  },
  facts: {
    margin: 0,
    padding: "9px 10px",
    display: "grid",
    gridTemplateColumns: "auto minmax(0, 1fr)",
    gap: "5px 10px",
    borderRadius: "7px",
    backgroundColor: tokens.sunken,
  },
  term: { color: tokens.textTertiary, fontSize: "9px" },
  value: {
    margin: 0,
    color: tokens.textPrimary,
    fontFamily: tokens.fontData,
    fontSize: "9px",
    textAlign: "right",
    overflowWrap: "anywhere",
  },
  actions: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px" },
  action: {
    minHeight: "40px",
    padding: "0 10px",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    gap: "7px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "7px",
    backgroundColor: tokens.canvas,
    color: tokens.textPrimary,
    fontFamily: tokens.fontBody,
    fontSize: "10px",
    fontWeight: 650,
    cursor: "pointer",
    ":disabled": { opacity: 0.55, cursor: "not-allowed" },
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "2px" },
    [hoverFine]: { ":hover": { borderColor: tokens.lineStrong } },
  },
  status: {
    minHeight: "34px",
    margin: 0,
    padding: "7px 9px",
    display: "flex",
    alignItems: "flex-start",
    gap: "7px",
    borderRadius: "7px",
    backgroundColor: tokens.accentSoft,
    color: tokens.accentText,
    fontSize: "10px",
    lineHeight: 1.45,
  },
  failure: { color: tokens.failure },
  success: { color: tokens.success },
  note: { margin: 0, color: tokens.textTertiary, fontSize: "9px", lineHeight: 1.45 },
});

const DOMAIN_LABELS: Readonly<Record<UpscaleDomain, string>> = {
  photo: "Photo",
  portrait: "Portrait",
  "document-text": "Document / texte",
  "illustration-screen": "Illustration / écran",
  archive: "Archive",
};

function stateCopy(state: RecipePortabilityState): string | null {
  if (state.status === "idle") return null;
  if (state.status === "working") {
    return state.action === "import"
      ? "Validation de la recette locale…"
      : "Création de la recette canonique…";
  }
  if (state.status === "failed") return state.message;
  const action = state.action === "import" ? "Recette importée" : "Recette exportée";
  return `${action} · ${fileName(state.recipe.path)} · empreinte ${state.recipe.recipeHash.slice(0, 12)}…`;
}

export function RecipePortability({
  disabled,
  domain,
  engineId,
  treatmentProfile,
  onExport,
  onImport,
  state,
  tauri,
}: {
  disabled: boolean;
  domain: UpscaleDomain;
  engineId: UpscaleEngineId;
  treatmentProfile: UpscaleTreatmentProfile;
  onExport: () => void;
  onImport: () => void;
  state: RecipePortabilityState;
  tauri: boolean;
}) {
  const busy = state.status === "working";
  const importing = busy && state.action === "import";
  const exporting = busy && state.action === "export";
  const showActivity = busy && state.showActivity;
  const copy = stateCopy(state);
  return (
    <details {...stylex.props(styles.details)}>
      <summary {...stylex.props(styles.summary)}>
        <span>Recette locale</span>
        <span {...stylex.props(styles.summaryMeta)}>{DOMAIN_LABELS[domain]}</span>
      </summary>
      <div {...stylex.props(styles.body)}>
        <p {...stylex.props(styles.intro)}>
          Importe ou partage le moteur, l’intention, le domaine et leurs paramètres vérifiés. Le
          facteur, le format et la destination restent propres à ce traitement.
        </p>
        <dl {...stylex.props(styles.facts)}>
          <dt {...stylex.props(styles.term)}>Profil</dt>
          <dd {...stylex.props(styles.value)}>
            {presetLabelForRecipe(
              engineId,
              domain,
              treatmentProfile === "lanczos-crisp"
                ? "restore"
                : treatmentProfile === "seedvr2-balanced"
                  ? "creative-experimental"
                  : "faithful",
            )}
          </dd>
          <dt {...stylex.props(styles.term)}>Domaine exact</dt>
          <dd {...stylex.props(styles.value)}>{DOMAIN_LABELS[domain]}</dd>
          <dt {...stylex.props(styles.term)}>Moteur</dt>
          <dd {...stylex.props(styles.value)}>{engineId}</dd>
        </dl>
        <div {...stylex.props(styles.actions)}>
          <Button
            {...stylex.props(styles.action)}
            aria-busy={importing}
            disabled={disabled || busy || !tauri}
            onClick={onImport}
          >
            {importing && showActivity ? (
              <ActivitySpinner size={14} />
            ) : (
              <Upload aria-hidden="true" size={14} />
            )}
            Importer…
          </Button>
          <Button
            {...stylex.props(styles.action)}
            aria-busy={exporting}
            disabled={disabled || busy || !tauri}
            onClick={onExport}
          >
            {exporting && showActivity ? (
              <ActivitySpinner size={14} />
            ) : (
              <Download aria-hidden="true" size={14} />
            )}
            Exporter…
          </Button>
        </div>
        {copy ? (
          <output
            {...stylex.props(
              styles.status,
              state.status === "failed" && styles.failure,
              state.status === "succeeded" && styles.success,
            )}
            aria-live="polite"
          >
            {state.status === "failed" ? (
              <AlertTriangle aria-hidden="true" size={14} />
            ) : state.status === "succeeded" ? (
              <CheckCircle2 aria-hidden="true" size={14} />
            ) : (
              <FileJson2 aria-hidden="true" size={14} />
            )}
            <span>{copy}</span>
          </output>
        ) : null}
        <p {...stylex.props(styles.note)}>
          {tauri
            ? "L’import valide le schéma, l’empreinte et le resolver local. Il ne lance aucun traitement."
            : "Ouvre l’app macOS pour importer ou exporter une recette locale."}
        </p>
      </div>
    </details>
  );
}
