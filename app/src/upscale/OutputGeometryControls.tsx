import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { ChevronDown } from "lucide-react";
import { useId, useState } from "react";
import { tokens } from "../tokens.stylex";
import { type GeometryDraft, parseGeometryDraft } from "./outputGeometry";
import { upscaleStyles as styles } from "./upscaleStyles";

const sizingStyles = stylex.create({
  fields: { display: "grid", gap: "12px", marginTop: "12px", minWidth: 0 },
  label: { display: "grid", gap: "4px", fontSize: "12px", color: tokens.textSecondary },
  input: {
    minWidth: 0,
    width: "100%",
    boxSizing: "border-box",
    minHeight: "44px",
    padding: "8px 12px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "6px",
    color: tokens.textPrimary,
    backgroundColor: tokens.sunken,
    fontFamily: tokens.fontBody,
    fontSize: "15px",
    fontVariantNumeric: "tabular-nums",
    ":focus-visible": { outline: `2px solid ${tokens.focus}`, outlineOffset: "2px" },
    ":disabled": { opacity: 0.6, cursor: "not-allowed" },
  },
  error: { color: tokens.failure, margin: 0, fontSize: "12px" },
  selectWrap: { position: "relative", display: "block", minWidth: 0 },
  deliverySelect: { appearance: "none", paddingRight: "40px", fontSize: "16px" },
  selectIcon: {
    position: "absolute",
    right: "12px",
    top: "14px",
    pointerEvents: "none",
    color: tokens.textSecondary,
  },
});

const fields: Record<GeometryDraft["mode"], Array<[keyof GeometryDraft, string, boolean]>> = {
  scale: [],
  "restore-1x": [],
  dimensions: [
    ["width", "Largeur en pixels (facultative)", true],
    ["height", "Hauteur en pixels (facultative)", true],
  ],
  "long-edge": [["longEdge", "Bord long en pixels", true]],
  megapixels: [["megapixels", "Mégapixels", false]],
  physical: [
    ["physicalWidth", "Largeur d’impression (facultative)", false],
    ["physicalHeight", "Hauteur d’impression (facultative)", false],
    ["ppi", "Résolution en PPI", false],
  ],
};

