import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import {
  AlertTriangle,
  CheckCircle2,
  FileCheck2,
  FlaskConical,
  FolderOpen,
  FolderOutput,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { useId, useState } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { tokens } from "../tokens.stylex";
import { CommercialChallengeImport } from "./CommercialChallengeImport";
import { revealCommercialChallenge } from "./io";
import {
  type CommercialChallengeExportState,
  useCommercialChallengeExport,
} from "./useCommercialChallengeExport";

const hoverFine = "@media (hover: hover) and (pointer: fine)";

const styles = stylex.create({
  shell: {
    marginBottom: "14px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "8px",
    backgroundColor: tokens.raised,
    boxShadow: tokens.shadowRaised,
    overflow: "hidden",
  },
  summary: {
    minHeight: "44px",
    padding: "0 13px",
    display: "grid",
    gridTemplateColumns: "18px minmax(0, 1fr) auto",
    alignItems: "center",
    gap: "8px",
    color: tokens.textPrimary,
    fontSize: "11px",
    fontWeight: 650,
    cursor: "pointer",
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "-3px" },
    [hoverFine]: { ":hover": { backgroundColor: tokens.sunken } },
  },
  summaryIcon: { color: tokens.accentText },
  summaryStatus: {
    color: tokens.textTertiary,
    fontFamily: tokens.fontData,
    fontSize: "9px",
    fontWeight: 400,
    textAlign: "right",
  },
  summarySuccess: { color: tokens.success },
  body: {
    padding: "13px",
    display: "grid",
    gap: "12px",
    borderTopWidth: "1px",
    borderTopStyle: "solid",
    borderTopColor: tokens.lineSubtle,
  },
  header: {
    display: "grid",
    gridTemplateColumns: "18px minmax(0, 1fr) auto",
    alignItems: "start",
    gap: "8px",
  },
  headerIcon: { color: tokens.accentText },
  title: { margin: 0, color: tokens.textPrimary, fontSize: "11px", fontWeight: 670 },
  intro: {
    margin: "3px 0 0",
    color: tokens.textSecondary,
    fontSize: "9px",
    lineHeight: 1.5,
  },
  badge: {
    minHeight: "22px",
    padding: "0 7px",
    display: "inline-flex",
    alignItems: "center",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "5px",
    backgroundColor: tokens.canvas,
    color: tokens.textTertiary,
    fontFamily: tokens.fontData,
    fontSize: "8px",
    whiteSpace: "nowrap",
  },
  facts: {
    margin: 0,
    padding: "9px 10px",
    display: "grid",
    gridTemplateColumns: "58px minmax(0, 1fr)",
    gap: "6px 10px",
    borderRadius: "6px",
    backgroundColor: tokens.sunken,
  },
  term: { color: tokens.textTertiary, fontSize: "9px", fontWeight: 650 },
  value: { margin: 0, color: tokens.textSecondary, fontSize: "9px", lineHeight: 1.45 },
  boundary: {
    margin: 0,
    padding: "9px 10px",
    display: "grid",
    gridTemplateColumns: "16px minmax(0, 1fr)",
    alignItems: "start",
    gap: "8px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "6px",
    backgroundColor: tokens.canvas,
    color: tokens.textSecondary,
    fontSize: "9px",
    lineHeight: 1.5,
  },
  boundaryIcon: { color: tokens.success },
  actions: { display: "flex", flexWrap: "wrap", gap: "8px" },
  action: {
    minHeight: "44px",
    padding: "0 12px",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    gap: "8px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "6px",
    backgroundColor: tokens.canvas,
    color: tokens.textPrimary,
    fontFamily: tokens.fontBody,
    fontSize: "11px",
    fontWeight: 650,
    cursor: "pointer",
    ":disabled": { cursor: "not-allowed", opacity: 0.58 },
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "2px" },
    [hoverFine]: {
      ":not(:disabled):hover": {
        borderColor: tokens.lineStrong,
        backgroundColor: tokens.sunken,
      },
    },
  },
  primaryAction: {
    borderColor: tokens.accent,
    backgroundColor: tokens.accent,
    color: "#fffaf5",
    [hoverFine]: {
      ":not(:disabled):hover": {
        borderColor: tokens.accentHover,
        backgroundColor: tokens.accentHover,
      },
    },
  },
  state: {
    minHeight: "34px",
    margin: 0,
    padding: "7px 9px",
    display: "flex",
    alignItems: "flex-start",
    gap: "7px",
    borderRadius: "6px",
    backgroundColor: tokens.accentSoft,
    color: tokens.accentText,
    fontSize: "9px",
    lineHeight: 1.45,
  },
  stateSuccess: { color: tokens.success },
  stateFailure: { color: tokens.failure },
  note: { margin: 0, color: tokens.textTertiary, fontSize: "9px", lineHeight: 1.45 },
});

function stateCopy(state: CommercialChallengeExportState): string | null {
  if (state.status === "idle") return null;
  if (state.status === "exporting") {
    return "Copie et contrôle des huit cas du protocole…";
  }
  if (state.status === "cancelled") return "Export annulé. Aucun dossier n’a été créé.";
  if (state.status === "failed") return `${state.message} Vous pouvez réessayer.`;
  return `Challenge créé : ${state.challenge.folderName} · ${state.challenge.caseCount} cas · protocole ${state.challenge.corpusId}.`;
}

