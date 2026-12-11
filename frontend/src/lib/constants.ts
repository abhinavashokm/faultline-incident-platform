export const COPY_FEEDBACK_TIMEOUT_MS = 2000;
export const SEARCH_DEBOUNCE_MS = 300;
export const DEFAULT_API_DELAY_MS = 300;

export const TOAST_LIMIT = 3;
export const TOAST_DURATION_MS = 4000;

export const DEFAULT_STALE_TIME_MS = 5 * 60 * 1000;
export const INCIDENT_DETAIL_MAX_RETRIES = 2;

export const NAV_PROGRESS_INITIAL_PERCENT = 18;
export const NAV_PROGRESS_MAX_PERCENT = 85;
export const NAV_PROGRESS_MID_THRESHOLD_LOW = 50;
export const NAV_PROGRESS_MID_THRESHOLD_HIGH = 75;
export const NAV_PROGRESS_STEP_FAST = 12;
export const NAV_PROGRESS_STEP_MEDIUM = 6;
export const NAV_PROGRESS_STEP_SLOW = 2;
export const NAV_PROGRESS_TRICKLE_MS = 180;
export const NAV_PROGRESS_FINISH_DELAY_MS = 180;
export const NAV_PROGRESS_SAFETY_TIMEOUT_MS = 8000;

export const AUTH_ENDPOINTS = {
  LOGIN: "/api/v1/auth/login",
  REFRESH: "/api/v1/auth/refresh",
  SIGNUP: "/api/v1/auth/signup",
  VERIFY_EMAIL: "/api/v1/auth/verify-email",
  RESEND_VERIFICATION: "/api/v1/auth/resend-verification",
} as const;

export const PUBLIC_AUTH_PATHS = [
  AUTH_ENDPOINTS.LOGIN,
  AUTH_ENDPOINTS.REFRESH,
  AUTH_ENDPOINTS.SIGNUP,
  AUTH_ENDPOINTS.VERIFY_EMAIL,
  AUTH_ENDPOINTS.RESEND_VERIFICATION,
] as const;
