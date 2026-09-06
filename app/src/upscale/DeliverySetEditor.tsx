import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { ChevronDown, Plus, X } from "lucide-react";
import { useId, useState } from "react";
import { OutputGeometryControls } from "./OutputGeometryControls";
import { newDeliveryTarget, targetErrors, type DeliveryTargetDraft } from "./deliverySets";
import { deliverySetStyles as styles } from "./deliverySetStyles";
import { upscaleStyles } from "./upscaleStyles";
import type { OutputFormat } from "./types";

function TargetFields({
  target,
  onChange,
  validate,
  onSubmit,
}: {
  target: DeliveryTargetDraft;
  onChange: (target: DeliveryTargetDraft) => void;
  validate: boolean;
  onSubmit: () => void;
}) {
  const id = useId();
  const [touched, setTouched] = useState({ name: false, quality: false });
  const errors = targetErrors(target);
  const nameError = (validate || touched.name) && errors.nameTemplate;
  const qualityError = (validate || touched.quality) && errors.quality;
  return (
    <div {...stylex.props(styles.editor)}>
      <label {...stylex.props(styles.label)}>
        Format du livrable
        <span {...stylex.props(styles.selectWrap)}>
          <select
            {...stylex.props(styles.input, styles.select)}
            value={target.format}
            onChange={(event) =>
              onChange({ ...target, format: event.target.value as OutputFormat })
            }
          >
            <option value="png">PNG — sans perte</option>
            {target.bitDepth === 16 ? null : <option value="jpeg">JPEG</option>}
            {target.bitDepth === 16 ? null : <option value="webp">WebP</option>}
            <option value="tiff">TIFF — sans perte</option>
          </select>
          <ChevronDown aria-hidden="true" size={16} {...stylex.props(styles.selectIcon)} />
        </span>
      </label>
      {["jpeg", "webp"].includes(target.format) ? (
        <label {...stylex.props(styles.label)}>
          Qualité (1 à 100)
          <input
            {...stylex.props(styles.input)}
            value={target.quality}
            inputMode="numeric"
            autoComplete="off"
            aria-invalid={!!qualityError}
            aria-describedby={qualityError ? `${id}-quality` : undefined}
            onChange={(event) => onChange({ ...target, quality: event.target.value })}
            onBlur={() => setTouched((old) => ({ ...old, quality: true }))}
          />
          {qualityError ? (
            <span id={`${id}-quality`} {...stylex.props(styles.error)}>
              {qualityError}
            </span>
          ) : null}
        </label>
      ) : null}
      {errors.format ? <p {...stylex.props(styles.error)}>{errors.format}</p> : null}
      <OutputGeometryControls
        context="delivery"
        draft={target.geometry}
        disabled={false}
        validate={validate}
        onChange={(geometry) => onChange({ ...target, geometry })}
        onSubmit={onSubmit}
      />
      <label {...stylex.props(styles.label)}>
        Modèle de nom
        <input
          {...stylex.props(styles.input)}
          value={target.nameTemplate}
          autoComplete="off"
          spellCheck={false}
          aria-invalid={!!nameError}
          aria-describedby={`${id}-help${nameError ? ` ${id}-name` : ""}`}
          onChange={(event) => onChange({ ...target, nameTemplate: event.target.value })}
          onBlur={() => setTouched((old) => ({ ...old, name: true }))}
        />
      </label>
      <p id={`${id}-help`} {...stylex.props(styles.hint)}>
        {
          "{name} : image · {width}/{height} : pixels · {index} : numéro. L’extension est ajoutée automatiquement."
        }
      </p>
      {nameError ? (
        <p id={`${id}-name`} {...stylex.props(styles.error)}>
          {nameError}
        </p>
      ) : null}
    </div>
  );
}

export function DeliverySetEditor({
  targets,
  onChange,
  expanded,
  setExpanded,
  validate,
  onSubmit,
}: {
  targets: DeliveryTargetDraft[];
  onChange: (targets: DeliveryTargetDraft[]) => void;
  expanded: string;
  setExpanded: (id: string) => void;
  validate: boolean;
  onSubmit: () => void;
}) {
  const id = useId();
  return (
    <>
      <ol {...stylex.props(styles.list)} aria-label="Livrables à préparer">
        {targets.map((target, index) => (
          <li key={target.id} {...stylex.props(styles.row)}>
            <div {...stylex.props(styles.rowHeader)}>
              <button
                type="button"
                {...stylex.props(styles.rowToggle)}
                aria-expanded={expanded === target.id}
                aria-controls={`${id}-${target.id}`}
                onClick={() => setExpanded(expanded === target.id ? "" : target.id)}
              >
                <span>
                  Livrable {index + 1} · {target.format.toUpperCase()}
                </span>
                <ChevronDown size={16} aria-hidden="true" />
              </button>
              <Button
                {...stylex.props(upscaleStyles.secondaryAction, styles.secondary)}
                disabled={targets.length === 1}
                aria-label={`Retirer le livrable ${index + 1}`}
                onClick={() => {
                  onChange(targets.filter((item) => item.id !== target.id));
                  setExpanded(targets[index === 0 ? 1 : index - 1].id);
                }}
              >
                <X size={16} aria-hidden="true" />
              </Button>
            </div>
            <div id={`${id}-${target.id}`} hidden={expanded !== target.id}>
              <TargetFields
                target={target}
                validate={validate}
                onSubmit={onSubmit}
                onChange={(next) =>
                  onChange(targets.map((item) => (item.id === next.id ? next : item)))
                }
              />
            </div>
          </li>
        ))}
      </ol>
      <Button
        {...stylex.props(upscaleStyles.secondaryAction, styles.secondary)}
        disabled={targets.length === 8}
        onClick={() => {
          const target = newDeliveryTarget(targets[0]?.bitDepth ?? 8);
          onChange([...targets, target]);
          setExpanded(target.id);
        }}
      >
        <Plus aria-hidden="true" size={16} />
        Ajouter un livrable ({targets.length}/8)
      </Button>
    </>
  );
}
