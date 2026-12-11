export const RESERVED_PROJECT_SLUGS = [
  "overview",
  "issues",
  "projects",
  "settings",
  "alerts",
  "incidents",
  "investigations",
  "performance",
  "members",
  "billing",
  "api",
  "auth",
  "new",
] as const;

export type ReservedProjectSlug = (typeof RESERVED_PROJECT_SLUGS)[number];

export function isReservedProjectSlug(slug: string): boolean {
  return RESERVED_PROJECT_SLUGS.includes(slug.toLowerCase() as ReservedProjectSlug);
}

export const PROJECT_NAME_MIN_LENGTH = 2;
export const PROJECT_NAME_MAX_LENGTH = 50;
export const PROJECT_EDIT_NAME_MAX_LENGTH = 150;
export const PROJECT_SLUG_MIN_LENGTH = 2;

export const DEFAULT_PROJECT_ENVIRONMENT = "production" as const;
export const DEFAULT_PROJECT_PLATFORM = "fastapi" as const;
export const RELEASE_TOKEN_LENGTH = 54;