export function OutputGeometryControls({
  draft,
  disabled,
  onChange,
  onSubmit,
  context = "upscale",
  validate = false,
}: {
  draft: GeometryDraft;
  disabled: boolean;
  onChange: (draft: GeometryDraft) => void;
  onSubmit: () => void;
  context?: "upscale" | "delivery";
  validate?: boolean;
}) {
  const id = useId();
  const [touched, setTouched] = useState<Partial<Record<keyof GeometryDraft, boolean>>>({});
  const { errors } = parseGeometryDraft(draft);
  const custom = draft.mode !== "scale";
  const hint =
    draft.mode === "restore-1x"
      ? context === "delivery"
        ? "La taille du master est conservée. Aucun nouveau calcul IA."
        : "Le traitement conserve les dimensions d’origine. Son effet dépend du profil choisi."
      : draft.mode === "dimensions" || draft.mode === "physical"
        ? "Un seul côté conserve les proportions. Renseigner les deux impose un rectangle exact et peut déformer l’image."
        : "Les proportions sont conservées, avec un arrondi au pixel. La sortie exacte est vérifiée avant le rendu.";
  return (
    <fieldset {...stylex.props(styles.settingSection, styles.settingFieldset)} disabled={disabled}>
      <legend {...stylex.props(styles.settingLabel)}>
        {context === "delivery" ? "Dimensions du livrable" : "Dimensions de sortie"}
      </legend>
      {context === "upscale" ? (
        <>
          <div {...stylex.props(styles.segment)}>
            {([2, 4] as const).map((scale) => (
              <Button
                key={scale}
                {...stylex.props(
                  styles.segmentButton,
                  !custom && draft.scale === scale && styles.segmentActive,
                )}
                aria-pressed={!custom && draft.scale === scale}
                onClick={() => onChange({ ...draft, mode: "scale", scale })}
              >
                {scale}×
              </Button>
            ))}
          </div>
          <Button
            {...stylex.props(styles.secondaryAction)}
            aria-expanded={custom}
            aria-controls={custom ? `${id}-custom` : undefined}
            onClick={() => onChange({ ...draft, mode: custom ? "scale" : "dimensions" })}
          >
            <ChevronDown aria-hidden="true" size={16} />
            Dimensions personnalisées
          </Button>
        </>
      ) : null}
      {custom || context === "delivery" ? (
        <div id={`${id}-custom`} {...stylex.props(sizingStyles.fields)}>
          <label {...stylex.props(sizingStyles.label)}>
            Définir la taille par
            <span {...stylex.props(sizingStyles.selectWrap)}>
              <select
                {...stylex.props(
                  sizingStyles.input,
                  context === "delivery" && sizingStyles.deliverySelect,
                )}
                value={draft.mode === "scale" ? `scale-${draft.scale}` : draft.mode}
                name="output-size-mode"
                onChange={(event) => {
                  const value = event.target.value;
                  onChange(
                    value === "scale-2" || value === "scale-4"
                      ? { ...draft, mode: "scale", scale: value === "scale-2" ? 2 : 4 }
                      : { ...draft, mode: value as GeometryDraft["mode"] },
                  );
                }}
              >
                {context === "delivery" ? (
                  <>
                    <option value="scale-2">Deux fois la taille du master (2×)</option>
                    <option value="scale-4">Quatre fois la taille du master (4×)</option>
                  </>
                ) : null}
                <option value="dimensions">Largeur / hauteur</option>
                <option value="long-edge">Bord long</option>
                <option value="megapixels">Mégapixels</option>
                <option value="physical">Taille d’impression</option>
                <option value="restore-1x">
                  {context === "delivery" ? "Taille du master (1×)" : "Dimensions d’origine (1×)"}
                </option>
              </select>
              {context === "delivery" ? (
                <ChevronDown
                  size={16}
                  aria-hidden="true"
                  {...stylex.props(sizingStyles.selectIcon)}
                />
              ) : null}
            </span>
          </label>
          <p id={`${id}-hint`} {...stylex.props(styles.settingHint)}>
            {hint}
          </p>
          {draft.mode === "physical" ? (
            <label {...stylex.props(sizingStyles.label)}>
              Unité d’impression
              <span {...stylex.props(sizingStyles.selectWrap)}>
                <select
                  {...stylex.props(
                    sizingStyles.input,
                    context === "delivery" && sizingStyles.deliverySelect,
                  )}
                  value={draft.physicalUnit}
                  name="output-physical-unit"
                  onChange={(event) =>
                    onChange({
                      ...draft,
                      physicalUnit: event.target.value as GeometryDraft["physicalUnit"],
                    })
                  }
                >
                  <option value="cm">Centimètres</option>
                  <option value="mm">Millimètres</option>
                  <option value="in">Pouces</option>
                </select>
                {context === "delivery" ? (
                  <ChevronDown
                    size={16}
                    aria-hidden="true"
                    {...stylex.props(sizingStyles.selectIcon)}
                  />
                ) : null}
              </span>
            </label>
          ) : null}
          {fields[draft.mode].map(([field, label, integer]) => {
            const error = validate || touched[field] ? errors[field] : null;
            return (
              <div key={field} {...stylex.props(sizingStyles.label)}>
                <label htmlFor={`${id}-${field}`}>{label}</label>
                <input
                  {...stylex.props(sizingStyles.input)}
                  id={`${id}-${field}`}
                  name={`output-${field}`}
                  type="text"
                  inputMode={integer ? "numeric" : "decimal"}
                  autoComplete="off"
                  required={field === "longEdge" || field === "megapixels" || field === "ppi"}
                  value={draft[field]}
                  aria-invalid={Boolean(error)}
                  aria-describedby={`${id}-hint${error ? ` ${id}-${field}-error` : ""}`}
                  onChange={(event) => onChange({ ...draft, [field]: event.target.value })}
                  onBlur={() => setTouched((previous) => ({ ...previous, [field]: true }))}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      onSubmit();
                    }
                  }}
                />
                {error ? (
                  <output id={`${id}-${field}-error`} {...stylex.props(sizingStyles.error)}>
                    {error}
                  </output>
                ) : null}
              </div>
            );
          })}
          {context === "upscale" ? (
            <p {...stylex.props(styles.settingHint)}>
              L’audition d’une zone reste disponible avec les facteurs 2× et 4×.
            </p>
          ) : null}
        </div>
      ) : (
        <p {...stylex.props(styles.settingHint)}>
          {draft.scale === 2
            ? "Deux fois plus large et plus haut."
            : "Quatre fois plus large et plus haut."}
        </p>
      )}
    </fieldset>
  );
}
