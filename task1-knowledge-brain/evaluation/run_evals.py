# Task 1: Knowledge Brain - Evaluation Suite
import asyncio
import json
import logging
import time
from dataclasses import dataclass, asdict
from typing import List, Optional
from datetime import datetime

from retrieval.rag import RAGPipeline
from retrieval.embeddings import EmbeddingService
from app.database import init_db

logger = logging.getLogger(__name__)


@dataclass
class EvalCase:
    id: str
    question: str
    expected_answer_contains: List[str]  # Keywords that should appear
    expected_sources: List[str]  # URLs or titles that should be cited
    category: str  # "factual", "procedural", "troubleshooting", "configuration"
    difficulty: str  # "easy", "medium", "hard"


@dataclass
class EvalResult:
    case_id: str
    question: str
    answer: str
    status: str
    confidence: float
    sources_cited: List[str]
    latency_ms: int
    passed: bool
    failure_reason: Optional[str] = None
    retrieval_relevance: float = 0.0
    citation_accuracy: float = 0.0


# Evaluation test cases - at least 20 per requirements
EVAL_CASES = [
    EvalCase(
        id="KB-001",
        question="How do I configure Stripe as a payment gateway in Brilliant Directories?",
        expected_answer_contains=["Stripe", "payment gateway", "configure", "settings"],
        expected_sources=["payment", "gateway", "stripe"],
        category="configuration",
        difficulty="easy",
    ),
    EvalCase(
        id="KB-002",
        question="What are the steps to create a membership plan?",
        expected_answer_contains=["membership", "plan", "create", "level"],
        expected_sources=["membership", "plan"],
        category="procedural",
        difficulty="easy",
    ),
    EvalCase(
        id="KB-003",
        question="How do I customize the homepage layout?",
        expected_answer_contains=["homepage", "layout", "customize", "widget"],
        expected_sources=["homepage", "layout", "design"],
        category="configuration",
        difficulty="medium",
    ),
    EvalCase(
        id="KB-004",
        question="Why are my emails not being sent from the system?",
        expected_answer_contains=["email", "send", "SMTP", "configuration", "test"],
        expected_sources=["email", "SMTP", "notification"],
        category="troubleshooting",
        difficulty="medium",
    ),
    EvalCase(
        id="KB-005",
        question="How to set up Google Analytics tracking?",
        expected_answer_contains=["Google Analytics", "tracking", "ID", "analytics"],
        expected_sources=["analytics", "google", "tracking"],
        category="configuration",
        difficulty="easy",
    ),
    EvalCase(
        id="KB-006",
        question="Can I import listings from a CSV file?",
        expected_answer_contains=["import", "CSV", "listings", "bulk"],
        expected_sources=["import", "CSV", "listing"],
        category="factual",
        difficulty="easy",
    ),
    EvalCase(
        id="KB-007",
        question="How do I enable SSL/HTTPS for my directory?",
        expected_answer_contains=["SSL", "HTTPS", "certificate", "secure"],
        expected_sources=["SSL", "HTTPS", "security"],
        category="configuration",
        difficulty="medium",
    ),
    EvalCase(
        id="KB-008",
        question="What is the process for refunding a member payment?",
        expected_answer_contains=["refund", "payment", "member", "transaction"],
        expected_sources=["refund", "payment", "billing"],
        category="procedural",
        difficulty="medium",
    ),
    EvalCase(
        id="KB-009",
        question="How to add custom fields to listing submission form?",
        expected_answer_contains=["custom field", "listing", "form", "submission"],
        expected_sources=["custom field", "listing", "form"],
        category="configuration",
        difficulty="medium",
    ),
    EvalCase(
        id="KB-010",
        question="Why is my homepage showing a 404 error?",
        expected_answer_contains=["404", "homepage", "error", "page not found"],
        expected_sources=["404", "error", "page"],
        category="troubleshooting",
        difficulty="hard",
    ),
    EvalCase(
        id="KB-011",
        question="How do I set up email templates for automated notifications?",
        expected_answer_contains=["email template", "notification", "automated", "customize"],
        expected_sources=["email", "template", "notification"],
        category="configuration",
        difficulty="medium",
    ),
    EvalCase(
        id="KB-012",
        question="What are the system requirements for running Brilliant Directories?",
        expected_answer_contains=["system requirement", "PHP", "MySQL", "server", "version"],
        expected_sources=["requirement", "system", "server"],
        category="factual",
        difficulty="easy",
    ),
    EvalCase(
        id="KB-013",
        question="How to configure reCAPTCHA on registration forms?",
        expected_answer_contains=["reCAPTCHA", "registration", "form", "spam", "Google"],
        expected_sources=["reCAPTCHA", "captcha", "registration"],
        category="configuration",
        difficulty="easy",
    ),
    EvalCase(
        id="KB-014",
        question="How do I create a coupon code for membership discounts?",
        expected_answer_contains=["coupon", "discount", "membership", "code", "promo"],
        expected_sources=["coupon", "discount", "promo"],
        category="procedural",
        difficulty="easy",
    ),
    EvalCase(
        id="KB-015",
        question="Can I use my own domain name with Brilliant Directories?",
        expected_answer_contains=["domain", "custom domain", "DNS", "CNAME", "subdomain"],
        expected_sources=["domain", "DNS", "custom domain"],
        category="factual",
        difficulty="easy",
    ),
    EvalCase(
        id="KB-016",
        question="How to backup and restore my directory data?",
        expected_answer_contains=["backup", "restore", "data", "database", "export"],
        expected_sources=["backup", "restore", "database"],
        category="procedural",
        difficulty="hard",
    ),
    EvalCase(
        id="KB-017",
        question="Why are my listing images not displaying correctly?",
        expected_answer_contains=["image", "display", "upload", "size", "format", "permission"],
        expected_sources=["image", "upload", "media"],
        category="troubleshooting",
        difficulty="medium",
    ),
    EvalCase(
        id="KB-018",
        question="How do I set up multi-language support for my directory?",
        expected_answer_contains=["language", "multi-language", "translation", "localization", "WPML"],
        expected_sources=["language", "translation", "localization"],
        category="configuration",
        difficulty="hard",
    ),
    EvalCase(
        id="KB-019",
        question="What is the difference between a category and a folder in the directory?",
        expected_answer_contains=["category", "folder", "difference", "hierarchy", "structure"],
        expected_sources=["category", "folder", "structure"],
        category="factual",
        difficulty="easy",
    ),
    EvalCase(
        id="KB-020",
        question="How to integrate Mailchimp for email marketing?",
        expected_answer_contains=["Mailchimp", "email marketing", "integration", "API key", "list"],
        expected_sources=["Mailchimp", "email", "integration"],
        category="configuration",
        difficulty="medium",
    ),
    EvalCase(
        id="KB-021",
        question="How do I enable and configure the review system for listings?",
        expected_answer_contains=["review", "rating", "listing", "enable", "moderate"],
        expected_sources=["review", "rating", "listing"],
        category="configuration",
        difficulty="medium",
    ),
    EvalCase(
        id="KB-022",
        question="What happens when a membership expires - does the listing get removed?",
        expected_answer_contains=["membership", "expire", "listing", "remove", "grace period", "downgrade"],
        expected_sources=["membership", "expire", "listing"],
        category="factual",
        difficulty="medium",
    ),
    EvalCase(
        id="KB-023",
        question="How to set up social login (Facebook, Google) for members?",
        expected_answer_contains=["social login", "Facebook", "Google", "OAuth", "authentication"],
        expected_sources=["social", "login", "Facebook", "Google"],
        category="configuration",
        difficulty="medium",
    ),
    EvalCase(
        id="KB-024",
        question="How do I create a custom page with specific content?",
        expected_answer_contains=["custom page", "page builder", "content", "widget", "template"],
        expected_sources=["page", "custom", "builder"],
        category="procedural",
        difficulty="easy",
    ),
    EvalCase(
        id="KB-025",
        question="Why is the search not returning expected results?",
        expected_answer_contains=["search", "index", "rebuild", "results", "configuration", "facet"],
        expected_sources=["search", "index", "results"],
        category="troubleshooting",
        difficulty="hard",
    ),
]


