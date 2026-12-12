# Task 3: Meeting to Scope - Estimator Agent
import logging
import re
from typing import Dict, Any, List
from dataclasses import dataclass

from app.models import Requirement, TaskEstimate, ImplementationType

logger = logging.getLogger(__name__)


ESTIMATOR_PROMPT = """You are a software development estimator. Based on task descriptions and implementation requirements, provide realistic hour estimates.

Consider:
- Discovery time (understanding requirements)
- Implementation time (coding)
- Testing time (unit tests, integration tests)
- Documentation time
- Any dependencies or blockers

Return JSON:
{
  "task_description": "What needs to be done",
  "low_estimate": X,
  "likely_estimate": Y,
  "high_estimate": Z,
  "assumptions": ["List of assumptions made"],
  "complexity_factors": ["Technical challenges", "Dependencies", "Risk factors"]
}

Default estimates for common task types:
- Using existing feature: 1-4 hours (configuration + testing)
- UI customization with settings: 4-8 hours
- Custom feature with API: 16-40 hours
- Complex integration: 24-80 hours
- Bug fix: 2-16 hours depending on complexity"""


class EstimatorAgent:
    """Agent that creates task breakdowns and estimates."""

    def __init__(self):
        self.default_estimates = {
            "configuration": {"low": 1, "medium": 2, "high": 4},
            "ui_customization": {"low": 4, "medium": 8, "high": 16},
            "custom_feature": {"low": 16, "medium": 32, "high": 80},
            "integration": {"low": 24, "medium": 40, "high": 120},
            "bug_fix": {"low": 2, "medium": 8, "high": 16},
            "content": {"low": 4, "medium": 12, "high": 24},
            "data_migration": {"low": 8, "medium": 24, "high": 48},
        }

    def estimate_requirement(self, requirement: Requirement, feasibility: Dict[str, Any]) -> TaskEstimate:
        """Create a task estimate for a requirement."""
        impl_type = feasibility.get("implementation_type", ImplementationType.CUSTOM_DEVELOPMENT)
        base_estimate = feasibility.get("hour_estimate", self.default_estimates["custom_feature"])

        # Add discovery time
        discovery_time = {"low": 2, "medium": 4, "high": 8}

        # Add testing time (20-30% of implementation)
        testing_multiplier = 1.25

        # Build estimate
        hour_estimate = {
            "low": int((base_estimate["low"] + discovery_time["low"]) * testing_multiplier),
            "medium": int((base_estimate["medium"] + discovery_time["medium"]) * testing_multiplier),
            "high": int((base_estimate["high"] + discovery_time["high"]) * testing_multiplier),
        }

        # Generate assumptions
        assumptions = self._generate_assumptions(requirement, impl_type, feasibility)

        # Generate dependencies
        dependencies = requirement.depends_on

        # Create task ID
        task_id = self._generate_task_id(requirement.id)

        return TaskEstimate(
            task_id=task_id,
            description=self._generate_task_description(requirement, impl_type),
            low_estimate=hour_estimate["low"],
            likely_estimate=hour_estimate["medium"],
            high_estimate=hour_estimate["high"],
            assumptions=assumptions,
            dependencies=dependencies,
        )

    def _generate_task_description(self, requirement: Requirement, impl_type: ImplementationType) -> str:
        """Generate a human-readable task description."""
        type_descriptions = {
            ImplementationType.EXISTING_FEATURE: f"Configure {requirement.description} using existing product settings",
            ImplementationType.EXISTS_WITH_LIMITATION: f"Implement {requirement.description} with available product limitations",
            ImplementationType.CUSTOM_DEVELOPMENT: f"Develop custom feature for {requirement.description}",
            ImplementationType.PENDING_ANALYSIS: f"Analyze requirements for {requirement.description}",
        }
        return type_descriptions.get(impl_type, f"Implement {requirement.description}")

    def _generate_assumptions(self, requirement: Requirement, impl_type: ImplementationType, feasibility: Dict[str, Any]) -> List[str]:
        """Generate assumptions for the task."""
        assumptions = []

        if impl_type == ImplementationType.EXISTING_FEATURE:
            assumptions.append("Feature is available in current product version")
            if feasibility.get("existing_feature_url"):
                assumptions.append(f"Feature documentation: {feasibility['existing_feature_url']}")
        elif impl_type == ImplementationType.CUSTOM_DEVELOPMENT:
            assumptions.append("Client has approved custom development scope")
            assumptions.append("Development environment is properly configured")
            assumptions.append("Integration requirements have been clarified")

        if requirement.priority == "high":
            assumptions.append("High-priority items may require expedited timeline")
        if requirement.priority == "critical":
            assumptions.append("Critical items require extensive testing and backup plan")

        assumptions.append(f"Task includes testing and documentation")
        assumptions.append("Changes require human review before deployment")

        return assumptions

    def _generate_task_id(self, requirement_id: str) -> str:
        """Generate a task ID from a requirement ID."""
        return requirement_id.replace("REQ-", "TASK-", 1)

    def estimate_project(self, requirements: List[Requirement], feast_assessments: Dict[str, Any]) -> Dict[str, Any]:
        """Estimate entire project scope."""
        tasks = []
        total_low = 0
        total_medium = 0
        total_high = 0

        for req in requirements:
            feasibility = assessments.get(req.id, {
                "implementation_type": ImplementationType.CUSTOM_DEVELOPMENT,
                "hour_estimate": {"low": 16, "medium": 32, "high": 40},
            })

            task = self.estimate_requirement(req, feasibility)
            tasks.append(task)
            total_low += task.low_estimate
            total_medium += task.likely_estimate
            total_high += task.high_estimate

        return {
            "project_name": "Client Project",
            "tasks": [t.to_dict() for t in tasks],
            "totals": {
                "low_hours": total_low,
                "medium_hours": total_medium,
                "high_hours": total_high,
            },
            "summary": {
                "total_tasks": len(tasks),
                "configuration_tasks": sum(1 for t in tasks if "configure" in t.description.lower()),
                "development_tasks": sum(1 for t in tasks if "custom" in t.description.lower()),
            },
        }

    def estimate_followup_changes(
        self,
        original_requirements: List[Requirement],
        followup_requirements: List[Requirement],
        changes: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Estimate impact of changes from follow-up meeting."""
        added_requirements = [r for r in followup_requirements if r.id not in [orig.id for orig in original_requirements]]
        removed_requirements = []  # Would need original comparison
        modified_requirements = []  # Would need diff logic

        added_tasks = []
        total_added_hours = 0

        for req in added_requirements:
            feasibility = {"implementation_type": ImplementationType.CUSTOM_DEVELOPMENT, "hour_estimate": {"low": 16, "medium": 32, "high": 48}}
            task = self.estimate_requirement(req, feasibility)
            added_tasks.append(task.to_dict())
            total_added_hours += task.likely_estimate

        return {
            "changes_detected": len(changes),
            "new_requirements": len(added_requirements),
            "added_hours": total_added_hours,
            "added_tasks": added_tasks,
            "summary": f"{len(added_requirements)} new items added, estimated +{total_added_hours} hours",
        }
