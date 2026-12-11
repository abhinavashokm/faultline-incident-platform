function parsePositiveInt(raw: string | undefined, fallback: number): number {
  if (!raw) return fallback;
  const parsed = Number.parseInt(raw, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

function parseNonNegativeInt(raw: string | undefined, fallback: number): number {
  if (!raw) return fallback;
  const parsed = Number.parseInt(raw, 10);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : fallback;
}

function parseBoolean(raw: string | undefined, fallback: boolean): boolean {
  if (raw === undefined || raw === "") return fallback;
  return raw.toLowerCase() === "true";
}

export const env = {
  apiUrl: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
  ingestDsnHost: process.env.NEXT_PUBLIC_INGEST_DSN_HOST || "ingest.faultline.io",
  queryStaleTimeMs: parsePositiveInt(process.env.NEXT_PUBLIC_QUERY_STALE_TIME_MS, 300_000),
  queryRetry: parseNonNegativeInt(process.env.NEXT_PUBLIC_QUERY_RETRY, 1),
  enableQueryDevtools: parseBoolean(process.env.NEXT_PUBLIC_ENABLE_QUERY_DEVTOOLS, false),
  sdkFastPollIntervalMs: parsePositiveInt(process.env.NEXT_PUBLIC_SDK_FAST_POLL_INTERVAL_MS, 4_000),
  sdkSlowPollIntervalMs: parsePositiveInt(
    process.env.NEXT_PUBLIC_SDK_SLOW_POLL_INTERVAL_MS,
    30_000,
  ),
  defaultTracesSampleRate: process.env.NEXT_PUBLIC_DEFAULT_TRACES_SAMPLE_RATE || "1.0",
  enableDevDefaults: parseBoolean(
    process.env.NEXT_PUBLIC_ENABLE_DEV_DEFAULTS,
    process.env.NODE_ENV === "development",
  ),
  devLoginEmail: process.env.NEXT_PUBLIC_DEV_LOGIN_EMAIL || "",
  devLoginPassword: process.env.NEXT_PUBLIC_DEV_LOGIN_PASSWORD || "",
} as const;
