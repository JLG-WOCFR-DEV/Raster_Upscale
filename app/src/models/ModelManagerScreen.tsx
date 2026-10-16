import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import {
  AlertTriangle,
  Box,
  CheckCircle2,
  CircleHelp,
  Database,
  Download,
  HardDrive,
  Info,
  PackageCheck,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useMemo, useState } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { isTauriRuntime } from "../tauriRuntime";
import { formatBytes } from "../upscale/format";
import {
  assetStateLabel,
  declaredAssetBytes,
  domainLabel,
  modelStatus,
  visibleModels,
  type ModelCatalogScope,
} from "./catalog";
import { modelStyles as styles } from "./modelStyles";
import { ModelAssetInstallDialog, type ModelAssetInstallTarget } from "./ModelAssetInstallDialog";
import { ModelRemovalDialog, type ModelRemovalTarget } from "./ModelRemovalDialog";
import { ModelVerificationControl } from "./ModelVerificationControl";
import { Seedvr2RuntimePanel } from "./Seedvr2RuntimePanel";
import { useSeedvr2Runtime, type Seedvr2RuntimeControl } from "./useSeedvr2Runtime";
import type {
  ModelAssetSummary,
  ModelCatalogItem,
  ModelCatalogSnapshot,
  ModelLicenseGroups,
  ModelLicenseSummary,
} from "./types";
import { useModelCatalog } from "./useModelCatalog";
import { useModelAssetDownload } from "./useModelAssetDownload";
import { useModelAssetInstall } from "./useModelAssetInstall";
import { useModelRemoval } from "./useModelRemoval";
import { useModelVerification, type ModelVerificationState } from "./useModelVerification";

function statusTone(tone: ReturnType<typeof modelStatus>["tone"]) {
  if (tone === "success") return styles.toneSuccess;
  if (tone === "accent") return styles.toneAccent;
  if (tone === "warning") return styles.toneWarning;
  if (tone === "failure") return styles.toneFailure;
  return undefined;
}

function CatalogSummary({ catalog }: { catalog: ModelCatalogSnapshot }) {
  const appModels = catalog.models.filter((model) => model.appSupported);
  const readyModels = appModels.filter((model) => model.readiness.runtimeReady);
  const stats = [
    ["Moteurs dans l’app", String(appModels.length)],
    ["Prêts sur ce Mac", `${readyModels.length} / ${appModels.length}`],
    ["Cache local", formatBytes(catalog.cacheSizeBytes)],
    ["Espace libre", formatBytes(catalog.freeSpaceBytes)],
  ] as const;

  return (
    <section {...stylex.props(styles.summary)} aria-label="Résumé des modèles locaux">
      {stats.map(([label, value]) => (
        <div {...stylex.props(styles.stat)} key={label}>
          <span {...stylex.props(styles.statLabel)}>{label}</span>
          <strong {...stylex.props(styles.statValue)}>{value}</strong>
        </div>
      ))}
    </section>
  );
}

function CatalogToolbar({
  busy,
  scope,
  search,
  showActivity,
  onRefresh,
  onScopeChange,
  onSearchChange,
}: {
  busy: boolean;
  scope: ModelCatalogScope;
  search: string;
  showActivity: boolean;
  onRefresh: () => void;
  onScopeChange: (scope: ModelCatalogScope) => void;
  onSearchChange: (value: string) => void;
}) {
  return (
    <div {...stylex.props(styles.toolbar)}>
      <div {...stylex.props(styles.toolbarTop)}>
        <fieldset {...stylex.props(styles.scope)}>
          <legend {...stylex.props(styles.visuallyHidden)}>Périmètre du catalogue</legend>
          <Button
            {...stylex.props(styles.scopeButton, scope === "app" && styles.scopeActive)}
            aria-pressed={scope === "app"}
            onClick={() => onScopeChange("app")}
          >
            Dans l’app
          </Button>
          <Button
            {...stylex.props(styles.scopeButton, scope === "lab" && styles.scopeActive)}
            aria-pressed={scope === "lab"}
            onClick={() => onScopeChange("lab")}
          >
            Catalogue Lab
          </Button>
        </fieldset>
        <Button
          {...stylex.props(styles.refresh)}
          aria-busy={busy}
          aria-label="Actualiser l’inventaire local"
          disabled={busy}
          onClick={onRefresh}
          title={busy ? "Lecture du cache local en cours" : "Actualiser l’inventaire local"}
        >
          {busy && showActivity ? (
            <ActivitySpinner size={16} />
          ) : (
            <RefreshCw aria-hidden="true" size={16} />
          )}
        </Button>
      </div>
      <label {...stylex.props(styles.searchWrap)}>
        <Search {...stylex.props(styles.searchIcon)} aria-hidden="true" size={15} />
        <span {...stylex.props(styles.visuallyHidden)}>Rechercher un modèle</span>
        <input
          {...stylex.props(styles.search)}
          onChange={(event) => onSearchChange(event.currentTarget.value)}
          placeholder="Rechercher un modèle…"
          type="search"
          value={search}
        />
      </label>
    </div>
  );
}

