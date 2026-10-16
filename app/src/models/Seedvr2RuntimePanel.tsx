import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { useState } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { tokens } from "../tokens.stylex";
import { formatBytes } from "../upscale/format";
import { modelStyles } from "./modelStyles";
import { runtimeStateLabel, type Seedvr2Plan } from "./seedvr2Runtime";
import type { ModelCatalogItem } from "./types";
import type { Seedvr2RuntimeControl } from "./useSeedvr2Runtime";

const styles = stylex.create({
  panel: {
    display: "grid",
    gap: "16px",
    padding: "16px",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "10px",
    backgroundColor: tokens.sunken,
    fontSize: "13px",
    lineHeight: 1.5,
  },
  heading: { margin: 0, fontSize: "18px", lineHeight: 1.3 },
  copy: { margin: 0, color: tokens.textSecondary },
  facts: { display: "grid", gap: "8px", margin: 0 },
  term: { fontWeight: 650 },
  value: { margin: "4px 0 0", color: tokens.textSecondary, overflowWrap: "anywhere" },
  actions: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "12px" },
  action: { minHeight: "44px", fontSize: "13px" },
  field: {
    display: "flex",
    alignItems: "center",
    gap: "12px",
    minHeight: "44px",
    cursor: "pointer",
  },
  check: {
    width: "18px",
    height: "18px",
    flexShrink: 0,
    accentColor: tokens.accent,
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "3px" },
  },
  disclosure: {
    minHeight: "44px",
    padding: "10px 0",
    cursor: "pointer",
    overflowWrap: "anywhere",
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "2px" },
  },
  license: {
    width: "100%",
    boxSizing: "border-box",
    color: tokens.textPrimary,
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    margin: "8px 0",
    padding: "12px",
    maxHeight: "320px",
    overflow: "auto",
    whiteSpace: "pre-wrap",
    overflowWrap: "anywhere",
    fontFamily: tokens.fontData,
    fontSize: "12px",
    backgroundColor: tokens.raised,
    borderRadius: "6px",
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "2px" },
  },
  hash: { fontFamily: tokens.fontData, fontSize: "12px", overflowWrap: "anywhere" },
  group: { margin: 0, padding: 0, borderWidth: 0, minWidth: 0 },
});

function RuntimeLicenses({
  plan,
  disabled,
  onInstall,
}: {
  plan: Seedvr2Plan;
  disabled: boolean;
  onInstall: (hash: string) => void;
}) {
  const [accepted, setAccepted] = useState(false);
  const fingerprint = plan.license_set_sha256;
  if (!plan.prepared || !fingerprint || plan.required_free_bytes === null) return null;
  return (
    <div>
      <h4 {...stylex.props(styles.heading)}>2. Lire les licences puis installer</h4>
      <p {...stylex.props(styles.copy)}>
        {plan.notices.length} composants : Python autonome, dépendances MLX/MFLUX et cœur de l’app.
        Les poids ont leur propre licence.
      </p>
      <details>
        <summary {...stylex.props(styles.disclosure)}>
          Consulter toutes les notices du runtime
        </summary>
        {plan.notices.map((notice) => (
          <details key={notice.artifact}>
            <summary {...stylex.props(styles.disclosure)}>
              {notice.artifact} · {notice.documents.length} notices
            </summary>
            {notice.documents.map((document, index) => (
              <details key={`${document.path}:${index}`}>
                <summary {...stylex.props(styles.disclosure)}>{document.path}</summary>
                <textarea
                  {...stylex.props(styles.license)}
                  aria-label={`Notice ${document.path}`}
                  readOnly
                  rows={12}
                  value={document.text}
                />
              </details>
            ))}
          </details>
        ))}
      </details>
      <p {...stylex.props(styles.hash)}>Dossier présenté · SHA-256 {fingerprint}</p>
      <p {...stylex.props(styles.copy)}>
        Espace nécessaire à l’installation : {formatBytes(plan.required_free_bytes)}. Les archives
        vérifiées restent disponibles pour une reprise.
      </p>
      <label {...stylex.props(styles.field)}>
        <input
          {...stylex.props(styles.check)}
          type="checkbox"
          checked={accepted}
          disabled={disabled}
          onChange={(event) => setAccepted(event.currentTarget.checked)}
        />
        J’accepte les licences du dossier présenté pour installer ce runtime local.
      </label>
      <Button
        {...stylex.props(modelStyles.assetAction, styles.action)}
        disabled={disabled || !accepted}
        onClick={() => onInstall(fingerprint)}
      >
        Installer le runtime accepté
      </Button>
    </div>
  );
}

