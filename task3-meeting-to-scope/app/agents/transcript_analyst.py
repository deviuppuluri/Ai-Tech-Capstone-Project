# Task 3: Meeting to Scope - Transcript Analyst Agent
import asyncio
import logging
import re
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime

from openai import AsyncOpenAI

from app.models import Requirement, RequirementStatus, RequirementType
from app.knowledge_client import get_knowledge_client

logger = logging.getLogger(__name__)


TRANSCRIPT_ANALYST_PROMPT = """You are a professional consultant analyzing a client meeting transcript.

Extract explicit requirements, decisions, and commitments made by the client. For each item:
1. What was specifically requested?
2. Who requested it? (Client, Consultant)
3. Was it confirmed or just mentioned?
4. Are there any deadlines or dates mentioned?
5. Are there any questions asked that need follow-up?

Be thorough - don't miss implicit requirements hidden in casual conversation.

Return JSON with the following structure:
{
  "requirements": [
    {
      "description": "What was requested",
      "speaker": "Who requested it",
      "status": "confirmed|mentioned|question",
      "priority": "low|medium|high|critical",
      "deadline": "ISO date or null",
      "notes": "Any additional context"
    }
  ],
  "questions": ["List of follow-up questions needed"],
  "decisions": ["Key decisions made in the meeting"],
  "commitments": ["What was committed to do"],
  "pain_points": ["Problems client wants solved"]
}

Focus on extracting concrete, actionable items. Skip casual chat, greetings, and small talk."""


class TranscriptAnalyst:
    """Agent that analyzes meeting transcripts and extracts requirements."""

    def __init__(self, openai_key: str = None, model: str = "gpt-4o"):
        self.client = AsyncOpenAI(api_key=openai_key or "")
        self.model = model
        self.knowledge_client = get_knowledge_client()

    async def analyze_transcript(self, transcript: str, session_id: str = "1") -> Dict[str, Any]:
        """Analyze a meeting transcript and extract structured information."""
        # For long transcripts, chunk and analyze
        if len(transcript) > 100000:  # > 100KB
            analysis = await self._analyze_in_chunks(transcript, session_id)
        else:
            analysis = await self._analyze_single(transcript, session_id)

        return analysis

    async def _analyze_single(self, transcript: str, session_id: str) -> Dict[str, Any]:
        """Analyze a single transcript."""
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": TRANSSCRIPT_ANALYST_PROMPT},
                {"role": "user", "content": f"Session ID: {session_id}\n\nTranscript:\n{transcript}"},
            ],
            temperature=0.1,
            max_tokens=4000,
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content
        import json
        return json.loads(content) if content else {}

    async def _analyze_in_chunks(self, transcript: str, session_id: str) -> Dict[str, Any]:
        """Analyze a long transcript in chunks for better handling."""
        # Split by speaker turns or sections
        chunks = self._split_transcript(transcript)

        all_requirements = []
        all_questions = []
        all_decisions = []
        all_commitments = []
        all_pain_points = []

        for i, chunk in enumerate(chunks):
            analysis = await self._analyze_single(
                chunk,
                f"{session_id}_chunk_{i+1}"
            )

            all_requirements.extend(analysis.get("requirements", []))
            all_questions.extend(analysis.get("questions", []))
            all_decisions.extend(analysis.get("decisions", []))
            all_commitments.extend(analysis.get("commitments", []))
            all_pain_points.extend(analysis.get("pain_points", []))

        # Merge and deduplicate
        seen_ids = set()
        unique_requirements = []
        for req in all_requirements:
            req_hash = hashlib.md5(req["description"].encode()).hexdigest()[:12]
            if req_hash not in seen_ids:
                seen_ids.add(req_hash)
                unique_requirements.append(req)

        return {
            "requirements": unique_requirements[:200],  # Limit for safety
            "questions": list(set(all_questions)),
            "decisions": list(set(all_decisions)),
            "commitments": list(set(all_commitments)),
            "pain_points": list(set(all_pain_points)),
        }

    def _split_transcript(self, transcript: str) -> List[str]:
        """Split transcript into manageable chunks."""
        # Simple split by paragraph or speaker
        paragraphs = transcript.strip().split('\n\n')
        chunks = []
        current_chunk = ""

        for para in paragraphs:
            if len(current_chunk) + len(para) > 8000:
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = para
            else:
                current_chunk += "\n\n" + para if current_chunk else para

        if current_chunk:
            chunks.append(current_chunk)

        return chunks if chunks else [transcript[:10000]]

    def extract_requirement_id(self, description: str, index: int) -> str:
        """Generate a stable ID for a requirement."""
        import hashlib
        clean_desc = re.sub(r'[^\w\s]', '', description.lower())[:50]
        hash_val = hashlib.md5(clean_desc.encode()).hexdigest()[:8]
        return f"REQ-{index+1:03d}-{hash_val}"

    async def extract_concrete_requirements(self, transcript: str, session_id: str = "1") -> List[Requirement]:
        """Extract concrete Requirement objects from transcript."""
        import hashlib

        analysis = await self.analyze_transcript(transcript, session_id)

        requirements = []
        for i, req_data in enumerate(analysis.get("requirements", [])):
            req_type = self._classify_requirement_type(req_data.get("description", ""))

            requirement = Requirement(
                id=self.extract_requirement_id(req_data.get("description", ""), i),
                description=req_data.get("description", ""),
                requirement_type=req_type,
                source=f"Meeting {session_id}: {req_data.get('speaker', 'client')}",
                status=RequirementStatus.CONFIRMED if req_data.get("status") == "confirmed" else RequirementStatus.NEEDS_CLARIFICATION,
                priority=req_data.get("priority", "medium"),
                requirement_id=req_data.get("requirement_id") if "requirement_id" in req_data else None,
                acceptance_criteria=[req_data.get("description", "")],  # Simple default
                notes=req_data.get("notes"),
            )
            requirements.append(requirement)

        return requirements

    def _classify_requirement_type(self, description: str) -> RequirementType:
        """Classify the type of requirement."""
        desc_lower = description.lower()

        if any(word in desc_lower for word in ["payment", "billing", "refund", "invoice", "price", "cost"]):
            return RequirementType.FEATURE  # Billing features
        if any(word in desc_lower for word in ["search", "filter", "sorting", "sort", "find", "locate"]):
            return RequirementType.FEATURE
        if any(word in desc_lower for word in ["design", "layout", "color", "theme", "style", "appearance"]):
            return RequirementType.DESIGN
        if any(word in desc_lower for word in ["integration", "connect", "api", "webhook", "sync"]):
            return RequirementType.INTEGRATION
        if any(word in desc_lower for word in ["bug", "error", "broken", "not working", "crash", "fail"]):
            return RequirementType.BUG_FIX
        if any(word in desc_lower for word in ["image", "photo", "video", "media", "upload", "download", "content"]):
            return RequirementType.CONTENT
        return RequirementType.UNKNOWN


import hashlib