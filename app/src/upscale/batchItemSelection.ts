import { itemFormatLabel } from "./batchItemIdentity";
import { formatFrenchCount } from "./format";
import type { OutputFormat, PreparedImage } from "./types";

export interface BatchSelectionOverlayPatch {
  paths: readonly string[];
  geometry?: boolean;
  format?: OutputFormat | null;
  sharpening?: boolean;
}

export interface BatchSelectionState {
  selected: ReadonlySet<string>;
  anchor: string | null;
  focus: string | null;
}

export type SelectionCommand =
  | { type: "click"; path: string; additive: boolean; range: boolean }
  | { type: "toggle"; path: string }
  | { type: "toggle-focus" }
  | { type: "select-visible" }
  | { type: "deselect-visible" }
  | { type: "deselect-all" }
  | { type: "move-focus"; direction: -1 | 1; extend: boolean };

export type OverlayTriState = "inherit" | "override" | "mixed";

export type FormatSelectionState =
  | { kind: "inherit" }
  | { kind: "override"; format: OutputFormat }
  | { kind: "mixed" };

export function emptyBatchSelection(): BatchSelectionState {
  return { selected: new Set(), anchor: null, focus: null };
}

export function selectedPathList(selected: ReadonlySet<string>): string[] {
  return [...selected];
}

export function rangePaths(visiblePaths: readonly string[], from: string, to: string): string[] {
  const start = visiblePaths.indexOf(from);
  const end = visiblePaths.indexOf(to);
  if (start < 0 && end < 0) return [to];
  if (start < 0) return [to];
  if (end < 0) return [from];
  const [low, high] = start < end ? [start, end] : [end, start];
  return visiblePaths.slice(low, high + 1);
}

export function pruneSelectionState(
  state: BatchSelectionState,
  livePaths: ReadonlySet<string>,
): BatchSelectionState {
  let dropped = false;
  const selected = new Set<string>();
  for (const path of state.selected) {
    if (livePaths.has(path)) selected.add(path);
    else dropped = true;
  }
  const anchor = state.anchor && livePaths.has(state.anchor) ? state.anchor : null;
  const focus = state.focus && livePaths.has(state.focus) ? state.focus : null;
  if (!dropped && anchor === state.anchor && focus === state.focus) return state;
  return { selected, anchor, focus };
}

function neighborPath(
  visiblePaths: readonly string[],
  focus: string | null,
  direction: -1 | 1,
): string | null {
  if (visiblePaths.length === 0) return null;
  if (focus === null) {
    return direction === 1 ? visiblePaths[0] : visiblePaths[visiblePaths.length - 1];
  }
  const index = visiblePaths.indexOf(focus);
  if (index < 0) {
    return direction === 1 ? visiblePaths[0] : visiblePaths[visiblePaths.length - 1];
  }
  const next = index + direction;
  if (next < 0 || next >= visiblePaths.length) return focus;
  return visiblePaths[next];
}

export function applySelectionCommand(
  state: BatchSelectionState,
  visiblePaths: readonly string[],
  command: SelectionCommand,
): BatchSelectionState {
  if (command.type === "deselect-all") {
    return emptyBatchSelection();
  }
  if (command.type === "select-visible") {
    const selected = new Set(state.selected);
    for (const path of visiblePaths) selected.add(path);
    const focus = state.focus ?? visiblePaths[0] ?? null;
    const anchor = state.anchor ?? visiblePaths[0] ?? null;
    return { selected, anchor, focus };
  }
  if (command.type === "deselect-visible") {
    const hide = new Set(visiblePaths);
    const selected = new Set<string>();
    for (const path of state.selected) {
      if (!hide.has(path)) selected.add(path);
    }
    const anchor = state.anchor && !hide.has(state.anchor) ? state.anchor : null;
    const focus = state.focus && !hide.has(state.focus) ? state.focus : state.focus;
    return { selected, anchor, focus };
  }
  if (command.type === "toggle" || command.type === "toggle-focus") {
    const path = command.type === "toggle" ? command.path : state.focus;
    if (!path) return state;
    const selected = new Set(state.selected);
    if (selected.has(path)) selected.delete(path);
    else selected.add(path);
    return { selected, anchor: path, focus: path };
  }
  if (command.type === "move-focus") {
    const path = neighborPath(visiblePaths, state.focus, command.direction);
    if (!path) return state;
    if (!command.extend) return { ...state, focus: path };
    const from = state.anchor ?? state.focus ?? path;
    return { selected: new Set(rangePaths(visiblePaths, from, path)), anchor: from, focus: path };
  }
  const { path, additive, range } = command;
  if (range) {
    const from = state.anchor ?? path;
    const spanned = rangePaths(visiblePaths, from, path);
    const selected = additive ? new Set(state.selected) : new Set<string>();
    for (const item of spanned) selected.add(item);
    return { selected, anchor: from, focus: path };
  }
  if (additive) {
    const selected = new Set(state.selected);
    if (selected.has(path)) selected.delete(path);
    else selected.add(path);
    return { selected, anchor: path, focus: path };
  }
  return { selected: new Set([path]), anchor: path, focus: path };
}

export function selectionCommandFromPointer(
  path: string,
  event: { shiftKey: boolean; metaKey: boolean; ctrlKey: boolean },
  source: "checkbox" | "row",
): SelectionCommand {
  const additive = event.metaKey || event.ctrlKey || (source === "checkbox" && !event.shiftKey);
  return { type: "click", path, additive, range: event.shiftKey };
}

