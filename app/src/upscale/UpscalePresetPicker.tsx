import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { Camera, Check, ScanText, ShieldCheck, WandSparkles } from "lucide-react";

import { tokens } from "../tokens.stylex";
import {
  UPSCALE_PRESETS,
  isUpscalePresetAvailable,
  presetEngineProbe,
  type UpscalePresetId,
} from "./presets";
import type { UpscaleEngineProbe } from "./types";

const hoverFine = "@media (hover: hover) and (pointer: fine)";

const styles = stylex.create({
  fieldset: { minWidth: 0, margin: 0, padding: 0, borderWidth: 0 },
  legend: {
    margin: "0 0 9px",
    color: tokens.textPrimary,
    fontSize: "12px",
    fontWeight: 650,
  },
  list: { display: "grid", gap: "6px" },
  option: {
    width: "100%",
    minHeight: "62px",
    padding: "9px 10px",
    display: "grid",
    gridTemplateColumns: "34px minmax(0, 1fr) 18px",
    alignItems: "center",
    gap: "9px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "8px",
    backgroundColor: tokens.canvas,
    color: tokens.textSecondary,
    fontFamily: tokens.fontBody,
    textAlign: "left",
    cursor: "pointer",
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "2px" },
    [hoverFine]: { ":hover": { borderColor: tokens.lineStrong, color: tokens.textPrimary } },
  },
  selected: {
    borderColor: tokens.accent,
    backgroundColor: tokens.accentSoft,
    color: tokens.accentText,
  },
  unavailable: { opacity: 0.55, cursor: "not-allowed" },
  icon: {
    width: "34px",
    height: "34px",
    display: "grid",
    placeItems: "center",
    borderRadius: "7px",
    backgroundColor: tokens.sunken,
    color: tokens.textSecondary,
  },
  selectedIcon: { backgroundColor: tokens.raised, color: tokens.accentText },
  copy: { minWidth: 0, display: "grid", gap: "3px" },
  name: { color: tokens.textPrimary, fontSize: "12px", fontWeight: 680 },
  description: { color: tokens.textSecondary, fontSize: "10px", lineHeight: 1.35 },
  technical: {
    color: tokens.textTertiary,
    fontFamily: tokens.fontData,
    fontSize: "9px",
    lineHeight: 1.35,
  },
  selectedMark: { color: tokens.accentText },
  helper: {
    margin: "8px 0 0",
    color: tokens.textTertiary,
    fontSize: "10px",
    lineHeight: 1.45,
  },
});

const presetIcons = {
  faithful: ShieldCheck,
  restore: WandSparkles,
  photo: Camera,
  "text-illustration": ScanText,
} as const;

export function UpscalePresetPicker({
  disabled,
  engineProbes,
  labMode,
  onSelect,
  presetId,
  native16Source = false,
}: {
  disabled: boolean;
  engineProbes: readonly UpscaleEngineProbe[];
  labMode: boolean;
  onSelect: (presetId: UpscalePresetId) => void;
  presetId: UpscalePresetId;
  native16Source?: boolean;
}) {
  const selectedPreset = UPSCALE_PRESETS.find((preset) => preset.id === presetId);
  const selectedProbe = selectedPreset ? presetEngineProbe(selectedPreset, engineProbes) : null;
  return (
    <fieldset {...stylex.props(styles.fieldset)} disabled={disabled}>
      <legend {...stylex.props(styles.legend)}>Profil</legend>
      <div {...stylex.props(styles.list)}>
        {UPSCALE_PRESETS.map((preset) => {
          const Icon = presetIcons[preset.id];
          const probe = presetEngineProbe(preset, engineProbes);
          const available = isUpscalePresetAvailable(preset, probe, native16Source);
          const selected = preset.id === presetId;
          const availability = probe
            ? probe.available
              ? native16Source && preset.experimental
                ? "Refusé sur une source 16 bits"
                : preset.technicalLabel
              : "Indisponible sur ce Mac"
            : available
              ? preset.technicalLabel
              : "Vérification du moteur…";
          const statusLine = !available || labMode ? availability : null;
          return (
            <Button
              key={preset.id}
              {...stylex.props(
                styles.option,
                selected && styles.selected,
                !available && styles.unavailable,
              )}
              aria-disabled={!available}
              aria-pressed={selected}
              onClick={() => {
                if (available) onSelect(preset.id);
              }}
            >
              <span {...stylex.props(styles.icon, selected && styles.selectedIcon)}>
                <Icon aria-hidden="true" size={17} />
              </span>
              <span {...stylex.props(styles.copy)}>
                <span {...stylex.props(styles.name)}>{preset.label}</span>
                <span {...stylex.props(styles.description)}>{preset.description}</span>
                {statusLine ? <span {...stylex.props(styles.technical)}>{statusLine}</span> : null}
              </span>
              {selected ? (
                <Check {...stylex.props(styles.selectedMark)} aria-hidden="true" size={16} />
              ) : (
                <span aria-hidden="true" />
              )}
            </Button>
          );
        })}
      </div>
      <p {...stylex.props(styles.helper)}>
        {labMode
          ? `Mode Lab : ${selectedProbe?.label ?? "vérification locale"}. La recette reste prioritaire, avec contrôle direct du moteur ci-dessous.`
          : "La phrase du profil choisi est le contrat. Aucun score ne choisit à ta place."}
      </p>
    </fieldset>
  );
}
