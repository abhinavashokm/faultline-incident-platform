# Faultline Database Schema

Visual reference for the Faultline logical data model. Each service owns its own PostgreSQL database and schema—there are no cross-service foreign keys.

Authoritative DBML source: [schema.dbml](./schema.dbml)

---

## 1. Control Plane (`control`)

Owns users, email verification codes, workspaces, memberships, projects, API keys, settings, releases, and deployments.

```mermaid
erDiagram
    control_users {
        uuid id PK
        citext email UK
        varchar password_hash
        varchar full_name
        varchar status
        timestamptz email_verified_at
        timestamptz password_changed_at
        timestamptz last_login_at
        timestamptz created_at
        timestamptz updated_at
    }

    control_email_verification_codes {
        uuid id PK
        uuid user_id FK
        char code_hash
        int attempts
        timestamptz expires_at
        timestamptz consumed_at
        timestamptz created_at
    }

    control_workspaces {
        uuid id PK
        varchar name
        varchar slug UK
        varchar status
        uuid created_by FK
        timestamptz created_at
        timestamptz updated_at
    }

    control_workspace_members {
        uuid id PK
        uuid workspace_id FK
        uuid user_id FK
        varchar role
        uuid invited_by FK
        timestamptz created_at
        timestamptz updated_at
    }

    control_projects {
        uuid id PK
        uuid workspace_id FK
        varchar name
        varchar slug
        text description
        varchar platform
        varchar status
        timestamptz archived_at
        uuid archived_by FK
        uuid created_by FK
        timestamptz created_at
        timestamptz updated_at
    }

    control_project_api_keys {
        uuid id PK
        uuid workspace_id
        uuid project_id FK
        varchar key_type
        char key_hash UK
        varchar key_prefix
        varchar public_key UK
        timestamptz last_used_at
        timestamptz revoked_at
        uuid created_by FK
        timestamptz created_at
    }

    control_project_settings {
        uuid id PK
        uuid workspace_id FK
        uuid project_id FK
        int retention_days
        int_array ignored_status_codes
        int version
        uuid updated_by FK
        timestamptz created_at
        timestamptz updated_at
    }

    control_releases {
        uuid id PK
        uuid workspace_id FK
        uuid project_id FK
        varchar version
        varchar commit_sha
        varchar artifact_ref
        uuid created_by_key_id FK
        timestamptz created_at
    }

    control_deployments {
        uuid id PK
        uuid workspace_id FK
        uuid project_id FK
        uuid release_id FK
        varchar environment
        varchar kind
        varchar status
        uuid rollback_of_deployment_id FK
        varchar external_run_id
        uuid deployed_by FK
        uuid deployed_by_key_id FK
        varchar failure_reason
        jsonb metadata
        timestamptz created_at
        timestamptz started_at
        timestamptz finished_at
    }

    control_users ||--o{ control_email_verification_codes : has
    control_users ||--o{ control_workspaces : creates
    control_users ||--o{ control_workspace_members : joins
    control_users ||--o{ control_workspace_members : invites
    control_workspaces ||--o{ control_workspace_members : has
    control_workspaces ||--o{ control_projects : owns
    control_users ||--o{ control_projects : creates
    control_users ||--o{ control_projects : archives
    control_projects ||--o{ control_project_api_keys : has
    control_users ||--o{ control_project_api_keys : creates
    control_projects ||--|| control_project_settings : configures
    control_users ||--o{ control_project_settings : updates
    control_projects ||--o{ control_releases : has
    control_project_api_keys ||--o{ control_releases : creates
    control_projects ||--o{ control_deployments : has
    control_releases ||--o{ control_deployments : deploys
    control_deployments ||--o| control_deployments : rolls_back
    control_users ||--o{ control_deployments : deploys
    control_project_api_keys ||--o{ control_deployments : triggers
```

---

## 2. Processing (`processing`)

Owns grouped issues, error events, 1-minute endpoint metric buckets, idempotent batch tracking, and regression records.