class Evaluator:
    """Run evaluation suite for Knowledge Brain."""

    def __init__(self):
        self.rag = RAGPipeline()
        self.embedder = EmbeddingService()

    async def run_all(self) -> dict:
        """Run all evaluation cases."""
        logger.info(f"Running {len(EVAL_CASES)} evaluation cases...")
        results = []

        for case in EVAL_CASES:
            result = await self._run_case(case)
            results.append(result)
            logger.info(f"{case.id}: {'PASS' if result.passed else 'FAIL'} - {result.failure_reason or 'OK'}")

        return self._summarize(results)

    async def _run_case(self, case: EvalCase) -> EvalResult:
        """Run a single evaluation case."""
        start = time.time()

        try:
            response = await self.rag.answer(case.question)

            # Check if answer contains expected keywords
            answer_lower = response.answer.lower()
            keywords_found = sum(
                1 for kw in case.expected_answer_contains
                if kw.lower() in answer_lower
            )
            keyword_coverage = keywords_found / len(case.expected_answer_contains) if case.expected_answer_contains else 1.0

            # Check if expected sources were cited
            cited_titles = [s.title.lower() for s in response.sources]
            sources_found = sum(
                1 for src in case.expected_sources
                if any(src.lower() in title for title in cited_titles)
            )
            source_coverage = sources_found / len(case.expected_sources) if case.expected_sources else 1.0

            # Determine pass/fail
            passed = (
                response.status.value == "answered" and
                keyword_coverage >= 0.5 and
                source_coverage >= 0.3 and
                response.confidence >= 0.3
            )

            failure_reason = None
            if response.status.value != "answered":
                failure_reason = f"Status: {response.status.value}"
            elif keyword_coverage < 0.5:
                failure_reason = f"Low keyword coverage: {keyword_coverage:.1%}"
            elif source_coverage < 0.3:
                failure_reason = f"Low source coverage: {source_coverage:.1%}"
            elif response.confidence < 0.3:
                failure_reason = f"Low confidence: {response.confidence:.2f}"

            return EvalResult(
                case_id=case.id,
                question=case.question,
                answer=response.answer,
                status=response.status.value,
                confidence=response.confidence,
                sources_cited=[s.title for s in response.sources],
                latency_ms=response.latency_ms,
                passed=passed,
                failure_reason=failure_reason,
                retrieval_relevance=sum(s.relevance for s in response.sources) / len(response.sources) if response.sources else 0,
                citation_accuracy=source_coverage,
            )

        except Exception as e:
            logger.exception(f"Error in eval case {case.id}")
            return EvalResult(
                case_id=case.id,
                question=case.question,
                answer="",
                status="error",
                confidence=0.0,
                sources_cited=[],
                latency_ms=int((time.time() - start) * 1000),
                passed=False,
                failure_reason=f"Exception: {str(e)}",
            )

    def _summarize(self, results: List[EvalResult]) -> dict:
        """Summarize evaluation results."""
        total = len(results)
        passed = sum(1 for r in results if r.passed)
        failed = total - passed

        avg_latency = sum(r.latency_ms for r in results) / total if total > 0 else 0
        avg_confidence = sum(r.confidence for r in results) / total if total > 0 else 0
        avg_relevance = sum(r.retrieval_relevance for r in results) / total if total > 0 else 0
        avg_citation = sum(r.citation_accuracy for r in results) / total if total > 0 else 0

        by_category = {}
        for r in results:
            case = next(c for c in EVAL_CASES if c.id == r.case_id)
            cat = case.category
            if cat not in by_category:
                by_category[cat] = {"total": 0, "passed": 0}
            by_category[cat]["total"] += 1
            if r.passed:
                by_category[cat]["passed"] += 1

        by_difficulty = {}
        for r in results:
            case = next(c for c in EVAL_CASES if c.id == r.case_id)
            diff = case.difficulty
            if diff not in by_difficulty:
                by_difficulty[diff] = {"total": 0, "passed": 0}
            by_difficulty[diff]["total"] += 1
            if r.passed:
                by_category[diff]["passed"] += 1

        return {
            "timestamp": datetime.utcnow().isoformat(),
            "total_cases": total,
            "passed": passed,
            "failed": failed,
            "pass_rate": round(passed / total * 100, 1) if total > 0 else 0,
            "avg_latency_ms": round(avg_latency),
            "avg_confidence": round(avg_confidence, 2),
            "avg_retrieval_relevance": round(avg_relevance, 3),
            "avg_citation_accuracy": round(avg_citation, 3),
            "by_category": by_category,
            "by_difficulty": by_difficulty,
            "results": [asdict(r) for r in results],
        }


async def main():
    """Main entry point for evaluation."""
    logging.basicConfig(level=logging.INFO)

    await init_db()

    evaluator = Evaluator()
    summary = await evaluator.run_all()

    # Save results
    with open("eval_results.json", "w") as f:
        json.dump(summary, f, indent=2)

    print("\n" + "="*50)
    print("EVALUATION SUMMARY")
    print("="*50)
    print(f"Total Cases: {summary['total_cases']}")
    print(f"Passed: {summary['passed']} ({summary['pass_rate']}%)")
    print(f"Failed: {summary['failed']}")
    print(f"Avg Latency: {summary['avg_latency_ms']}ms")
    print(f"Avg Confidence: {summary['avg_confidence']}")
    print(f"Avg Retrieval Relevance: {summary['avg_retrieval_relevance']}")
    print(f"Avg Citation Accuracy: {summary['avg_citation_accuracy']}")
    print("\nBy Category:")
    for cat, stats in summary["by_category"].items():
        rate = stats["passed"] / stats["total"] * 100 if stats["total"] > 0 else 0
        print(f"  {cat}: {stats['passed']}/{stats['total']} ({rate:.1f}%)")

    return summary


if __name__ == "__main__":
    asyncio.run(main())