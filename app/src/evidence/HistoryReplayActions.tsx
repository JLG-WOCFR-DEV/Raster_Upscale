import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, ImageIcon, RotateCcw, ShieldCheck } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import { tokens } from "../tokens.stylex";
import {
  historyReplayEligibility,
  type HistoryReplayAction,
  type HistoryReplayState,
} from "./historyReplay";
import type { EvidenceSummary } from "./types";

const reduceMotion = "@media (prefers-reduced-motion: reduce)";
const hoverFine = "@media (hover: hover) and (pointer: fine)";

const styles = stylex.create({
  region: {
    display: "grid",
    gap: "12px",
    padding: "14px 16px 16px",
    backgroundColor: tokens.sunken,
    borderTopWidth: "1px",
    borderTopStyle: "solid",
    borderTopColor: tokens.lineSubtle,
  },
  headingRow: { display: "flex", alignItems: "flex-start", gap: "9px" },
  glyph: {
    width: "30px",
    height: "30px",
    flexShrink: 0,
    display: "grid",
    placeItems: "center",
    borderRadius: "8px",
    color: tokens.accentText,
    backgroundColor: tokens.accentSoft,
  },
  copy: { minWidth: 0, display: "grid", gap: "3px" },
  title: { margin: 0, fontSize: "13px", fontWeight: 680, color: tokens.textPrimary },
  text: { margin: 0, fontSize: "12px", lineHeight: 1.45, color: tokens.textSecondary },
  actions: { display: "flex", flexWrap: "wrap", gap: "8px" },
  action: {
    minHeight: "40px",
    padding: "0 14px",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    gap: "8px",
    borderRadius: "6px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    color: tokens.textPrimary,
    backgroundColor: tokens.raised,
    fontFamily: tokens.fontBody,
    fontSize: "13px",
    fontWeight: 620,
    cursor: "pointer",
    transitionProperty: "border-color, background-color, color",
    transitionDuration: "120ms",
    ":focus-visible": { outline: `2px solid ${tokens.focus}`, outlineOffset: "2px" },
    ":disabled": { cursor: "not-allowed", opacity: 0.55 },
    [hoverFine]: {
      ":hover:not(:disabled)": { borderColor: tokens.lineStrong, backgroundColor: tokens.canvas },
    },
    [reduceMotion]: { transitionDuration: "0ms" },
  },
  primary: {
    borderColor: tokens.accent,
    color: "#fffaf5",
    backgroundColor: tokens.accent,
    [hoverFine]: { ":hover:not(:disabled)": { backgroundColor: tokens.accentHover } },
  },
  status: {
    minHeight: "18px",
    display: "flex",
    alignItems: "center",
    gap: "7px",
    color: tokens.textTertiary,
    fontSize: "11px",
    lineHeight: 1.4,
  },
  failure: { color: tokens.failure },
});

function actionBusy(state: HistoryReplayState, action: HistoryReplayAction): boolean {
  return state.status === "verifying" && state.action === action;
}

export function HistoryReplayActions({
  canInspect,
  onAction,
  state,
  summary,
}: {
  canInspect: boolean;
  onAction: (action: HistoryReplayAction) => void;
  state: HistoryReplayState;
  summary: EvidenceSummary;
}) {
  const eligibility = historyReplayEligibility(summary);
  if (!eligibility.eligible) return null;
  const visibleState =
    state.status === "idle" || state.recordPath === summary.relativePath
      ? state
      : ({ status: "idle" } as const);
  const verifying = visibleState.status === "verifying";
  const disabled = verifying || !canInspect;
  const openBusy = actionBusy(visibleState, "open-result");
  const prepareBusy = actionBusy(visibleState, "prepare-again");
  return (
    <section {...stylex.props(styles.region)} aria-labelledby="history-replay-title">
      <div {...stylex.props(styles.headingRow)}>
        <span {...stylex.props(styles.glyph)} aria-hidden="true">
          <ShieldCheck size={17} />
        </span>
        <div {...stylex.props(styles.copy)}>
          <h3 id="history-replay-title" {...stylex.props(styles.title)}>
            Reprendre ce traitement
          </h3>
          <p {...stylex.props(styles.text)}>
            La source, la sortie, la recette et leurs empreintes seront revérifiées localement.
          </p>
        </div>
      </div>
      <div {...stylex.props(styles.actions)}>
        <Button
          {...stylex.props(styles.action, styles.primary)}
          aria-busy={openBusy}
          disabled={disabled}
          onClick={() => onAction("open-result")}
        >
          {openBusy && visibleState.status === "verifying" && visibleState.showActivity ? (
            <ActivitySpinner size={14} />
          ) : (
            <ImageIcon aria-hidden="true" size={15} />
          )}
          Rouvrir le résultat
        </Button>
        <Button
          {...stylex.props(styles.action)}
          aria-busy={prepareBusy}
          disabled={disabled}
          onClick={() => onAction("prepare-again")}
        >
          {prepareBusy && visibleState.status === "verifying" && visibleState.showActivity ? (
            <ActivitySpinner size={14} />
          ) : (
            <RotateCcw aria-hidden="true" size={15} />
          )}
          Préparer à nouveau
        </Button>
      </div>
      <output
        {...stylex.props(styles.status, visibleState.status === "failed" && styles.failure)}
        aria-live="polite"
      >
        {visibleState.status === "failed" ? <AlertTriangle aria-hidden="true" size={14} /> : null}
        {visibleState.status === "verifying"
          ? "Vérification des preuves locales…"
          : visibleState.status === "failed"
            ? visibleState.message
            : canInspect
              ? "Aucun traitement ne démarre automatiquement."
              : "Ouvre l’app macOS pour vérifier et reprendre ce traitement."}
      </output>
    </section>
  );
}
