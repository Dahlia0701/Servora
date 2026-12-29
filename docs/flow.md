# Servora AI | Workflow

Servora AI uses LangGraph to guide each simulated customer conversation, understand customer responses and safely update the technician schedule.

## Workflow diagram

```mermaid
flowchart TD
    A[Tomorrow's booked visits] --> B{Do-not-call check}
    B -->|Allowed| C[Calling agent]
    B -->|Opted out| H[Human review]

    C -->|Confirm or reschedule| D[Detail agent]
    C -->|Cancel or safety signal| E[Decision agent]
    C -->|Repeated invalid input or no answer| H

    D --> E
    D -->|No answer| H
    E -->|Booking decision| F[Update PostgreSQL]
    E -->|Missing or unclear details| D
    E -->|Customer question| G[FAQ answer using RAG]
    E -->|Urgent or unresolved| H

    G -->|Answer found| D
    G -->|Answer not found| H

    F --> I[Save outcome in MongoDB]
    H --> I
    I --> J[End visit]
    J -. After all calls .-> K[Assign available slots to waiting customers]
    K --> L[Final technician schedule]
```

## How it works

| Stage | What happens |
|---|---|
| Calling agent | After the do-not-call check, collects the customer response and retries an invalid key or silence once. |
| Detail agent | Uses LangChain, Gemini and Pydantic to extract appliance details, the problem, landmark and preferred time from customer text. |
| Decision agent | Applies Python rules to confirm, cancel or reschedule a visit after checking PostgreSQL availability. |
| RAG | Retrieves relevant FAQ entries and uses Gemini to select an approved answer. Unsupported questions go to a human. |
| Human review | LangGraph pauses and resumes the workflow after a reviewer acknowledges or defers an unclear, urgent or opted-out case. |
| Waitlist scheduling | After the original calls, available slots are tentatively reserved for eligible waiting customers by priority. |

## Data and safety

- **LangGraph:** Maintains conversation state and controls the next step, including clarification loops and human handoff.
- **PostgreSQL:** Stores customers, visits, call responses and schedules. Unique indexes, locking and transactions prevent overlapping active bookings for the same fixed slot.
- **MongoDB:** Saves transcripts, structured extractions and decision reasons for review.
- **LangSmith:** Traces supported AI and workflow operations for debugging.

If a customer rejects all offered alternative slots, the existing reservation is retained. Unclear replies or unsupported questions are not treated as confirmed bookings.

> The current project uses a text-based call simulation. Real telephone calls and speech processing are proposed in the [integration design](integration.md).
