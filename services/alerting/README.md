# Faultline Alerting & Notification Service

The Alerting & Notification Service manages alert rules, alert states, and notification delivery channels.
It operates as a unified service with two distinct internal modules/roles:
- **`ROLE=alerts`**: Evaluates alert rules from Kafka events (`issue-events`) and manages alert states. (`regression-events` is configured as a default topic name in settings but is not yet consumed.)
- **`ROLE=delivery`**: Reliably dispatches queued notifications to external channels (Slack, Webhooks) via an internal outbox pattern.
- **HTTP API**: Serves endpoints for alert rules, alerts, notification channels, and delivery history.

### Test a notification channel

Send an authenticated `POST /api/v1/projects/{project_id}/notification-channels/{channel_id}/test`
with an empty request body. The endpoint sends a sample using the saved webhook or email
settings, including for disabled channels. It returns `204` when the receiver accepts
the request, `404` for a channel outside the active workspace or project, `409` for
an unsupported channel type, or `502` on delivery failure. Test sends do not create an
alert or a delivery history entry.

Webhook tests and regular webhook alerts use the same sender. Configure the same
`ALERTING_WEBHOOK_ENCRYPTION_KEY` in the API and delivery worker. The sender POSTs JSON
to a public HTTPS destination with a five-second deadline and does not follow redirects.
The `X-Faultline-Signature` header contains `sha256=<hex digest>`, computed as HMAC-SHA256
over the exact request body using the signing secret returned at channel creation.
`X-Faultline-Delivery-Id` identifies the outbound delivery. Test requests use
`event_type: "notification.test"` with `project_id`, `channel_id`, and `message` fields.

### Edit or delete a notification channel

`PATCH /api/v1/projects/{project_id}/notification-channels/{channel_id}` accepts the
channel's existing `channel_type`, a `name` and `destination`, and an optional
`enabled` value. It returns the updated channel without credentials. For webhooks,
omit `auth` to keep saved authentication, pass `null` to remove it, or supply a
replacement. A changed webhook URL requires an explicit authentication choice.
The signing secret is retained.

`DELETE /api/v1/projects/{project_id}/notification-channels/{channel_id}` returns
`204` and uses the existing foreign-key cascades to remove rule associations and
deliveries, including delivery attempts. Both operations return `404` for channels
outside the authenticated workspace or requested project.
