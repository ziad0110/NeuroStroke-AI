'use client';
import { useCallback, useEffect, useState } from 'react';
import { api } from './api';
export function useResource<T>(path: string | null) {
  const [result, setResult] = useState<{
    path: string | null;
    version: number;
    data: T | null;
    error: Error | null;
    loading: boolean;
  }>({ path, version: 0, data: null, error: null, loading: !!path });
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((v) => v + 1), []);
  useEffect(() => {
    if (!path) return;
    let live = true;
    const controller = new AbortController();
    // A route or manual retry starts a fresh request; never show stale study data.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setResult({ path, version, data: null, error: null, loading: true });
    api<T>(path, { signal: controller.signal })
      .then((value) => {
        if (live) setResult({ path, version, data: value, error: null, loading: false });
      })
      .catch((e) => {
        if (live) setResult({ path, version, data: null, error: e, loading: false });
      });
    return () => {
      live = false;
      controller.abort();
    };
  }, [path, version]);
  const current = result.path === path && result.version === version;
  return {
    data: current ? result.data : null,
    error: current ? result.error : null,
    loading: !!path && (!current || result.loading),
    reload,
  };
}
