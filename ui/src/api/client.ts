const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(
  /\/+$/,
  "",
);
const REQUEST_TIMEOUT_MS = 6_000;
const MOCK_MODE = import.meta.env.VITE_USE_MOCK === "1" || import.meta.env.MOCK === "1";

export interface ApiResult<T> {
  data: T;
  fromMock: boolean;
  error: string | null;
  lastUpdated: string;
}

interface GetOptions<T> {
  normalize?: (payload: unknown) => T | null;
  timeoutMs?: number;
}

function isAbortError(cause: unknown): boolean {
  return cause instanceof DOMException && cause.name === "AbortError";
}

export async function get<T>(
  path: string,
  fallback: T,
  options: GetOptions<T> = {},
): Promise<ApiResult<T>> {
  const timestamp = new Date().toISOString();

  if (MOCK_MODE) {
    return { data: fallback, fromMock: true, error: null, lastUpdated: timestamp };
  }

  const controller = new AbortController();
  const timeout = window.setTimeout(
    () => controller.abort(),
    options.timeoutMs ?? REQUEST_TIMEOUT_MS,
  );

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      method: "GET",
      headers: { Accept: "application/json" },
      signal: controller.signal,
    });

    if (!response.ok) {
      return {
        data: fallback,
        fromMock: true,
        error: `GET ${path} returned HTTP ${response.status}`,
        lastUpdated: timestamp,
      };
    }

    const payload: unknown = await response.json();
    const normalized = options.normalize ? options.normalize(payload) : (payload as T);

    if (normalized === null || normalized === undefined) {
      return {
        data: fallback,
        fromMock: true,
        error: `GET ${path} returned an unexpected response shape`,
        lastUpdated: timestamp,
      };
    }

    return { data: normalized, fromMock: false, error: null, lastUpdated: timestamp };
  } catch (cause: unknown) {
    return {
      data: fallback,
      fromMock: true,
      error: isAbortError(cause)
        ? `GET ${path} timed out`
        : `GET ${path} failed (${cause instanceof Error ? cause.message : "network error"})`,
      lastUpdated: timestamp,
    };
  } finally {
    window.clearTimeout(timeout);
  }
}
