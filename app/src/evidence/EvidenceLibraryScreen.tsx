import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import {
  AlertTriangle,
  Archive,
  ArrowUpRight,
  CheckCircle2,
  Columns3,
  FileImage,
  FolderOpen,
  ImageIcon,
  Search,
} from "lucide-react";
import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useMemo,
  useState,
  type ForwardedRef,
} from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { collectMetricRows } from "./contracts";
import {
  chooseEvidenceRoot,
  fixtureArtifactUrl,
  loadFixtureIndex,
  readArtifactBlob,
  readEvidenceDetail,
  readFixtureDetail,
  tauriFileSystem,
} from "./io";
import { HistoryReplayActions } from "./HistoryReplayActions";
import { LibraryDeliveryInspector } from "./LibraryDeliveryInspector";
import { deliveryReference } from "./libraryDeliveries";
import {
  type HistoryHandoff,
  type HistoryReplayAction,
  type HistoryReplayState,
} from "./historyReplay";
import { useHistoryReplay } from "./useHistoryReplay";
import { filterEvidenceRecords, EVIDENCE_SCREEN_KINDS } from "./libraryView";
import { scanEvidenceRoot } from "./scanner";
import type {
  EvidenceDetail,
  EvidenceIndex,
  EvidenceKind,
  EvidenceStatus,
  EvidenceSummary,
} from "./types";
import { formatDate, kindLabel, statusLabel } from "../format";
import type { EvidenceScreen } from "../navigation";
import { SCREEN_COPY } from "../screenCopy";
import { styles } from "../styles";
import { isTauriRuntime } from "../tauriRuntime";
import { type EvidenceChromeHint, type EvidenceLibraryApi } from "./chrome";

function statusStyle(status: EvidenceStatus) {
  if (status === "succeeded") return styles.statusSuccess;
  if (status === "failed") return styles.statusFailure;
  if (status === "running" || status === "pending") return styles.statusRunning;
  if (status === "interrupted" || status === "partial") return styles.statusInterrupted;
  return styles.statusUnknown;
}
function Status({ status }: { status: EvidenceStatus }) {
  return (
    <span {...stylex.props(styles.statusWrap)}>
      <span {...stylex.props(styles.statusDot, statusStyle(status))} aria-hidden="true" />
      {statusLabel(status)}
    </span>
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
          kinds={EVIDENCE_SCREEN_KINDS[screen]}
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

export const EvidenceLibraryScreen = forwardRef(function EvidenceLibraryScreen(
  {
    screen,
    onChromeChange,
    onHandoff,
  }: {
    screen: EvidenceScreen;
    onChromeChange: (hint: EvidenceChromeHint) => void;
    onHandoff: (handoff: HistoryHandoff) => void;
  },
  ref: ForwardedRef<EvidenceLibraryApi>,
) {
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
  const artifactObjectUrl = useObjectUrl(previewBlob);

  const applyIndex = useCallback((next: EvidenceIndex) => {
    setIndex(next);
    setSelected(next.records[0] ?? null);
    setError(null);
  }, []);

  const resetConsultation = useCallback(() => {
    setKindFilter("all");
    setSearch("");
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

  const visibleRecords = useMemo(
    () => filterEvidenceRecords(index?.records ?? [], screen, kindFilter, search),
    [index, kindFilter, screen, search],
  );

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

  const showHistoryHandoff = useCallback(
    (handoff: HistoryHandoff) => {
      resetConsultation();
      onHandoff(handoff);
    },
    [onHandoff, resetConsultation],
  );
  const historyReplay = useHistoryReplay({
    index,
    onReady: showHistoryHandoff,
    selected,
    tauri,
  });

  useImperativeHandle(
    ref,
    () => ({
      chooseRoot,
      cancelReplay: historyReplay.cancel,
      resetConsultation,
    }),
    [chooseRoot, historyReplay.cancel, resetConsultation],
  );

  useEffect(() => {
    onChromeChange({
      loading,
      hasIndex: Boolean(index),
      rootPath: index?.rootPath ?? null,
      rootLabel: index?.rootLabel ?? null,
      scannedAt: index?.scannedAt ?? null,
    });
  }, [index, loading, onChromeChange]);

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

  return (
    <ViewerContent
      canReplayHistory={tauri}
      counts={counts}
      detail={detail}
      detailLoading={detailLoading}
      error={error}
      historyReplayState={historyReplay.state}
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
      onChooseRoot={() => void chooseRoot()}
      onFilter={setKindFilter}
      onHistoryReplay={(action) => void historyReplay.replay(action)}
      onPreview={previewArtifact}
      onSearch={setSearch}
      onSelect={setSelected}
    />
  );
});
