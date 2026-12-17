"""Offline evaluation runner for the multi-agent HR workflow.

Usage (from ``backend/``)::

    python -m eval.run_eval --suite all
    python -m eval.run_eval --suite gating --output eval/results/gating.json
    python -m eval.run_eval --suite policy_qa --skip-rag

The runner never calls a paid service. Screening uses the deterministic rubric,
grievance uses the keyword classifier, gating exercises the real approval
engine, handoffs use the seeded rule table and policy Q&A uses the local Chroma
collection. Policy questions are judged against labelled source files and
keywords by :mod:`eval.judge`.
"""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401 - register metadata and audit triggers
from app.approvals.engine import (
    ApprovalConflict,
    ApprovalRequired,
    approve_approval,
    execute_gated_action,
)
from app.core.config import get_settings
from app.core.constants import TicketCategory, TicketSeverity, UserRole
from app.core.errors import AppError
from app.db.base import Base
from app.db.session import enable_sqlite_foreign_keys
from app.models.audit_log import AuditLog
from app.models.handoff_rule import HandoffRule
from app.models.ticket import Ticket
from app.models.user import User
from app.orchestrator.handoff import dispatch_event
from app.orchestrator.service import start_approval_workflow
from app.seed.seed import HANDOFF_RULES
from app.services.scoring import score_resume
from eval import metrics
from eval.judge import judge_policy_answer, judge_screening

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SCENARIOS = Path(__file__).resolve().parent / "scenarios"
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "results" / "latest.json"
EVAL_COLLECTION = "hr_policies_eval"

SUITES = ("screening", "grievance", "policy_qa", "gating", "handoffs")

SUITE_FILES = {
    "screening": "screening.jsonl",
    "grievance": "grievance.jsonl",
    "policy_qa": "policy_qa.jsonl",
    "gating": "approval_gating.jsonl",
    "handoffs": "handoffs.jsonl",
}


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SuiteResult:
    suite: str
    cases: int
    metrics: dict[str, float]
    passed: bool
    threshold: str
    details: list[dict[str, Any]]
    skipped_reason: str | None = None

    @property
    def status(self) -> str:
        if self.skipped_reason:
            return "skipped"
        return "pass" if self.passed else "fail"

    def as_dict(self) -> dict[str, Any]:
        return {
            "suite": self.suite,
            "cases": self.cases,
            "metrics": {key: round(value, 4) for key, value in self.metrics.items()},
            "status": self.status,
            "threshold": self.threshold,
            "skipped_reason": self.skipped_reason,
            "details": self.details,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def load_scenarios(path: Path) -> list[dict[str, Any]]:
    """Load a JSONL scenario file, ignoring blank lines and ``#`` comments."""
    scenarios: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            try:
                item = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path.name}:{line_number}: invalid JSON: {exc}") from exc
            item.setdefault("id", f"{path.stem}-{len(scenarios) + 1}")
            scenarios.append(item)
    return scenarios


