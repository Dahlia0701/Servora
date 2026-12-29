<div align="center">

# Servora AI

### AI-Powered Repair Visit Confirmation & Scheduling Agent

From multilingual customer conversations to verified technician schedules.

[Overview](#overview) · [Architecture](#architecture) · [Setup](#setup) · [Testing](#testing) · [Limitations](#limitations)

</div>

---

<a id="overview"></a>

## ✨ Overview

Servora AI is a Python-based AI workflow prototype developed for the Shramii AI/ML internship assignment. It simulates customer calls to confirm, cancel or reschedule appliance repair visits, collects service details in English, Hindi and Hinglish, answers supported questions, and safely updates technician schedules.

The system combines LLM-powered language understanding with deterministic booking rules. The demo starts with ten mock visits, three technicians, four waiting customers and four fixed time slots per technician.

### Core capabilities

| | Feature | What it does |
|---|---|---|
| 📞 | Visit confirmation | Simulates customer calls, keypad responses, silence and invalid-input retries. |
| 🧠 | Multilingual extraction | Uses Gemini and Pydantic to extract appliance, issue, landmark, preferred slot and customer intent. |
| 🔀 | Stateful orchestration | Uses LangGraph to route conversations, request clarification and pause for human review. |
| 📚 | Grounded FAQ retrieval | Retrieves relevant FAQ entries using embeddings and returns only approved stored answers. |
| 📅 | Technician scheduling | Checks availability, confirms or reschedules visits, and reserves free slots for waitlisted customers by priority. |
| 🛡️ | Booking integrity | Uses PostgreSQL transactions, row locking and partial composite unique indexes to prevent conflicting active reservations. |
| 👤 | Human intervention | Escalates unsupported, unclear, urgent or opted-out cases and records the review status. |
| 🔍 | Audit and observability | Stores transcripts, extractions and decisions in MongoDB; traces supported LLM and graph operations using LangSmith. |

> This is a text-based call simulation using fictional customer data. Real telephony, speech recognition and voice synthesis are proposed extensions, not implemented features.

<a id="architecture"></a>

## 🏗️ Architecture

The diagram shows the main conversation flow at a high level.

```mermaid
flowchart TD
    A[Scheduled visits] --> B[Calling agent]
    B -->|Confirm or reschedule| C[Detail agent - Gemini]
    B -->|Cancel| D[Decision agent]
    C --> D
    D -->|Booking decision| E[Update PostgreSQL]
    D -->|Customer question| F[FAQ answer using RAG]
    D -->|Unclear or urgent| G[Human review]
    F --> C
    E --> H[Save conversation and outcome]
    G --> H
    H --> I[MongoDB audit logs]
```

**LangGraph** controls the workflow, **LangChain** connects the AI components, and **LangSmith** traces execution. After all customer calls, the scheduler assigns available slots to waiting customers.

### Key design choices

- **AI interprets; code decides:** Gemini extracts customer details, while Python and PostgreSQL control bookings.
- **Grounded answers:** RAG retrieves relevant FAQs and Gemini selects an approved answer ID instead of inventing prices.
- **Safe scheduling:** PostgreSQL prevents double booking using availability checks, row locking, unique indexes and transactions.
- **Human review:** Unclear or unsupported cases are escalated rather than guessed.
- **Separate storage:** PostgreSQL manages bookings; MongoDB stores transcripts and decision logs.
- **Offline testing:** Predefined fixtures allow the same workflow to be tested without external APIs.

Detailed diagrams: [Workflow](docs/flow.md) · [Proposed integration design](docs/integration.md)

## 🛠️ Tech stack

| Layer | Technologies |
|---|---|
| Application | Python 3.11 / 3.12, CLI |
| AI & orchestration | LangGraph, LangChain, Google Gemini (configurable), Pydantic |
| Retrieval | Gemini embeddings (`gemini-embedding-001` by default), LangChain InMemoryVectorStore |
| Transactional storage | PostgreSQL 16, psycopg |
| Audit storage | MongoDB 7, PyMongo |
| Infrastructure | Docker, Docker Compose, python-dotenv |
| Observability | LangSmith |
| Testing | pytest, SQLite, offline fixtures |

## 📁 Project structure

```text
Servora-AI/
├── main.py                     # CLI, interactive and scripted conversations
├── config.py                   # Environment settings, timezone and slots
├── graph.py                    # LangGraph nodes, routing and human handoff
├── extract.py                  # Gemini extraction, schemas and safety guards
├── rag.py                      # FAQ retrieval and grounded answer selection
├── scheduler.py                # Priority-based waitlist assignment
├── db.py                       # PostgreSQL operations and MongoDB audit storage
├── schema.sql                  # Relational schema, keys and booking constraints
├── seed.py                     # Fictional customers, visits and technicians
├── queries.py                  # SQL schedule, transcripts and pending handoffs
├── setup_check.py              # Live connectivity and AI smoke checks
├── data/
│   ├── faq.md                  # Approved service FAQs
│   ├── scenarios.json          # Scripted conversations and expected outcomes
│   ├── samples.jsonl           # 10 labelled extraction examples
│   └── offline_fixtures.jsonl  # Additional deterministic test examples
├── tests/                      # Workflow, extraction and database tests
├── compose.yaml                # Local PostgreSQL and MongoDB services
├── .env.example                # Environment variable template
├── .gitignore
├── requirements.txt
└── pytest.ini
```

<a id="setup"></a>

## 🚀 Quick start

**Requirements:** Python 3.11 or 3.12, Docker Desktop with Docker Compose, and Google Gemini / LangSmith credentials for live mode.

### 1. Set up the Python environment

From the project root (macOS or Linux):

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### 2. Configure environment variables

If `.env` does not already exist, copy the template:

```bash
cp .env.example .env
```

Add your keys from [Google AI Studio](https://aistudio.google.com/apikey) and [LangSmith](https://smith.langchain.com/). Keep the database settings supplied in the template unless you change the Docker configuration.

```dotenv
GOOGLE_API_KEY=your_private_google_api_key
MODEL_NAME=your_accessible_gemini_model
EMBEDDING_MODEL=gemini-embedding-001

LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_private_langsmith_api_key
LANGSMITH_PROJECT=repair-voice-agent
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
INJECT_FAULT=false
```

Choose a Gemini model available to your account and the LangSmith endpoint appropriate for your workspace. Tracing can be disabled locally with `LANGSMITH_TRACING=false` when not required.

### 3. Start databases and verify connections

Open Docker Desktop, then run:

```bash
docker compose up -d --wait
docker compose ps
python setup_check.py
python seed.py
```

PostgreSQL is exposed locally on port **5433**, and MongoDB on port **27018**. Named Docker volumes retain data across normal container restarts.

### 4. Run Servora AI

```bash
python main.py --visit 10            # Interactive customer conversation
python main.py --batch               # Interactive calls and waitlist assignment
python main.py --scenario normal     # Scripted successful scenario (live services)
python main.py --scenario all        # All scripted scenarios
python main.py --finalize            # Assign free slots to waiting customers
python queries.py                    # Display database evidence
```

During interactive calls, enter **1** to confirm, **2** to cancel, or **3** to reschedule. A blank response simulates silence. At a handoff, choose `acknowledge` or `defer`.

For a fresh demo, `python main.py --scenario all --reset` resets and reseeds the project's mock data before running all scenarios. Use the reset option only on the intended isolated demo database.

### 5. Run without API keys or Docker

```bash
python main.py --offline --scenario all
python -m pytest -q
```

> Security: Never commit `.env`, real API keys or real customer information. The bundled databases use local development settings, not production security. The offline mode returns predefined fixture results for known messages, not actual Gemini predictions.

<a id="testing"></a>

## 🧪 Testing & environment

The corrected implementation passed 37 automated tests, including four additional regression tests and two live PostgreSQL and MongoDB integration tests, with no failed or skipped tests. All eight required assignment scenarios were also verified using live Gemini execution. Offline tests use deterministic fixtures, and the live database tests verify database behavior independently of LLM prediction quality.
| Area | What is verified |
|---|---|
| Conversation scenarios | Normal confirmations, invalid keys, silence, vague times, unavailable slots, urgent cases and human handoffs. |
| Structured extraction | Pydantic schema compliance, safety guards and predefined multilingual examples. |
| Booking correctness | Unique-index conflict rejection, rescheduling rollback and priority-based waitlist assignment. |
| Audit logging | Stored responses, decision records and repeat-event deduplication. |
| Live integrations | `setup_check.py` checks PostgreSQL, MongoDB, Gemini extraction and FAQ retrieval. |
| Observability | Successful and deliberately failed traces can be inspected in LangSmith after live execution. |


### Trace and database evidence

```bash
python main.py --scenario normal
python main.py --failed-trace
python queries.py
```

The failed-trace command intentionally raises a validation error to demonstrate inspection of failure paths. It is not an unexpected production error. In LangSmith, inspect the successful and failed runs in the configured project; share only verified traces containing mock data.

The query script retrieves tomorrow's active technician schedule, a conversation transcript and pending human handoffs.


## 🔍 LangSmith Traces

LangSmith is used to monitor workflow execution,
inspect LLM responses and debug errors.

| Trace | Description | Link |
|---|---|---|
| Successful execution | Demonstrates successful customer confirmation and booking workflow. | [View Trace](https://aws.smith.langchain.com/o/b08cd698-eacd-4115-b06a-2a1529e5ff8a/a/repair-voice-agent/projects/p/cd388c52-e885-44bc-a069-dcb418a5773c?peek=01a2c19a-2b86-76cf-8994-2f80e46649dd&peeked_trace=01a2c19a-2b86-76cf-8994-2f80e46649dd&start_time=2026-12-29T11%3A40%3A36.10296Z&peek_project=cd388c52-e885-44bc-a069-dcb418a5773c&peekedConversationId=10%3A2a7ca643c45f4a29bff007bc139e1f8f&trace_id=01a2c19a-2b86-76cf-8994-2f80e46649dd&run_id=01a2c19a-2b86-76cf-8994-2f80e46649dd) |
| Failed execution | Demonstrates an intentionally triggered Pydantic validation error for debugging. | [View Trace](https://aws.smith.langchain.com/o/b08cd698-eacd-4115-b06a-2a1529e5ff8a/a/repair-voice-agent/projects/p/cd388c52-e885-44bc-a069-dcb418a5773c?start_time=2026-12-29T11%3A42%3A19.70759Z&peek_project=cd388c52-e885-44bc-a069-dcb418a5773c&peek=01a2c19b-c03b-757a-884d-417c5cfa28a9&peeked_trace=01a2c19b-c03b-757a-884d-417c5cfa28a9) |

The failed trace was intentionally generated to
demonstrate error observability.


<a id="limitations"></a>

## 🔭 Limitations & future scope

| Current limitation | Planned direction |
|---|---|
| Calls are simulated through a terminal, with no actual audio or telephone integration. | Telephony gateway, speech-to-text, text-to-speech and authenticated event webhooks. |
| Booking data is seeded locally using fictional customers and fixed two-hour slots. | Integration with an existing booking platform, travel-time constraints and technician specialization. |
| Graph checkpoints and the FAQ vector index are in memory. | Durable checkpoints, persistent retrieval storage and restart-safe recovery. |
| PostgreSQL and MongoDB writes are not a single atomic distributed transaction. | Transactional outbox, idempotent event processing and audit-log reconciliation. |
| Scheduling locks all technician rows in a transaction; concurrent load has not been benchmarked. | More granular locking and concurrency/load testing. |
| Pydantic validates structure, not whether all extracted facts are correct; the small FAQ and keyword guard have limited coverage. | Labelled evaluation datasets, broader multilingual testing and measured extraction/retrieval quality. |
| No fine-tuning has been performed; JSONL examples demonstrate a possible training data format. | Evaluate prompting first, then consider fine-tuning if justified by evidence. |
| No production authentication, retention policy, call consent management or actual support dashboard. | Secure APIs, access controls, consent and privacy controls, with a human review interface. |


---

<div align="center">

Servora AI is an engineering prototype, not a production-ready dispatch or telephone service.

Built by Shruti Thakur · [GitHub](https://github.com/Dahlia0701)

</div>
