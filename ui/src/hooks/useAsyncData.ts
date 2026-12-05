import { useCallback, useEffect, useRef, useState } from "react";
import type { ApiResult } from "../api/client";

export interface AsyncDataState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  fromMock: boolean;
  lastUpdated: string | null;
  refresh: () => void;
}

export function useAsyncData<T>(
  loader: () => Promise<ApiResult<T>>,
  refreshKey = 0,
  intervalMs = 60_000,
): AsyncDataState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [fromMock, setFromMock] = useState(true);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);
  const [localRefresh, setLocalRefresh] = useState(0);
  const requestId = useRef(0);
  const hasData = useRef(false);

  const refresh = useCallback(() => {
    setLocalRefresh((value) => value + 1);
  }, []);

  useEffect(() => {
    const id = ++requestId.current;
    setLoading(!hasData.current);

    void loader()
      .then((result) => {
        if (id !== requestId.current) return;
        setData(result.data);
        setFromMock(result.fromMock);
        setError(result.error);
        setLastUpdated(result.lastUpdated);
        hasData.current = true;
      })
      .catch((cause: unknown) => {
        if (id !== requestId.current) return;
        setError(cause instanceof Error ? cause.message : "The request failed.");
      })
      .finally(() => {
        if (id === requestId.current) setLoading(false);
      });

    if (intervalMs <= 0) {
      return () => {
        requestId.current += 1;
      };
    }

    const timer = window.setInterval(() => {
      const refreshId = ++requestId.current;
      void loader()
        .then((result) => {
          if (refreshId !== requestId.current) return;
          setData(result.data);
          setFromMock(result.fromMock);
          setError(result.error);
          setLastUpdated(result.lastUpdated);
        })
        .catch((cause: unknown) => {
          if (refreshId !== requestId.current) return;
          setError(cause instanceof Error ? cause.message : "The request failed.");
        });
    }, intervalMs);

    return () => {
      window.clearInterval(timer);
      requestId.current += 1;
    };
  }, [loader, refreshKey, localRefresh, intervalMs]);

  return { data, loading, error, fromMock, lastUpdated, refresh };
}
