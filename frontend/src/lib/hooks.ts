import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorMessage } from "./api";
import type { SystemStatus } from "./types";

/** Load data on mount and when deps change. Call reload() to refresh. */
export function useApi<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  const reload = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      setData(await fnRef.current());
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { data, error, loading, reload, setData };
}

/** Run `callback` every `ms` while `active` is true. */
export function useInterval(callback: () => void, ms: number, active: boolean) {
  const saved = useRef(callback);
  saved.current = callback;
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => saved.current(), ms);
    return () => clearInterval(id);
  }, [ms, active]);
}

/** Model status, polled while any model is still loading. */
export function useSystemStatus() {
  const { data, reload } = useApi<SystemStatus>(() => api.systemStatus(), []);
  const loading = data?.components.some((c) => c.status === "loading" || c.status === "not_loaded") ?? false;
  useInterval(() => reload(true), 4000, loading);
  return data;
}
