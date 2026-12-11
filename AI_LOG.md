# AI Tech Consultant - AI Interaction Log

## Five Most Useful Prompts to Claude

### 1. Repository Structure Design
**Prompt:** "Design a modular repository structure for a 3-part AI system with Python backend, TypeScript frontend, and shared knowledge base. Include tests, docs, and deployment configs."

**Why useful:** This gave me a proven structure that separated concerns cleanly, making each task independently runnable and testable.

### 2. FastAPI RAG Endpoint Design
**Prompt:** "Design a FastAPI endpoint for a RAG system that answers questions with citations. Include error handling, rate limiting, and proper response schema."

**Why useful:** Generated production-ready code with proper async handling, input validation, and clean API contracts that Tasks 2 and 3 could consume.

### 3. Multimodal Image Processing
**Prompt:** "Design a system to download, analyze, and store image metadata from web articles. Include base64 encoding, OpenAI vision API calls, and database storage."

**Why useful:** This solved the "images as input" requirement from the assignment, creating a reusable vision processing module.

### 4. Transcript-to-Scope Orchestration
**Prompt:** "Design a multi-agent system that takes client meeting transcripts and produces scoped requirements, estimates, and proposals. Include change detection for follow-up meetings."

**Why useful:** This broke a complex problem into logical stages (analysis → feasibility → estimation → proposal) with clear handoffs and human approval checkpoints.

### 5. PostgreSQL Schema for AI Applications
**Prompt:** "Design a PostgreSQL schema with pgvector extension for storing articles, embeddings, user feedback, and queries. Include appropriate indexes for fast retrieval."

**Why useful:** Created a schema that handled all entity relationships correctly, including proper foreign keys, full-text search compatibility, and vector similarity search.

---

## One Time I Rejected the AI's Answer

**Context:** When implementing the knowledge base ingestion, the initial code would download all images synchronously, which would have caused the crawler to fail on slow connections and potentially hit rate limits.

**AI's Suggested Solution:** "Download each image immediately after parsing the article, then process them with the vision model."

**Why I Rejected It:** This approach:
- Would cause the crawler to crash on large files or slow servers
- Didn't respect rate limits for image downloads
- Mixed ingestion (crawling) with processing (vision) unnecessarily
- Would fail if the vision API was temporarily unavailable

**What I Did Instead:** I modified the approach to:
1. Store image URLs with the article during ingestion
2. Process images in a separate async batch job with rate limiting
3. Update the database when processing completes
4. Include fallback descriptions if vision processing fails

This resulted in a more robust, resumable crawler that handles failures gracefully.