```mermaid
erDiagram
    processing_issues {
        uuid id PK
        uuid workspace_id
        uuid project_id
        char fingerprint
        smallint fingerprint_version
        varchar title
        varchar exception_type
        varchar culprit
        varchar level
        varchar status
        timestamptz first_seen_at
        timestamptz last_seen_at
        bigint occurrence_count
        bigint affected_users_count
        varchar first_release
        varchar last_release
        timestamptz resolved_at
        varchar resolved_in_release
        uuid resolved_by
        timestamptz created_at
        timestamptz updated_at
    }

    processing_error_events {
        uuid id PK
        uuid workspace_id
        uuid project_id
        uuid issue_id FK
        char fingerprint
        varchar event_type
        varchar level
        varchar exception_type
        varchar message
        jsonb stack_frames
        varchar service
        varchar route_template
        varchar http_method
        smallint status_code
        varchar environment
        varchar release
        char user_hash
        jsonb context
        timestamptz occurred_at
        timestamptz received_at
    }

    processing_metric_buckets {
        uuid workspace_id
        uuid project_id PK
        varchar environment PK
        varchar service PK
        varchar route_template PK
        varchar http_method PK
        varchar release PK
        timestamptz bucket_start PK
        bigint request_count
        bigint error_count
        jsonb status_counts
        bigint_array latency_histogram
        smallint histogram_version
        timestamptz updated_at
    }

    processing_processed_batches {
        uuid batch_id PK
        uuid workspace_id
        uuid project_id
        timestamptz processed_at
    }

    processing_regression_records {
        uuid id PK
        uuid project_id
        varchar endpoint
        varchar http_method
        varchar environment
        uuid baseline_release_id
        uuid detected_release_id
        varchar metric_name
        numeric baseline_value
        numeric observed_value
        numeric change_percent
        varchar status
        timestamp detected_at
        timestamp resolved_at
        jsonb evidence
    }

    processing_issues ||--o{ processing_error_events : groups
```

---

## 3. Alerting (`alerting`)

Owns alert rules, evaluation states, firing/resolved alerts, notification channels, deliveries, delivery attempts, and processed Kafka events.

```mermaid
erDiagram
    alerting_alert_rules {
        uuid id PK
        uuid workspace_id
        uuid project_id
        varchar name
        varchar rule_type
        jsonb conditions
        jsonb recovery_conditions
        varchar severity
        varchar environment
        boolean enabled
        int minimum_event_count
        int window_seconds
        int cooldown_seconds
        uuid created_by
        timestamp created_at
        timestamp updated_at
    }

    alerting_alert_states {
        uuid id PK
        uuid workspace_id
        uuid project_id
        uuid rule_id FK
        varchar deduplication_key
        varchar status
        timestamp first_triggered_at
        timestamp last_triggered_at
        timestamp last_evaluated_at
        timestamp updated_at
    }

    alerting_alerts {
        uuid id PK
        uuid workspace_id
        uuid project_id
        uuid rule_id FK
        uuid state_id FK
        varchar title
        varchar severity
        varchar status
        bigint occurrence_count
        timestamp first_triggered_at
        timestamp last_triggered_at
        uuid acknowledged_by
        timestamp acknowledged_at
        timestamp recovered_at
        jsonb details
        timestamp created_at
        timestamp updated_at
    }

    alerting_notification_channels {
        uuid id PK
        uuid workspace_id
        uuid project_id
        varchar name
        varchar channel_type
        text destination
        text credentials_encrypted
        varchar secret_reference
        boolean enabled
        timestamptz created_at
        timestamptz updated_at
    }

    alerting_alert_rule_channels {
        uuid id PK
        uuid rule_id FK
        uuid channel_id FK
        timestamptz created_at
    }

    alerting_deliveries {
        uuid id PK
        uuid workspace_id
        uuid project_id
        uuid alert_id FK
        uuid channel_id FK
        varchar idempotency_key UK
        varchar status
        int attempt_count
        timestamp next_attempt_at
        timestamp delivered_at
        text last_error
        jsonb payload
        timestamp created_at
        timestamp updated_at
    }

    alerting_delivery_attempts {
        uuid id PK
        uuid delivery_id FK
        int attempt_number
        varchar status
        int http_status_code
        text response_summary
        text error_message
        timestamp started_at
        timestamp finished_at
    }

    alerting_processed_events {
        uuid event_id PK
        uuid project_id
        varchar event_type
        timestamptz processed_at
    }

    alerting_alert_rules ||--o{ alerting_alert_states : tracks
    alerting_alert_rules ||--o{ alerting_alerts : triggers
    alerting_alert_states ||--o{ alerting_alerts : produces
    alerting_alert_rules ||--o{ alerting_alert_rule_channels : routes_to
    alerting_notification_channels ||--o{ alerting_alert_rule_channels : attached_to
    alerting_alerts ||--o{ alerting_deliveries : dispatches
    alerting_notification_channels ||--o{ alerting_deliveries : receives
    alerting_deliveries ||--o{ alerting_delivery_attempts : records
```

