# LangGraph workflow

```mermaid
flowchart TD
    START([Start per visit]) --> C{Check do-not-call}
    C -->|Allowed| A[Calling agent: menu]
    C -->|Opted out| P[Prepare human handoff]
    A -->|Wrong key or silence: first| A
    A -->|Wrong key or silence: second| P
    A -->|1 or 3| B[Detail agent: structured extraction]
    A -->|2 or safety signal| D[Decision agent: Python rules]
    B --> D
    B -->|No answer| P
    D -->|Question| R[RAG: retrieve FAQ select ID]
    R -->|Grounded answer| B
    R -->|Unknown| P
    D -->|Clarify, reschedule or alternate| B
    D -->|Urgent, opt-out, unclear or error| P
    D -->|Confirm, move or cancel| S[Save reason and outcome]
    P --> H[Interrupt: human review]
    H -->|Command resume| S
    S --> E([End visit])
    E -. after all original calls .-> W[Decision agent: fill waiting list]
    W --> F[Final technician schedule]
```

State includes visit ID, unique run ID, menu attempts, detail attempts, customer/agent messages, extracted details, route, result, human flag, reason, and human choice. PostgreSQL owns booking truth, MongoDB stores structured logs, and LangSmith traces nodes and model calls.
