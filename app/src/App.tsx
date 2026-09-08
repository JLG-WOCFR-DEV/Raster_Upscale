import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import {
  AlertTriangle,
  Archive,
  ArrowUpRight,
  Boxes,
  CheckCircle2,
  CircleHelp,
  Columns3,
  FileImage,
  FolderOpen,
  History,
  ImageIcon,
  ImageUp,
  LibraryBig,
  ListTodo,
  ListChecks,
  Moon,
  RefreshCw,
  Search,
  Sun,
} from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ActivitySpinner } from "./ActivitySpinner";
import { FirstRunGuide } from "./FirstRunGuide";
import { collectMetricRows } from "./evidence/contracts";
import {
  chooseEvidenceRoot,
  fixtureArtifactUrl,
  isTauriRuntime,
  loadFixtureIndex,
  readArtifactBlob,
  readEvidenceDetail,
  readFixtureDetail,
  tauriFileSystem,
} from "./evidence/io";
import { HistoryReplayActions } from "./evidence/HistoryReplayActions";
import { LibraryDeliveryInspector } from "./evidence/LibraryDeliveryInspector";
import { deliveryReference } from "./evidence/libraryDeliveries";
import {
  type HistoryHandoff,
  type HistoryReplayAction,
  type HistoryReplayState,
} from "./evidence/historyReplay";
import { useHistoryReplay } from "./evidence/useHistoryReplay";
import { scanEvidenceRoot } from "./evidence/scanner";
import type {
  EvidenceDetail,
  EvidenceIndex,
  EvidenceKind,
  EvidenceStatus,
  EvidenceSummary,
} from "./evidence/types";
import { formatDate, kindLabel, statusLabel } from "./format";
import {
  type EvidenceScreen,
  isEvidenceScreen,
  navigationScreens,
  type Screen,
  screenForWorkspaceMode,
} from "./navigation";
import { styles } from "./styles";
import { darkTheme, lightTheme } from "./tokens.stylex";
import { UpscaleScreen } from "./upscale/UpscaleScreen";
import { WorkspaceModeSwitch } from "./WorkspaceModeSwitch";
import { persistWorkspaceMode, readWorkspaceMode, type WorkspaceMode } from "./workspaceMode";

const BatchQueueScreen = lazy(async () => {
  const module = await import("./upscale/BatchQueueScreen");
  return { default: module.BatchQueueScreen };
});
const ModelManagerScreen = lazy(async () => {
  const module = await import("./models/ModelManagerScreen");
  return { default: module.ModelManagerScreen };
});

type Theme = "light" | "dark";

const FIRST_RUN_GUIDE_KEY = "raster-upscale:first-run-guide:v1";

function shouldShowFirstRunGuide(): boolean {
  try {
    return window.localStorage.getItem(FIRST_RUN_GUIDE_KEY) !== "completed";
  } catch {
    return true;
  }
}

function rememberFirstRunGuide(): void {
  try {
    window.localStorage.setItem(FIRST_RUN_GUIDE_KEY, "completed");
  } catch {
    // A blocked preference store must never block the local upscale workflow.
  }
}

const SCREEN_KINDS: Record<EvidenceScreen, readonly EvidenceKind[]> = {
  library: ["delivery", "session", "run", "batch", "job", "workspace"],
  sessions: ["session", "run", "batch"],
  jobs: ["job"],
  compare: ["workspace"],
  history: ["delivery", "session", "run", "batch", "job", "workspace"],
};

const SCREEN_COPY: Record<Screen, { title: string; empty: string }> = {
  upscale: { title: "Upscale", empty: "" },
  queue: { title: "File d’attente", empty: "" },
  library: { title: "Bibliothèque", empty: "Aucune preuve reconnue dans cette racine." },
  models: { title: "Modèles", empty: "" },
  sessions: { title: "Sessions", empty: "Aucune session, run ou batch reconnu dans cette racine." },
  jobs: { title: "Journaux", empty: "Aucun journal local reconnu dans cette racine." },
  compare: {
    title: "Comparaisons",
    empty: "Aucun workspace de comparaison reconnu dans cette racine.",
  },
  history: { title: "Historique", empty: "Aucune preuve reconnue dans cette racine." },
};