function summaryCopy(state: CommercialChallengeExportState): string {
  if (state.status === "exporting") return "Création…";
  if (state.status === "succeeded") return `${state.challenge.caseCount} cas prêts`;
  if (state.status === "failed") return "À réessayer";
  return "8 cas · hors ligne";
}

export function CommercialChallengeExport({
  disabledReason,
  enabled,
}: {
  disabledReason: string | null;
  enabled: boolean;
}) {
  const noteId = useId();
  const [revealError, setRevealError] = useState<string | null>(null);
  const { exportChallenge, state } = useCommercialChallengeExport();
  const busy = state.status === "exporting";
  const copy = stateCopy(state);
  const challenge = state.status === "succeeded" ? state.challenge : null;

  return (
    <details {...stylex.props(styles.shell)}>
      <summary {...stylex.props(styles.summary)}>
        <FlaskConical {...stylex.props(styles.summaryIcon)} aria-hidden="true" size={15} />
        <span>Challenge externe</span>
        <span
          {...stylex.props(
            styles.summaryStatus,
            state.status === "succeeded" && styles.summarySuccess,
          )}
          aria-live="polite"
        >
          {summaryCopy(state)}
        </span>
      </summary>
      <div {...stylex.props(styles.body)}>
        <div {...stylex.props(styles.header)}>
          <FileCheck2 {...stylex.props(styles.headerIcon)} aria-hidden="true" size={16} />
          <div>
            <h3 {...stylex.props(styles.title)}>Comparer la qualité avec une app tierce</h3>
            <p {...stylex.props(styles.intro)}>
              Raster Upscale prépare un dossier autonome à ouvrir manuellement dans Topaz, Adobe,
              Upscayl ou une autre app.
            </p>
          </div>
          <span {...stylex.props(styles.badge)}>challenge-v2</span>
        </div>

        <dl {...stylex.props(styles.facts)}>
          <dt {...stylex.props(styles.term)}>Inclus</dt>
          <dd {...stylex.props(styles.value)}>
            8 images synthétiques verrouillées, tailles cibles, références du protocole et dossier
            outputs vide.
          </dd>
          <dt {...stylex.props(styles.term)}>Exclus</dt>
          <dd {...stylex.props(styles.value)}>
            Vos images, résultats, chemins absolus, identité de machine, mémoire et chronométrages.
          </dd>
        </dl>

        <p {...stylex.props(styles.boundary)}>
          <ShieldCheck {...stylex.props(styles.boundaryIcon)} aria-hidden="true" size={15} />
          <span>
            Le protocole compare uniquement la qualité des sorties. Les temps restent propres à
            chaque machine : il ne démontre pas une équité de performances entre ce Mac et une RTX.
          </span>
        </p>

        <div {...stylex.props(styles.actions)}>
          <Button
            {...stylex.props(styles.action, styles.primaryAction)}
            aria-busy={busy}
            aria-describedby={noteId}
            disabled={!enabled || busy}
            onClick={() => {
              setRevealError(null);
              void exportChallenge();
            }}
          >
            {busy && state.showActivity ? (
              <ActivitySpinner size={14} />
            ) : (
              <FolderOutput aria-hidden="true" size={15} />
            )}
            {busy
              ? "Création du challenge…"
              : state.status === "failed"
                ? "Réessayer l’export…"
                : challenge
                  ? "Préparer un autre challenge…"
                  : "Préparer le challenge externe…"}
          </Button>
          {challenge ? (
            <Button
              {...stylex.props(styles.action)}
              onClick={() => {
                setRevealError(null);
                void revealCommercialChallenge(challenge.path).catch((reason: unknown) => {
                  setRevealError(
                    reason instanceof Error ? reason.message : `Finder indisponible : ${reason}`,
                  );
                });
              }}
            >
              <FolderOpen aria-hidden="true" size={15} />
              Afficher dans le Finder
            </Button>
          ) : null}
        </div>

        {copy ? (
          <output
            {...stylex.props(
              styles.state,
              state.status === "succeeded" && styles.stateSuccess,
              state.status === "failed" && styles.stateFailure,
            )}
            aria-live="polite"
          >
            {state.status === "succeeded" ? (
              <CheckCircle2 aria-hidden="true" size={14} />
            ) : state.status === "failed" ? (
              <AlertTriangle aria-hidden="true" size={14} />
            ) : state.status === "cancelled" ? (
              <XCircle aria-hidden="true" size={14} />
            ) : (
              <FolderOutput aria-hidden="true" size={14} />
            )}
            <span>{copy}</span>
          </output>
        ) : null}
        {revealError ? (
          <p {...stylex.props(styles.state, styles.stateFailure)} role="alert">
            <AlertTriangle aria-hidden="true" size={14} />
            <span>Finder non ouvert : {revealError}</span>
          </p>
        ) : null}
        <p id={noteId} {...stylex.props(styles.note)}>
          {!enabled
            ? (disabledReason ?? "Export local indisponible pour le moment.")
            : "La feuille macOS choisit le dossier parent. Un nom numéroté évite tout écrasement."}
        </p>

        <CommercialChallengeImport enabled={enabled} />
      </div>
    </details>
  );
}
