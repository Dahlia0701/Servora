# Servora AI | Integration Design

**Proposed integration with an existing repair-booking platform**

Servora AI currently simulates calls through a terminal. In the future, it can connect to a company's booking system and a telephony service without replacing its existing AI and scheduling logic. The interfaces below are proposed, not implemented.

## 1. Integration flow

```mermaid
flowchart TD
    A[Existing booking platform] <-->|Get visits / send schedule updates| B[Servora API - FastAPI]
    B <-->|Start calls / receive call events| C[Telephony provider]
    B <-->|Text input / agent response| D[Existing LangGraph workflow]
    D -->|Check and update bookings| E[(PostgreSQL)]
    D -->|Save conversations and decisions| F[(MongoDB)]
    D -->|Unclear or urgent cases| G[Human support]
    G -->|Review and resume| B
```

A telephony provider such as Twilio or Exotel could handle real calls. Customer speech is converted to text and passed to the existing Calling, Detail and Decision agents. The agent's response is converted back into speech. LangChain, Gemini, RAG and LangSmith can continue to work with the existing workflow.

## 2. APIs and webhooks

| Proposed interface | Purpose |
|---|---|
| Booking API: `GET /visits?date=YYYY-MM-DD`, `GET /technicians`, `GET /waiting-list` | Fetch tomorrow's visits, technician details and waiting customers. |
| Telephony API: `POST /calls` | Start an approved customer call using its visit ID. |
| Incoming webhook: `POST /webhooks/call-events` | Receive keypad input, transcribed speech or call status (e.g. no answer). |
| Servora API: `POST /visits/{id}/confirm`, `/cancel`, `/reschedule` | Apply booking actions using the existing Python rules and SQL transactions. |
| Outgoing webhook: `schedule.updated` | Notify the booking platform of committed schedule changes. |
| Human review API: `POST /human-reviews/{id}/resolve` | Record a reviewer decision and resume the pending workflow. |

## 3. Database design

| Database | Records |
|---|---|
| PostgreSQL | `customers`, `visits`, `technicians`, `waiting_list`, `call_responses`, `schedule`; proposed `outbox` for reliable update notifications. |
| MongoDB | `transcripts`, `extractions`, `decision_logs` for audit and human-review evidence. |

PostgreSQL remains the source of truth for the integrated booking workflow; the existing platform receives committed changes rather than making competing writes independently.

## 4. Failure handling

- **No response or API timeout:** Retry a limited number of times; send unresolved cases to human support.
- **Duplicate events:** Verify signed webhooks and use unique event IDs to avoid processing the same event twice.
- **Unavailable slot:** Keep the original booking when a reschedule fails; use PostgreSQL constraints and transaction rollback.
- **Failed schedule notification:** Save the update to an outbox in the booking transaction and retry delivery later.
- **Urgent, unclear or unknown questions:** Escalate for human review; respect do-not-call requests.
- **Restart or privacy risk:** Store durable conversation checkpoints, obtain call consent, use encrypted connections and restrict access to customer data.

> Scope: The API, real calls, webhook delivery, durable checkpoints and outbox are future integration work. The current project implements the text simulation and its AI, scheduling and audit logic.

Repository: [Dahlia0701/Servora](https://github.com/Dahlia0701/Servora)