function ModelList({
  models,
  selected,
  onSelect,
}: {
  models: ModelCatalogItem[];
  selected: ModelCatalogItem | null;
  onSelect: (id: string) => void;
}) {
  if (models.length === 0) {
    return <p {...stylex.props(styles.emptyList)}>Aucun modèle ne correspond à ce périmètre.</p>;
  }

  return (
    <ul {...stylex.props(styles.list)} aria-label="Modèles disponibles">
      {models.map((model) => {
        const status = modelStatus(model);
        const ready = model.readiness.runtimeReady;
        return (
          <li key={model.id}>
            <Button
              {...stylex.props(styles.row, selected?.id === model.id && styles.rowSelected)}
              aria-pressed={selected?.id === model.id}
              onClick={() => onSelect(model.id)}
            >
              {ready ? (
                <PackageCheck
                  {...stylex.props(styles.rowIcon, styles.rowIconSuccess)}
                  aria-hidden="true"
                  size={17}
                />
              ) : (
                <Box {...stylex.props(styles.rowIcon)} aria-hidden="true" size={17} />
              )}
              <span {...stylex.props(styles.rowCopy)}>
                <span {...stylex.props(styles.rowTitle)}>{model.displayName}</span>
                <span {...stylex.props(styles.rowMeta)}>{model.id}</span>
              </span>
              <span {...stylex.props(styles.rowStatus, statusTone(status.tone))}>
                {status.label}
              </span>
            </Button>
          </li>
        );
      })}
    </ul>
  );
}