---

## 4. Incident (`incidents`)

Owns incident lifecycle records, linked issue/alert snapshots, and timeline entries.

```mermaid
erDiagram
    incidents_incidents {
        uuid id PK
        uuid workspace_id
        uuid project_id
        varchar title
        text description
        varchar severity
        varchar status
        uuid created_by
        uuid assigned_to
        timestamp started_at
        timestamp resolved_at
        timestamp closed_at
        timestamp created_at
        timestamp updated_at
    }

    incidents_incident_issues {
        uuid id PK
        uuid incident_id FK
        uuid issue_id
        varchar issue_title
        varchar error_type
        text error_message
        timestamp first_seen_at
        timestamp last_seen_at
        bigint occurrence_count
        timestamp snapshot_at
    }

    incidents_incident_alerts {
        uuid id PK
        uuid incident_id FK
        uuid alert_id
        varchar alert_title
        varchar severity
        varchar status
        timestamp triggered_at
        timestamp snapshot_at
    }

    incidents_incident_timeline {
        uuid id PK
        uuid incident_id FK
        uuid actor_id
        varchar event_type
        text message
        jsonb metadata
        timestamp created_at
    }

    incidents_incidents ||--o{ incidents_incident_issues : links
    incidents_incidents ||--o{ incidents_incident_alerts : links
    incidents_incidents ||--o{ incidents_incident_timeline : logs
```

---

## 5. Investigation (`investigation`)

Owns AI investigations, collected evidence references, recommended actions, and vector-indexed knowledge documents.

```mermaid
erDiagram
    investigation_investigations {
        uuid id PK
        uuid workspace_id
        uuid project_id
        varchar subject_type
        uuid subject_id
        jsonb subject_snapshot
        varchar status
        text summary
        text likely_cause
        varchar confidence_label
        varchar model_name
        timestamptz started_at
        timestamptz completed_at
        text error_message
        timestamptz created_at
    }

    investigation_evidence {
        uuid id PK
        uuid workspace_id FK
        uuid project_id FK
        uuid investigation_id FK
        varchar source_type
        uuid source_record_id
        text source_reference
        varchar collection_status
        text evidence_summary
        numeric relevance_score
        boolean cited_by_llm
        timestamptz collected_at
        jsonb metadata
    }

    investigation_recommendations {
        uuid id PK
        uuid workspace_id FK
        uuid project_id FK
        uuid investigation_id FK
        varchar action_type
        text description
        text rationale
        varchar priority
        varchar status
        timestamptz created_at
    }

    investigation_knowledge_documents {
        uuid id PK
        uuid workspace_id
        uuid project_id
        varchar title
        varchar source_type
        text source_uri
        varchar content_hash
        varchar status
        timestamptz updated_at
        timestamptz created_at
    }

    investigation_knowledge_chunks {
        uuid id PK
        uuid workspace_id FK
        uuid project_id
        uuid document_id FK
        int chunk_index
        text content
        varchar embedding_model
        vector embedding
        jsonb metadata
        timestamptz created_at
    }

    investigation_investigations ||--o{ investigation_evidence : gathers
    investigation_investigations ||--o{ investigation_recommendations : proposes
    investigation_knowledge_documents ||--o{ investigation_knowledge_chunks : splits_into
```
