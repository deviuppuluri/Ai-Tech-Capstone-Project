# Task 3: Meeting to Scope - FastAPI Application
from contextlib import asynccontextmanager
from datetime import datetime
import logging
import json
from typing import Optional, Dict, Any

from fastapi import FastAPI, HTTPException, UploadFile, File
from pydantic import BaseModel, Field
from enum import Enum

from app.orchestrator import get_orchestrator
from app.models import ImplementationType

logger = logging.getLogger(__name__)


class MeetingType(str, Enum):
    INITIAL = "initial"
    FOLLOWUP = "followup"


class MeetingInput(BaseModel):
    transcript: str
    session_id: str = "1"
    meeting_number: int = 1
    is_followup: bool = False
    original_session_id: Optional[str] = None
    original_meeting_number: Optional[int] = None


class TranscriptUpload(BaseModel):
    filename: str
    content: str


# In-memory storage for demonstration
# In production, use a database
class MeetingStore:
    def __init__(self):
        self.meetings: Dict[str, Dict[str, Any]] = {}
        self.scopes: Dict[str, Dict[str, Any]] = {}
        self.proposals: Dict[str, str] = {}

    def store_meeting(self, session_id: str, meeting_data: Dict[str, Any]) -> None:
        self.meetings[session_id] = meeting_data

    def get_meeting(self, session_id: str) -> Optional[Dict[str, Any]]:
        return self.meetings.get(session_id)

    def store_scope(self, session_id: str, scope_data: Dict[str, Any]) -> None:
        self.scopes[session_id] = scope_data

    def get_scope(self, session_id: str) -> Optional[Dict[str, Any]]:
        return self.scopes.get(session_id)

    def store_proposal(self, session_id: str, proposal: str) -> None:
        self.proposals[session_id] = proposal

    def get_proposal(self, session_id: str) -> Optional[str]:
        return self.proposals.get(session_id)


store = MeetingStore()

# FastAPI app
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Meeting-to-Scope API")
    yield
    logger.info("Shutting down Meeting-to-Scope API")


app = FastAPI(
    title="Meeting-to-Scope API",
    description="Transform client meeting transcripts into scopes of work and proposals",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health_check():
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}


@app.post("/meetings/process", response_model=Dict[str, Any])
async def process_meeting(input: MeetingInput):
    """Process a meeting transcript and generate initial scope."""
    orchestrator = get_orchestrator()

    if input.is_followup and input.original_session_id:
        # Get original meeting data
        original_meeting = store.get_meeting(input.original_session_id)
        if not original_meeting:
            raise HTTPException(status_code=404, detail="Original meeting not found")

        # Process follow-up
        result = await orchestrator.process_followup_meeting(
            original_transcript=original_meeting.get("transcript", ""),
            followup_transcript=input.transcript,
            original_scope=original_meeting.get("scope", {}),
            session_id=input.session_id,
            original_meeting_id=input.original_meeting_number or 1,
            followup_meeting_id=input.meeting_number,
        )
    else:
        # Process initial meeting
        result = await orchestrator.process_initial_meeting(
            transcript=input.transcript,
            session_id=input.session_id,
            meeting_number=input.meeting_number,
        )

    # Store result
    store.store_meeting(input.session_id, {
        "transcript": input.transcript,
        "process_result": result,
        "scope": result.get("scope", {}),
    })
    store.store_scope(input.session_id, result.get("scope", {}))

    return result


@app.post("/meetings/upload", response_model=Dict[str, Any])
async def upload_transcript(
    file: UploadFile = File(...),
    session_id: str = "1",
    meeting_number: int = 1,
):
    """Upload and process a transcript file."""
    content = await file.read()
    transcript = content.decode('utf-8')

    orchestrator = get_orchestrator()
    result = await orchestrator.process_initial_meeting(
        transcript=transcript,
        session_id=session_id,
        meeting_number=meeting_number,
    )

    store.store_meeting(session_id, {
        "filename": file.filename,
        "transcript": transcript,
        "scope": result.get("scope", {}),
    })

    return result


@app.get("/meetings/{session_id}", response_model=Dict[str, Any])
async def get_meeting(session_id: str):
    """Get meeting data by session ID."""
    meeting = store.get_meeting(session_id)
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


@app.get("/meetings/{session_id}/scope", response_model=Dict[str, Any])
async def get_scope(session_id: str):
    """Get the scope for a session."""
    scope = store.get_scope(session_id)
    if not scope:
        raise HTTPException(status_code=404, detail="Scope not found")
    return scope


