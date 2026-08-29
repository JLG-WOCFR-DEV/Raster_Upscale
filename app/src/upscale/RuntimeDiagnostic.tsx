import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, CheckCircle2, RefreshCw, Stethoscope, XCircle } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import { tokens } from "../tokens.stylex";
import { formatBytes } from "./format";
import type { RuntimeState } from "./types";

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
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "2px" },
    [hoverFine]: { ":hover": { borderColor: tokens.lineStrong, backgroundColor: tokens.sunken } },
  },
  localNote: { margin: 0, color: tokens.textTertiary, fontSize: "9px", lineHeight: 1.45 },
});

function diagnosticSummary(runtime: RuntimeState): {
  label: string;
  tone: "neutral" | "success" | "warning" | "failure";
} {
  if (runtime.status === "checking") return { label: "Vérification…", tone: "neutral" };
  if (runtime.status === "unavailable") return { label: "À corriger", tone: "failure" };
  const available = runtime.probe.engines.filter((engine) => engine.available).length;
  return {
    label: `${available}/${runtime.probe.engines.length} moteur(s) prêt(s)`,
    tone: available === runtime.probe.engines.length ? "success" : "warning",
  };
}

export function RuntimeDiagnostic({
  canRetry,
  onRetry,
  runtime,
}: {
  canRetry: boolean;
  onRetry: () => void;
  runtime: RuntimeState;
}) {
  const summary = diagnosticSummary(runtime);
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
        {runtime.status === "checking" ? (
          <output {...stylex.props(styles.loading)}>
            <ActivitySpinner size={14} />
            Vérification de Python, Lanczos et MLX. Chaque sonde est bornée à 20 secondes.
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
                Vérifier à nouveau
              </Button>
            ) : null}
          </>
        ) : (
          <>
            <dl {...stylex.props(styles.facts)}>
              <div {...stylex.props(styles.fact)}>
                <dt {...stylex.props(styles.term)}>Raster Upscale</dt>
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
      </div>
    </details>
  );
}