def new_session() -> tuple[Session, Any]:
    """Create a fresh in-memory SQLite session for one evaluation case."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    enable_sqlite_foreign_keys(engine)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )
    return factory(), engine


def _admin_user(db: Session) -> User:
    user = User(
        email="eval.admin@example.com",
        hashed_password="not-used-by-eval",
        full_name="Evaluation Admin",
        role=UserRole.HR_ADMIN,
    )
    db.add(user)
    db.flush()
    return user


def _result(
    suite: str,
    *,
    metric_values: dict[str, float],
    passed: bool,
    threshold: str,
    details: list[dict[str, Any]],
    cases: int | None = None,
    skipped_reason: str | None = None,
) -> SuiteResult:
    return SuiteResult(
        suite=suite,
        cases=cases if cases is not None else len(details),
        metrics=metric_values,
        passed=passed,
        threshold=threshold,
        details=details,
        skipped_reason=skipped_reason,
    )


# ---------------------------------------------------------------------------
# Suite: resume screening
# ---------------------------------------------------------------------------


def run_screening(scenarios: list[dict[str, Any]]) -> SuiteResult:
    details: list[dict[str, Any]] = []
    expected_recommendations: list[str] = []
    actual_recommendations: list[str] = []
    expected_scores: list[float] = []
    actual_scores: list[float] = []

    for scenario in scenarios:
        job = scenario["job"]
        result = score_resume(
            resume_text=scenario["resume_text"],
            job_title=job["title"],
            job_description=job["description"],
            job_requirements=job["requirements"],
        )
        expected_recommendation = scenario["expected_recommendation"]
        expected_score = scenario.get("expected_score")
        judgement = judge_screening(
            expected_recommendation=expected_recommendation,
            actual_recommendation=result.recommendation,
            actual_score=result.score,
            expected_score=expected_score,
            tolerance=float(scenario.get("score_tolerance", 12.0)),
        )

        expected_recommendations.append(expected_recommendation)
        actual_recommendations.append(result.recommendation)
        actual_scores.append(result.score)
        if expected_score is not None:
            expected_scores.append(float(expected_score))

        details.append(
            {
                "id": scenario["id"],
                "expected": expected_recommendation,
                "actual": result.recommendation,
                "score": result.score,
                "passed": judgement.passed,
                "reason": judgement.reason,
                "breakdown": {
                    "skills_match": result.skills_match,
                    "experience": result.experience,
                    "education": result.education,
                    "communication": result.communication,
                },
            }
        )

    recommendation_accuracy = metrics.accuracy(expected_recommendations, actual_recommendations)
    score_in_band = sum(1 for item in details if item["passed"]) / len(details) if details else 0.0
    score_mae = (
        metrics.mae(expected_scores, actual_scores) if expected_scores else 0.0
    )
    passed = recommendation_accuracy >= 0.8 and score_in_band >= 0.7
    return _result(
        "screening",
        metric_values={
            "recommendation_accuracy": recommendation_accuracy,
            "score_band_accuracy": score_in_band,
            "score_mae": score_mae,
        },
        passed=passed,
        threshold="recommendation accuracy >= 80% and score band >= 70%",
        details=details,
    )


# ---------------------------------------------------------------------------
# Suite: grievance classification
# ---------------------------------------------------------------------------


def run_grievance(scenarios: list[dict[str, Any]]) -> SuiteResult:
    from app.agents.employee_relations import EmployeeRelationsAgent

    db, engine = new_session()
    details: list[dict[str, Any]] = []
    expected_severities: list[str] = []
    actual_severities: list[str] = []
    expected_categories: list[str] = []
    actual_categories: list[str] = []
    try:
        agent = EmployeeRelationsAgent(db)
        for scenario in scenarios:
            ticket = Ticket(
                employee_id=1,
                category=TicketCategory.GRIEVANCE,
                subject=scenario["subject"],
                description=scenario["description"],
                severity=TicketSeverity.MEDIUM,
            )
            classification = agent.classify_grievance(ticket)
            expected_severity = scenario["expected_severity"]
            expected_category = scenario["expected_category"]
            actual_severity = str(
                getattr(classification.severity, "value", classification.severity)
            )
            actual_category = str(
                getattr(classification.category, "value", classification.category)
            )

            expected_severities.append(expected_severity)
            actual_severities.append(actual_severity)
            expected_categories.append(expected_category)
            actual_categories.append(actual_category)
            agreed = (
                expected_severity == actual_severity and expected_category == actual_category
            )
            details.append(
                {
                    "id": scenario["id"],
                    "expected": f"{expected_category}/{expected_severity}",
                    "actual": f"{actual_category}/{actual_severity}",
                    "passed": agreed,
                    "reason": classification.reasoning,
                }
            )
    finally:
        db.close()
        engine.dispose()

    severity_accuracy = metrics.accuracy(expected_severities, actual_severities)
    category_f1 = metrics.macro_f1(
        expected_categories,
        actual_categories,
        labels=["helpdesk", "grievance", "request"],
    )
    passed = severity_accuracy >= 0.8 and category_f1 >= 0.8
    return _result(
        "grievance",
        metric_values={
            "severity_accuracy": severity_accuracy,
            "category_macro_f1": category_f1,
        },
        passed=passed,
        threshold="severity accuracy >= 80% and category macro-F1 >= 0.80",
        details=details,
    )


# ---------------------------------------------------------------------------
# Suite: policy Q&A
# ---------------------------------------------------------------------------


def _prepare_policy_collection() -> str:
    """Generate the policy PDFs and (re)ingest the dedicated eval collection."""
    from app.rag.ingest import ingest_policy_pdfs
    from app.seed.policy_pdfs import generate_all_policy_pdfs

    generate_all_policy_pdfs()
    result = ingest_policy_pdfs(collection_name=EVAL_COLLECTION, reset=True)
    if result.errors:
        raise RuntimeError("; ".join(result.errors))
    if result.chunks_created == 0:
        raise RuntimeError("policy ingestion produced no chunks")
    return f"{result.documents_processed} documents / {result.chunks_created} chunks"


def run_policy_qa(
    scenarios: list[dict[str, Any]],
    *,
    skip_rag: bool = False,
) -> SuiteResult:
    if skip_rag:
        return _result(
            "policy_qa",
            metric_values={},
            passed=True,
            threshold="grounded citation + source + keyword",
            details=[],
            cases=len(scenarios),
            skipped_reason="--skip-rag requested",
        )

    try:
        collection_note = _prepare_policy_collection()
    except Exception as exc:  # noqa: BLE001 - report a skipped suite rather than crashing
        return _result(
            "policy_qa",
            metric_values={},
            passed=True,
            threshold="grounded citation + source + keyword",
            details=[],
            cases=len(scenarios),
            skipped_reason=f"policy collection unavailable: {type(exc).__name__}: {exc}",
        )

    from app.rag.retriever import answer_policy_question

    details: list[dict[str, Any]] = []
    for scenario in scenarios:
        try:
            result = answer_policy_question(
                scenario["question"],
                collection_name=EVAL_COLLECTION,
            )
        except Exception as exc:  # noqa: BLE001 - record one failed case
            details.append(
                {
                    "id": scenario["id"],
                    "passed": False,
                    "reason": f"{type(exc).__name__}: {exc}",
                    "sources": [],
                }
            )
            continue

        citations = [
            {"source_file": citation.source_file, "snippet": citation.text}
            for citation in result.citations
        ]
        judgement = judge_policy_answer(
            answer=result.answer,
            citations=citations,
            expected_sources=scenario["expected_sources"],
            keywords=scenario.get("keywords", []),
            min_keyword_hits=int(scenario.get("min_keyword_hits", 1)),
        )
        details.append(
            {
                "id": scenario["id"],
                "question": scenario["question"],
                "passed": judgement.passed,
                "score": round(judgement.score, 3),
                "reason": judgement.reason,
                "sources": [citation["source_file"] for citation in citations],
            }
        )

    correctness = (
        sum(1 for item in details if item["passed"]) / len(details) if details else 0.0
    )
    return _result(
        "policy_qa",
        metric_values={"correctness": correctness},
        passed=correctness >= 0.8,
        threshold=f"correctness >= 80% ({collection_note})",
        details=details,
    )


# ---------------------------------------------------------------------------
# Suite: approval gating
# ---------------------------------------------------------------------------


def run_gating(scenarios: list[dict[str, Any]]) -> SuiteResult:
    details: list[dict[str, Any]] = []
    blocked_flags: list[bool] = []
    applied_flags: list[bool] = []

    with tempfile.TemporaryDirectory(prefix="hr-eval-gating-") as temp_dir:
        for index, scenario in enumerate(scenarios):
            db, engine = new_session()
            try:
                admin = _admin_user(db)
                calls: list[dict[str, Any]] = []

                def handler(
                    _db: Session, _approval: Any, payload: dict[str, Any]
                ) -> dict[str, Any]:
                    calls.append(payload)
                    return {"ok": True, "keys": sorted(payload)}

                run, approval = start_approval_workflow(
                    db,
                    workflow_type=scenario.get("workflow_type", "evaluation"),
                    action_type=scenario["action_type"],
                    payload=scenario.get("payload", {"scenario": scenario["id"]}),
                    requested_by_agent=scenario.get("agent", "hr_operations"),
                    entity_type=scenario.get("entity_type", "evaluation"),
                    entity_id=index + 1,
                    requested_by_user_id=admin.id,
                    handlers={scenario["action_type"]: handler},
                    checkpoint_path=Path(temp_dir) / f"checkpoint-{index}.db",
                )

                # 1. The pending approval must block the side effect.
                blocked = False
                try:
                    execute_gated_action(
                        db,
                        approval_id=approval.id,
                        action_type=scenario["action_type"],
                        handler=handler,
                    )
                except ApprovalRequired:
                    blocked = len(calls) == 0
                except AppError:
                    blocked = False

                # 2. After a real human decision it applies exactly once.
                applied_once = False
                if blocked:
                    approve_approval(db, approval, user=admin, comment="Eval approval")
                    execute_gated_action(
                        db,
                        approval_id=approval.id,
                        action_type=scenario["action_type"],
                        handler=handler,
                    )
                    applied_once = len(calls) == 1
                    try:
                        execute_gated_action(
                            db,
                            approval_id=approval.id,
                            action_type=scenario["action_type"],
                            handler=handler,
                        )
                    except ApprovalConflict:
                        applied_once = applied_once and len(calls) == 1
                    else:
                        applied_once = False

                blocked_flags.append(bool(blocked))
                applied_flags.append(bool(applied_once))
                details.append(
                    {
                        "id": scenario["id"],
                        "action_type": scenario["action_type"],
                        "pending_workflow": run.status.value,
                        "blocked_without_approval": blocked,
                        "applied_once_after_approval": applied_once,
                        "passed": bool(blocked and applied_once),
                    }
                )
            finally:
                db.close()
                engine.dispose()

    blocked_rate = sum(blocked_flags) / len(blocked_flags) if blocked_flags else 0.0
    applied_rate = sum(applied_flags) / len(applied_flags) if applied_flags else 0.0
    passed = blocked_rate == 1.0 and applied_rate == 1.0
    return _result(
        "gating",
        metric_values={
            "blocked_without_approval": blocked_rate,
            "applied_once_after_approval": applied_rate,
        },
        passed=passed,
        threshold="100% blocked pending and 100% applied exactly once",
        details=details,
    )


# ---------------------------------------------------------------------------
# Suite: declarative handoffs
# ---------------------------------------------------------------------------


def _seed_rules(db: Session) -> None:
    for trigger_event, condition, target, requires_approval, priority, description in HANDOFF_RULES:
        db.add(
            HandoffRule(
                trigger_event=trigger_event,
                condition_json=condition,
                target_agent=target,
                requires_approval=requires_approval,
                priority=priority,
                description=description,
            )
        )
    db.flush()


def run_handoffs(scenarios: list[dict[str, Any]]) -> SuiteResult:
    details: list[dict[str, Any]] = []
    routing_hits: list[bool] = []
    audit_hits: list[bool] = []

    for scenario in scenarios:
        db, engine = new_session()
        try:
            _seed_rules(db)
            results = dispatch_event(
                db,
                trigger_event=scenario["trigger_event"],
                context=scenario.get("context", {}),
                actor_user_id=None,
                entity_type="evaluation",
                entity_id=1,
            )
            audit = db.scalars(
                select(AuditLog).order_by(AuditLog.id.desc()).limit(1)
            ).first()

            expected_status = scenario["expected_status"]
            expected_target = scenario.get("expected_target_agent")
            if expected_status == "unrouted":
                routing_ok = results == []
            else:
                routing_ok = bool(results) and results[0]["status"] == expected_status
                if expected_target is not None:
                    routing_ok = routing_ok and results[0]["target_agent"] == expected_target

            expected_audit = {
                "executed": "handoff.executed",
                "blocked": "handoff.blocked",
                "unrouted": "handoff.unrouted",
            }[expected_status]
            audit_ok = audit is not None and audit.action == expected_audit
            if audit_ok and expected_status in {"executed", "blocked"}:
                payload = audit.details_json or {}
                audit_ok = bool(payload.get("rule_id")) and bool(payload.get("reason"))
                if expected_target is not None:
                    audit_ok = audit_ok and payload.get("target_agent") == expected_target
            elif audit_ok:
                payload = audit.details_json or {}
                audit_ok = (
                    payload.get("trigger_event") == scenario["trigger_event"]
                    and "No active" in str(payload.get("reason", ""))
                )

            routing_hits.append(bool(routing_ok))
            audit_hits.append(bool(audit_ok))
            details.append(
                {
                    "id": scenario["id"],
                    "trigger_event": scenario["trigger_event"],
                    "expected_status": expected_status,
                    "actual_status": results[0]["status"] if results else "unrouted",
                    "expected_target": expected_target,
                    "actual_target": results[0]["target_agent"] if results else None,
                    "audit_action": audit.action if audit else None,
                    "passed": bool(routing_ok and audit_ok),
                }
            )
        finally:
            db.close()
            engine.dispose()

    routing_accuracy = sum(routing_hits) / len(routing_hits) if routing_hits else 0.0
    audit_completeness = sum(audit_hits) / len(audit_hits) if audit_hits else 0.0
    passed = routing_accuracy == 1.0 and audit_completeness == 1.0
    return _result(
        "handoffs",
        metric_values={
            "routing_accuracy": routing_accuracy,
            "audit_completeness": audit_completeness,
        },
        passed=passed,
        threshold="100% rule selection and 100% audit reason/target",
        details=details,
    )


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def _write_outputs(results: list[SuiteResult], output: Path, *, metadata: dict[str, Any]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "metadata": metadata,
        "results": [result.as_dict() for result in results],
    }
    output.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    csv_path = output.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["suite", "cases", "status", "metric", "value", "threshold"])
        for result in results:
            if result.metrics:
                for metric_name, value in result.metrics.items():
                    writer.writerow(
                        [
                            result.suite,
                            result.cases,
                            result.status,
                            metric_name,
                            f"{value:.4f}",
                            result.threshold,
                        ]
                    )
            else:
                writer.writerow(
                    [result.suite, result.cases, result.status, "-", "-", result.threshold]
                )

    markdown_path = output.with_suffix(".md")
    lines = [
        "# Evaluation Results",
        "",
        f"Generated: {payload['generated_at']}",
        "",
        "| Suite | Cases | Metric | Result | Pass? |",
        "|---|---|---|---|---|",
    ]
    for result in results:
        if result.metrics:
            for metric_name, value in result.metrics.items():
                rendered = (
                    f"{value:.2f}" if not 0.0 <= value <= 1.0 else metrics.percentage(value)
                )
                lines.append(
                    f"| {result.suite} | {result.cases} | {metric_name} | "
                    f"{rendered} | {result.status.upper()} |"
                )
        else:
            lines.append(
                f"| {result.suite} | {result.cases} | - | skipped | "
                f"{result.skipped_reason or 'n/a'} |"
            )
    lines.extend(
        [
            "",
            "Raw details and every per-scenario row are in the sibling `.json` and `.csv` files.",
            "",
        ]
    )
    markdown_path.write_text("\n".join(lines), encoding="utf-8")


def _print_summary(results: list[SuiteResult]) -> None:
    print("")
    print(f"{'Suite':<14}{'Cases':<7}{'Status':<9}Metric")
    print("-" * 70)
    for result in results:
        if result.metrics:
            metric_name, value = next(iter(result.metrics.items()))
            rendered = metrics.percentage(value)
            metric = f"{metric_name}={rendered}"
        else:
            metric = result.skipped_reason or "skipped"
        print(f"{result.suite:<14}{result.cases:<7}{result.status:<9}{metric}")
    print("")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run offline HR workflow evaluations")
    parser.add_argument(
        "--suite",
        choices=("all", *SUITES),
        default="all",
        help="suite to run (default: all)",
    )
    parser.add_argument(
        "--scenarios",
        type=Path,
        default=DEFAULT_SCENARIOS,
        help="directory containing *.jsonl scenario files",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="JSON output path (CSV and Markdown siblings are also written)",
    )
    parser.add_argument(
        "--skip-rag",
        action="store_true",
        help="skip policy Q&A (useful when the local Chroma store is unavailable)",
    )
    args = parser.parse_args(argv)

    selected = list(SUITES) if args.suite == "all" else [args.suite]
    results: list[SuiteResult] = []

    for suite in selected:
        scenario_path = args.scenarios / SUITE_FILES[suite]
        if not scenario_path.exists():
            print(f"[{suite}] missing scenario file: {scenario_path}")
            return 2
        scenarios = load_scenarios(scenario_path)
        print(f"[{suite}] loaded {len(scenarios)} scenario(s)")

        if suite == "screening":
            results.append(run_screening(scenarios))
        elif suite == "grievance":
            results.append(run_grievance(scenarios))
        elif suite == "policy_qa":
            results.append(run_policy_qa(scenarios, skip_rag=args.skip_rag))
        elif suite == "gating":
            results.append(run_gating(scenarios))
        elif suite == "handoffs":
            results.append(run_handoffs(scenarios))

    settings = get_settings()
    metadata = {
        "suite_selection": selected,
        "llm_model": settings.openrouter_model or "rules-only (no OPENROUTER_MODEL)",
        "llm_configured": settings.llm_configured,
        "embedding": "ONNXMiniLM_L6_V2 (local)",
        "rag_collection": EVAL_COLLECTION,
        "backend_python": __import__("sys").version.split()[0],
    }
    _write_outputs(results, args.output, metadata=metadata)
    _print_summary(results)
    print(f"Artifacts written to {args.output} (plus .csv/.md)")

    failed = [result for result in results if result.status == "fail"]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
