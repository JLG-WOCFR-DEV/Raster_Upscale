import { Toggle } from "@base-ui/react/toggle";
import { ToggleGroup } from "@base-ui/react/toggle-group";
import * as stylex from "@stylexjs/stylex";

import { tokens } from "./tokens.stylex";
import type { WorkspaceMode } from "./workspaceMode";

const hoverFine = "@media (hover: hover) and (pointer: fine)";

const styles = stylex.create({
  group: {
    height: "40px",
    padding: "3px",
    display: "grid",
    gridTemplateColumns: "repeat(2, minmax(54px, 1fr))",
    gap: "2px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "8px",
    backgroundColor: tokens.sunken,
  },
  option: {
    minWidth: 0,
    padding: "0 10px",
    borderWidth: 0,
    borderRadius: "5px",
    backgroundColor: "transparent",
    color: tokens.textSecondary,
    fontFamily: tokens.fontBody,
    fontSize: "11px",
    fontWeight: 650,
    cursor: "pointer",
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "1px" },
    [hoverFine]: { ":hover": { color: tokens.textPrimary } },
  },
  active: {
    backgroundColor: tokens.overlay,
    color: tokens.textPrimary,
    boxShadow: tokens.shadowRaised,
  },
});

export function WorkspaceModeSwitch({
  mode,
  onChange,
}: {
  mode: WorkspaceMode;
  onChange: (mode: WorkspaceMode) => void;
}) {
  return (
    <ToggleGroup
      {...stylex.props(styles.group)}
      aria-label="Niveau d’interface"
      value={[mode]}
      onValueChange={(values) => {
        const next = values[0];
        if (next === "simple" || next === "lab") onChange(next);
      }}
    >
      {(["simple", "lab"] as const).map((value) => (
        <Toggle
          key={value}
          {...stylex.props(styles.option, mode === value && styles.active)}
          value={value}
        >
          {value === "simple" ? "Simple" : "Lab"}
        </Toggle>
      ))}
    </ToggleGroup>
  );
}
