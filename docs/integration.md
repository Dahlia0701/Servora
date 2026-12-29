# Integration design (proposed, not implemented)

```mermaid
flowchart LR
  B[Existing booking platform] -->|GET tomorrow visits and waitlist| O[Agent orchestrator]
  O -->|POST signed call request| T[Telephony gateway]
  T -->|Signed webhook: DTMF speech no answer| O
  O -->|Conditional routing| L[LangGraph + LangChain]
  L -->|Read FAQ| R[Vector index]
  L -->|Transactional booking changes| P[(PostgreSQL)]
  L -->|Transcript and JSON logs| M[(MongoDB)]
  L -->|Unclear or urgent| H[Human support queue]
  P --> X[Transactional outbox]
  X -->|Signed schedule update webhook| B
  H -->|Authenticated review API| O
  L -. trace .-> S[LangSmith]
```

| Interface | Proposed contract |
|---|---|
| Booking platform reads | GET /visits?date=YYYY-MM-DD; GET /technicians; GET /waiting-list |
| Telephony | POST /calls (visit_id, consent reference, idempotency key); POST /webhooks/call-events (event_id, status, response) |
| Agent actions | POST /visits/{id}/confirm, /cancel, /reschedule; POST /human-reviews/{id}/resolve |
| Notification | Signed outbound schedule.updated webhook with event ID, version, visit ID and reason |
| Storage | PostgreSQL customers, visits, technicians, waiting_list, call_responses, schedule, proposed outbox; Mongo transcripts, extractions and decision_logs |

**Failure handling:** validate webhook signature and timestamp; de-duplicate event IDs; use bounded retries with backoff for timeouts and transient 429/5xx errors; do not retry invalid input indefinitely. Ack only after durable acceptance. On duplicate booking, retain old booking and offer alternatives. Use DB transaction and outbox to publish changes reliably. Reconcile logs asynchronously. Failed or unclear cases enter human queue; urgent cases have priority. Opt-out suppresses all future calls. Store persistent checkpoints, access controls, consent, retention limits and redact real customer PII before tracing; enforce encrypted transport. These are production design proposals, not claims of features in this local simulation.
