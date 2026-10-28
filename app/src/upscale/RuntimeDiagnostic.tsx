import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileJson2,
  RefreshCw,
  ShieldCheck,
  Stethoscope,
  XCircle,
} from "lucide-react";
import { useId } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { tokens } from "../tokens.stylex";
import { appBuildIdentityCopy } from "./appBuildIdentity";
import { formatBytes } from "./format";
import type { RuntimeState } from "./types";
import { useAppBuildIdentity } from "./useAppBuildIdentity";
import {
  type SupportDiagnosticExportState,
  useSupportDiagnosticExport,
} from "./useSupportDiagnosticExport";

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
  summaryIcon: { color: tokens.textSecondary },
  summaryStatus: {
    color: tokens.textTertiary,
    fontFamily: tokens.fontData,
    fontSize: "9px",
    fontWeight: 400,
    textAlign: "right",
  },
  success: { color: tokens.success },
  warning: { color: tokens.warning },
  failure: { color: tokens.failure },
  body: {
    padding: "13px",
    display: "grid",
    gap: "12px",
    borderTopWidth: "1px",
    borderTopStyle: "solid",
    borderTopColor: tokens.lineSubtle,
  },
  loading: {
    margin: 0,
    minHeight: "34px",
    display: "flex",
    alignItems: "center",
    gap: "8px",
    color: tokens.textSecondary,
    fontSize: "10px",
  },
  error: {
    margin: 0,
    display: "flex",
    alignItems: "flex-start",
    gap: "8px",
    color: tokens.failure,
    fontSize: "10px",
    lineHeight: 1.5,
  },
  facts: { margin: 0, display: "grid", gap: "8px" },
  fact: {
    display: "grid",
    gridTemplateColumns: "110px minmax(0, 1fr)",
    alignItems: "baseline",
    gap: "10px",
  },
  term: { color: tokens.textTertiary, fontSize: "9px" },
  value: {
    margin: 0,
    color: tokens.textPrimary,
    fontFamily: tokens.fontData,
    fontSize: "9px",
    overflowWrap: "anywhere",
  },
  engines: {
    margin: 0,
    padding: 0,
    display: "grid",
    gap: "8px",
    listStyle: "none",
  },
  engine: {
    display: "grid",
    gridTemplateColumns: "16px minmax(0, 1fr)",
    alignItems: "start",
    gap: "8px",
  },
  engineName: { color: tokens.textPrimary, fontSize: "10px", fontWeight: 650 },
  engineDetail: {
    display: "block",
    marginTop: "2px",
    color: tokens.textTertiary,
    fontSize: "9px",
    lineHeight: 1.45,
  },
  action: {
    minHeight: "44px",
    padding: "0 12px",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    gap: "8px",
    justifySelf: "start",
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
  localNote: { margin: 0, color: tokens.textTertiary, fontSize: "9px", lineHeight: 1.45 },
  supportPanel: {
    padding: "12px",
    display: "grid",
    gap: "10px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "8px",
    backgroundColor: tokens.sunken,
  },
  supportHeader: {
    display: "grid",
    gridTemplateColumns: "18px minmax(0, 1fr) auto",
    alignItems: "start",
    gap: "8px",
  },
  supportIcon: { color: tokens.success },
  supportTitle: {
    margin: 0,
    color: tokens.textPrimary,
    fontSize: "11px",
    fontWeight: 670,
  },
  supportIntro: {
    margin: "3px 0 0",
    color: tokens.textSecondary,
    fontSize: "9px",
    lineHeight: 1.5,
  },
  supportBadge: {
    minHeight: "22px",
    padding: "0 7px",
    display: "inline-flex",
    alignItems: "center",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "5px",
    backgroundColor: tokens.raised,
    color: tokens.textTertiary,
    fontFamily: tokens.fontData,
    fontSize: "8px",
    whiteSpace: "nowrap",
  },
  privacyFacts: {
    margin: 0,
    padding: "9px 10px",
    display: "grid",
    gridTemplateColumns: "58px minmax(0, 1fr)",
    gap: "6px 10px",
    borderRadius: "6px",
    backgroundColor: tokens.canvas,
  },
  privacyTerm: { color: tokens.textTertiary, fontSize: "9px", fontWeight: 650 },
  privacyValue: {
    margin: 0,
    color: tokens.textSecondary,
    fontSize: "9px",
    lineHeight: 1.45,
  },
  supportActionRow: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "10px",
  },
  supportState: {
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
  supportStateSuccess: { color: tokens.success },
  supportStateFailure: { color: tokens.failure },
});

