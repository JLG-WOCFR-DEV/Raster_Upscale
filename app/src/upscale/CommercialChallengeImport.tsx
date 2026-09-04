import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, CheckCircle2, FolderInput, XCircle } from "lucide-react";
import { useId, useState } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { tokens } from "../tokens.stylex";
import type { CommercialExecutionMode } from "./types";
import {
  type CommercialChallengeImportState,
  useCommercialChallengeImport,
} from "./useCommercialChallengeImport";

const hoverFine = "@media (hover: hover) and (pointer: fine)";

const styles = stylex.create({
  shell: {
    paddingTop: "12px",
    display: "grid",
    gap: "12px",
    borderTopWidth: "1px",
    borderTopStyle: "solid",
    borderTopColor: tokens.lineSubtle,
  },
  header: {
    display: "grid",
    gridTemplateColumns: "18px minmax(0, 1fr)",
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
  form: {
    display: "grid",
    gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
    gap: "9px",
  },
  field: { display: "grid", gap: "5px" },
  label: { color: tokens.textSecondary, fontSize: "9px", fontWeight: 650 },
  input: {
    width: "100%",
    minWidth: 0,
    minHeight: "36px",
    padding: "0 9px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "6px",
    backgroundColor: tokens.canvas,
    color: tokens.textPrimary,
    fontFamily: tokens.fontBody,
    fontSize: "10px",
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "1px" },
    ":disabled": { opacity: 0.58 },
  },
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

interface CommercialMetadataFields {
  application: string;
  applicationVersion: string;
  modelName: string;
  preset: string;
  executionMode: CommercialExecutionMode;
  outputColorSpace: string;
}

const emptyMetadata: CommercialMetadataFields = {
  application: "",
  applicationVersion: "",
  modelName: "",
  preset: "",
  executionMode: "local",
  outputColorSpace: "",
};

function importStateCopy(state: CommercialChallengeImportState): string | null {
  if (state.status === "idle") return null;
  if (state.status === "importing") {
    return "Vérification du challenge, des huit sorties et de leur géométrie…";
  }
  if (state.status === "cancelled") return "Import annulé. Aucune session n’a été créée.";
  if (state.status === "failed") return `${state.message} Corrigez le dossier ou les métadonnées.`;
  return `Session importée : ${state.session.application} ${state.session.applicationVersion} · ${state.session.modelName} · ${state.session.caseCount} cas vérifiés.`;
}

function CommercialImportNotice({ state }: { state: CommercialChallengeImportState }) {
  const copy = importStateCopy(state);
  if (!copy) return null;
  const icon =
    state.status === "succeeded" ? (
      <CheckCircle2 aria-hidden="true" size={14} />
    ) : state.status === "failed" ? (
      <AlertTriangle aria-hidden="true" size={14} />
    ) : state.status === "cancelled" ? (
      <XCircle aria-hidden="true" size={14} />
    ) : (
      <FolderInput aria-hidden="true" size={14} />
    );
  return (
    <output
      {...stylex.props(
        styles.state,
        state.status === "succeeded" && styles.stateSuccess,
        state.status === "failed" && styles.stateFailure,
      )}
      aria-live="polite"
    >
      {icon}
      <span>{copy}</span>
    </output>
  );
}

export function CommercialChallengeImport({ enabled }: { enabled: boolean }) {
  const noteId = useId();
  const [metadata, setMetadata] = useState<CommercialMetadataFields>(emptyMetadata);
  const { importChallenge, state } = useCommercialChallengeImport();
  const busy = state.status === "importing";
  const ready =
    enabled &&
    [
      metadata.application,
      metadata.applicationVersion,
      metadata.modelName,
      metadata.preset,
      metadata.outputColorSpace,
    ].every((value) => value.trim().length > 0);
  const update = <Key extends keyof CommercialMetadataFields>(
    key: Key,
    value: CommercialMetadataFields[Key],
  ) => setMetadata((current) => ({ ...current, [key]: value }));

  return (
    <section {...stylex.props(styles.shell)}>
      <div {...stylex.props(styles.header)}>
        <FolderInput {...stylex.props(styles.headerIcon)} aria-hidden="true" size={16} />
        <div>
          <h3 {...stylex.props(styles.title)}>Reprendre les résultats dans le Lab</h3>
          <p {...stylex.props(styles.intro)}>
            Renseignez exactement le traitement utilisé, puis choisissez le dossier du challenge
            complété. L’import vérifie les huit images avant de créer une session locale.
          </p>
        </div>
      </div>

      <div {...stylex.props(styles.form)}>
        <label {...stylex.props(styles.field)}>
          <span {...stylex.props(styles.label)}>Application</span>
          <input
            {...stylex.props(styles.input)}
            autoComplete="off"
            disabled={!enabled || busy}
            maxLength={120}
            onChange={(event) => update("application", event.target.value)}
            placeholder="ex. Topaz Gigapixel"
            required
            value={metadata.application}
          />
        </label>
        <label {...stylex.props(styles.field)}>
          <span {...stylex.props(styles.label)}>Version exacte</span>
          <input
            {...stylex.props(styles.input)}
            autoComplete="off"
            disabled={!enabled || busy}
            maxLength={80}
            onChange={(event) => update("applicationVersion", event.target.value)}
            placeholder="ex. 9.0.1"
            required
            value={metadata.applicationVersion}
          />
        </label>
        <label {...stylex.props(styles.field)}>
          <span {...stylex.props(styles.label)}>Modèle</span>
          <input
            {...stylex.props(styles.input)}
            autoComplete="off"
            disabled={!enabled || busy}
            maxLength={160}
            onChange={(event) => update("modelName", event.target.value)}
            placeholder="ex. Standard"
            required
            value={metadata.modelName}
          />
        </label>
        <label {...stylex.props(styles.field)}>
          <span {...stylex.props(styles.label)}>Preset et réglages</span>
          <input
            {...stylex.props(styles.input)}
            autoComplete="off"
            disabled={!enabled || busy}
            maxLength={160}
            onChange={(event) => update("preset", event.target.value)}
            placeholder="ex. Recover v2 · détail 12"
            required
            value={metadata.preset}
          />
        </label>
        <label {...stylex.props(styles.field)}>
          <span {...stylex.props(styles.label)}>Lieu du calcul</span>
          <select
            {...stylex.props(styles.input)}
            disabled={!enabled || busy}
            onChange={(event) =>
              update("executionMode", event.target.value as CommercialExecutionMode)
            }
            value={metadata.executionMode}
          >
            <option value="local">Local</option>
            <option value="cloud">Cloud</option>
          </select>
        </label>
        <label {...stylex.props(styles.field)}>
          <span {...stylex.props(styles.label)}>Espace couleur de sortie</span>
          <input
            {...stylex.props(styles.input)}
            autoComplete="off"
            disabled={!enabled || busy}
            maxLength={120}
            onChange={(event) => update("outputColorSpace", event.target.value)}
            placeholder="ex. sRGB IEC61966-2.1"
            required
            value={metadata.outputColorSpace}
          />
        </label>
      </div>

      <div {...stylex.props(styles.actions)}>
        <Button
          {...stylex.props(styles.action)}
          aria-busy={busy}
          aria-describedby={noteId}
          disabled={!ready || busy}
          onClick={() => void importChallenge(metadata)}
        >
          {busy && state.showActivity ? (
            <ActivitySpinner size={14} />
          ) : (
            <FolderInput aria-hidden="true" size={15} />
          )}
          {busy ? "Vérification et import…" : "Choisir et importer le challenge…"}
        </Button>
      </div>

      <CommercialImportNotice state={state} />
      <p id={noteId} {...stylex.props(styles.note)}>
        Tous les champs sont obligatoires. Le reçu conserve les hashes, dimensions et profils ICC
        détectés ; la préférence humaine et tout claim comparatif restent à faire séparément.
      </p>
    </section>
  );
}
