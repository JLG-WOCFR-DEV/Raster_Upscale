import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { useId, useState } from "react";
import { tokens } from "../tokens.stylex";
import {
  DELIVERY_PRESETS_KEY,
  nameTemplateError,
  parseDeliveryPresets,
  storeDeliveryPresets,
  type DeliveryPreset,
  type DeliverySettings,
} from "./deliveryPresets";
import { upscaleStyles as styles } from "./upscaleStyles";

const fields = stylex.create({
  group: { display: "grid", gap: "12px", marginTop: "12px", minWidth: 0 },
  label: { display: "grid", gap: "4px", color: tokens.textSecondary, fontSize: "12px" },
  input: {
    width: "100%",
    minWidth: 0,
    boxSizing: "border-box",
    minHeight: "44px",
    padding: "8px 12px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "6px",
    backgroundColor: tokens.sunken,
    color: tokens.textPrimary,
    fontFamily: tokens.fontBody,
    fontSize: "16px",
    ":focus-visible": { outline: `2px solid ${tokens.focus}`, outlineOffset: "2px" },
    ":disabled": { opacity: 0.6, cursor: "not-allowed" },
  },
  error: { color: tokens.failure, fontSize: "12px", margin: 0 },
});

function readRegistry() {
  try {
    const raw = localStorage.getItem(DELIVERY_PRESETS_KEY);
    return { raw, presets: parseDeliveryPresets(raw), error: null as string | null };
  } catch (reason) {
    return { raw: null, presets: [] as DeliveryPreset[], error: String(reason) };
  }
}