export function selectionCommandFromKeyboard(event: {
  key: string;
  shiftKey: boolean;
  metaKey: boolean;
  ctrlKey: boolean;
}): SelectionCommand | null {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "a") {
    return { type: "select-visible" };
  }
  if (event.key === "Escape") return { type: "deselect-all" };
  if (event.key === "ArrowDown") {
    return { type: "move-focus", direction: 1, extend: event.shiftKey };
  }
  if (event.key === "ArrowUp") {
    return { type: "move-focus", direction: -1, extend: event.shiftKey };
  }
  if (event.key === " " || event.key === "Enter") return { type: "toggle-focus" };
  return null;
}

export function visibleCheckboxState(
  visiblePaths: readonly string[],
  selected: ReadonlySet<string>,
): boolean | "mixed" {
  if (visiblePaths.length === 0) return false;
  let count = 0;
  for (const path of visiblePaths) {
    if (selected.has(path)) count += 1;
  }
  if (count === 0) return false;
  if (count === visiblePaths.length) return true;
  return "mixed";
}

export function hiddenSelectedCount(
  selected: ReadonlySet<string>,
  visiblePaths: readonly string[],
): number {
  const visible = new Set(visiblePaths);
  let count = 0;
  for (const path of selected) {
    if (!visible.has(path)) count += 1;
  }
  return count;
}

export function overlayTriState(
  selected: readonly string[],
  overlayPaths: ReadonlySet<string>,
): OverlayTriState {
  if (selected.length === 0) return "inherit";
  let enabled = 0;
  for (const path of selected) {
    if (overlayPaths.has(path)) enabled += 1;
  }
  if (enabled === 0) return "inherit";
  if (enabled === selected.length) return "override";
  return "mixed";
}

export function formatSelectionState(
  selected: readonly string[],
  overlays: ReadonlyMap<string, OutputFormat>,
): FormatSelectionState {
  if (selected.length === 0) return { kind: "inherit" };
  const first = overlays.get(selected[0]) ?? null;
  for (const path of selected.slice(1)) {
    const value = overlays.get(path) ?? null;
    if (value !== first) return { kind: "mixed" };
  }
  return first === null ? { kind: "inherit" } : { kind: "override", format: first };
}

export function applyOverlayFlagToSelection(
  current: ReadonlySet<string>,
  selected: ReadonlySet<string>,
  enabled: boolean,
): Set<string> {
  const next = new Set(current);
  for (const path of selected) {
    if (enabled) next.add(path);
    else next.delete(path);
  }
  return next;
}

export function applyFormatToSelection(
  current: ReadonlyMap<string, OutputFormat>,
  selected: ReadonlySet<string>,
  format: OutputFormat | null,
  batchFormat: OutputFormat,
): Map<string, OutputFormat> {
  const next = new Map(current);
  const inherit = format === null || format === batchFormat;
  for (const path of selected) {
    if (inherit) next.delete(path);
    else next.set(path, format);
  }
  return next;
}

export function omitPathsFromSet(
  current: ReadonlySet<string>,
  paths: ReadonlySet<string>,
): Set<string> {
  const next = new Set<string>();
  for (const path of current) {
    if (!paths.has(path)) next.add(path);
  }
  return next;
}

export function omitPathsFromMap<T>(
  current: ReadonlyMap<string, T>,
  paths: ReadonlySet<string>,
): Map<string, T> {
  const next = new Map<string, T>();
  for (const [path, value] of current) {
    if (!paths.has(path)) next.set(path, value);
  }
  return next;
}

export function removeImagesByPath(
  images: readonly PreparedImage[],
  selected: ReadonlySet<string>,
): PreparedImage[] {
  return images.filter((image) => !selected.has(image.path));
}

export function selectionValueSummary(options: {
  count: number;
  geometry: OverlayTriState;
  overlayScaleLabel: string;
  format: FormatSelectionState;
  sharpening: OverlayTriState | "hidden";
  batchFormatLabel: string;
}): string {
  if (options.count === 0) {
    return "Sélectionne des images pour appliquer un facteur, un format ou l’héritage.";
  }
  const parts: string[] = [formatFrenchCount(options.count, "image visée", "images visées")];
  if (options.geometry === "mixed") parts.push("facteur mixte");
  else if (options.geometry === "override") parts.push(options.overlayScaleLabel);
  else parts.push("facteur du lot");
  if (options.format.kind === "mixed") parts.push("formats mixtes");
  else if (options.format.kind === "override") parts.push(itemFormatLabel(options.format.format));
  else parts.push(options.batchFormatLabel);
  if (options.sharpening === "mixed") parts.push("accentuation mixte");
  else if (options.sharpening === "override") parts.push("accentuation distincte");
  return parts.join(" · ");
}

export function selectionChangeAnnouncement(options: {
  count: number;
  inheritAll?: boolean;
  geometry?: boolean;
  overlayScaleLabel: string;
  format?: OutputFormat | null;
  batchFormatLabel: string;
  sharpening?: boolean;
  sharpeningLabel: string | null;
  removed?: boolean;
}): string {
  const count = formatFrenchCount(options.count, "image visée", "images visées");
  if (options.removed) return `${count} · retirées de la file`;
  if (options.inheritAll) return `${count} · héritage du lot`;
  const parts: string[] = [];
  if (options.geometry === true) parts.push(options.overlayScaleLabel);
  if (options.geometry === false) parts.push("facteur du lot");
  if (options.format === null) parts.push(options.batchFormatLabel);
  else if (options.format) parts.push(itemFormatLabel(options.format));
  if (options.sharpening === true && options.sharpeningLabel) {
    parts.push(options.sharpeningLabel);
  }
  if (options.sharpening === false) parts.push("accentuation du lot");
  return parts.length ? `${count} · ${parts.join(" · ")}` : count;
}
