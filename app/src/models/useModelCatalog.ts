import { useCallback, useEffect, useRef, useState } from "react";

import { listModelCatalog } from "./io";
import type { ModelCatalogSnapshot } from "./types";

export type ModelCatalogState =
  | {
      status: "loading";
      requestId: number;
      showActivity: boolean;
      previous: ModelCatalogSnapshot | null;
    }
  | { status: "ready"; catalog: ModelCatalogSnapshot }
  | { status: "failed"; message: string; previous: ModelCatalogSnapshot | null };

function errorMessage(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}

export function useModelCatalog(enabled: boolean) {
  const requestId = useRef(0);
  const busy = useRef(false);
  const activityTimer = useRef<number | null>(null);
  const currentCatalog = useRef<ModelCatalogSnapshot | null>(null);
  const [state, setState] = useState<ModelCatalogState>({
    status: "loading",
    requestId: 0,
    showActivity: false,
    previous: null,
  });

  const refresh = useCallback(async () => {
    if (!enabled || busy.current) return;
    busy.current = true;
    const currentRequest = requestId.current + 1;
    requestId.current = currentRequest;
    setState({
      status: "loading",
      requestId: currentRequest,
      showActivity: false,
      previous: currentCatalog.current,
    });
    if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
    activityTimer.current = window.setTimeout(() => {
      setState((current) =>
        current.status === "loading" && current.requestId === currentRequest
          ? { ...current, showActivity: true }
          : current,
      );
    }, 200);
    try {
      const catalog = await listModelCatalog();
      if (requestId.current !== currentRequest) return;
      currentCatalog.current = catalog;
      setState({ status: "ready", catalog });
    } catch (reason) {
      if (requestId.current !== currentRequest) return;
      setState({
        status: "failed",
        message: `Catalogue non lu : ${errorMessage(reason)}`,
        previous: currentCatalog.current,
      });
    } finally {
      if (requestId.current === currentRequest) busy.current = false;
      if (activityTimer.current !== null) {
        window.clearTimeout(activityTimer.current);
        activityTimer.current = null;
      }
    }
  }, [enabled]);

  useEffect(() => {
    if (enabled) void refresh();
    return () => {
      requestId.current += 1;
      busy.current = false;
      if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
    };
  }, [enabled, refresh]);

  return { refresh, state };
}
