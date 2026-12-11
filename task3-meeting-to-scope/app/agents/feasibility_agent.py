# Task 3: Meeting to Scope - Feasibility Agent
import logging
from typing import Dict, Any, Optional
from dataclasses import dataclass

from app.models import Requirement, ImplementationType
from app.knowledge_client import get_knowledge_client

logger = logging.getLogger(__name__)


FEASIBILITY_PROMPT = """You are a product feasibility analyst. Based on the client's requirement and the product knowledge base, determine:

1. Does the product already have this capability through configuration or built-in features?
2. Would this require custom development?
3. What are the limitations if using existing features?
4. Are there any documented ways to achieve similar results?

Categories:
- EXISTING_FEATURE: Available through settings/configuration
- EXISTS_WITH_LIMITATION: Similar feature exists but with constraints
- CUSTOM_DEVELOPMENT: Requires new custom code
- NEEDS_CLARIFICATION: Cannot determine from available knowledge
- NOT_SUPPORTED: Product cannot do this

Return JSON:
{
  "implementation_type": "existing_feature|custom_development|...",
  "confidence": 0.0-1.0,
  "existing_feature_name": "Name if available",
  "existing_feature_url": "Documentation URL if available",
  "limitations": ["List of limitations if applicable"],
  "recommendation": "Suggested approach",
  "estimated_complexity": "small|medium|large",
  "hour_estimate": {"low": X, "medium": Y, "high": Z}
}"""


class FeasibilityAgent:
    """Agent that checks if requirements can be met with existing features."""

    def __init__(self, knowledge_url: str = "http://localhost:8000"):
        self.knowledge_client = get_knowledge_client(knowledge_url)

    async def assess_requirement(self, requirement: Requirement) -> Dict[str, Any]:
        """Assess the feasibility of a requirement."""
        # Build query based on requirement
        if requirement.requirement_type.value == "FEATURE":
            query = f"Does Brilliant Directories have a feature or setting for: {requirement.description}?"
        elif requirement.requirement_type.value == "INTEGRATION":
            query = f"Can Brilliant Directories integrate with or connect to: {requirement.description}?"
        elif requirement.requirement_type.value == "DESIGN":
            query = f"Can I customize or change the design/appearance for: {requirement.description}?"
        else:
            query = f"How to: {requirement.description}"

        result = await self.knowledge_client.query(query)

        if result.is_supported and result.confidence > 0.7:
            implementation_type = ImplementationType.EXISTING_FEATURE
            hour_estimate = {"low": 1, "medium": 2, "high": 4}
            estimation = "Using existing feature"
        elif result.confidence > 0.5:
            # Partial match - might be similar but not exact
            implementation_type = ImplementationType.EXISTS_WITH_LIMITATION
            hour_estimate = {"low": 2, "medium": 8, "high": 16}
            estimation = "Partial solution available, may need customization"
        else:
            implementation_type = ImplementationType.CUSTOM_DEVELOPMENT
            hour_estimate = {"low": 8, "medium": 16, "high": 32}
            estimation = "Would require custom development"

        return {
            "requirement_id": requirement.id,
            "implementation_type": implementation_type,
            "confidence": result.confidence,
            "existing_feature_name": result.feature_name,
            "existing_feature_url": result.feature_url,
            "answer_from_kb": result.answer,
            "limitations": [],
            "recommendation": estimation,
            "estimated_complexity": self._assess_complexity(implementation_type, requirement),
            "hour_estimate": hour_estimate,
            "needs_client_confirmation": implementation_type == ImplementationType.CUSTOM_DEVELOPMENT,
        }

    def _assess_complexity(self, impl_type: ImplementationType, requirement: Requirement) -> str:
        """Assess complexity based on implementation type and requirement."""
        if impl_type == ImplementationType.EXISTING_FEATURE:
            return "small"
        elif impl_type == ImplementationType.EXISTS_WITH_LIMITATION:
            return "medium"
        elif impl_type == ImplementationType.CUSTOM_DEVELOPMENT:
            if requirement.priority == "high" or requirement.priority == "critical":
                return "large"
            return "medium"
        return "medium"

    async def assess_all_requirements(self, requirements: list) -> Dict[str, Any]:
        """Assess feasibility of multiple requirements."""
        results = {}
        needs_custom_dev = []

        for req in requirements:
            result = await self.assess_requirement(req)
            results[req.id] = result

            if result["implementation_type"] == ImplementationType.CUSTOM_DEVELOPMENT:
                needs_custom_dev.append({
                    "requirement_id": req.id,
                    "description": req.description,
                    "hour_estimate": result["hour_estimate"],
                })

        return {
            "results": results,
            "needs_custom_development": needs_custom_dev,
            "can_implement_with_existing": len(needs_custom_dev) == 0,
            "summary": {
                "existing_features": sum(1 for r in results.values() if r["implementation_type"] == ImplementationType.EXISTING_FEATURE),
                "limited_features": sum(1 for r in results.values() if r["implementation_type"] == ImplementationType.EXISTS_WITH_LIMITATION),
                "custom_development": sum(1 for r in results.values() if r["implementation_type"] == ImplementationType.CUSTOM_DEVELOPMENT),
            }
        }

    def generate_summary(self, assessment_results: Dict[str, Any]) -> str:
        """Generate a human-readable summary of feasibility assessment."""
        summary = assessment_results["summary"]

        lines = [
            "## Feature Feasibility Assessment",
            "",
            f"Based on analysis of the Brilliant Directories knowledge base:",
            "",
            f"- **Features available through existing settings**: {summary['existing_features']}",
            f"- **Features with limitations**: {summary['limited_features']}",
            f"- **Features requiring custom development**: {summary['custom_development']}",
            "",
        ]

        if summary["custom_development"] > 0:
            lines.append("### Items Requiring Custom Development:")
            for item in assessment_results["needs_custom_development"]:
                lines.append(f"- {item['description']} (est. {item['hour_estimate']['low']}-{item['hour_estimate']['high']} hours)")
            lines.append("")
            lines.append("**These items should be quoted separately as they are outside standard product capabilities.**")

        return "\n".join(lines)