function RuntimeRemoval({
  disabled,
  onRemove,
}: {
  disabled: boolean;
  onRemove: (downloads: boolean) => void;
}) {
  const [confirmed, setConfirmed] = useState(false);
  const [downloads, setDownloads] = useState(false);
  return (
    <details>
      <summary {...stylex.props(styles.disclosure)}>Retirer le runtime géré…</summary>
      <p {...stylex.props(styles.copy)}>
        Retire uniquement les installations gérées de SeedVR2. Les poids, les résultats et les
        interpréteurs externes sont conservés. Une inférence en cours interdit ce retrait.
      </p>
      <fieldset {...stylex.props(styles.group)} disabled={disabled}>
        <legend>Confirmer le retrait local</legend>
        <label {...stylex.props(styles.field)}>
          <input
            {...stylex.props(styles.check)}
            type="checkbox"
            checked={downloads}
            onChange={(event) => setDownloads(event.currentTarget.checked)}
          />
          Retirer aussi les archives téléchargées du runtime
        </label>
        <label {...stylex.props(styles.field)}>
          <input
            {...stylex.props(styles.check)}
            type="checkbox"
            checked={confirmed}
            onChange={(event) => setConfirmed(event.currentTarget.checked)}
          />
          Je confirme le retrait du runtime géré uniquement.
        </label>
        <Button
          {...stylex.props(modelStyles.removeAction, styles.action)}
          disabled={disabled || !confirmed}
          onClick={() => onRemove(downloads)}
        >
          Confirmer le retrait du runtime
        </Button>
      </fieldset>
    </details>
  );
}

function RuntimeProgress({ control }: { control: Seedvr2RuntimeControl }) {
  if (!control.working) return null;
  const progress = control.progress;
  const labels: Record<string, string> = {
    prepare: "Préparation des archives",
    install: "Installation du runtime",
    remove: "Retrait du runtime",
  };
  const phases: Record<string, string> = {
    download: "téléchargement",
    extract: "extraction",
    install: "installation",
    verify: "vérification",
  };
  return (
    <div aria-busy="true">
      <p {...stylex.props(styles.actions)}>
        <ActivitySpinner size={18} />
        <output aria-live="polite">{labels[control.working]}</output>
      </p>
      <p>
        <output aria-live="polite">{progress?.message ?? "Attente du service local…"}</output>
      </p>
      {progress?.current != null && progress.total != null ? (
        <p>
          {progress.phase === "download"
            ? `Fichier courant : ${formatBytes(progress.current)} / ${formatBytes(progress.total)}`
            : `Étape ${phases[progress.phase ?? ""] ?? "locale"} : ${progress.current} / ${progress.total}`}
        </p>
      ) : null}
      <p {...stylex.props(styles.copy)}>
        La progression décrit l’étape courante. L’activation reste à confirmer par la réponse finale
        et la relecture du statut.
      </p>
      {control.working !== "remove" ? (
        <Button
          {...stylex.props(modelStyles.assetAction, styles.action)}
          disabled={control.cancelling}
          onClick={() => void control.cancel()}
        >
          {control.cancelling ? "Annulation demandée…" : "Annuler l’opération runtime"}
        </Button>
      ) : null}
    </div>
  );
}

function RuntimeFacts({
  control,
  model,
}: {
  control: Seedvr2RuntimeControl;
  model: ModelCatalogItem;
}) {
  const status = control.overview?.status;
  const plan = control.overview?.plan;
  const source = status?.selection.source;
  const origins = {
    managed: "Runtime géré",
    environment: "Interpréteur externe explicite",
    development: "Environnement de développement",
  };
  return (
    <dl {...stylex.props(styles.facts)}>
      <div>
        <dt {...stylex.props(styles.term)}>Hôte</dt>
        <dd {...stylex.props(styles.value)}>
          {plan
            ? "Compatible avec ce verrou : macOS 14 ou plus récent, Apple Silicon natif."
            : "Compatibilité non confirmée. macOS 14 arm64 natif requis ; Intel et Rosetta refusés."}
        </dd>
      </div>
      <div>
        <dt {...stylex.props(styles.term)}>Runtime géré</dt>
        <dd {...stylex.props(styles.value)}>
          {status
            ? status.managed.runtime_ready
              ? "Installé, intégrité vérifiée."
              : `Non prêt · ${runtimeStateLabel(status.managed.state)}`
            : "État non lu."}
        </dd>
      </div>
      <div>
        <dt {...stylex.props(styles.term)}>Interpréteur sélectionné</dt>
        <dd {...stylex.props(styles.value)}>
          {source ? origins[source] : "Aucune sélection valide"}
          {status?.selection.error ? ` · ${status.selection.error}` : ""}
        </dd>
      </div>
      <div>
        <dt {...stylex.props(styles.term)}>Poids SeedVR2</dt>
        <dd {...stylex.props(styles.value)}>
          {model.readiness.verified
            ? "Vérifiés dans le catalogue local."
            : "Manquants ou non vérifiés. Utilise les actions des poids ci-dessous et leur licence distincte."}
        </dd>
      </div>
      <div>
        <dt {...stylex.props(styles.term)}>Moteur / Metal</dt>
        <dd {...stylex.props(styles.value)}>
          {model.runtimeDetail} L’installation du runtime seule n’autorise aucune création ; une
          sonde fraîche et les poids vérifiés restent requis.
        </dd>
      </div>
    </dl>
  );
}

