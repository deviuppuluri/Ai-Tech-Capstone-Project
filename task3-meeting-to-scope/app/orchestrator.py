# Task 3: Meeting to Scope - Orchestrator
import asyncio
import logging
from typing import Dict, Any, Optional
from dataclasses import dataclass

from app.models import Scope, Proposal, MeetingDiff
from app.agents.transcript_analyst import TranscriptAnalyst
from app.agents.feasibility_agent import FeasibilityAgent
from app.agents.estimator import EstimatorAgent
from app.agents.proposal_agent import ProposalAgent

logger = logging.getLogger(__name__)


class ScopingOrchestrator:
    """Orchestrates the meeting-to-scope workflow through multiple agents."""

    def __init__(self, knowledge_url: str = "http://localhost:8000"):
        self.transcript_analyst = TranscriptAnalyst()
        self.feasibility_agent = FeasibilityAgent(knowledge_url)
        self.estimator = EstimatorAgent()
        self.proposal_agent = ProposalAgent()

    async def process_initial_meeting(
        self,
        transcript: str,
        session_id: str = "1",
        meeting_number: int = 1,
    ) -> Dict[str, Any]:
        """Process an initial client meeting transcript."""
        logger.info(f"Processing initial meeting {session_id}")

        # Step 1: Analyze transcript
        logger.info("Step 1: Analyzing transcript...")
        analysis = await self.transcript_analyst.analyze_transcript(transcript, session_id)

        # Step 2: Extract requirements
        logger.info("Step 2: Extracting requirements...")
        requirements = await self.transcript_analyst.extract_concrete_requirements(transcript, session_id)

        if not requirements:
            logger.warning("No requirements extracted from transcript")
            return {
                "status": "error",
                "message": "Could not extract requirements from transcript",
            }

        # Step 3: Check feasibility
        logger.info("Step 3: Checking feasibility with Knowledge Brain...")
        feasibility = await self.feasibility_agent.assess_all_requirements(requirements)

        # Step 4: Create scope
        logger.info("Step 4: Creating scope...")
        scope = Scope(
            project_id=session_id,
            meeting_number=meeting_number,
            requirements=requirements,
            assumptions=["Client will provide timely feedback", "Requirements may evolve during development"],
            exclusions=["Custom third-party integrations not specified", "Features not discussed in meeting"],
            risks=["Requirements clarity may need improvement", "Estimates are preliminary"],
        )

        # Step 5: Generate estimates
        logger.info("Step 5: Generating estimates...")
        estimates = self.estimator.estimate_project(requirements, feasibility)
        scope.tasks = [
            type('TaskEstimate', (), e)() for e in estimates.get("tasks", [])
        ]

        # Step 6: Generate proposal
        logger.info("Step 6: Generating proposal...")
        proposal = self.proposal_agent.generate_proposal(
            scope=scope,
            meeting_context=f"Initial client meeting (Session {session_id})",
            title=f"Project Proposal - Session {session_id}",
        )

        return {
            "status": "success",
            "session_id": session_id,
            "meeting_number": meeting_number,
            "scope": scope.to_dict(),
            "proposal": proposal.to_dict() if proposal else None,
            "feasibility_summary": feasibility.get("summary", {}),
            "requires_client_review": True,
            "next_steps": [
                "Review scope and proposal with client",
                "Address any questions from feasibility assessment",
                "Get client approval",
                "Begin detailed planning",
            ],
        }

    async def process_followup_meeting(
        self,
        original_transcript: str,
        followup_transcript: str,
        original_scope: Dict[str, Any],
        session_id: str = "1",
        original_meeting_id: str = "1",
        followup_meeting_id: str = "2",
    ) -> Dict[str, Any]:
        """Process a follow-up meeting that modifies the original scope."""
        logger.info(f"Processing follow-up meeting for session {session_id}")

        # Step 1: Analyze follow-up transcript
        logger.info("Step 1: Analyzing follow-up transcript...")
        followup_analysis = await self.transcript_analyst.analyze_transcript(
            followup_transcript,
            f"{session_id}_followup"
        )

        # Step 2: Extract requirements from both meetings
        logger.info("Step 2: Comparing requirements...")
        original_requirements = await self.transcript_analyst.extract_concrete_requirements(
            original_transcript, original_meeting_id
        )
        followup_requirements = await self.transcript_analyst.extract_concrete_requirements(
            followup_transcript, f"{session_id}_followup"
        )

        # Step 3: Detect changes
        logger.info("Step 3: Detecting changes...")
        changes = self._detect_changes(original_requirements, followup_requirements)

        # Step 4: Create change summary
        logger.info("Step 4: Creating change summary...")
        change_summary = self.proposal_agent.generate_change_summary(
            original_scope=Scope(**original_scope),  # Reconstruct from dict
            changes=changes,
        )

        # Step 5: Update scope for follow-up
        logger.info("Step 5: Updating scope...")
        updated_scope = Scope(
            project_id=session_id,
            meeting_number=2,
            requirements=followup_requirements,
            assumptions=original_scope.get("assumptions", []),
            exclusions=original_scope.get("exclusions", []),
            risks=original_scope.get("risks", []),
        )

        # Step 6: Re-estimate
        feasibility = await self.feasibility_agent.assess_all_requirements(followup_requirements)
        estimates = self.estimator.estimate_project(followup_requirements, feasibility)
        updated_scope.tasks = [
            type('TaskEstimate', (), e)() for e in estimates.get("tasks", [])
        ]

        # Step 7: Calculate delta
        original_hours = Scope(**original_scope).total_likely_hours
        new_hours = updated_scope.total_likely_hours
        hour_delta = new_hours - original_hours

        # Update change info with scope impact
        for change in changes:
            if change.get("change_type") == "added":
                change["impact_on_estimate"] = f"+{hour_delta} hours"

        return {
            "status": "success",
            "session_id": session_id,
            "meeting_number": 2,
            "change_summary": change_summary,
            "changes_detected": len(changes),
            "changes": changes,
            "scope": updated_scope.to_dict(),
            "original_hours": original_hours,
            "new_hours": new_hours,
            "hour_delta": hour_delta,
            "requires_client_review": True,
            "additional_work": hour_delta > 0,  # New work requires extra billing
            "next_steps": [
                "Review changes with client",
                "Confirm additional work pricing if applicable",
                "Update project approval",
                "Proceed with updated scope",
            ] if hour_delta > 0 else [
                "Review updated requirements with client",
                "Confirm scope remains within budget",
                "Proceed with implementation",
            ],
        }

    def _detect_changes(
        self,
        original: list,
        updated: list,
    ) -> list:
        """Detect changes between two sets of requirements."""
        changes = []
        original_ids = {r.id for r in original}
        updated_ids = {r.id for r in updated}

        # New requirements
        for req in updated:
            if req.id not in original_ids:
                changes.append({
                    "requirement_id": req.id,
                    "change_type": "added",
                    "new_description": req.description,
                    "outside_scope": False,  # Would need original scope comparison
                })

        # Removed requirements
        for req in original:
            if req.id not in updated_ids:
                changes.append({
                    "requirement_id": req.id,
                    "change_type": "removed",
                    "old_description": req.description,
                    "outside_scope": False,
                })

        return changes

    async def generate_final_proposal(
        self,
        scope: Scope,
        meeting_context: str = "Final review",
    ) -> str:
        """Generate final human-approved proposal document."""
        proposal = self.proposal_agent.generate_proposal(
            scope=scope,
            meeting_context=meeting_context,
        )
        return self.proposal_agent.format_proposal(proposal)


# Singleton orchestrator
_orchestrator: Optional[ScopingOrchestrator] = None


def get_orchestrator(knowledge_url: str = "http://localhost:8000") -> ScopingOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = ScopingOrchestrator(knowledge_url)
    return _orchestrator