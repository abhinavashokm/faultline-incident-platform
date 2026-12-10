export interface Project {
  id: string;
  name: string;
  slug: string;
  description?: string | null;
  platform?: string | null;
  status?: string;
  created_at?: string;
  updated_at?: string;
  dsn?: string;
  environment?: string;
  apiKey?: string;
  createdAt?: string;
  eventCount?: number;
}

export interface ProjectUpdate {
  name?: string;
  description?: string | null;
}

export interface ProjectApiKeyResponse {
  id: string;
  key_type: "ingest" | "release";
  dsn: string;
  last_used_at?: string | null;
  created_at: string;
}

export interface SdkConfig {
  name: string;
  installCommand: string;
  initSnippet: string;
  envSnippet: string;
  dsn: string;
  apiKey: string;
}

export interface LiveStatusEvent {
  status: "waiting" | "received";
  event?: {
    id: string;
    title: string;
    timestamp: string;
    ip: string;
  };
}

export interface TelemetryStatusResponse {
  lastTelemetryAt: string | null;
  lastErrorAt: string | null;
  lastPerfAt: string | null;
}

export interface SdkInstanceInfo {
  instanceId: string;
  environment: string;
  release: string | null;
  service: string | null;
  sdkVersion: string | null;
  queueDepth: number;
  lastHeartbeatAt: string;
}

export interface SdkHealthResponse {
  status: "connected" | "disconnected";
  activeInstances: number;
  lastHeartbeatAt: string | null;
  instances: SdkInstanceInfo[];
}