function initialTheme(): Theme {
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function statusStyle(status: EvidenceStatus) {
  if (status === "succeeded") return styles.statusSuccess;
  if (status === "failed") return styles.statusFailure;
  if (status === "running" || status === "pending") return styles.statusRunning;
  if (status === "interrupted" || status === "partial") return styles.statusInterrupted;
  return styles.statusUnknown;
}

function screenIcon(screen: Screen) {
  const Icon = {
    upscale: ImageUp,
    queue: ListTodo,
    library: LibraryBig,
    models: Boxes,
    sessions: ListChecks,
    jobs: Archive,
    compare: Columns3,
    history: History,
  }[screen];
  return <Icon aria-hidden="true" size={17} strokeWidth={1.8} />;
}

function NavItem({
  screen,
  active,
  onSelect,
}: {
  screen: Screen;
  active: boolean;
  onSelect: () => void;
}) {
  return (
    <Button
      {...stylex.props(styles.navButton, active && styles.navActive)}
      aria-label={SCREEN_COPY[screen].title}
      aria-current={active ? "page" : undefined}
      onClick={onSelect}
      title={SCREEN_COPY[screen].title}
    >
      {active ? <span {...stylex.props(styles.navIndicator)} aria-hidden="true" /> : null}
      {screenIcon(screen)}
      <span {...stylex.props(styles.navLabel)}>{SCREEN_COPY[screen].title}</span>
    </Button>
  );
}

function Status({ status }: { status: EvidenceStatus }) {
  return (
    <span {...stylex.props(styles.statusWrap)}>
      <span {...stylex.props(styles.statusDot, statusStyle(status))} aria-hidden="true" />
      {statusLabel(status)}
    </span>
  );
}

function ScreenPending({ label }: { label: string }) {
  return (
    <section {...stylex.props(styles.state)} aria-busy="true" aria-live="polite">
      <div {...stylex.props(styles.stateInner)}>
        <div {...stylex.props(styles.stateIcon)}>
          <ActivitySpinner size={22} />
        </div>
        <h2 {...stylex.props(styles.stateTitle)}>{label}</h2>
        <p {...stylex.props(styles.stateText)}>Chargement de l’écran local…</p>
      </div>
    </section>
  );
}

function EmptyState({
  hasRoot,
  loading,
  message,
  onChoose,
}: {
  hasRoot: boolean;
  loading: boolean;
  message: string;
  onChoose: () => void;
}) {
  return (
    <section {...stylex.props(styles.state)} aria-live="polite" aria-busy={loading}>
      <div {...stylex.props(styles.stateInner)}>
        <div {...stylex.props(styles.stateIcon)}>
          {loading ? (
            <ActivitySpinner size={22} />
          ) : hasRoot ? (
            <Archive aria-hidden="true" size={22} />
          ) : (
            <FolderOpen aria-hidden="true" size={22} />
          )}
        </div>
        <h2 {...stylex.props(styles.stateTitle)}>
          {loading
            ? "Lecture des preuves…"
            : hasRoot
              ? "Rien à afficher ici"
              : "Choisis une racine locale"}
        </h2>
        <p {...stylex.props(styles.stateText)}>
          {loading
            ? "Les fichiers reconnus sont lus sans modifier leur contenu."
            : hasRoot
              ? message
              : "Le viewer accède uniquement au dossier accordé par le dialogue système macOS."}
        </p>
        {!loading ? (
          <Button {...stylex.props(styles.primaryButton)} onClick={onChoose}>
            <FolderOpen aria-hidden="true" size={16} />
            {hasRoot ? "Choisir une autre racine" : "Choisir un dossier"}
          </Button>
        ) : null}
      </div>
    </section>
  );
}

function EvidenceTable({
  records,
  selected,
  onSelect,
}: {
  records: EvidenceSummary[];
  selected: EvidenceSummary | null;
  onSelect: (record: EvidenceSummary) => void;
}) {
  const moveSelection = useCallback(
    (event: React.KeyboardEvent<HTMLButtonElement>, index: number) => {
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
      event.preventDefault();
      const next = Math.max(
        0,
        Math.min(records.length - 1, index + (event.key === "ArrowDown" ? 1 : -1)),
      );
      onSelect(records[next]);
      document.querySelector<HTMLButtonElement>(`[data-row-index="${next}"]`)?.focus();
    },
    [onSelect, records],
  );

  return (
    <div {...stylex.props(styles.tableWrap)}>
      <table {...stylex.props(styles.table)}>
        <thead>
          <tr>
            <th {...stylex.props(styles.tableHeader)}>Preuve</th>
            <th {...stylex.props(styles.tableHeader)}>État</th>
            <th {...stylex.props(styles.tableHeader)}>Contexte</th>
            <th {...stylex.props(styles.tableHeader, styles.tableHeaderRight)}>Schéma</th>
          </tr>
        </thead>
        <tbody>
          {records.map((record, index) => (
            <tr
              {...stylex.props(
                styles.tableRow,
                selected?.relativePath === record.relativePath && styles.tableRowSelected,
              )}
              key={record.relativePath}
            >
              <td {...stylex.props(styles.tableCell)}>
                <button
                  {...stylex.props(styles.rowButton)}
                  aria-pressed={selected?.relativePath === record.relativePath}
                  data-row-index={index}
                  onClick={() => onSelect(record)}
                  onKeyDown={(event) => moveSelection(event, index)}
                >
                  <span {...stylex.props(styles.rowTitle)}>
                    {record.delivery?.sourceName ?? record.id}
                  </span>
                  <span
                    {...stylex.props(styles.rowMeta, record.delivery && styles.deliveryRowMeta)}
                  >
                    {record.delivery
                      ? deliveryReference(record)
                      : `${kindLabel(record.kind)} · ${formatDate(record.createdAt)}`}
                  </span>
                </button>
              </td>
              <td {...stylex.props(styles.tableCell)}>
                <Status status={record.status} />
              </td>
              <td {...stylex.props(styles.tableCell)}>
                <span {...stylex.props(styles.rowTitle)}>
                  {record.delivery
                    ? `${record.delivery.succeededCount}/${record.itemCount} créés · état enregistré`
                    : (record.modelId ?? "—")}
                </span>
                <span {...stylex.props(styles.rowMeta)}>
                  {record.delivery
                    ? "Sans nouvelle inférence"
                    : [record.device, record.dtype].filter(Boolean).join(" · ") || "Non enregistré"}
                </span>
              </td>
              <td {...stylex.props(styles.tableCell, styles.numeric)}>v{record.schemaVersion}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Inspector({
  rootPath,
  canReplayHistory,
  detail,
  historyReplayState,
  loading,
  previewLoading,
  previewUrl,
  previewLabel,
  showHistoryReplay,
  onHistoryReplay,
  onPreview,
}: {
  rootPath: string | null;
  canReplayHistory: boolean;
  detail: EvidenceDetail | null;
  historyReplayState: HistoryReplayState;
  loading: boolean;
  previewLoading: boolean;
  previewUrl: string | null;
  previewLabel: string | null;
  showHistoryReplay: boolean;
  onHistoryReplay: (action: HistoryReplayAction) => void;
  onPreview: (path: string, label: string) => void;
}) {
  if (loading) {
    return (
      <aside {...stylex.props(styles.inspector)} aria-busy="true" aria-live="polite">
        <div {...stylex.props(styles.state)}>
          <ActivitySpinner size={22} />
        </div>
      </aside>
    );
  }
  if (!detail) {
    return (
      <aside {...stylex.props(styles.inspector)}>
        <div {...stylex.props(styles.state)}>
          <div {...stylex.props(styles.stateInner)}>
            <div {...stylex.props(styles.stateIcon)}>
              <ImageIcon aria-hidden="true" size={22} />
            </div>
            <h2 {...stylex.props(styles.stateTitle)}>Inspecteur</h2>
            <p {...stylex.props(styles.stateText)}>
              Sélectionne une preuve pour lire ses faits enregistrés.
            </p>
          </div>
        </div>
      </aside>
    );
  }
  const metrics = collectMetricRows(detail.raw);
  const { summary } = detail;
  return (
    <aside {...stylex.props(styles.inspector)} aria-label="Détail de la preuve">
      <header {...stylex.props(styles.inspectorHeader)}>
        {summary.delivery ? (
          <>
            <h2 {...stylex.props(styles.inspectorTitle)}>{summary.delivery.sourceName}</h2>
            <p {...stylex.props(styles.deliveryInspectorMeta)}>
              Livraison · {formatDate(summary.createdAt)} · schéma v{summary.schemaVersion}
            </p>
            <div {...stylex.props(styles.inspectorPath)}>{summary.id}</div>
          </>
        ) : (
          <>
            <div {...stylex.props(styles.inspectorKind)}>
              {kindLabel(summary.kind)} · schéma v{summary.schemaVersion}
            </div>
            <h2 {...stylex.props(styles.inspectorTitle)}>{summary.id}</h2>
          </>
        )}
        <div {...stylex.props(styles.inspectorPath)}>{summary.relativePath}</div>
      </header>
      {summary.kind === "delivery" ? (
        <LibraryDeliveryInspector
          key={`${rootPath}:${summary.relativePath}`}
          rootPath={rootPath}
          summary={summary}
          canInspect={canReplayHistory}
        />
      ) : (
        <>
          <section {...stylex.props(styles.inspectorSection)}>
            <h3 {...stylex.props(styles.sectionTitle)}>Faits enregistrés</h3>
            <dl {...stylex.props(styles.facts)}>
              <dt {...stylex.props(styles.factLabel)}>État</dt>
              <dd {...stylex.props(styles.factValue)}>{statusLabel(summary.status)}</dd>
              <dt {...stylex.props(styles.factLabel)}>Date</dt>
              <dd {...stylex.props(styles.factValue)}>{formatDate(summary.createdAt)}</dd>
              <dt {...stylex.props(styles.factLabel)}>Moteur</dt>
              <dd {...stylex.props(styles.factValue)}>{summary.modelId ?? "Non enregistré"}</dd>
              <dt {...stylex.props(styles.factLabel)}>Device</dt>
              <dd {...stylex.props(styles.factValue)}>{summary.device ?? "Non enregistré"}</dd>
              <dt {...stylex.props(styles.factLabel)}>Précision</dt>
              <dd {...stylex.props(styles.factValue)}>{summary.dtype ?? "Non enregistrée"}</dd>
            </dl>
          </section>
          <section {...stylex.props(styles.inspectorSection)}>
            <h3 {...stylex.props(styles.sectionTitle)}>Mesures brutes</h3>
            {metrics.length ? (
              <div {...stylex.props(styles.metrics)}>
                {metrics.map((metric) => (
                  <div {...stylex.props(styles.metricRow)} key={metric.key}>
                    <span {...stylex.props(styles.metricKey)}>{metric.key}</span>
                    <span {...stylex.props(styles.metricValue)}>{metric.value}</span>
                  </div>
                ))}
              </div>
            ) : (
              <p {...stylex.props(styles.stateText)}>
                Aucune mesure directement attachée à ce record.
              </p>
            )}
          </section>
          <section {...stylex.props(styles.inspectorSection)}>
            <h3 {...stylex.props(styles.sectionTitle)}>Artefacts</h3>
            {detail.artifacts.length ? (
              <div {...stylex.props(styles.artifactList)}>
                {detail.artifacts.slice(0, 12).map((artifact) => (
                  <button
                    {...stylex.props(styles.artifactButton)}
                    aria-label={
                      artifact.previewable
                        ? artifact.key
                        : `${artifact.key}, artefact non prévisualisable`
                    }
                    disabled={!artifact.previewable || previewLoading}
                    key={artifact.key}
                    onClick={() => onPreview(artifact.relativePath, artifact.key)}
                    title={
                      artifact.previewable
                        ? "Prévisualiser localement"
                        : "Artefact non prévisualisable"
                    }
                  >
                    {artifact.previewable ? (
                      <FileImage aria-hidden="true" size={15} />
                    ) : (
                      <ArrowUpRight aria-hidden="true" size={15} />
                    )}
                    <span {...stylex.props(styles.artifactName)}>{artifact.key}</span>
                  </button>
                ))}
              </div>
            ) : (
              <p {...stylex.props(styles.stateText)}>Aucun artefact déclaré.</p>
            )}
            {previewLoading ? (
              <output {...stylex.props(styles.previewLoading)} aria-live="polite" aria-busy="true">
                <ActivitySpinner size={18} />
                Lecture de l’aperçu local…
              </output>
            ) : previewUrl ? (
              <img
                {...stylex.props(styles.preview)}
                src={previewUrl}
                alt={`Prévisualisation de ${previewLabel ?? "l’artefact"}`}
              />
            ) : null}
          </section>
          {showHistoryReplay ? (
            <HistoryReplayActions
              canInspect={canReplayHistory}
              onAction={onHistoryReplay}
              state={historyReplayState}
              summary={summary}
            />
          ) : null}
        </>
      )}
      <section {...stylex.props(styles.inspectorSection)}>
        <details {...stylex.props(styles.rawDetails)}>
          <summary {...stylex.props(styles.rawSummary)}>Afficher le JSON brut</summary>
          <pre {...stylex.props(styles.rawCode)}>{JSON.stringify(detail.raw, null, 2)}</pre>
        </details>
      </section>
    </aside>
  );
}

interface SummaryCounts {
  total: number;
  sessions: number;
  succeeded: number;
  attention: number;
}

function useObjectUrl(blob: Blob | null): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!blob) {
      // Clear a URL whose cleanup just ran when the selected record changes.
      // oxlint-disable-next-line react/set-state-in-effect
      setUrl(null);
      return;
    }
    const next = URL.createObjectURL(blob);
    // The paired cleanup revokes this exact URL before a new blob replaces it.
    // oxlint-disable-next-line react/set-state-in-effect
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [blob]);
  return url;
}

function AppSidebar({
  index,
  screen,
  workspaceMode,
  onSelectScreen,
}: {
  index: EvidenceIndex | null;
  screen: Screen;
  workspaceMode: WorkspaceMode;
  onSelectScreen: (screen: Screen) => void;
}) {
  return (
    <aside {...stylex.props(styles.sidebar)}>
      <div {...stylex.props(styles.brand)}>
        <div {...stylex.props(styles.brandMark)} aria-hidden="true">
          RU
        </div>
        <div {...stylex.props(styles.brandText)}>
          <div {...stylex.props(styles.brandName)}>Raster Upscale</div>
          <div {...stylex.props(styles.brandMeta)}>Studio local macOS</div>
        </div>
      </div>
      <nav {...stylex.props(styles.nav)} aria-label="Navigation principale">
        {navigationScreens(workspaceMode).map((item) => (
          <NavItem
            key={item}
            screen={item}
            active={screen === item}
            onSelect={() => onSelectScreen(item)}
          />
        ))}
      </nav>
      <div {...stylex.props(styles.sidebarFooter)}>
        <div {...stylex.props(styles.boundaryLabel)}>
          {screen === "upscale" || screen === "queue"
            ? "Traitement"
            : screen === "models"
              ? "Gestion locale"
              : "Frontière de lecture"}
        </div>
        <div {...stylex.props(styles.boundaryValue)}>
          {screen === "upscale" || screen === "queue"
            ? "Local uniquement · aucune transmission"
            : screen === "models"
              ? "Manifestes, licences et cache · aucun réseau"
              : (index?.rootPath ?? "Aucune racine accordée")}
        </div>
      </div>
    </aside>
  );
}

function AppTopbar({
  index,
  loading,
  screen,
  theme,
  workspaceMode,
  onChooseRoot,
  onModeChange,
  onShowGuide,
  onToggleTheme,
}: {
  index: EvidenceIndex | null;
  loading: boolean;
  screen: Screen;
  theme: Theme;
  workspaceMode: WorkspaceMode;
  onChooseRoot: () => void;
  onModeChange: (mode: WorkspaceMode) => void;
  onShowGuide: () => void;
  onToggleTheme: () => void;
}) {
  return (
    <header {...stylex.props(styles.topbar)}>
      <div {...stylex.props(styles.topbarContext)}>
        <h1 {...stylex.props(styles.pageTitle)}>{SCREEN_COPY[screen].title}</h1>
        <div {...stylex.props(styles.pageContext)}>
          {screen === "upscale"
            ? workspaceMode === "lab"
              ? "Moteur · diagnostic · preuve locale"
              : "Profil · échelle · sortie locale"
            : screen === "queue"
              ? workspaceMode === "lab"
                ? "File d’attente · runtime · reprise locale"
                : "Plusieurs images · ordre · destination"
              : screen === "models"
                ? "Assets · licences · cache local"
                : index
                  ? `${index.rootLabel} · lu ${formatDate(index.scannedAt)}`
                  : "Aucune racine locale"}
        </div>
      </div>
      <div {...stylex.props(styles.topbarActions)}>
        <WorkspaceModeSwitch mode={workspaceMode} onChange={onModeChange} />
        <span {...stylex.props(styles.experimentBadge)}>
          {screen === "upscale" || screen === "queue"
            ? "Local · originaux préservés"
            : screen === "models"
              ? "Local · cache contrôlé"
              : "Local · lecture seule"}
        </span>
        <Button
          id="onboarding-trigger"
          {...stylex.props(styles.iconButton)}
          aria-label="Afficher le guide de démarrage"
          onClick={onShowGuide}
        >
          <CircleHelp aria-hidden="true" size={17} />
        </Button>
        <Button
          {...stylex.props(styles.iconButton)}
          aria-label={theme === "dark" ? "Utiliser le thème clair" : "Utiliser le thème sombre"}
          onClick={onToggleTheme}
        >
          {theme === "dark" ? (
            <Sun aria-hidden="true" size={17} />
          ) : (
            <Moon aria-hidden="true" size={17} />
          )}
        </Button>
        {isEvidenceScreen(screen) ? (
          <Button {...stylex.props(styles.primaryButton)} onClick={onChooseRoot} disabled={loading}>
            {loading ? (
              <ActivitySpinner size={15} />
            ) : index ? (
              <RefreshCw aria-hidden="true" size={15} />
            ) : (
              <FolderOpen aria-hidden="true" size={15} />
            )}
            {loading ? "Lecture…" : index ? "Changer" : "Choisir"}
          </Button>
        ) : null}
      </div>
    </header>
  );
}

function SummaryStrip({ counts }: { counts: SummaryCounts }) {
  return (
    <section {...stylex.props(styles.summaryStrip)} aria-label="Résumé de la racine">
      <div {...stylex.props(styles.stat, styles.statPrimary)}>
        <div {...stylex.props(styles.statLabel)}>Preuves reconnues</div>
        <div {...stylex.props(styles.statValue, styles.statPrimaryValue)}>{counts.total}</div>
      </div>
      <div {...stylex.props(styles.stat)}>
        <div {...stylex.props(styles.statLabel)}>Sessions</div>
        <div {...stylex.props(styles.statValue)}>{counts.sessions}</div>
      </div>
      <div {...stylex.props(styles.stat)}>
        <div {...stylex.props(styles.statLabel)}>Réussies</div>
        <div {...stylex.props(styles.statValue)}>{counts.succeeded}</div>
      </div>
      <div {...stylex.props(styles.stat)}>
        <div {...stylex.props(styles.statLabel)}>À examiner</div>
        <div {...stylex.props(styles.statValue)}>{counts.attention}</div>
      </div>
    </section>
  );
}

function EvidenceToolbar({
  kinds,
  kindFilter,
  search,
  onFilter,
  onSearch,
}: {
  kinds: readonly EvidenceKind[];
  kindFilter: EvidenceKind | "all";
  search: string;
  onFilter: (kind: EvidenceKind | "all") => void;
  onSearch: (value: string) => void;
}) {
  if (kinds.length === 0) return null;
  return (
    <div {...stylex.props(styles.toolbar)}>
      <label {...stylex.props(styles.visuallyHidden)} htmlFor="evidence-search">
        Rechercher dans les preuves
      </label>
      <div {...stylex.props(styles.searchWrap)}>
        <Search {...stylex.props(styles.searchIcon)} aria-hidden="true" size={15} />
        <input
          {...stylex.props(styles.searchInput)}
          id="evidence-search"
          type="search"
          placeholder="Identifiant, moteur, chemin…"
          value={search}
          onChange={(event) => onSearch(event.target.value)}
        />
      </div>
      {kinds.length > 1 ? (
        <Button
          {...stylex.props(styles.filterButton, kindFilter === "all" && styles.filterActive)}
          aria-pressed={kindFilter === "all"}
          onClick={() => onFilter("all")}
        >
          Tout
        </Button>
      ) : null}
      {kinds.length > 1
        ? kinds.map((kind) => (
            <Button
              key={kind}
              {...stylex.props(styles.filterButton, kindFilter === kind && styles.filterActive)}
              aria-pressed={kindFilter === kind}
              onClick={() => onFilter(kind)}
            >
              {kindLabel(kind)}
            </Button>
          ))
        : null}
    </div>
  );
}

function EvidenceWorkspace({
  rootPath,
  canReplayHistory,
  detail,
  detailLoading,
  historyReplayState,
  kindFilter,
  previewLabel,
  previewLoading,
  previewUrl,
  records,
  screen,
  search,
  selected,
  onFilter,
  onHistoryReplay,
  onPreview,
  onSearch,
  onSelect,
}: {
  rootPath: string | null;
  canReplayHistory: boolean;
  detail: EvidenceDetail | null;
  detailLoading: boolean;
  historyReplayState: HistoryReplayState;
  kindFilter: EvidenceKind | "all";
  previewLabel: string | null;
  previewLoading: boolean;
  previewUrl: string | null;
  records: EvidenceSummary[];
  screen: EvidenceScreen;
  search: string;
  selected: EvidenceSummary | null;
  onFilter: (kind: EvidenceKind | "all") => void;
  onHistoryReplay: (action: HistoryReplayAction) => void;
  onPreview: (path: string, label: string) => void;
  onSearch: (value: string) => void;
  onSelect: (record: EvidenceSummary) => void;
}) {
  return (
    <section {...stylex.props(styles.workspace)}>
      <div {...stylex.props(styles.listPane)}>
        <EvidenceToolbar
          kinds={SCREEN_KINDS[screen]}
          kindFilter={kindFilter}
          search={search}
          onFilter={onFilter}
          onSearch={onSearch}
        />
        <EvidenceTable records={records} selected={selected} onSelect={onSelect} />
      </div>
      <Inspector
        rootPath={rootPath}
        canReplayHistory={canReplayHistory}
        detail={detail}
        historyReplayState={historyReplayState}
        loading={detailLoading}
        previewLoading={previewLoading}
        previewUrl={previewUrl}
        previewLabel={previewLabel}
        showHistoryReplay={screen === "history" || screen === "library"}
        onHistoryReplay={onHistoryReplay}
        onPreview={onPreview}
      />
    </section>
  );
}

interface ViewerContentProps {
  canReplayHistory: boolean;
  counts: SummaryCounts;
  detail: EvidenceDetail | null;
  detailLoading: boolean;
  error: string | null;
  historyReplayState: HistoryReplayState;
  index: EvidenceIndex | null;
  kindFilter: EvidenceKind | "all";
  loading: boolean;
  previewLabel: string | null;
  previewLoading: boolean;
  previewUrl: string | null;
  records: EvidenceSummary[];
  screen: EvidenceScreen;
  search: string;
  selected: EvidenceSummary | null;
  onChooseRoot: () => void;
  onFilter: (kind: EvidenceKind | "all") => void;
  onHistoryReplay: (action: HistoryReplayAction) => void;
  onPreview: (path: string, label: string) => void;
  onSearch: (value: string) => void;
  onSelect: (record: EvidenceSummary) => void;
}

function ViewerContent(props: ViewerContentProps) {
  const { index, screen } = props;
  const empty = !index || props.loading || props.records.length === 0;
  return (
    <div {...stylex.props(styles.content)}>
      {props.error ? (
        <div {...stylex.props(styles.warningBar)} role="alert">
          <AlertTriangle aria-hidden="true" size={17} />
          <span>{props.error}</span>
        </div>
      ) : null}
      {index?.warnings.length || index?.truncated ? (
        <output {...stylex.props(styles.warningBar)}>
          <AlertTriangle aria-hidden="true" size={17} />
          <span>
            {index.warnings.length} fichier(s) écarté(s)
            {index.truncated ? " · inventaire borné atteint" : ""}. Les records valides restent
            consultables.
          </span>
        </output>
      ) : null}
      {screen === "compare" ? (
        <div {...stylex.props(styles.warningBar)}>
          <Columns3 aria-hidden="true" size={17} />
          <span>
            Entre devices différents, ce viewer compare uniquement la qualité des sorties. Les temps
            et mémoires restent des profils séparés par hôte.
          </span>
        </div>
      ) : null}
      {index ? <SummaryStrip counts={props.counts} /> : null}
      {empty ? (
        <EmptyState
          hasRoot={Boolean(index)}
          loading={props.loading}
          message={SCREEN_COPY[screen].empty}
          onChoose={props.onChooseRoot}
        />
      ) : (
        <EvidenceWorkspace
          rootPath={index?.rootPath ?? null}
          canReplayHistory={props.canReplayHistory}
          detail={props.detail}
          detailLoading={props.detailLoading}
          historyReplayState={props.historyReplayState}
          kindFilter={props.kindFilter}
          previewLabel={props.previewLabel}
          previewLoading={props.previewLoading}
          previewUrl={props.previewUrl}
          records={props.records}
          screen={screen}
          search={props.search}
          selected={props.selected}
          onFilter={props.onFilter}
          onHistoryReplay={props.onHistoryReplay}
          onPreview={props.onPreview}
          onSearch={props.onSearch}
          onSelect={props.onSelect}
        />
      )}
      {index && index.records.length > 0 ? (
        <div {...stylex.props(styles.warningBar)}>
          <CheckCircle2 aria-hidden="true" size={17} />
          <span>
            Lecture locale seulement. Aucun fichier de la racine sélectionnée n’est créé, modifié ou
            envoyé.
          </span>
        </div>
      ) : null}
    </div>
  );
}

interface ViewerShellProps extends Omit<ViewerContentProps, "screen"> {
  guideOpen: boolean;
  historyHandoff: HistoryHandoff | null;
  screen: Screen;
  theme: Theme;
  workspaceMode: WorkspaceMode;
  guideFinalFocus: () => HTMLElement | null;
  onDismissGuide: () => void;
  onModeChange: (mode: WorkspaceMode) => void;
  onSelectScreen: (screen: Screen) => void;
  onShowGuide: () => void;
  onStartGuide: () => void;
  onToggleTheme: () => void;
}

function ViewerShell(props: ViewerShellProps) {
  const guideContainer = useRef<HTMLDivElement>(null);
  return (
    <div
      ref={guideContainer}
      {...stylex.props(styles.app, props.theme === "dark" ? darkTheme : lightTheme)}
    >
      <a {...stylex.props(styles.skipLink)} href="#main-content">
        Aller au contenu
      </a>
      <AppSidebar
        index={props.index}
        screen={props.screen}
        workspaceMode={props.workspaceMode}
        onSelectScreen={props.onSelectScreen}
      />
      <main {...stylex.props(styles.main)} id="main-content">
        <AppTopbar
          index={props.index}
          loading={props.loading}
          screen={props.screen}
          theme={props.theme}
          workspaceMode={props.workspaceMode}
          onChooseRoot={props.onChooseRoot}
          onModeChange={props.onModeChange}
          onShowGuide={props.onShowGuide}
          onToggleTheme={props.onToggleTheme}
        />
        {props.screen === "upscale" ? (
          <UpscaleScreen
            key={props.historyHandoff?.requestId ?? "direct"}
            initialHistoryHandoff={props.historyHandoff}
            workspaceMode={props.workspaceMode}
          />
        ) : (
          <Suspense fallback={<ScreenPending label={SCREEN_COPY[props.screen].title} />}>
            {props.screen === "queue" ? (
              <BatchQueueScreen workspaceMode={props.workspaceMode} />
            ) : props.screen === "models" ? (
              <ModelManagerScreen />
            ) : (
              <ViewerContent {...props} screen={props.screen} />
            )}
          </Suspense>
        )}
      </main>
      <FirstRunGuide
        finalFocus={props.guideFinalFocus}
        onDismiss={props.onDismissGuide}
        onStart={props.onStartGuide}
        open={props.guideOpen}
        portalContainer={guideContainer}
      />
    </div>
  );
}

export default function App() {
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const [workspaceMode, setWorkspaceMode] = useState<WorkspaceMode>(readWorkspaceMode);
  const [screen, setScreen] = useState<Screen>("upscale");
  const [guideOpen, setGuideOpen] = useState(shouldShowFirstRunGuide);
  const guideFocusTarget = useRef<"drop" | "trigger">("trigger");
  const [index, setIndex] = useState<EvidenceIndex | null>(null);
  const [selected, setSelected] = useState<EvidenceSummary | null>(null);
  const [detail, setDetail] = useState<EvidenceDetail | null>(null);
  const [previewBlob, setPreviewBlob] = useState<Blob | null>(null);
  const [fixturePreviewUrl, setFixturePreviewUrl] = useState<string | null>(null);
  const [previewLabel, setPreviewLabel] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [kindFilter, setKindFilter] = useState<EvidenceKind | "all">("all");
  const [loading, setLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const tauri = isTauriRuntime();

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document
      .querySelector<HTMLMetaElement>('meta[name="theme-color"]')
      ?.setAttribute("content", theme === "dark" ? "#1d1b18" : "#f5f2ec");
  }, [theme]);

  const artifactObjectUrl = useObjectUrl(previewBlob);

  const applyIndex = useCallback((next: EvidenceIndex) => {
    setIndex(next);
    setSelected(next.records[0] ?? null);
    setError(null);
  }, []);

  useEffect(() => {
    if (tauri) return;
    // Browser preview synchronizes with the committed fixture instead of a Tauri dialog.
    // oxlint-disable-next-line react/set-state-in-effect
    setLoading(true);
    loadFixtureIndex()
      .then(applyIndex)
      .catch((reason: unknown) =>
        setError(reason instanceof Error ? reason.message : String(reason)),
      )
      .finally(() => setLoading(false));
  }, [applyIndex, tauri]);

  useEffect(() => {
    if (!index || !selected) {
      // Clear stale inspector data when filters remove the selected record.
      // oxlint-disable-next-line react/set-state-in-effect
      setDetail(null);
      return;
    }
    let cancelled = false;
    setDetailLoading(true);
    setPreviewBlob(null);
    setFixturePreviewUrl(null);
    setPreviewLoading(false);
    const reader = tauri ? readEvidenceDetail(index, selected) : readFixtureDetail(selected);
    reader
      .then((next) => {
        if (!cancelled) setDetail(next);
      })
      .catch((reason: unknown) => {
        if (!cancelled) setError(reason instanceof Error ? reason.message : String(reason));
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [index, selected, tauri]);

  const chooseRoot = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      if (tauri) {
        const root = await chooseEvidenceRoot();
        if (root) applyIndex(await scanEvidenceRoot(root, tauriFileSystem));
      } else {
        applyIndex(await loadFixtureIndex());
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setLoading(false);
    }
  }, [applyIndex, tauri]);

  const visibleRecords = useMemo(() => {
    if (!isEvidenceScreen(screen)) return [];
    const allowed = new Set(SCREEN_KINDS[screen]);
    const needle = search.trim().toLocaleLowerCase("fr");
    return (index?.records ?? []).filter((record) => {
      if (!allowed.has(record.kind)) return false;
      if (kindFilter !== "all" && record.kind !== kindFilter) return false;
      if (!needle) return true;
      return [
        record.id,
        record.relativePath,
        record.modelId,
        record.device,
        record.dtype,
        record.delivery?.sourceName,
        record.delivery?.runId,
      ]
        .filter(Boolean)
        .some((value) => value?.toLocaleLowerCase("fr").includes(needle));
    });
  }, [index, kindFilter, screen, search]);

  useEffect(() => {
    if (selected && visibleRecords.some((record) => record.relativePath === selected.relativePath))
      return;
    // Keep the inspector aligned with the first visible row after a filter or screen change.
    // oxlint-disable-next-line react/set-state-in-effect
    setSelected(visibleRecords[0] ?? null);
  }, [selected, visibleRecords]);

  const previewArtifact = useCallback(
    async (path: string, label: string) => {
      if (!index || !selected) return;
      setPreviewLoading(true);
      setPreviewLabel(label);
      try {
        if (tauri) {
          setFixturePreviewUrl(null);
          setPreviewBlob(await readArtifactBlob(index, selected, path));
        } else {
          setPreviewBlob(null);
          setFixturePreviewUrl(fixtureArtifactUrl(selected, path));
        }
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : String(reason));
      } finally {
        setPreviewLoading(false);
      }
    },
    [index, selected, tauri],
  );

  const showHistoryHandoff = useCallback(() => {
    setKindFilter("all");
    setSearch("");
    setScreen("upscale");
  }, []);
  const historyReplay = useHistoryReplay({
    index,
    onReady: showHistoryHandoff,
    selected,
    tauri,
  });

  const counts = useMemo(() => {
    const all = index?.records ?? [];
    return {
      total: all.length,
      sessions: all.filter((record) => record.kind === "session").length,
      succeeded: all.filter((record) => record.status === "succeeded").length,
      attention: all.filter(
        (record) =>
          record.status === "failed" ||
          record.status === "interrupted" ||
          record.status === "partial",
      ).length,
    };
  }, [index]);

  const switchScreen = (next: Screen) => {
    historyReplay.cancel({ clearHandoff: next !== "upscale" });
    setScreen(next);
    setKindFilter("all");
    setSearch("");
  };
  const dismissGuide = () => {
    rememberFirstRunGuide();
    setGuideOpen(false);
  };
  const showGuide = () => {
    guideFocusTarget.current = "trigger";
    setGuideOpen(true);
  };
  const startGuide = () => {
    guideFocusTarget.current = "drop";
    switchScreen("upscale");
    dismissGuide();
  };
  const changeWorkspaceMode = (mode: WorkspaceMode) => {
    persistWorkspaceMode(mode);
    setWorkspaceMode(mode);
    setScreen((current) => screenForWorkspaceMode(current, mode));
    setKindFilter("all");
    setSearch("");
  };
  return (
    <ViewerShell
      canReplayHistory={tauri}
      counts={counts}
      detail={detail}
      detailLoading={detailLoading}
      error={error}
      historyHandoff={historyReplay.handoff}
      historyReplayState={historyReplay.state}
      guideFinalFocus={() =>
        document.getElementById(
          guideFocusTarget.current === "drop" ? "upscale-drop-zone" : "onboarding-trigger",
        )
      }
      guideOpen={guideOpen}
      index={index}
      kindFilter={kindFilter}
      loading={loading}
      previewLabel={previewLabel}
      previewLoading={previewLoading}
      previewUrl={artifactObjectUrl ?? fixturePreviewUrl}
      records={visibleRecords}
      screen={screen}
      search={search}
      selected={selected}
      theme={theme}
      workspaceMode={workspaceMode}
      onChooseRoot={chooseRoot}
      onDismissGuide={dismissGuide}
      onFilter={setKindFilter}
      onHistoryReplay={(action) => void historyReplay.replay(action)}
      onPreview={previewArtifact}
      onSearch={setSearch}
      onSelect={setSelected}
      onSelectScreen={switchScreen}
      onModeChange={changeWorkspaceMode}
      onShowGuide={showGuide}
      onStartGuide={startGuide}
      onToggleTheme={() => setTheme((current) => (current === "dark" ? "light" : "dark"))}
    />
  );
}