function AssetList({
  actionsBusy,
  assets,
  onRequestInstall,
}: {
  actionsBusy: boolean;
  assets: ModelAssetSummary[];
  onRequestInstall: (asset: ModelAssetSummary, trigger: HTMLButtonElement) => void;
}) {
  if (assets.length === 0) {
    return <p {...stylex.props(styles.emptyList)}>Aucun asset déclaré dans ce manifeste.</p>;
  }

  return (
    <ul {...stylex.props(styles.assetList)}>
      {assets.map((asset) => {
        const actionableState = asset.state === "missing" || asset.state === "corrupt";
        const installable =
          asset.required &&
          actionableState &&
          asset.filename !== null &&
          asset.sha256 !== null &&
          asset.licenseStatus === "resolved";
        return (
          <li {...stylex.props(styles.asset)} key={asset.id}>
            <div {...stylex.props(styles.assetHeader)}>
              <div>
                <strong {...stylex.props(styles.assetName)}>{asset.filename ?? asset.id}</strong>
                <span {...stylex.props(styles.assetRole)}>
                  {asset.role} · {asset.required ? "requis" : "optionnel"}
                </span>
              </div>
              <span {...stylex.props(styles.assetStatus)}>{assetStateLabel(asset.state)}</span>
            </div>
            <dl {...stylex.props(styles.assetFacts)}>
              <dt {...stylex.props(styles.assetTerm)}>Taille</dt>
              <dd {...stylex.props(styles.assetValue)}>
                {asset.sizeBytes === null ? "Non déclarée" : formatBytes(asset.sizeBytes)}
              </dd>
              <dt {...stylex.props(styles.assetTerm)}>Sérialisation</dt>
              <dd {...stylex.props(styles.assetValue)}>
                {asset.serialization ?? "Non déclarée"} · confiance {asset.trust}
              </dd>
              <dt {...stylex.props(styles.assetTerm)}>Révision</dt>
              <dd {...stylex.props(styles.assetValue)}>{asset.revision ?? "Non verrouillée"}</dd>
              <dt {...stylex.props(styles.assetTerm)}>Empreinte</dt>
              <dd {...stylex.props(styles.assetValue)}>
                {asset.sha256 ? `SHA-256 ${asset.sha256}` : "Non déclarée"}
              </dd>
            </dl>
            {asset.reason ? <p {...stylex.props(styles.reason)}>{asset.reason}</p> : null}
            {actionableState ? (
              <Button
                {...stylex.props(styles.assetAction)}
                disabled={!installable || actionsBusy}
                onClick={(event) => onRequestInstall(asset, event.currentTarget)}
                title={
                  installable && !actionsBusy
                    ? asset.state === "corrupt"
                      ? "Réparer cet asset par téléchargement reprenable ou depuis un fichier local"
                      : "Télécharger cet asset ou choisir un fichier local, puis vérifier son SHA-256"
                    : actionsBusy
                      ? "Une autre opération locale est en cours"
                      : "Installation bloquée : empreinte, nom de fichier ou licence non résolus"
                }
              >
                <Download aria-hidden="true" size={15} />
                {installable
                  ? asset.state === "corrupt"
                    ? "Réparer…"
                    : "Installer…"
                  : "Installation bloquée"}
              </Button>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

const LICENSE_GROUP_LABELS: Record<keyof ModelLicenseGroups, string> = {
  code: "Code",
  weights: "Poids",
  baseModels: "Modèle de base",
  vae: "VAE",
  tokenizer: "Tokenizer",
  data: "Données",
  other: "Autre",
};

function licensesWithGroup(groups: ModelLicenseGroups) {
  return (
    Object.entries(groups) as Array<[keyof ModelLicenseGroups, ModelLicenseSummary[]]>
  ).flatMap(([group, licenses]) => licenses.map((license) => ({ group, license })));
}

function LicenseList({ groups }: { groups: ModelLicenseGroups }) {
  const licenses = licensesWithGroup(groups);
  if (licenses.length === 0) {
    return <p {...stylex.props(styles.emptyList)}>Aucune licence déclarée.</p>;
  }

  return (
    <ul {...stylex.props(styles.licenseList)}>
      {licenses.map(({ group, license }) => (
        <li {...stylex.props(styles.license)} key={`${group}:${license.id}`}>
          <div>
            <strong {...stylex.props(styles.licenseName)}>{license.license}</strong>
            <span {...stylex.props(styles.licenseMeta)}>
              {LICENSE_GROUP_LABELS[group]} · {license.id}
            </span>
          </div>
          <span {...stylex.props(styles.assetStatus)}>{license.status}</span>
        </li>
      ))}
    </ul>
  );
}

function ModelInspector({
  runtimeControl,
  runtimeExternalBusy,
  catalogBusy,
  installBusy,
  modelActionsBusy,
  model,
  removalBusy,
  verificationState,
  onRequestInstall,
  onRequestRemove,
  onVerify,
}: {
  runtimeControl: Seedvr2RuntimeControl;
  runtimeExternalBusy: boolean;
  catalogBusy: boolean;
  installBusy: boolean;
  modelActionsBusy: boolean;
  model: ModelCatalogItem | null;
  removalBusy: boolean;
  verificationState: ModelVerificationState;
  onRequestInstall: (
    model: ModelCatalogItem,
    asset: ModelAssetSummary,
    trigger: HTMLButtonElement,
  ) => void;
  onRequestRemove: (model: ModelCatalogItem, trigger: HTMLButtonElement) => void;
  onVerify: (modelId: string) => void;
}) {
  if (!model) {
    return (
      <div {...stylex.props(styles.inspector)}>
        <p {...stylex.props(styles.emptyList)}>Sélectionne un modèle pour lire son manifeste.</p>
      </div>
    );
  }

  const status = modelStatus(model);
  const assetBytes = declaredAssetBytes(model);
  const providers = model.runtimeContract.providers
    .map((provider) => `${provider.device} · ${provider.dtypes.join("/")}`)
    .join(", ");
  const licenseState = model.readiness.licenseResolved ? "Résolues" : "Revue requise";
  const hasInstalledAssets = model.readiness.assets.some(
    ({ installedSizeBytes }) => installedSizeBytes !== null,
  );
  return (
    <article {...stylex.props(styles.inspector)} aria-labelledby="model-detail-title">
      <header {...stylex.props(styles.inspectorHeader)}>
        <div>
          <h2 {...stylex.props(styles.title)} id="model-detail-title">
            {model.displayName}
          </h2>
          <p {...stylex.props(styles.modelId)}>{model.id}</p>
        </div>
        <span {...stylex.props(styles.statusBadge, statusTone(status.tone))}>{status.label}</span>
      </header>

      <p {...stylex.props(styles.supportBanner)}>
        {model.appSupported ? (
          <CheckCircle2 {...stylex.props(styles.supportIcon)} aria-hidden="true" size={16} />
        ) : (
          <CircleHelp {...stylex.props(styles.supportIcon)} aria-hidden="true" size={16} />
        )}
        <span>
          {model.appSupported
            ? model.id === "lanczos"
              ? "Inclus dans l’app. Aucun téléchargement de poids."
              : model.readiness.runtimeReady
                ? "Worker prêt sur ce Mac. Un fichier de poids présent n’équivaut pas à un moteur utilisable."
                : `Moteur proposé dans l’app, mais indisponible ici : ${model.runtimeDetail}`
            : "Catalogue Lab uniquement. Ce modèle n’est pas sélectionnable dans l’écran de traitement."}
        </span>
      </p>

      {model.id === "mflux-seedvr2-3b" ? (
        <Seedvr2RuntimePanel
          control={runtimeControl}
          model={model}
          externalBusy={runtimeExternalBusy}
        />
      ) : null}

      <ModelVerificationControl
        catalogBusy={catalogBusy || installBusy}
        model={model}
        onVerify={onVerify}
        state={verificationState}
      />

      <dl {...stylex.props(styles.facts)}>
        <div {...stylex.props(styles.fact)}>
          <dt {...stylex.props(styles.factTerm)}>Runtime</dt>
          <dd {...stylex.props(styles.factValue)}>
            {model.runtimeContract.framework} · {model.runtimeContract.execution}
          </dd>
        </div>
        <div {...stylex.props(styles.fact)}>
          <dt {...stylex.props(styles.factTerm)}>Fournisseurs</dt>
          <dd {...stylex.props(styles.factValue)}>{providers || "Aucun déclaré"}</dd>
        </div>
        <div {...stylex.props(styles.fact)}>
          <dt {...stylex.props(styles.factTerm)}>Assets</dt>
          <dd {...stylex.props(styles.factValue)}>
            {model.readiness.verified
              ? "Vérifiés"
              : model.readiness.installed
                ? "Installés"
                : "Incomplets"}
          </dd>
        </div>
        <div {...stylex.props(styles.fact)}>
          <dt {...stylex.props(styles.factTerm)}>Licences</dt>
          <dd {...stylex.props(styles.factValue)}>{licenseState}</dd>
        </div>
        <div {...stylex.props(styles.fact)}>
          <dt {...stylex.props(styles.factTerm)}>Poids déclarés</dt>
          <dd {...stylex.props(styles.factValue)}>
            {assetBytes === null ? "Taille partielle" : formatBytes(assetBytes)}
          </dd>
        </div>
        <div {...stylex.props(styles.fact)}>
          <dt {...stylex.props(styles.factTerm)}>Conversion / cache</dt>
          <dd {...stylex.props(styles.factValue)}>
            {model.runtimeContract.conversion.mode} · {model.runtimeContract.cache.mode}
          </dd>
        </div>
      </dl>

      <section {...stylex.props(styles.section)}>
        <div {...stylex.props(styles.sectionHeader)}>
          <h3 {...stylex.props(styles.sectionTitle)}>Contrat de traitement</h3>
          <span {...stylex.props(styles.sectionMeta)}>{model.modelContract.family}</span>
        </div>
        <div {...stylex.props(styles.chips)}>
          {model.modelContract.domains.map((domain) => (
            <span {...stylex.props(styles.chip)} key={domain}>
              {domainLabel(domain)}
            </span>
          ))}
          {model.modelContract.nativeScales.map((scale) => (
            <span {...stylex.props(styles.chip)} key={scale}>
              ×{scale}
            </span>
          ))}
          {model.modelContract.channels.input.map((channel) => (
            <span {...stylex.props(styles.chip)} key={channel}>
              {channel.toUpperCase()}
            </span>
          ))}
        </div>
      </section>

      <section {...stylex.props(styles.section)}>
        <div {...stylex.props(styles.sectionHeader)}>
          <h3 {...stylex.props(styles.sectionTitle)}>Assets</h3>
          <span {...stylex.props(styles.sectionMeta)}>
            {model.readiness.assets.length} déclaré(s)
          </span>
        </div>
        <AssetList
          actionsBusy={catalogBusy || modelActionsBusy}
          assets={model.readiness.assets}
          onRequestInstall={(asset, trigger) => onRequestInstall(model, asset, trigger)}
        />
        {hasInstalledAssets ? (
          <div {...stylex.props(styles.cacheActions)}>
            <Button
              {...stylex.props(styles.removeAction)}
              disabled={catalogBusy || modelActionsBusy}
              onClick={(event) => onRequestRemove(model, event.currentTarget)}
              title={
                catalogBusy || modelActionsBusy
                  ? "Une autre opération locale est en cours"
                  : "Retirer tous les assets locaux de ce modèle après confirmation"
              }
            >
              {removalBusy ? (
                <ActivitySpinner size={15} />
              ) : (
                <Trash2 aria-hidden="true" size={15} />
              )}
              Retirer les assets locaux…
            </Button>
          </div>
        ) : null}
      </section>

      <section {...stylex.props(styles.section)}>
        <div {...stylex.props(styles.sectionHeader)}>
          <h3 {...stylex.props(styles.sectionTitle)}>Licences</h3>
          <span {...stylex.props(styles.sectionMeta)}>{licenseState}</span>
        </div>
        <LicenseList groups={model.readiness.licenses} />
      </section>

      <p {...stylex.props(styles.footerNote)}>
        <Info aria-hidden="true" size={16} />
        <span>
          Le réseau n’est utilisé qu’après une action explicite pour acquérir un asset épinglé. Le
          traitement des images reste local, chaque poids est vérifié avant publication et toute
          suppression demande une confirmation distincte.
        </span>
      </p>
    </article>
  );
}

function UnavailableState() {
  return (
    <section {...stylex.props(styles.loading)} aria-live="polite">
      <div {...stylex.props(styles.loadingInner)}>
        <HardDrive aria-hidden="true" size={24} />
        <strong>Inventaire disponible dans l’app macOS</strong>
        <span>Le navigateur ne peut pas lire le cache local de modèles.</span>
      </div>
    </section>
  );
}

export function ModelManagerScreen() {
  const tauri = isTauriRuntime();
  const { refresh, state } = useModelCatalog(tauri);
  const runtimeControl = useSeedvr2Runtime(tauri, refresh);
  const verification = useModelVerification(refresh);
  const installation = useModelAssetInstall(refresh);
  const download = useModelAssetDownload(refresh);
  const removal = useModelRemoval(refresh);
  const [scope, setScope] = useState<ModelCatalogScope>("app");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [installTarget, setInstallTarget] = useState<ModelAssetInstallTarget | null>(null);
  const [removalTarget, setRemovalTarget] = useState<ModelRemovalTarget | null>(null);
  const catalog = state.status === "ready" ? state.catalog : state.previous;
  const busy = state.status === "loading";
  const showActivity = state.status === "loading" && state.showActivity;
  const installBusy = installation.state.status === "working";
  const downloadBusy = download.state.status === "downloading";
  const removalBusy = removal.state.status === "removing";
  const runtimeExternalBusy =
    verification.state.status === "verifying" || installBusy || downloadBusy || removalBusy;
  const runtimeBusy = runtimeControl.working !== null || runtimeControl.reading;
  const modelActionsBusy = runtimeExternalBusy || runtimeBusy;
  const models = useMemo(
    () => visibleModels(catalog?.models ?? [], scope, search),
    [catalog?.models, scope, search],
  );
  const selected = models.find((model) => model.id === selectedId) ?? models[0] ?? null;

  if (!tauri) return <UnavailableState />;
  if (!catalog && state.status === "loading") {
    return (
      <section {...stylex.props(styles.loading)} aria-busy="true" aria-live="polite">
        <div {...stylex.props(styles.loadingInner)}>
          {showActivity ? <ActivitySpinner size={22} /> : <Database aria-hidden="true" size={22} />}
          <span>Lecture des manifestes et du cache local…</span>
        </div>
      </section>
    );
  }
  if (!catalog && state.status === "failed") {
    return (
      <section {...stylex.props(styles.screen)} aria-live="polite">
        <p {...stylex.props(styles.error)}>
          <AlertTriangle aria-hidden="true" size={17} />
          <span>{state.message}</span>
          <Button {...stylex.props(styles.retry)} onClick={() => void refresh()}>
            <RefreshCw aria-hidden="true" size={15} />
            Réessayer
          </Button>
        </p>
      </section>
    );
  }
  if (!catalog) return null;

  return (
    <>
      <main {...stylex.props(styles.screen)}>
        <div {...stylex.props(styles.localNotice)}>
          <span {...stylex.props(styles.localLead)}>
            <ShieldCheck {...stylex.props(styles.localIcon)} aria-hidden="true" size={16} />
            Inventaire du cache et des manifestes sur ce Mac.
          </span>
          <span {...stylex.props(styles.localMeta)}>
            Traitement d’image local · réseau uniquement sur demande pour les poids ou le runtime
          </span>
        </div>

        {state.status === "failed" ? (
          <p {...stylex.props(styles.error)} role="alert">
            <AlertTriangle aria-hidden="true" size={17} />
            <span>{state.message} L’inventaire précédent reste affiché.</span>
            <Button {...stylex.props(styles.retry)} onClick={() => void refresh()}>
              <RefreshCw aria-hidden="true" size={15} />
              Réessayer
            </Button>
          </p>
        ) : (
          <CatalogSummary catalog={catalog} />
        )}

        <section {...stylex.props(styles.workspace)} aria-busy={busy}>
          <div {...stylex.props(styles.listPane)}>
            <CatalogToolbar
              busy={busy}
              onRefresh={() => void refresh()}
              onScopeChange={setScope}
              onSearchChange={setSearch}
              scope={scope}
              search={search}
              showActivity={showActivity}
            />
            <ModelList models={models} onSelect={setSelectedId} selected={selected} />
          </div>
          <ModelInspector
            runtimeControl={runtimeControl}
            runtimeExternalBusy={runtimeExternalBusy || busy}
            catalogBusy={busy}
            installBusy={installBusy || downloadBusy || runtimeBusy}
            model={selected}
            modelActionsBusy={modelActionsBusy}
            onRequestInstall={(model, asset, trigger) =>
              setInstallTarget({ model, asset, trigger })
            }
            onRequestRemove={(model, trigger) => setRemovalTarget({ model, trigger })}
            onVerify={(modelId) => void verification.verify(modelId)}
            removalBusy={removalBusy}
            verificationState={verification.state}
          />
        </section>
      </main>
      {installTarget ? (
        <ModelAssetInstallDialog
          key={`${installTarget.model.id}:${installTarget.asset.id}`}
          downloadState={download.state}
          installState={installation.state}
          onCancelDownload={() => void download.cancel()}
          onClose={() => setInstallTarget(null)}
          onDownload={(request) => void download.download(request)}
          onInstall={(request) => void installation.install(request)}
          target={installTarget}
        />
      ) : null}
      {removalTarget ? (
        <ModelRemovalDialog
          key={removalTarget.model.id}
          onClose={() => setRemovalTarget(null)}
          onRemove={(modelId) => void removal.remove(modelId)}
          state={removal.state}
          target={removalTarget}
        />
      ) : null}
    </>
  );
}
