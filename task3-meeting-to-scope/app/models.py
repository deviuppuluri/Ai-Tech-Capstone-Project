# Task 3: Meeting to Scope - Domain Models
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID, uuid4


class RequirementStatus(str, Enum):
    CONFIRMED = "confirmed"
    PROPOSAL = "proposal"
    DISPUTED = "disputed"
    NEEDS_CLARIFICATION = "needs_clarification"


class RequirementType(str, Enum):
    FEATURE = "feature"
    CONTENT = "content"
    INTEGRATION = "integration"
    DESIGN = "design"
    CONFIGURATION = "configuration"
    BUG_FIX = "bug_fix"
    UNKNOWN = "unknown"


class ImplementationType(str, Enum):
    EXISTING_FEATURE = "existing_feature"
    CUSTOM_DEVELOPMENT = "custom_development"
    PENDING_ANALYSIS = "pending_analysis"


@dataclass
class Requirement:
    """A requirement extracted from client meeting."""
    id: str
    description: str
    requirement_type: RequirementType
    source: str  # Transcript reference
    status: RequirementStatus = RequirementStatus.NEEDS_CLARIFICATION
    priority: str = "medium"  # low, medium, high, critical
    requirement_id: Optional[str] = None  # For linking to previous requirements

    # Implementation details
    implementation_type: ImplementationType = ImplementationType.PENDING_ANALYSIS
    existing_feature_name: Optional[str] = None
    existing_feature_url: Optional[str] = None
    custom_dev_estimate_hours: Optional[Dict[str, int]] = None  # low, likely, high

    # Acceptance criteria
    acceptance_criteria: List[str] = field(default_factory=list)

    # Dependencies
    depends_on: List[str] = field(default_factory=list)
    blocks: List[str] = field(default_factory=list)

    # Notes
    notes: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "requirement_type": self.requirement_type.value,
            "source": self.source,
            "status": self.status.value,
            "priority": self.priority,
            "requirement_id": self.requirement_id,
            "implementation_type": self.implementation_type.value,
            "existing_feature_name": self.existing_feature_name,
            "existing_feature_url": self.existing_feature_url,
            "custom_dev_estimate_hours": self.custom_dev_estimate_hours,
            "acceptance_criteria": self.acceptance_criteria,
            "dependencies": self.depends_on,
            "blocks": self.blocks,
            "notes": self.notes,
        }


@dataclass
class TaskEstimate:
    """Estimated hours for a task."""
    task_id: str
    description: str
    low_estimate: int
    likely_estimate: int
    high_estimate: int
    assumptions: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "description": self.description,
            "low_estimate": self.low_estimate,
            "likely_estimate": self.likely_estimate,
            "high_estimate": self.high_estimate,
            "assumptions": self.assumptions,
            "dependencies": self.dependencies,
        }


@dataclass
class Scope:
    """Scope of work definition."""
    project_id: str
    meeting_number: int
    requirements: List[Requirement] = field(default_factory=list)
    tasks: List[TaskEstimate] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    exclusions: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)
    approved: bool = False

    @property
    def total_low_hours(self) -> int:
        return sum(t.low_estimate for t in self.tasks)

    @property
    def total_likely_hours(self) -> int:
        return sum(t.likely_estimate for t in self.tasks)

    @property
    def total_high_hours(self) -> int:
        return sum(t.high_estimate for t in self.tasks)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project_id": self.project_id,
            "meeting_number": self.meeting_number,
            "requirements": [r.to_dict() for r in self.requirements],
            "tasks": [t.to_dict() for t in self.tasks],
            "assumptions": self.assumptions,
            "exclusions": self.exclusions,
            "risks": self.risks,
            "total_hours": {
                "low": self.total_low_hours,
                "likely": self.total_likely_hours,
                "high": self.total_high_hours,
            },
            "approved": self.approved,
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class Change:
    """A change detected between meetings."""
    requirement_id: str
    change_type: str  # added, removed, modified
    old_description: Optional[str] = None
    new_description: Optional[str] = None
    impact_on_estimate: Optional[str] = None  # added_hours, removed_hours, modified
    outside_scope: bool = False  # New work not in original scope

    def to_dict(self) -> Dict[str, Any]:
        return {
            "requirement_id": self.requirement_id,
            "change_type": self.change_type,
            "old_description": self.old_description,
            "new_description": self.new_description,
            "impact_on_estimate": self.impact_on_estimate,
            "outside_scope": self.outside_scope,
        }


@dataclass
class MeetingDiff:
    """Changes between two meetings."""
    original_meeting_id: str
    followup_meeting_id: str
    changes: List[Change] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "original_meeting_id": self.original_meeting_id,
            "followup_meeting_id": self.followup_meeting_id,
            "changes": [c.to_dict() for c in self.changes],
        }


@dataclass
class Proposal:
    """Client-ready proposal document."""
    scope: Scope
    title: str
    executive_summary: str
    timeline: List[Dict[str, Any]] = field(default_factory=list)
    pricing_assumptions: List[str] = field(default_factory=list)
    client_responsibilities: List[str] = field(default_factory=list)
    next_steps: List[str] = field(default_factory=list)
    approved: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scope": self.scope.to_dict(),
            "title": self.title,
            "executive_summary": self.executive_summary,
            "timeline": self.timeline,
            "pricing_assumptions": self.pricing_assumptions,
            "client_responsibilities": self.client_responsibilities,
            "next_steps": self.next_steps,
            "approved": self.approved,
        }