function diagnosticSummary(runtime: RuntimeState): {
  label: string;
  tone: "neutral" | "success" | "warning" | "failure";
} {
  if (runtime.status === "checking") {
    return {
      label: runtime.action === "repair" ? "Réparation…" : "Vérification…",
      tone: "neutral",
    };
  }
  if (runtime.status === "unavailable") return { label: "À corriger", tone: "failure" };
  const available = runtime.probe.engines.filter((engine) => engine.available).length;
  return {
    label: `${available}/${runtime.probe.engines.length} moteur(s) prêt(s)`,
    tone: available === runtime.probe.engines.length ? "success" : "warning",
  };
}

function supportStateCopy(state: SupportDiagnosticExportState): string | null {
  if (state.status === "idle") return null;
  if (state.status === "exporting") {
    return "Création et contrôle du diagnostic expurgé…";
  }
  if (state.status === "cancelled") return "Export annulé. Aucun fichier n’a été créé.";
  if (state.status === "failed") return `${state.message} Vous pouvez réessayer.`;
  return `Diagnostic créé localement : ${state.diagnostic.fileName} · ID ${state.diagnostic.diagnosticId.slice(0, 12)}… · ${state.diagnostic.omittedFieldCount} catégories exclues.`;
}

export function RuntimeDiagnostic({
  canExport,
  canRetry,
  onRetry,
  runtime,
}: {
  canExport: boolean;
  canRetry: boolean;
  onRetry: () => void;
  runtime: RuntimeState;
}) {
  const summary = diagnosticSummary(runtime);
  const buildIdentity = useAppBuildIdentity(canExport);
  const privacyNoteId = useId();
  const { exportDiagnostic, state: supportState } = useSupportDiagnosticExport();
  const supportBusy = supportState.status === "exporting";
  const supportCopy = supportStateCopy(supportState);
  const supportDisabled = !canExport || supportBusy || runtime.status === "checking";
  return (
    <details {...stylex.props(styles.shell)}>
      <summary {...stylex.props(styles.summary)}>
        <Stethoscope {...stylex.props(styles.summaryIcon)} aria-hidden="true" size={15} />
        <span>Diagnostic local</span>
        <span
          {...stylex.props(
            styles.summaryStatus,
            summary.tone === "success" && styles.success,
            summary.tone === "warning" && styles.warning,
            summary.tone === "failure" && styles.failure,
          )}
          aria-live="polite"
        >
          {summary.label}
        </span>
      </summary>
      <div {...stylex.props(styles.body)}>
        <dl {...stylex.props(styles.facts)}>
          <div {...stylex.props(styles.fact)}>
            <dt {...stylex.props(styles.term)}>Application</dt>
            <dd {...stylex.props(styles.value)} data-app-build-identity={buildIdentity.status}>
              {appBuildIdentityCopy(buildIdentity)}
            </dd>
          </div>
        </dl>
        {runtime.status === "checking" ? (
          <output {...stylex.props(styles.loading)}>
            <ActivitySpinner size={14} />
            {runtime.action === "repair"
              ? "Redémarrage du contrôleur local puis nouvelle vérification bornée."
              : "Vérification bornée de Python, Lanczos et MLX. L’app proposera une réparation en cas d’échec."}
          </output>
        ) : runtime.status === "unavailable" ? (
          <>
            <p {...stylex.props(styles.error)} role="alert">
              <AlertTriangle aria-hidden="true" size={15} />
              <span>{runtime.detail}</span>
            </p>
            {canRetry ? (
              <Button {...stylex.props(styles.action)} onClick={onRetry}>
                <RefreshCw aria-hidden="true" size={15} />
                Réparer et vérifier
              </Button>
            ) : null}
          </>
        ) : (
          <>
            <dl {...stylex.props(styles.facts)}>
              <div {...stylex.props(styles.fact)}>
                <dt {...stylex.props(styles.term)}>Cœur Python</dt>
                <dd {...stylex.props(styles.value)}>{runtime.probe.version ?? "inconnue"}</dd>
              </div>
              <div {...stylex.props(styles.fact)}>
                <dt {...stylex.props(styles.term)}>Source</dt>
                <dd {...stylex.props(styles.value)}>{runtime.probe.source ?? "runtime local"}</dd>
              </div>
              <div {...stylex.props(styles.fact)}>
                <dt {...stylex.props(styles.term)}>Python</dt>
                <dd {...stylex.props(styles.value)}>{runtime.probe.interpreter ?? "non résolu"}</dd>
              </div>
              {runtime.probe.controller ? (
                <div {...stylex.props(styles.fact)}>
                  <dt {...stylex.props(styles.term)}>Contrôleur</dt>
                  <dd
                    {...stylex.props(
                      styles.value,
                      runtime.probe.controller.recovered ? styles.warning : styles.success,
                    )}
                    aria-live="polite"
                  >
                    {runtime.probe.controller.recovered
                      ? `Relancé automatiquement · protocole v${runtime.probe.controller.protocolVersion} · génération ${runtime.probe.controller.generation}`
                      : `Actif · protocole v${runtime.probe.controller.protocolVersion} · génération ${runtime.probe.controller.generation}`}
                  </dd>
                </div>
              ) : null}
              <div {...stylex.props(styles.fact)}>
                <dt {...stylex.props(styles.term)}>Mémoire unifiée</dt>
                <dd {...stylex.props(styles.value)}>
                  {runtime.probe.totalMemoryBytes === null
                    ? "non lisible"
                    : formatBytes(runtime.probe.totalMemoryBytes)}
                </dd>
              </div>
            </dl>
            <ul {...stylex.props(styles.engines)} aria-label="État des moteurs locaux">
              {runtime.probe.engines.map((engine) => (
                <li key={engine.engineId} {...stylex.props(styles.engine)}>
                  {engine.available ? (
                    <CheckCircle2 {...stylex.props(styles.success)} aria-hidden="true" size={14} />
                  ) : (
                    <XCircle {...stylex.props(styles.warning)} aria-hidden="true" size={14} />
                  )}
                  <span>
                    <span {...stylex.props(styles.engineName)}>
                      {engine.label} · {engine.available ? "prêt" : "indisponible"}
                    </span>
                    <span {...stylex.props(styles.engineDetail)}>{engine.detail}</span>
                  </span>
                </li>
              ))}
            </ul>
            {canRetry ? (
              <Button {...stylex.props(styles.action)} onClick={onRetry}>
                <RefreshCw aria-hidden="true" size={15} />
                Vérifier à nouveau
              </Button>
            ) : null}
            <p {...stylex.props(styles.localNote)}>
              Lecture locale uniquement. Aucun diagnostic, chemin ou inventaire n’est transmis.
            </p>
          </>
        )}
        <section {...stylex.props(styles.supportPanel)} aria-label="Diagnostic support expurgé">
          <div {...stylex.props(styles.supportHeader)}>
            <ShieldCheck {...stylex.props(styles.supportIcon)} aria-hidden="true" size={16} />
            <div>
              <h3 {...stylex.props(styles.supportTitle)}>Diagnostic support expurgé</h3>
              <p {...stylex.props(styles.supportIntro)}>
                Un JSON versionné pour comprendre l’état de l’app sans joindre vos contenus.
              </p>
            </div>
            <span {...stylex.props(styles.supportBadge)}>support-safe-v1</span>
          </div>
          <dl {...stylex.props(styles.privacyFacts)}>
            <dt {...stylex.props(styles.privacyTerm)}>Inclus</dt>
            <dd {...stylex.props(styles.privacyValue)}>
              Version, révision et date de build de l’app, versions sûres, macOS, architecture,
              mémoire unifiée et disponibilité codifiée des moteurs.
            </dd>
            <dt {...stylex.props(styles.privacyTerm)}>Exclus</dt>
            <dd {...stylex.props(styles.privacyValue)}>
              Images, chemins, nom de machine, utilisateur, variables d’environnement, secrets,
              poids et détails libres.
            </dd>
          </dl>
          <div {...stylex.props(styles.supportActionRow)}>
            <Button
              {...stylex.props(styles.action)}
              aria-busy={supportBusy}
              aria-describedby={privacyNoteId}
              disabled={supportDisabled}
              onClick={() => void exportDiagnostic()}
            >
              {supportBusy && supportState.showActivity ? (
                <ActivitySpinner size={14} />
              ) : (
                <Download aria-hidden="true" size={15} />
              )}
              Exporter un diagnostic expurgé…
            </Button>
          </div>
          {supportCopy ? (
            <output
              {...stylex.props(
                styles.supportState,
                supportState.status === "succeeded" && styles.supportStateSuccess,
                supportState.status === "failed" && styles.supportStateFailure,
              )}
              aria-live="polite"
            >
              {supportState.status === "succeeded" ? (
                <CheckCircle2 aria-hidden="true" size={14} />
              ) : supportState.status === "failed" ? (
                <AlertTriangle aria-hidden="true" size={14} />
              ) : (
                <FileJson2 aria-hidden="true" size={14} />
              )}
              <span>{supportCopy}</span>
            </output>
          ) : null}
          <p id={privacyNoteId} {...stylex.props(styles.localNote)}>
            {!canExport
              ? "Disponible dans l’app macOS. Aucun diagnostic n’est envoyé depuis cette vue."
              : runtime.status === "checking"
                ? "Attendez la fin de la vérification locale. Le fichier restera sur ce Mac."
                : "La feuille macOS choisit l’emplacement. Rien n’est envoyé ni ajouté aux preuves."}
          </p>
        </section>
      </div>
    </details>
  );
}
