# AI Tech Consultant

An integrated AI system for software/service businesses that handles product knowledge, customer emails, and meeting-to-scope workflows.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    AI Tech Consultant                        │
├─────────────────────────────────────────────────────────────┤
│  Task 1: Knowledge Brain (Python)                           │
│  ├── RAG with multimodal support (text + images)            │
│  ├── Daily incremental ingestion from sitemap               │
│  ├── Clean REST API for downstream tasks                    │
│  └── Human escalation for unanswered questions              │
├─────────────────────────────────────────────────────────────┤
│  Task 2: Inbox Agent (TypeScript)                           │
│  ├── Email classification & knowledge retrieval             │
│  ├── Structured draft generation with citations             │
│  ├── Human review & feedback loop                           │
│  └── 20-consecutive-approval autonomy rule                  │
├─────────────────────────────────────────────────────────────┤
│  Task 3: Meeting to Scope (Python)                          │
│  ├── Multi-agent: Analyst → Feasibility → Scope → Estimate │
│  ├── Product capability checking via Task 1 API             │
│  ├── Follow-up meeting diff & change tracking               │
│  └── Human approval gate before client delivery             │
└─────────────────────────────────────────────────────────────┘
```

## Quick Start

```bash
# 1. Install dependencies
cd task1-knowledge-brain && pip install -r requirements.txt
cd ../task2-inbox-agent && npm install
cd ../task3-meeting-to-scope && pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env  # Add API keys

# 3. Run all services (from root)
docker-compose up --build
# OR run individually:
# Task 1: python -m app.main
# Task 2: npm run dev
# Task 3: python -m app.main
```

## Tasks Overview

### Task 1 - Knowledge Brain (`task1-knowledge-brain/`)
- **Source**: Brilliant Directories Solution Center (`support.brilliantdirectories.com/support/sitemap.xml`)
- **Features**: Web scraping, RAG with embeddings, multimodal image understanding, daily incremental updates, REST API
- **Run**: `python -m app.main` (FastAPI on port 8000)

### Task 2 - Inbox Agent (`task2-inbox-agent/`)
- **Language**: TypeScript (Node.js/Next.js)
- **Features**: Email classification, Knowledge Brain integration, draft generation, human review UI, feedback learning
- **Run**: `npm run dev` (Next.js on port 3000)

### Task 3 - Meeting to Scope (`task3-meeting-to-scope/`)
- **Language**: Python
- **Features**: Multi-agent orchestration, transcript analysis, feasibility checking, scope generation, change detection
- **Run**: `python -m app.main` (FastAPI on port 8001)

## Documentation

- [DESIGN.md](DESIGN.md) - Architecture decisions, dropped features, model choices
- [EVALS.md](EVALS.md) - Evaluation results, model comparisons, cost/latency metrics
- [AI_LOG.md](AI_LOG.md) - Key AI coding prompts and rejected suggestions

## Evaluation

Each task has 20+ test cases covering quality, cost, speed, and reliability. Run evaluations:

```bash
# Task 1
cd task1-knowledge-brain && python -m evaluation.run_evals

# Task 2
cd task2-inbox-agent && npm run test

# Task 3
cd task3-meeting-to-scope && python -m evaluation.run_evals
```