export function DeliveryOptions({
  settings,
  disabled,
  nameTemplate,
  onNameTemplate,
  onApply,
  onVerify,
}: {
  settings: DeliverySettings | null;
  disabled: boolean;
  nameTemplate: string | null;
  onNameTemplate: (template: string | null) => void;
  onApply: (settings: DeliverySettings) => void;
  onVerify: () => void;
}) {
  const id = useId();
  const [registry, setRegistry] = useState(readRegistry);
  const [selected, setSelected] = useState("");
  const [name, setName] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [touched, setTouched] = useState(false);
  const [removed, setRemoved] = useState<DeliveryPreset | null>(null);
  const templateError = touched ? nameTemplateError(nameTemplate) : null;
  const current = registry.presets.find((preset) => preset.id === selected);
  const write = (presets: DeliveryPreset[], message: string) => {
    try {
      const raw = storeDeliveryPresets(localStorage, registry.raw, presets);
      setRegistry({ raw, presets, error: null });
      setError(null);
      setNotice(message);
      return true;
    } catch (reason) {
      setError(String(reason));
      return false;
    }
  };
  const save = (replace: boolean) => {
    setTouched(true);
    if (!settings || nameTemplateError(nameTemplate)) {
      setError("Vérifie les dimensions et la règle de nommage avant d’enregistrer.");
      return;
    }
    if (!name.trim()) {
      setError("Donne un nom au preset.");
      return;
    }
    if (replace && !current) return;
    const preset: DeliveryPreset = {
      ...settings,
      name: name.trim(),
      id: replace ? current!.id : crypto.randomUUID(),
    };
    const next = replace
      ? registry.presets.map((item) => (item.id === preset.id ? preset : item))
      : [...registry.presets, preset];
    if (write(next, `Preset « ${preset.name} » enregistré sur cet appareil.`))
      setSelected(preset.id);
  };

  return (
    <details {...stylex.props(styles.settingSection)}>
      <summary {...stylex.props(styles.advancedSummary)}>Nommage et presets de livraison</summary>
      <fieldset {...stylex.props(styles.settingFieldset, fields.group)} disabled={disabled}>
        <legend {...stylex.props(styles.visuallyHidden)}>Nommage et presets de livraison</legend>
        <label {...stylex.props(fields.label)} htmlFor={`${id}-naming`}>
          Nommage du fichier
          <select
            id={`${id}-naming`}
            {...stylex.props(fields.input)}
            value={nameTemplate === null ? "auto" : "custom"}
            onChange={(event) => {
              onNameTemplate(event.target.value === "auto" ? null : "{name}-{width}x{height}");
              setTouched(false);
            }}
          >
            <option value="auto">Automatique</option>
            <option value="custom">Personnalisé</option>
          </select>
        </label>
        {nameTemplate !== null ? (
          <>
            <p id={`${id}-hint`} {...stylex.props(styles.settingHint)}>
              {
                "{name} : original · {width} / {height} : pixels livrés · {index} : numéro à 4 chiffres. L’extension est ajoutée automatiquement."
              }
            </p>
            <label {...stylex.props(fields.label)} htmlFor={`${id}-template`}>
              Règle de nommage
              <input
                id={`${id}-template`}
                {...stylex.props(fields.input)}
                value={nameTemplate}
                required
                aria-invalid={!!templateError}
                aria-describedby={`${id}-hint${templateError ? ` ${id}-template-error` : ""}`}
                onChange={(event) => onNameTemplate(event.target.value)}
                onBlur={() => setTouched(true)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    setTouched(true);
                    onVerify();
                  }
                }}
              />
            </label>
            {templateError ? (
              <p id={`${id}-template-error`} {...stylex.props(fields.error)} role="alert">
                {templateError}
              </p>
            ) : null}
          </>
        ) : null}
        <p {...stylex.props(styles.settingHint)}>
          Un preset conserve dimensions, format, dossier et nommage. Le moteur et l’image ne
          changent pas.
        </p>
        <label {...stylex.props(fields.label)} htmlFor={`${id}-presets`}>
          Preset enregistré
          <select
            id={`${id}-presets`}
            {...stylex.props(fields.input)}
            value={selected}
            onChange={(event) => {
              const preset = registry.presets.find((item) => item.id === event.target.value);
              setSelected(preset?.id ?? "");
              setName(preset?.name ?? "");
              setError(null);
            }}
          >
            <option value="">
              {registry.presets.length ? "Choisir un preset" : "Aucun preset enregistré"}
            </option>
            {registry.presets.map((preset) => (
              <option key={preset.id} value={preset.id}>
                {preset.name}
              </option>
            ))}
          </select>
        </label>
        {current ? (
          <Button
            {...stylex.props(styles.secondaryAction)}
            onClick={() => {
              onApply(current);
              setNotice(
                `Preset « ${current.name} » appliqué. Vérifie la sortie avant de créer le fichier.`,
              );
            }}
          >
            Appliquer le preset
          </Button>
        ) : null}
        <label {...stylex.props(fields.label)} htmlFor={`${id}-name`}>
          Nom du preset
          <input
            id={`${id}-name`}
            {...stylex.props(fields.input)}
            value={name}
            maxLength={64}
            aria-required="true"
            aria-invalid={error === "Donne un nom au preset."}
            aria-describedby={error ? `${id}-save-error` : undefined}
            onChange={(event) => setName(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                save(false);
              }
            }}
          />
        </label>
        <Button
          {...stylex.props(styles.secondaryAction)}
          disabled={!!registry.error}
          onClick={() => save(false)}
        >
          Enregistrer un nouveau preset
        </Button>
        {current ? (
          <>
            <Button {...stylex.props(styles.secondaryAction)} onClick={() => save(true)}>
              Remplacer « {current.name} »
            </Button>
            <Button
              {...stylex.props(styles.secondaryAction)}
              onClick={() => {
                if (
                  write(
                    registry.presets.filter((item) => item.id !== current.id),
                    "Preset supprimé. Aucun fichier image n’a été supprimé.",
                  )
                ) {
                  setRemoved(current);
                  setSelected("");
                }
              }}
            >
              Supprimer le preset
            </Button>
          </>
        ) : null}
        {removed ? (
          <Button
            {...stylex.props(styles.secondaryAction)}
            onClick={() => {
              if (write([...registry.presets, removed], "Suppression du preset annulée."))
                setRemoved(null);
            }}
          >
            Annuler la suppression
          </Button>
        ) : null}
        {error || registry.error ? (
          <>
            <p id={`${id}-save-error`} {...stylex.props(fields.error)} role="alert">
              {error ?? registry.error}
            </p>
            <Button
              {...stylex.props(styles.secondaryAction)}
              onClick={() => {
                setRegistry(readRegistry());
                setError(null);
                setSelected("");
              }}
            >
              Recharger les presets
            </Button>
          </>
        ) : null}
        <output {...stylex.props(styles.settingHint)}>{notice}</output>
      </fieldset>
    </details>
  );
}
