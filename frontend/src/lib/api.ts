import type {
  DataHealth,
  Episode,
  HistoryPoint,
  LocationStatus,
  ModelEvaluation,
  Overview,
  WeatherPoint,
} from "../types/api";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status?: number,
    public readonly code?: string
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export class ApiConfigError extends ApiError {
  constructor(message: string) {
    super(message, 0, "CONFIG_ERROR");
    this.name = "ApiConfigError";
  }
}

declare global {
  interface Window {
    __AIRWATCH_CONFIG__?: {
      apiBaseUrl?: string;
    };
  }
}

export function resolveApiBaseUrl(): { url: string; error?: string } {
  // 1. Runtime config on window (supports moving static containers between environments)
  const runtimeConfig =
    typeof window !== "undefined"
      ? window.__AIRWATCH_CONFIG__?.apiBaseUrl
      : undefined;

  // 2. Meta tag runtime config
  const metaConfig =
    typeof document !== "undefined"
      ? document
          .querySelector('meta[name="airwatch-api-base-url"]')
          ?.getAttribute("content")
          ?.trim()
      : undefined;

  // 3. Build-time Vite environment variable
  const buildTimeRaw = (import.meta.env.VITE_API_BASE_URL ?? "").trim();

  const chosen = (runtimeConfig || metaConfig || buildTimeRaw || "").trim();
  const isProd = import.meta.env.PROD;

  if (!chosen) {
    if (isProd) {
      return {
        url: "",
        error:
          "Production API URL is not configured. Set VITE_API_BASE_URL or configure window.__AIRWATCH_CONFIG__.apiBaseUrl.",
      };
    }
    // Isolated local development default
    return { url: "http://localhost:8000" };
  }

  // Reject localhost in production builds unless specifically in dev mode
  const normalized = chosen.replace(/\/+$/, "");
  if (
    isProd &&
    (normalized.includes("://localhost") ||
      normalized.includes("://127.0.0.1") ||
      normalized.startsWith("localhost") ||
      normalized.startsWith("127.0.0.1"))
  ) {
    return {
      url: "",
      error:
        "Production frontend build cannot fall back to localhost. Set a valid public API origin.",
    };
  }

  // Relative path like /api is valid for same-origin proxy
  if (normalized.startsWith("/")) {
    return { url: normalized };
  }

  // Validate absolute URL
  try {
    const parsed = new URL(normalized);
    if (parsed.username || parsed.password) {
      return { url: "", error: "API base URL must not contain credentials." };
    }
    if (isProd && parsed.protocol !== "https:") {
      return {
        url: "",
        error: "Production API base URL must use HTTPS protocol.",
      };
    }
    if (!["http:", "https:"].includes(parsed.protocol)) {
      return {
        url: "",
        error: `Unsupported API base URL protocol: "${parsed.protocol}"`,
      };
    }
    return { url: normalized };
  } catch {
    return { url: "", error: `Malformed API base URL: "${normalized}"` };
  }
}

export function getApiConfigDiagnostics(): {
  resolvedUrl: string;
  hasError: boolean;
  errorMessage?: string;
  mode: string;
} {
  const { url, error } = resolveApiBaseUrl();
  return {
    resolvedUrl: url ? url.replace(/:[^:@]*@/, ":***@") : "",
    hasError: Boolean(error),
    errorMessage: error,
    mode: import.meta.env.MODE || (import.meta.env.PROD ? "production" : "development"),
  };
}

async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  const { url: base, error: configError } = resolveApiBaseUrl();
  if (configError) {
    throw new ApiConfigError(configError);
  }

  const cleanPath = path.startsWith("/") ? path : `/${path}`;
  const targetUrl = `${base}${cleanPath}`;

  try {
    const response = await fetch(targetUrl, {
      signal,
      headers: {
        Accept: "application/json",
      },
    });

    if (!response.ok) {
      let message = `AirWatch API returned ${response.status}`;
      let code: string | undefined;

      try {
        const body = (await response.json()) as {
          detail?: string | { detail?: string; code?: string };
          message?: string;
          code?: string;
        } | null;

        if (body) {
          if (typeof body.detail === "string") {
            message = body.detail;
          } else if (body.detail && typeof body.detail === "object") {
            message = body.detail.detail || message;
            code = body.detail.code;
          } else if (body.message) {
            message = body.message;
          }
          code = code || body.code;
        }
      } catch {
        // Response was not JSON
      }

      throw new ApiError(message, response.status, code);
    }

    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    if (signal?.aborted) {
      throw err;
    }
    throw new ApiError(
      err instanceof Error ? err.message : "Failed to communicate with AirWatch API"
    );
  }
}

export const api = {
  overview: (signal?: AbortSignal) => request<Overview>("/api/v1/overview", signal),
  locations: (signal?: AbortSignal) => request<LocationStatus[]>("/api/v1/locations", signal),
  latest: (signal?: AbortSignal) => request<LocationStatus[]>("/api/v1/air-quality/latest", signal),
  health: (signal?: AbortSignal) => request<DataHealth>("/api/v1/data-health", signal),
  episodes: (signal?: AbortSignal) => request<Episode[]>("/api/v1/episodes", signal),
  modelEvaluation: (signal?: AbortSignal) =>
    request<ModelEvaluation[]>("/api/v1/model-evaluation", signal),
  weather: (location: string, signal?: AbortSignal) =>
    request<WeatherPoint[]>(
      `/api/v1/weather/latest?location_id=${encodeURIComponent(location)}`,
      signal
    ),
  history: (location: string, days: number, signal?: AbortSignal) =>
    request<HistoryPoint[]>(
      `/api/v1/air-quality/history?location_id=${encodeURIComponent(location)}&days=${days}`,
      signal
    ),
};
