import { useCallback, useEffect, useRef, useState } from "react";

import { classifyBatchRestoreFailure } from "../upscale/batchRestore";
import { inspectUpscaleRun } from "../upscale/io";
import type { EvidenceIndex, EvidenceSummary } from "./types";
import {
  initialHistoryReplayState,
  type HistoryHandoff,
  type HistoryReplayAction,
  type HistoryReplayState,
} from "./historyReplay";
import { resolveHistoryReplayBatchPath } from "./io";

export function useHistoryReplay({
  index,
  onReady,
  selected,
  tauri,
}: {
  index: EvidenceIndex | null;
  onReady: (handoff: HistoryHandoff) => void;
  selected: EvidenceSummary | null;
  tauri: boolean;
}) {
  const [state, setState] = useState<HistoryReplayState>(initialHistoryReplayState);
  const [handoff, setHandoff] = useState<HistoryHandoff | null>(null);
  const requestRef = useRef(0);
  const timerRef = useRef<number | null>(null);
  const selectedPathRef = useRef<string | null>(null);

  useEffect(
    () => () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    },
    [],
  );

  useEffect(() => {
    selectedPathRef.current = selected?.relativePath ?? null;
  }, [selected]);

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    timerRef.current = null;
  }, []);

  const cancel = useCallback(
    ({ clearHandoff = false }: { clearHandoff?: boolean } = {}) => {
      requestRef.current += 1;
      clearTimer();
      setState(initialHistoryReplayState());
      if (clearHandoff) setHandoff(null);
    },
    [clearTimer],
  );

  const replay = useCallback(
    async (action: HistoryReplayAction) => {
      if (!tauri || !index || !selected) return;
      const record = selected;
      const request = ++requestRef.current;
      clearTimer();
      setState({
        status: "verifying",
        action,
        recordPath: record.relativePath,
        showActivity: false,
      });
      timerRef.current = window.setTimeout(() => {
        timerRef.current = null;
        if (requestRef.current !== request) return;
        setState({
          status: "verifying",
          action,
          recordPath: record.relativePath,
          showActivity: true,
        });
      }, 200);
      let restorePath = record.relativePath;
      try {
        const batchPath = await resolveHistoryReplayBatchPath(index, record);
        restorePath = batchPath;
        if (requestRef.current !== request || selectedPathRef.current !== record.relativePath)
          return;
        const inspection = await inspectUpscaleRun(batchPath);
        if (requestRef.current !== request || selectedPathRef.current !== record.relativePath)
          return;
        clearTimer();
        setState(initialHistoryReplayState());
        const nextHandoff = { requestId: crypto.randomUUID(), action, inspection };
        setHandoff(nextHandoff);
        onReady(nextHandoff);
      } catch (reason) {
        if (requestRef.current !== request) return;
        clearTimer();
        const issue = classifyBatchRestoreFailure(restorePath, reason);
        setState({
          status: "failed",
          action,
          message: issue.detail,
          recordPath: record.relativePath,
        });
      }
    },
    [clearTimer, index, onReady, selected, tauri],
  );

  return { cancel, handoff, replay, state };
}
