import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import {
  Archive,
  Boxes,
  CircleHelp,
  Columns3,
  FolderOpen,
  History,
  ImageUp,
  LibraryBig,
  ListTodo,
  ListChecks,
  Moon,
  RefreshCw,
  Sun,
} from "lucide-react";
import { Suspense, useCallback, useEffect, useRef, useState, type RefObject } from "react";

import { ActivitySpinner } from "./ActivitySpinner";
import {
  EMPTY_EVIDENCE_CHROME,
  type EvidenceChromeHint,
  type EvidenceLibraryApi,
} from "./evidence/chrome";
import type { HistoryHandoff } from "./evidence/historyReplay";
import { FirstRunGuide } from "./FirstRunGuide";
import { formatDate } from "./format";
import { LazyScreenBoundary, ScreenPending } from "./LazyScreenBoundary";
import {
  createInitialLazyScreens,
  type LazyScreenKind,
  lazyScreenKind,
  replaceLazyScreen,
} from "./lazyScreens";
import {
  type EvidenceScreen,
  isEvidenceScreen,
  navigationScreens,
  type Screen,
  screenForWorkspaceMode,
} from "./navigation";
import { SCREEN_COPY } from "./screenCopy";
import { styles } from "./styles";
import { darkTheme, lightTheme } from "./tokens.stylex";
import { UpscaleScreen } from "./upscale/UpscaleScreen";
import { WorkspaceModeSwitch } from "./WorkspaceModeSwitch";
import { persistWorkspaceMode, readWorkspaceMode, type WorkspaceMode } from "./workspaceMode";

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

function initialTheme(): Theme {
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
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

function AppSidebar({
  evidenceRootPath,
  screen,
  workspaceMode,
  onSelectScreen,
}: {
  evidenceRootPath: string | null;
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
              : (evidenceRootPath ?? "Aucune racine accordée")}
        </div>
      </div>
    </aside>
  );
}

function AppTopbar({
  evidenceChrome,
  screen,
  theme,
  workspaceMode,
  onChooseRoot,
  onModeChange,
  onShowGuide,
  onToggleTheme,
}: {
  evidenceChrome: EvidenceChromeHint;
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
                : evidenceChrome.hasIndex
                  ? `${evidenceChrome.rootLabel} · lu ${formatDate(evidenceChrome.scannedAt)}`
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
          <Button
            {...stylex.props(styles.primaryButton)}
            onClick={onChooseRoot}
            disabled={evidenceChrome.loading}
          >
            {evidenceChrome.loading ? (
              <ActivitySpinner size={15} />
            ) : evidenceChrome.hasIndex ? (
              <RefreshCw aria-hidden="true" size={15} />
            ) : (
              <FolderOpen aria-hidden="true" size={15} />
            )}
            {evidenceChrome.loading ? "Lecture…" : evidenceChrome.hasIndex ? "Changer" : "Choisir"}
          </Button>
        ) : null}
      </div>
    </header>
  );
}

