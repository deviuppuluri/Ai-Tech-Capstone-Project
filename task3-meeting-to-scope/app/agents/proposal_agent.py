# Task 3: Meeting to Scope - Proposal Agent
import logging
from typing import Dict, Any, List
from datetime import datetime, timedelta

from app.models import Scope, Proposal, Requirement, RequirementStatus

logger = logging.getLogger(__name__)


PROPOSAL_TEMPLATE = """# {title}

## Executive Summary

{executive_summary}

{meeting_context}

## Scope and Deliverables

### Requirements

{requirements_table}

### Key Deliverables

{deliverables}

## Timeline and Milestones

{timeline}

## Estimated Effort

{hours_estimate}

## Assumptions

{assumptions}

## Exclusions

{exclusions}

## Client Responsibilities

{client_responsibilities}

## Risks and Open Questions

{risks}

## Next Steps

{next_steps}

---

*This proposal was generated based on client meeting discussions. All work requires human approval before client delivery.*

**Generated:** {generated_date}
**Project Lead:** [To be assigned]
**Contact:** [Project Manager Email]
"""

class ProposalAgent:
    """Agent that creates client-ready proposals from scope."""

    def __init__(self, hourly_rate: float = 75.0, currency: str = "USD"):
        self.hourly_rate = hourly_rate
        self.currency = currency

    def generate_proposal(
        self,
        scope: Scope,
        meeting_context: str = "Initial client meeting",
        title: str = "Project Proposal",
        executive_summary: str = None,
    ) -> Proposal:
        """Generate a client-ready proposal from a scope."""

        if not executive_summary:
            executive_summary = self._generate_executive_summary(scope, meeting_context)

        proposal = Proposal(
            scope=scope,
            title=title,
            executive_summary=executive_summary,
            timeline=self._generate_timeline(scope),
            pricing_assumptions=[
                f"Hourly rate: {self.currency} {self.hourly_rate}",
                "Estimate includes development, testing, and documentation",
                "Does not include third-party services or external integrations unless specified",
                "Travel and accommodation not included",
            ],
            client_responsibilities=[
                "Provide timely feedback on deliverables",
                "Approve requirements before development begins",
                "Provide access to required systems and data",
                "Participate in regular status meetings",
            ],
            next_steps=[
                "Review and approve this proposal",
                "Sign project agreement with terms and conditions",
                "Schedule project kickoff meeting",
                "Begin work according to approved timeline",
            ],
            approved=False,
        )

        return proposal

    def _generate_executive_summary(self, scope: Scope, meeting_context: str) -> str:
        """Generate executive summary based on scope."""
        confirmed = sum(1 for r in scope.requirements if r.status == RequirementStatus.CONFIRMED)
        needs_clarification = sum(1 for r in scope.requirements if r.status == RequirementStatus.NEEDS_CLARIFICATION)

        summary = f"""This proposal outlines the scope of work for addressing client requests discussed in the following meeting: {meeting_context}.

Key Points:
- **Total Requirements Identified:** {len(scope.requirements)}
- **Confirmed Requirements:** {confirmed}
- **Needs Clarification:** {needs_clarification}
- **Estimated Hours:** {scope.total_likely_hours} hours
- **Estimated Cost:** {self.currency} {scope.total_likely_hours * self.hourly_rate:,}

"""

        if needs_clarification > 0:
            summary += "The following items require additional clarification before development can begin:\n"
            for req in scope.requirements:
                if req.status == RequirementStatus.NEEDS_CLARIFICATION:
                    summary += f"- {req.description}\n"
            summary += "\n"

        return summary

    def _generate_timeline(self, scope: Scope, start_date: datetime = None) -> List[Dict[str, Any]]:
        """Generate a timeline of milestones."""
        if start_date is None:
            start_date = datetime.now() + timedelta(days=1)

        # Simple timeline based on hours (assuming 6-8 hours/day)
        total_days = (scope.total_high_hours + scope.total_low_hours) / 2 / 8

        milestones = []

        # Phase 1: Discovery & Planning
        milestones.append({
            "phase": "Discovery & Planning",
            "start": start_date.strftime("%Y-%m-%d"),
            "end": (start_date + timedelta(days=max(2, int(total_days * 0.15)))).strftime("%Y-%m-%d"),
            "duration_days": max(2, int(total_days * 0.15)),
            "deliverables": ["Requirements clarification", "Technical design", "Development plan"],
        })

        # Phase 2: Development
        milestones.append({
            "phase": "Development",
            "start": (start_date + timedelta(days=max(2, int(total_days * 0.15)))).strftime("%Y-%m-%d"),
            "end": (start_date + timedelta(days=int(total_days * 0.6))).strftime("%Y-%m-%d"),
            "duration_days": int(total_days * 0.6),
            "deliverables": ["Feature implementation", "Testing", "Documentation"],
        })

        # Phase 3: Review & Delivery
        milestones.append({
            "phase": "Review & Delivery",
            "start": (start_date + timedelta(days=int(total_days * 0.6) + 1)).strftime("%Y-%m-%d"),
            "end": (start_date + timedelta(days=int(total_days) + 1)).strftime("%Y-%m-%d"),
            "duration_days": max(3, int(total_days * 0.25)),
            "deliverables": ["Client review", "Revisions", "Final delivery"],
        })

        return milestones

    def _generate_requirements_table(self) -> str:
        """Generate requirements table placeholder."""
        return "(Requirements will be populated based on client meeting transcript)"

    def _generate_deliverables(self, scope: Scope) -> str:
        """Generate deliverables list."""
        items = []
        for req in scope.requirements[:5]:  # Top 5
            items.append(f"- {req.description}")
        if len(scope.requirements) > 5:
            items.append(f"- ... and {len(scope.requirements) - 5} more items")
        return "\n".join(items)

    def _generate_hours_estimate(self, scope: Scope) -> str:
        """Generate hours estimate section."""
        return f"""### Development Hours

| Estimate Type | Hours | Cost ({self.currency}) |
|--------------|-------|------------------------|
| Low Estimate | {scope.total_low_hours} | {self.currency} {scope.total_low_hours * self.hourly_rate:,} |
| Likely Estimate | {scope.total_likely_hours} | {self.currency} {scope.total_likely_hours * self.hourly_rate:,} |
| High Estimate | {scope.total_high_hours} | {self.currency} {scope.total_high_hours * self.hourly_rate:,} |

*Note: Estimates are based on requirements discussion. Final hours may vary based on changes during development.*"""

    def _generate_meeting_context(self, meeting_number: int = 1) -> str:
        """Generate meeting context section."""
        return f"""## Client Meeting Context

This proposal is based on discussion during **Meeting {meeting_number}**.

"""

    def format_proposal(self, proposal: Proposal) -> str:
        """Format proposal as a readable document."""
        # Generate requirements table
        req_table = "| ID | Requirement | Type | Status |\n|----|-------------|------|--------|\n"
        for req in proposal.scope.requirements:
            req_table += f"| {req.id} | {req.description[:50]}... | {req.requirement_type.value} | {req.status.value} |\n"

        return PROPOSAL_TEMPLATE.format(
            title=proposal.title,
            executive_summary=proposal.executive_summary,
            meeting_context=self._generate_meeting_context(proposal.scope.meeting_number),
            requirements_table=req_table,
            deliverables=self._generate_deliverables(proposal.scope),
            timeline=self._format_timeline(proposal.timeline),
            hours_estimate=self._generate_hours_estimate(proposal.scope),
            assumptions="\n".join(f"- {a}" for a in proposal.scoping.assumptions) if proposal.scope.assumptions else "- No additional assumptions",
            exclusions="\n".join(f"- {e}" for e in proposal.scope.exclusions) if proposal.scope.exclusions else "- No exclusions at this time",
            client_responsibilities="\n".join(f"- {c}" for c in proposal.client_responsibilities),
            risks="\n".join(f"- {r}" for r in proposal.risks) if proposal.risks else "- No known risks identified",
            next_steps="\n".join(f"{i+1}. {s}" for i, s in enumerate(proposal.next_steps)),
            generated_date=datetime.now().strftime("%Y-%m-%d"),
        )

    def _format_timeline(self, timeline: List[Dict[str, Any]]) -> str:
        """Format timeline as markdown table."""
        lines = ["| Phase | Start Date | End Date | Duration | Deliverables |", "|-------|------------|----------|----------|--------------|"]
        for phase in timeline:
            lines.append(f"| {phase['phase']} | {phase['start']} | {phase['end']} | {phase['duration_days']} days | {', '.join(phase['deliverables'][:2])} |")
        return "\n".join(lines)

    def generate_change_summary(
        self,
        original_scope: Scope,
        changes: List[Dict[str, Any]],
    ) -> str:
        """Generate summary of changes from follow-up meeting."""
        lines = [
            "# Change Summary",
            "",
            "## Changes from Meeting",
            "",
        ]

        added = [c for c in changes if c.get("change_type") == "added"]
        modified = [c for c in changes if c.get("change_type") == "modified"]
        removed = [c for c in changes if c.get("change_type") == "removed"]
        outside = [c for c in changes if c.get("outside_scope")]

        if added:
            lines.append("### New Items Added")
            for c in added:
                lines.append(f"- {c.get('new_description', 'New requirement')}")
            lines.append("")

        if modified:
            lines.append("### Modified Items")
            for c in modified:
                lines.append(f"- {c.get('old_description', '')} → {c.get('new_description', '')}")
            lines.append("")

        if removed:
            lines.append("### Removed Items")
            for c in removed:
                lines.append(f"- {c.get('old_description', 'Removed item')}")
            lines.append("")

        if outside:
            lines.append("### Potentially Out-of-Scope Items")
            lines.append("These items were discussed but not approved in the original scope:")
            for c in outside:
                lines.append(f"- {c.get('new_description', 'New item')}")
            lines.append("")
            lines.append("**These items should be quoted separately as additional work.**")

        return "\n".join(lines)