export function Seedvr2RuntimePanel({
  control,
  model,
  externalBusy,
}: {
  control: Seedvr2RuntimeControl;
  model: ModelCatalogItem;
  externalBusy: boolean;
}) {
  const plan = control.overview?.plan;
  const status = control.overview?.status;
  const disabled = externalBusy || control.reading || control.working !== null;
  return (
    <section {...stylex.props(styles.panel)} aria-label="Installation du runtime SeedVR2">
      <h3 {...stylex.props(styles.heading)}>Installer Créatif IA sur ce Mac</h3>
      <p {...stylex.props(styles.copy)}>
        Prépare le runtime local, puis accepte ses licences pour l’installer. Aucun poids ni
        traitement d’image n’est lancé par ce parcours.
      </p>
      <RuntimeFacts control={control} model={model} />
      {control.reading ? (
        <p>
          <output>Vérification locale du runtime et des archives…</output>
        </p>
      ) : null}
      {control.overview?.statusError ? (
        <p role="alert">Statut non confirmé : {control.overview.statusError}</p>
      ) : null}
      {control.overview?.planError ? (
        <p role="alert">Préparation indisponible : {control.overview.planError}</p>
      ) : null}
      {status?.managed.last_operation ? (
        <p {...stylex.props(styles.copy)}>
          Dernière tentative : {runtimeStateLabel(status.managed.last_operation.state)}
          {status.managed.last_operation.error ? ` · ${status.managed.last_operation.error}` : ""}.
          Cet état ne remplace pas celui de l’installation active.
        </p>
      ) : null}
      {control.error ? <p role="alert">{control.error}</p> : null}
      {control.message ? (
        <p>
          <output>{control.message}</output>
        </p>
      ) : null}
      <RuntimeProgress control={control} />
      <div {...stylex.props(styles.actions)}>
        <Button
          {...stylex.props(modelStyles.assetAction, styles.action)}
          disabled={disabled}
          onClick={() => void control.refresh()}
        >
          Relire l’état du runtime
        </Button>
        {plan && !plan.prepared ? (
          <Button
            {...stylex.props(modelStyles.assetAction, styles.action)}
            disabled={disabled}
            onClick={() => void control.run("prepare")}
          >
            Préparer ou reprendre les archives · jusqu’à {formatBytes(plan.download_bytes)}
          </Button>
        ) : null}
      </div>
      {plan && !plan.prepared ? (
        <p {...stylex.props(styles.copy)}>
          1. Cette préparation télécharge et vérifie les archives. Elle n’accepte aucune licence et
          n’exécute pas le nouveau Python. La taille indiquée est un majorant avant reprise, sans
          estimation de durée.
        </p>
      ) : null}
      {plan?.prepared ? (
        <RuntimeLicenses
          key={`${control.revision}:${plan.license_set_sha256}`}
          plan={plan}
          disabled={disabled}
          onInstall={(hash) => void control.run("install", hash)}
        />
      ) : null}
      <p {...stylex.props(styles.copy)}>
        Après interruption, les fichiers partiels se reprennent après contrôle. Une installation
        inactive est recréée depuis les archives vérifiées. Relis l’état avant toute nouvelle
        tentative.
      </p>
      <RuntimeRemoval
        key={control.revision}
        disabled={disabled}
        onRemove={(downloads) => void control.run("remove", downloads)}
      />
    </section>
  );
}
