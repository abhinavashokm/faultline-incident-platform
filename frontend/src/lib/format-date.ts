const HAS_TIMEZONE_SUFFIX = /(?:Z|[+-]\d{2}:?\d{2})$/i;

/**
 * Parse a timestamp string or Date as an instant in UTC.
 * ISO strings without an explicit offset are treated as UTC rather than local time.
 */
export function parseUtcDate(value: string | Date | null | undefined): Date | null {
  if (value == null) return null;
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }
  if (typeof value !== "string") return null;

  const trimmed = value.trim();
  if (!trimmed) return null;

  const normalized =
    trimmed.includes("T") && !HAS_TIMEZONE_SUFFIX.test(trimmed) ? `${trimmed}Z` : trimmed;
  const parsed = new Date(normalized);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

export interface FormatDateOptions {
  timeZone?: string;
  includeSeconds?: boolean;
}

export function formatDateTime(
  value: string | Date | null | undefined,
  options: FormatDateOptions = {},
): string {
  const date = parseUtcDate(value);
  if (!date) return typeof value === "string" ? value : "";

  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: options.includeSeconds ? "medium" : "short",
    ...(options.timeZone ? { timeZone: options.timeZone } : {}),
  }).format(date);
}

export function formatDate(
  value: string | Date | null | undefined,
  options: Pick<FormatDateOptions, "timeZone"> = {},
): string {
  const date = parseUtcDate(value);
  if (!date) return typeof value === "string" ? value : "";

  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    ...(options.timeZone ? { timeZone: options.timeZone } : {}),
  }).format(date);
}
