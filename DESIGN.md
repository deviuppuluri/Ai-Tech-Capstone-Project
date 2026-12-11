# AI Tech Consultant - Design Document

## The Problem

Software businesses need to deliver faster, cheaper, and more consistently. The bottleneck is not coding (which got 10-20x cheaper), but everything around it: knowing the product, answering customer questions, turning conversations into clear work, and estimating accurately.

A small business that paid $2,000 for a website change two years ago now pays nothing directly but spends hours figuring out how to update it themselves. The slow part is finding the right information, not writing the code.

## The Solution: Three Agents, One Knowledge Base

We built three connected systems that share a single Knowledge Brain, ensuring consistency and eliminating duplicate effort.

### Task 1: Knowledge Brain (Python)
The foundation. A RAG system that ingests the Brilliant Directories help center, understands images, and answers technical questions with citations. It stays fresh daily.

### Task 2: Inbox Agent (TypeScript)
Consumes the Knowledge Brain API to draft email replies. Learns from human feedback, with a 20-consecutive-approval rule for autonomous sending.

### Task 3: Meeting-to-Scope (Python)
Multi-agent system that turns meeting transcripts into scoped work, estimates, and proposals. Checks existing features to prevent scope creep.

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                        CLIENT INTERACTION                           │
├─────────────────────────────────────────────────────────────────────┤
│  Email Inbox  │  Client Meeting  │  Knowledge Chat                   │
│  (Task 2)    │  (Task 3)        │  (Task 1 API)                     │
└────────────────────────┬─────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────────┐
│                       KNOWLEDGE BRAIN (Task 1)                       │
│                                                                      │
│  Sitemap Crawler    │  Article Parser   │  Chunker    │  Vector DB   │
│  (polite, resumable)│  (HTML → text)    │  (512 tokens)│  (pgvector)  │
│                                                                      │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │                    RAG Pipeline                                │  │
│  │  Query → Retrieve → Rank → Generate → Cite → Return           │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                      │
│  REST API Endpoints:                                                 │
│  POST /query      - Answer a question                             │
│  POST /ingestion/run - Run crawler                                 │
│  POST /escalations - Create human escalation                       │
│  GET /stats       - Knowledge base statistics                     │
└─────────────────────────────────────────────────────────────────────┘
                         │
         ┌───────────────┼───────────────┐
         ▼               ▼               ▼
┌─────────────┐  ┌─────────────┐  ┌─────────────┐
│  TASK 2     │  │  TASK 3     │  │  External   │
│  Inbox Agent│  │  Meeting-   │  │  Systems    │
│             │  │  to-Scope   │  │             │
│ • Email     │  │             │  │             │
│   Classif.  │  │ • Transcript│  │             │
│ • Knowledge │  │   Analyst   │  │             │
│   Client    │  │ • Feasibil. │  │             │
│ • Drafting  │  │   Agent     │  │             │
│ • Feedback  │  │ • Estimator │  │             │
│ • Review UI │  │ • Proposal  │  │             │
│ • Autonomy  │  │   Agent     │  │             │
└─────────────┘  └─────────────┘  └─────────────┘
```

## Key Design Decisions

### 1. Shared Knowledge Brain API
Tasks 2 and 3 call the Knowledge Brain via API, not by copying code. This makes the knowledge service reusable by other applications and allows each task to evolve independently.

### 2. Multimodal Image Understanding
Screenshots in articles contain critical UI information. We store image metadata and descriptions from vision models, making them searchable alongside text.

### 3. Polite, Resumable Crawler
The crawler respects rate limits, retries with exponential backoff, and checkpoints progress. If interrupted, it can resume without reprocessing everything.

### 4. Daily Incremental Updates
The system checks the sitemap daily, finds changed pages via content hashing, and updates only what's necessary. Removed articles are deactivated.

### 5. Human Escalation Flow
When the system cannot answer with sufficient confidence, it escalates to a human expert. The expert's answer is stored and becomes part of the knowledge base.

### 6. Classification and Risk Assessment
Emails are classified into categories and risk levels. High-risk categories (refunds, complaints, quotes) always require human approval.

### 7. 20-Consecutive-Approval Rule
After 20 consecutive drafts approved without edits, a category becomes eligible for autonomous sending. Quality monitoring can revoke this privilege.

### 8. Multi-Agent for Meetings
Each meeting stage has a dedicated agent with a specific responsibility: transcript analysis, feasibility checking, estimation, and proposal writing.

### 9. Change Detection
Follow-up meetings are compared against the approved scope. Changes are identified, priced, and flagged for client approval.

## Model Choices

We use Claude models as the central intelligence:

| Component | Model | Rationale |
|-----------|-------|-----------|
| QA Generation | Claude 3.5 Haiku | Fast, cost-effective for text QA |
| Image Understanding | Claude 3.5 Sonnet | Better vision capabilities |
| Email Classification | GPT-4o-mini | Good balance of cost and accuracy |
| Draft Generation | GPT-4o | High quality structured output |
| Transcript Analysis | GPT-4o | Handles long context well |
| Proposal Generation | GPT-4o | Creates well-formatted documents |

## Features Dropped

- **Real-time email sending**: Would complicate the demo and add email provider integrations
- **User authentication**: Not required for the capstone scope
- **Real database persistence for Task 2**: We used SQLite for simplicity in demo
- **Scheduled task UI**: Admin endpoints are sufficient for demonstration
- **A/B testing of prompts**: Would add complexity beyond the 4-day limit

## What Happens When Things Go Wrong

1. **Knowledge Brain unavailable**: Inbox Agent drafts without evidence and flags for human review
2. **Transcript too long**: We chunk and analyze in stages, preserving context
3. **Low confidence answer**: Escalates to human expert with context
4. **Autonomy quality drops**: Counter resets and category re-review required
5. **Follow-up changes scope**: System detects and prices additional work

## Next Steps

1. Add caching layer for Knowledge Brain responses
2. Implement webhook integration for real email processing
3. Add user preferences for tone and response style
4. Create analytics dashboard for agent performance
5. Support multiple product knowledge bases per instance