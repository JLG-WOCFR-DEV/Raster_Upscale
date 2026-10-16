import { useCallback, useEffect, useRef, useState } from "react";

import { invalidateRuntimeProbe } from "../upscale/io";
import type { UpscaleProgressEvent } from "../upscale/types";
import { cancelModelDownload } from "./io";
import {
  readSeedvr2Overview,
  removeSeedvr2Runtime,
  runSeedvr2Operation,
  type Seedvr2Overview,
} from "./seedvr2Io";
import { runtimeError } from "./seedvr2Runtime";

export function useSeedvr2Runtime(enabled: boolean, onChanged: () => void | Promise<void>) {
  const alive = useRef(false);
  const busy = useRef(false);
  const active = useRef<string | null>(null);
  const [overview, setOverview] = useState<Seedvr2Overview | null>(null);
  const [reading, setReading] = useState(false);
  const [working, setWorking] = useState<"prepare" | "install" | "remove" | null>(null);
  const [progress, setProgress] = useState<UpscaleProgressEvent | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [revision, setRevision] = useState(0);

  const read = useCallback(async () => {
    if (alive.current) setReading(true);
    const next = await readSeedvr2Overview();
    if (alive.current) {
      setOverview(next);
      setRevision((value) => value + 1);
      setReading(false);
    }
  }, []);

  const refresh = useCallback(async () => {
    if (!enabled || busy.current) return;
    busy.current = true;
    try {
      await read();
    } finally {
      busy.current = false;
    }
  }, [enabled, read]);

  useEffect(() => {
    alive.current = true;
    if (enabled) void refresh();
    return () => {
      alive.current = false;
      if (active.current) void cancelModelDownload(active.current).catch(() => undefined);
    };
  }, [enabled, refresh]);

  const run = useCallback(
    async (action: "prepare" | "install" | "remove", value?: string | boolean) => {
      if (!enabled || busy.current) return;
      if (
        action === "install" &&
        (!overview?.plan?.prepared || value !== overview.plan.license_set_sha256)
      )
        return;
      busy.current = true;
      const operationId = `seedvr2-runtime-${crypto.randomUUID()}`;
      active.current = action === "remove" ? null : operationId;
      setWorking(action);
      setProgress(null);
      setError(null);
      setMessage(null);
      setCancelling(false);
      try {
        if (action === "remove") await removeSeedvr2Runtime(value === true);
        else
          await runSeedvr2Operation(
            action,
            operationId,
            (event) => {
              if (alive.current && active.current === event.operationId) setProgress(event);
            },
            typeof value === "string" ? value : undefined,
          );
        if (alive.current) setMessage("Opération terminée. L’état local est relu ci-dessous.");
      } catch (reason) {
        if (alive.current)
          setError(
            `${runtimeError(reason)} Relis l’état local avant de reprendre ; une installation précédente peut être restée active.`,
          );
      } finally {
        active.current = null;
        invalidateRuntimeProbe();
        try {
          if (alive.current) {
            await read();
            await onChanged();
          }
        } finally {
          busy.current = false;
          if (alive.current) {
            setWorking(null);
            setCancelling(false);
          }
        }
      }
    },
    [enabled, onChanged, overview?.plan, read],
  );

  const cancel = useCallback(async () => {
    const operationId = active.current;
    if (!operationId || cancelling) return;
    setCancelling(true);
    try {
      if (!(await cancelModelDownload(operationId)))
        throw new Error("L’opération n’est plus active.");
    } catch (reason) {
      if (alive.current && active.current === operationId) {
        setError(runtimeError(reason));
        setCancelling(false);
      }
    }
  }, [cancelling]);

  return {
    overview,
    reading,
    working,
    progress,
    message,
    error,
    cancelling,
    revision,
    refresh,
    run,
    cancel,
  };
}

export type Seedvr2RuntimeControl = ReturnType<typeof useSeedvr2Runtime>;