@app.get("/meetings/{session_id}/proposal", response_model=str)
async def get_proposal(session_id: str):
    """Get the generated proposal for a session."""
    proposal = store.get_proposal(session_id)

    if not proposal:
        # Generate if not exists
        scope = store.get_scope(session_id)
        if not scope:
            raise HTTPException(status_code=404, detail="Scope not found")

        orchestrator = get_orchestrator()
        from app.models import Scope
        scope_obj = Scope(**scope)
        proposal = await orchestrator.generate_final_proposal(scope_obj)
        store.store_proposal(session_id, proposal)

    return proposal


@app.get("/meetings/{session_id}/proposal/text")
async def get_proposal_text(session_id: str):
    """Get proposal as plain text document."""
    proposal = store.get_proposal(session_id)

    if not proposal:
        scope = store.get_scope(session_id)
        if not scope:
            raise HTTPException(status_code=404, detail="Scope not found")

        orchestrator = get_orchestrator()
        from app.models import Scope
        scope_obj = Scope(**scope)
        proposal = await orchestrator.generate_final_proposal(scope_obj)
        store.store_proposal(session_id, proposal)

    return {"proposal": proposal, "format": "markdown"}


@app.post("/meetings/{session_id}/approve", response_model=Dict[str, Any])
async def approve_scope(session_id: str):
    """Mark scope as approved."""
    scope = store.get_scope(session_id)
    if not scope:
        raise HTTPException(status_code=404, detail="Scope not found")

    scope["approved"] = True
    scope["approved_at"] = datetime.utcnow().isoformat()
    store.store_scope(session_id, scope)

    # Generate final proposal
    orchestrator = get_orchestrator()
    from app.models import Scope
    scope_obj = Scope(**scope)
    proposal = await orchestrator.generate_final_proposal(scope_obj)
    store.store_proposal(session_id, proposal)

    return {
        "status": "approved",
        "session_id": session_id,
        "proposal_generated": True,
    }


@app.get("/implementations/{requirement_id}")
async def check_implementation(requirement_id: str):
    """Check if a requirement can be implemented with existing features."""
    orchestrator = get_orchestrator()

    # This would query the Knowledge Brain for implementation status
    # For now, return placeholder
    return {
        "requirement_id": requirement_id,
        "implementation_type": ImplementationType.PENDING_ANALYSIS.value,
        "confidence": 0.0,
        "message": "Run process_meeting first to check implementation status",
    }


# Example meeting transcripts for testing
EXAMPLE_TRANSCRIPTS = {
    "meeting_1": """Client: We need to improve our website search functionality. Customers are having trouble finding products.

Consultant: What specifically is the issue with the search?

Client: The results aren't relevant. When someone searches for "red shoes", they get everything in the catalog.

Consultant: Are there specific product attributes you'd like to filter by?

Client: Yes, we need to search by brand, category, price range, and color.

Consultant: Do you have a membership system where users can save favorites?

Client: Yes, but we haven't set up the search filters yet.

Consultant: Would you like me to show you how to configure search filtering in the admin panel, or do you need custom development?

Client: Let's start with what's available in the settings.""",

    "meeting_2": """Consultant: Hi again! I have the proposal for the search improvements.

Client: That looks good. We also need to add a newsletter signup form on the homepage.

Consultant: That's a new feature not in the original scope.

Client: Oh, I forgot about that. Can we add it?

Consultant: Yes, but it would be additional quoted work. Would you like me to provide a separate estimate?

Client: Please do. Also, can we make the logo click through to the homepage?

Consultant: That's likely a simple configuration option. Let me check the design settings.

Client: The timeline is also important. We need this ready for our holiday sale.

Consultant: Based on the original scope and these additions, I'll need to revise the timeline and estimate.""",

    "meeting_3": """Client: We've reviewed the updated scope. Let's confirm what's included.

Consultant: The search filters and homepage newsletter form are confirmed.

Client: What's the timeline?

Consultant: Development: 5-7 days, Testing: 2 days, Total: 1 week.

Client: Can we also add user reviews for products? That was mentioned in a previous discussion.

Consultant: That's outside the current approved scope. It would be additional quoted work.

Client: I see. Let's stick with the current scope for now.

Consultant: Great! The proposal is ready for your approval."""
}


@app.get("/examples")
async def get_examples():
    """Get example meeting transcripts."""
    return {
        "examples": {
            "initial_meeting": "meeting_1",
            "followup_meeting": "meeting_2",
            "conclusion_meeting": "meeting_3",
        },
        "description": "Use these IDs with the process endpoint for testing",
    }


@app.on_event("startup")
async def load_examples():
    """Load example meetings into store."""
    for session_id, transcript in EXAMPLE_TRANSCRIPTS.items():
        store.store_meeting(session_id, {
            "filename": f"{session_id}.txt",
            "transcript": transcript,
            "scope": {},
        })


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8001, reload=True)