function ViewerShell({
  evidenceChrome,
  evidenceOpened,
  evidenceScreen,
  evidenceRef,
  guideOpen,
  historyHandoff,
  screen,
  theme,
  workspaceMode,
  guideFinalFocus,
  onChromeChange,
  onDismissGuide,
  onHandoff,
  onModeChange,
  onSelectScreen,
  onShowGuide,
  onStartGuide,
  onToggleTheme,
}: {
  evidenceChrome: EvidenceChromeHint;
  evidenceOpened: boolean;
  evidenceScreen: EvidenceScreen;
  evidenceRef: RefObject<EvidenceLibraryApi | null>;
  guideOpen: boolean;
  historyHandoff: HistoryHandoff | null;
  screen: Screen;
  theme: Theme;
  workspaceMode: WorkspaceMode;
  guideFinalFocus: () => HTMLElement | null;
  onChromeChange: (hint: EvidenceChromeHint) => void;
  onDismissGuide: () => void;
  onHandoff: (handoff: HistoryHandoff) => void;
  onModeChange: (mode: WorkspaceMode) => void;
  onSelectScreen: (screen: Screen) => void;
  onShowGuide: () => void;
  onStartGuide: () => void;
  onToggleTheme: () => void;
}) {
  const guideContainer = useRef<HTMLDivElement>(null);
  const evidenceVisible = isEvidenceScreen(screen);
  const [lazyScreens, setLazyScreens] = useState(createInitialLazyScreens);
  const retryLazy = (kind: LazyScreenKind) => {
    setLazyScreens((current) => replaceLazyScreen(current, kind));
  };
  const BatchQueueScreen = lazyScreens.queue.Screen;
  const ModelManagerScreen = lazyScreens.models.Screen;
  const EvidenceLibraryScreen = lazyScreens.evidence.Screen;
  const activeLazyKind = lazyScreenKind(screen);
  return (
    <div
      ref={guideContainer}
      {...stylex.props(styles.app, theme === "dark" ? darkTheme : lightTheme)}
    >
      <a {...stylex.props(styles.skipLink)} href="#main-content">
        Aller au contenu
      </a>
      <AppSidebar
        evidenceRootPath={evidenceChrome.rootPath}
        screen={screen}
        workspaceMode={workspaceMode}
        onSelectScreen={onSelectScreen}
      />
      <main {...stylex.props(styles.main)} id="main-content">
        <AppTopbar
          evidenceChrome={evidenceChrome}
          screen={screen}
          theme={theme}
          workspaceMode={workspaceMode}
          onChooseRoot={() => {
            void evidenceRef.current?.chooseRoot();
          }}
          onModeChange={onModeChange}
          onShowGuide={onShowGuide}
          onToggleTheme={onToggleTheme}
        />
        {screen === "upscale" ? (
          <UpscaleScreen
            key={historyHandoff?.requestId ?? "direct"}
            initialHistoryHandoff={historyHandoff}
            workspaceMode={workspaceMode}
          />
        ) : screen === "queue" || screen === "models" ? (
          <LazyScreenBoundary
            key={`${screen}-${screen === "queue" ? lazyScreens.queue.generation : lazyScreens.models.generation}`}
            screenTitle={SCREEN_COPY[screen].title}
            onRetry={() => {
              if (activeLazyKind === "queue" || activeLazyKind === "models")
                retryLazy(activeLazyKind);
            }}
          >
            <Suspense fallback={<ScreenPending label={SCREEN_COPY[screen].title} />}>
              {screen === "queue" ? (
                <BatchQueueScreen workspaceMode={workspaceMode} />
              ) : (
                <ModelManagerScreen />
              )}
            </Suspense>
          </LazyScreenBoundary>
        ) : null}
        {evidenceOpened ? (
          <div hidden={!evidenceVisible} inert={!evidenceVisible ? true : undefined}>
            <LazyScreenBoundary
              key={`evidence-${lazyScreens.evidence.generation}`}
              screenTitle={SCREEN_COPY[evidenceScreen].title}
              onRetry={() => retryLazy("evidence")}
            >
              <Suspense
                fallback={
                  evidenceVisible ? <ScreenPending label={SCREEN_COPY[screen].title} /> : null
                }
              >
                <EvidenceLibraryScreen
                  ref={evidenceRef}
                  screen={evidenceScreen}
                  onChromeChange={onChromeChange}
                  onHandoff={onHandoff}
                />
              </Suspense>
            </LazyScreenBoundary>
          </div>
        ) : null}
      </main>
      <FirstRunGuide
        finalFocus={guideFinalFocus}
        onDismiss={onDismissGuide}
        onStart={onStartGuide}
        open={guideOpen}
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
  const [historyHandoff, setHistoryHandoff] = useState<HistoryHandoff | null>(null);
  const [evidenceOpened, setEvidenceOpened] = useState(false);
  const [evidenceScreen, setEvidenceScreen] = useState<EvidenceScreen>("library");
  const [evidenceChrome, setEvidenceChrome] = useState<EvidenceChromeHint>(EMPTY_EVIDENCE_CHROME);
  const evidenceRef = useRef<EvidenceLibraryApi | null>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document
      .querySelector<HTMLMetaElement>('meta[name="theme-color"]')
      ?.setAttribute("content", theme === "dark" ? "#1d1b18" : "#f5f2ec");
  }, [theme]);

  const acceptHandoff = useCallback((handoff: HistoryHandoff) => {
    setHistoryHandoff(handoff);
    setScreen("upscale");
  }, []);

  const switchScreen = (next: Screen) => {
    evidenceRef.current?.cancelReplay({ clearHandoff: next !== "upscale" });
    if (next !== "upscale") setHistoryHandoff(null);
    evidenceRef.current?.resetConsultation();
    if (isEvidenceScreen(next)) {
      setEvidenceOpened(true);
      setEvidenceScreen(next);
    }
    setScreen(next);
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
    const next = screenForWorkspaceMode(screen, mode);
    evidenceRef.current?.resetConsultation();
    if (isEvidenceScreen(next)) {
      setEvidenceOpened(true);
      setEvidenceScreen(next);
    }
    setScreen(next);
  };
  return (
    <ViewerShell
      evidenceChrome={evidenceChrome}
      evidenceOpened={evidenceOpened}
      evidenceScreen={evidenceScreen}
      evidenceRef={evidenceRef}
      historyHandoff={historyHandoff}
      guideFinalFocus={() =>
        document.getElementById(
          guideFocusTarget.current === "drop" ? "upscale-drop-zone" : "onboarding-trigger",
        )
      }
      guideOpen={guideOpen}
      screen={screen}
      theme={theme}
      workspaceMode={workspaceMode}
      onChromeChange={setEvidenceChrome}
      onDismissGuide={dismissGuide}
      onHandoff={acceptHandoff}
      onSelectScreen={switchScreen}
      onModeChange={changeWorkspaceMode}
      onShowGuide={showGuide}
      onStartGuide={startGuide}
      onToggleTheme={() => setTheme((current) => (current === "dark" ? "light" : "dark"))}
    />
  );
}
