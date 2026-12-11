export const ALERT_RULE_NAME_MAX_LENGTH = 150;
export const DEFAULT_ALERT_SEVERITY = "warning" as const;

export const RESERVED_WEBHOOK_HEADERS_REGEX =
  /^(?:host$|content-length$|content-type$|authorization$|connection$|transfer-encoding$|x-faultline-)/i;
