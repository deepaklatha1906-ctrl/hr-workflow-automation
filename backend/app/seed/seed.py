"""Deterministic demo data for the HR workflow project.

Usage (from ``backend/``)::

    python -m app.seed.seed
    python -m app.seed.seed --reset

``--reset`` clears demo business data but deliberately leaves the immutable
audit log untouched. To wipe everything, delete ``backend/data/hr_workflow.db``
and re-run ``alembic upgrade head``.
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, func, inspect, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.core.config import get_settings
from app.core.constants import (
    ApplicationStatus,
    ApprovalStatus,
    AttendanceStatus,
    DocumentStatus,
    EmploymentStatus,
    InterviewStatus,
    JobStatus,
    LeaveRequestStatus,
    OfferStatus,
    OnboardingStatus,
    TicketCategory,
    TicketSeverity,
    TicketStatus,
    UserRole,
    WorkflowStatus,
)
from app.core.security import hash_password
from app.db.session import SessionLocal, engine
from app.models.approval import Approval
from app.models.attendance import AttendanceRecord
from app.models.audit_log import AuditLog
from app.models.document import Document
from app.models.employee import Department, Employee
from app.models.handoff_rule import HandoffRule
from app.models.leave import LeaveBalance, LeaveRequest, LeaveType
from app.models.onboarding import OnboardingChecklist, OnboardingTask
from app.models.recruitment import Application, Candidate, Interview, Job, Offer
from app.models.ticket import Ticket
from app.models.user import User
from app.models.workflow_run import WorkflowRun

settings = get_settings()
rng = random.Random(42)

FIRST_NAMES = [
    "Aarav", "Diya", "Vihaan", "Ananya", "Arjun", "Ishita", "Rohan", "Meera",
    "Kabir", "Sara", "Aditya", "Nisha", "Rahul", "Priya", "Dev", "Kavya",
    "Siddharth", "Tara", "Manav", "Riya", "Kunal", "Neha", "Yash", "Pooja",
    "Aman", "Shreya", "Nikhil", "Anjali", "Varun", "Sneha", "Ritesh", "Maya",
    "Farhan", "Zoya", "Karan", "Isha", "Naveen", "Aisha", "Harsh", "Tanya",
]
LAST_NAMES = [
    "Mehta", "Kapoor", "Sharma", "Rao", "Verma", "Iyer", "Nair", "Singh",
    "Gupta", "Joshi", "Patel", "Reddy", "Bose", "Khan", "Malhotra", "Chopra",
    "Menon", "Das", "Bansal", "Saxena", "Kulkarni", "Agarwal", "Mishra",
    "Pillai", "Sethi", "Banerjee", "Jain", "Desai", "Khanna", "Trivedi",
    "Kaur", "Gill", "Roy", "Dutta", "Shah", "Naidu", "Bhat", "Kashyap",
    "Chawla", "Randhawa",
]

DEPARTMENTS = [
    ("Engineering", "ENG", "Product engineering and platform delivery"),
    ("Human Resources", "HR", "People operations, recruitment and employee relations"),
    ("Sales", "SALES", "Revenue and customer acquisition"),
    ("Finance", "FIN", "Accounting, payroll and financial planning"),
    ("Operations", "OPS", "Facilities, admin and business operations"),
]

LEAVE_TYPES = [
    ("Casual Leave", "CL", 12, True),
    ("Sick Leave", "SL", 10, True),
    ("Earned Leave", "EL", 15, True),
    ("Maternity Leave", "ML", 182, True),
    ("Unpaid Leave", "LWP", 0, False),
]

JOBS = [
    ("Senior Backend Engineer", "Engineering", JobStatus.OPEN, 2),
    ("Frontend Engineer", "Engineering", JobStatus.OPEN, 2),
    ("Data Analyst", "Engineering", JobStatus.OPEN, 1),
    ("HR Business Partner", "Human Resources", JobStatus.OPEN, 1),
    ("Talent Acquisition Specialist", "Human Resources", JobStatus.CLOSED, 1),
    ("Account Executive", "Sales", JobStatus.OPEN, 3),
    ("Sales Development Representative", "Sales", JobStatus.DRAFT, 2),
    ("Financial Analyst", "Finance", JobStatus.OPEN, 1),
    ("Payroll Specialist", "Finance", JobStatus.ON_HOLD, 1),
    ("Operations Coordinator", "Operations", JobStatus.OPEN, 1),
]

HANDOFF_RULES = [
    ("offer.send.requested", {}, "recruitment", True, 10,
     "Sending an offer always requires HR approval."),
    ("offer.accepted", {"status": "accepted"}, "hr_operations", False, 20,
     "Accepted offer triggers onboarding."),
    ("offer.declined", {"status": "declined"}, "recruitment", False, 30,
     "Close the candidate; no onboarding handoff."),
    ("offer.rejected", {"status": "rejected"}, "recruitment", False, 30,
     "Close the candidate; no onboarding handoff."),
    ("leave.decision", {}, "attendance_leave", True, 10,
     "Approving or rejecting leave requires an HR decision."),
    ("leave.approved", {"status": "approved"}, "attendance_leave", False, 20,
     "Update attendance records after leave is approved."),
    ("leave.rejected", {"status": "rejected"}, "attendance_leave", False, 20,
     "Notify only; attendance is not changed."),
    ("grievance.escalate", {"severity": "high"}, "hr_operations", True, 10,
     "High-severity grievance escalation requires HR approval."),
    ("grievance.low", {"severity": "low"}, "employee_relations", False, 20,
     "Answer low-severity grievance through policy RAG."),
    ("onboarding.completed", {"status": "completed"}, "hr_operations", False, 20,
     "Create the new employee's leave balance."),
    ("document.change", {}, "hr_operations", True, 10,
     "Any employee document change requires approval."),
    ("employee.record.change", {}, "hr_operations", True, 10,
     "Any employee record change requires approval."),
]


def _phone(index: int) -> str:
    return f"+91-90000-{10000 + index:05d}"


def _name(index: int) -> tuple[str, str]:
    return FIRST_NAMES[index % len(FIRST_NAMES)], LAST_NAMES[(index * 7 + 3) % len(LAST_NAMES)]


def _employee_specs() -> list[dict]:
    specs: list[dict] = []
    department_plan = [
        (0, 1, "Human Resources"),
        (1, 1, "Human Resources"),
        (2, 3, "Human Resources"),
        (5, 8, "Engineering"),
        (13, 6, "Sales"),
        (19, 5, "Finance"),
        (24, 6, "Operations"),
    ]
    designations = {
        "Human Resources": ["HR Director", "HR Executive", "HR Generalist", "HR Generalist", "Talent Partner"],
        "Engineering": ["Engineering Manager", "Senior Engineer", "Senior Engineer", "Software Engineer", "Software Engineer", "Software Engineer", "Software Engineer", "Software Engineer"],
        "Sales": ["Sales Manager", "Account Executive", "Account Executive", "Account Executive", "Account Executive", "Account Executive"],
        "Finance": ["Finance Manager", "Accountant", "Accountant", "Financial Analyst", "Financial Analyst"],
        "Operations": ["Operations Manager", "Operations Executive", "Operations Executive", "Operations Executive", "Operations Executive", "Operations Executive"],
    }
    for start, count, department_name in department_plan:
        for offset in range(count):
            index = start + offset
            first, last = _name(index)
            specs.append(
                {
                    "index": index,
                    "first_name": first,
                    "last_name": last,
                    "department": department_name,
                    "designation": designations[department_name][offset],
                    "is_manager": offset == 0,
                }
            )

    # The two login accounts get stable, documented employee identities.
    specs[0].update(
        {
            "first_name": "Aarav",
            "last_name": "Mehta",
            "designation": "HR Director",
            "email": settings.seed_admin_email,
        }
    )
    specs[1].update(
        {
            "first_name": "Diya",
            "last_name": "Kapoor",
            "designation": "HR Executive",
            "email": settings.seed_hr_email,
        }
    )
    specs[5].update(
        {
            "first_name": "Rohan",
            "last_name": "Verma",
            "designation": "Software Engineer",
            "email": settings.seed_employee_email,
        }
    )
    for spec in specs:
        spec.setdefault(
            "email",
            f"{spec['first_name'].lower()}.{spec['last_name'].lower()}{spec['index'] + 1}@example.com",
        )
    return specs


def reset_demo_data(db: Session) -> None:
    """Clear demo business rows in FK-safe order; keep the audit log."""
    order = [
        OnboardingTask,
        OnboardingChecklist,
        Offer,
        Interview,
        Application,
        Candidate,
        Job,
        LeaveRequest,
        Employee,  # placeholder replaced below to keep FK order readable
    ]
    # Explicit order (Employee is deleted near the end).
    order = [
        OnboardingTask,
        OnboardingChecklist,
        Offer,
        Interview,
        Application,
        Candidate,
        Job,
        LeaveRequest,
        LeaveBalance,
        AttendanceRecord,
        Document,
        Ticket,
        Approval,
        WorkflowRun,
        User,
        Employee,
        LeaveType,
        Department,
        HandoffRule,
    ]
    for model in order:
        db.execute(delete(model))
    db.commit()


def seed(db: Session) -> dict[str, int]:
    today = date.today()
    now = datetime.now(timezone.utc)
    current_year = today.year
    specs = _employee_specs()

    departments = {
        name: Department(name=name, code=code, description=description)
        for name, code, description in DEPARTMENTS
    }
    db.add_all(departments.values())
    db.flush()

    leave_types = {
        code: LeaveType(name=name, code=code, annual_quota=quota, paid=code != "LWP")
        for name, code, quota, paid in LEAVE_TYPES
    }
    db.add_all(leave_types.values())
    db.flush()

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

    # Generate and ingest policy PDFs for Employee Relations RAG
    from app.seed.policy_pdfs import generate_all_policy_pdfs
    from app.rag.ingest import ingest_policy_pdfs

    pdf_paths = generate_all_policy_pdfs()
    ingestion_result = ingest_policy_pdfs(reset=True)
    print(f"  Policy PDFs generated: {len(pdf_paths)}")
    print(f"  Policy chunks ingested: {ingestion_result.chunks_created} ({ingestion_result.documents_processed} documents)")
    if ingestion_result.errors:
        for err in ingestion_result.errors:
            print(f"  Ingestion error: {err}")

    employees: list[Employee] = []
    for spec in specs:
        joining = date(2018, 1, 15) + timedelta(days=spec["index"] * 97)
        if spec["index"] >= len(specs) - 3:
            joining = today - timedelta(days=10 + (len(specs) - spec["index"]) * 10)
        employees.append(
            Employee(
                employee_code=f"EMP-{spec['index'] + 1:04d}",
                first_name=spec["first_name"],
                last_name=spec["last_name"],
                email=spec["email"],
                phone=_phone(spec["index"]),
                department_id=departments[spec["department"]].id,
                designation=spec["designation"],
                date_of_joining=joining,
                status=(
                    EmploymentStatus.PROBATION
                    if spec["index"] >= len(specs) - 3
                    else EmploymentStatus.ACTIVE
                ),
                address=f"{12 + spec['index']} Demo Residency, Bengaluru 560001",
                emergency_contact_name=f"Contact {spec['last_name']}",
                emergency_contact_phone=_phone(spec["index"] + 500),
            )
        )
    db.add_all(employees)
    db.flush()

    # Managers are the first employee in each department.
    managers: dict[str, int] = {}
    for spec, employee in zip(specs, employees, strict=True):
        if spec["is_manager"]:
            managers[spec["department"]] = employee.id
    for spec, employee in zip(specs, employees, strict=True):
        if not spec["is_manager"]:
            employee.manager_id = managers[spec["department"]]

    admin_user = User(
        email=settings.seed_admin_email,
        hashed_password=hash_password(settings.seed_admin_password.get_secret_value()),
        full_name="Aarav Mehta",
        role=UserRole.HR_ADMIN,
        employee_id=employees[0].id,
    )
    hr_user = User(
        email=settings.seed_hr_email,
        hashed_password=hash_password(settings.seed_hr_password.get_secret_value()),
        full_name="Diya Kapoor",
        role=UserRole.HR_EXECUTIVE,
        employee_id=employees[1].id,
    )
    employee_user = User(
        email=settings.seed_employee_email,
        hashed_password=hash_password(
            settings.seed_employee_password.get_secret_value()
        ),
        full_name="Rohan Verma",
        role=UserRole.EMPLOYEE,
        employee_id=employees[5].id,
    )
    db.add_all([admin_user, hr_user, employee_user])
    db.flush()

    balance_count = 0
    for employee in employees:
        for code in ("CL", "SL", "EL"):
            leave_type = leave_types[code]
            used = Decimal(str(rng.randint(0, 4)))
            entitled = Decimal(str(leave_type.annual_quota))
            db.add(
                LeaveBalance(
                    employee_id=employee.id,
                    leave_type_id=leave_type.id,
                    year=current_year,
                    entitled=entitled,
                    used=used,
                    remaining=entitled - used,
                )
            )
            balance_count += 1

    jobs: list[Job] = []
    for title, department_name, status, openings in JOBS:
        jobs.append(
            Job(
                title=title,
                department_id=departments[department_name].id,
                description=(
                    f"We are hiring a {title} for the {department_name} team. "
                    "The role works closely with cross-functional stakeholders."
                ),
                requirements=(
                    "3+ years of relevant experience, strong communication, "
                    "and a track record of owning outcomes."
                ),
                openings=openings,
                status=status,
                created_by_user_id=admin_user.id,
            )
        )
    db.add_all(jobs)
    db.flush()

    candidates: list[Candidate] = []
    for index in range(40):
        first, last = _name(index + 10)
        candidates.append(
            Candidate(
                full_name=f"{first} {last}",
                email=f"candidate{index + 1}@example.com",
                phone=_phone(index + 1000),
                resume_path=f"seed_data/resumes/candidate_{index + 1}.pdf",
                source=rng.choice(["LinkedIn", "Referral", "Careers page", "Campus"]),
            )
        )
    db.add_all(candidates)
    db.flush()

    status_plan = (
        [ApplicationStatus.APPLIED] * 10
        + [ApplicationStatus.SCREENING] * 10
        + [ApplicationStatus.SHORTLISTED] * 8
        + [ApplicationStatus.INTERVIEW] * 7
        + [ApplicationStatus.OFFER] * 5
    )
    applications: list[Application] = []
    for index, (candidate, status) in enumerate(zip(candidates, status_plan, strict=True)):
        job = jobs[index % len(jobs)]
        scored = status != ApplicationStatus.APPLIED
        score = rng.randint(58, 94) if scored else None
        applications.append(
            Application(
                job_id=job.id,
                candidate_id=candidate.id,
                status=status,
                ai_score=score,
                score_breakdown=(
                    {
                        "skills_match": rng.randint(50, 98),
                        "experience": rng.randint(50, 95),
                        "education": rng.randint(55, 95),
                        "communication": rng.randint(55, 95),
                    }
                    if scored
                    else None
                ),
                screening_reasoning=(
                    "Structured demo score generated from the seeded rubric."
                    if scored
                    else None
                ),
            )
        )
    db.add_all(applications)
    db.flush()

    interview_count = 0
    for application in applications:
        if application.status in (ApplicationStatus.INTERVIEW, ApplicationStatus.OFFER):
            db.add(
                Interview(
                    application_id=application.id,
                    scheduled_at=now + timedelta(days=rng.randint(-5, 14)),
                    mode=rng.choice(["video", "onsite", "phone"]),
                    interviewer_name=rng.choice(["Aarav Mehta", "Diya Kapoor", "Engineering Panel"]),
                    status=InterviewStatus.COMPLETED if rng.random() < 0.5 else InterviewStatus.SCHEDULED,
                    feedback="Demo interview feedback." if rng.random() < 0.5 else None,
                )
            )
            interview_count += 1

    offer_count = 0
    for application in applications:
        if application.status == ApplicationStatus.OFFER:
            db.add(
                Offer(
                    application_id=application.id,
                    ctc=Decimal(str(rng.randint(8, 26) * 100000)),
                    joining_date=today + timedelta(days=rng.randint(20, 60)),
                    status=OfferStatus.DRAFT,
                    draft_text="Draft offer generated for demo purposes.",
                )
            )
            offer_count += 1

    attendance_count = 0
    for employee in employees:
        for offset in range(1, 61):
            day = today - timedelta(days=offset)
            if day.weekday() >= 5:
                continue
            roll = rng.random()
            if roll < 0.04:
                status = AttendanceStatus.ABSENT
                check_in = check_out = None
            elif roll < 0.07:
                status = AttendanceStatus.ON_LEAVE
                check_in = check_out = None
            elif roll < 0.13:
                status = AttendanceStatus.LATE
                check_in = time(9, rng.randint(35, 59))
                check_out = time(18, rng.randint(0, 30))
            elif roll < 0.18:
                status = AttendanceStatus.REMOTE
                check_in = time(9, rng.randint(0, 25))
                check_out = time(18, rng.randint(0, 30))
            else:
                status = AttendanceStatus.PRESENT
                check_in = time(9, rng.randint(0, 20))
                check_out = time(18, rng.randint(0, 30))
            db.add(
                AttendanceRecord(
                    employee_id=employee.id,
                    date=day,
                    check_in=check_in,
                    check_out=check_out,
                    status=status,
                    source="seed",
                )
            )
            attendance_count += 1

    # Leave requests: pending ones plus historical decisions with approvals+audit.
    leave_request_count = 0
    historical_count = 0
    for index in range(15):
        employee = employees[(index * 3 + 4) % len(employees)]
        leave_type = leave_types[("CL", "SL", "EL")[index % 3]]
        start = today + timedelta(days=rng.randint(-30, 30))
        days = rng.randint(1, 3)
        end = start + timedelta(days=days - 1)
        decision = (
            LeaveRequestStatus.APPROVED
            if index in (0, 4, 8)
            else LeaveRequestStatus.REJECTED
            if index in (2, 6)
            else LeaveRequestStatus.PENDING
        )
        request = LeaveRequest(
            employee_id=employee.id,
            leave_type_id=leave_type.id,
            start_date=start,
            end_date=end,
            days=Decimal(str(days)),
            reason=rng.choice(
                ["Family function", "Medical appointment", "Personal errand", "Vacation"]
            ),
            status=decision,
        )
        db.add(request)
        db.flush()
        leave_request_count += 1

        if decision != LeaveRequestStatus.PENDING:
            workflow = WorkflowRun(
                thread_id=f"seed-leave-{index + 1}",
                workflow_type="leave_request",
                status=WorkflowStatus.COMPLETED,
                current_node="completed",
                state_json={"leave_request_id": request.id, "decision": decision.value},
                created_by_user_id=admin_user.id,
                completed_at=now,
            )
            db.add(workflow)
            db.flush()
            approval = Approval(
                workflow_run_id=workflow.id,
                action_type="leave.decision",
                entity_type="leave_request",
                entity_id=request.id,
                payload_json={
                    "leave_request_id": request.id,
                    "employee_id": employee.id,
                    "status": decision.value,
                    "days": days,
                },
                status=(
                    ApprovalStatus.APPROVED
                    if decision == LeaveRequestStatus.APPROVED
                    else ApprovalStatus.REJECTED
                ),
                requested_by_agent="attendance_leave",
                requested_by_user_id=hr_user.id,
                decided_by=admin_user.id,
                decided_at=now,
                comment="Seeded historical decision for demo data.",
            )
            db.add(approval)
            db.flush()
            request.approval_id = approval.id
            db.add(
                AuditLog(
                    actor_user_id=admin_user.id,
                    actor_role=admin_user.role.value,
                    action="leave.decision",
                    entity_type="leave_request",
                    entity_id=request.id,
                    workflow_run_id=workflow.id,
                    details_json={"decision": decision.value, "days": days},
                    ip_address="127.0.0.1",
                )
            )
            if decision == LeaveRequestStatus.APPROVED:
                balance = db.scalar(
                    select(LeaveBalance).where(
                        LeaveBalance.employee_id == employee.id,
                        LeaveBalance.leave_type_id == leave_type.id,
                        LeaveBalance.year == current_year,
                    )
                )
                if balance is not None:
                    balance.used = balance.used + Decimal(str(days))
                    balance.remaining = balance.remaining - Decimal(str(days))
            historical_count += 1

    ticket_count = 0
    for index in range(20):
        employee = employees[(index * 5 + 2) % len(employees)]
        category = [TicketCategory.HELPDESK, TicketCategory.GRIEVANCE, TicketCategory.REQUEST][index % 3]
        severity = (
            TicketSeverity.HIGH
            if category == TicketCategory.GRIEVANCE and index % 2 == 0
            else TicketSeverity.LOW
            if category == TicketCategory.GRIEVANCE
            else TicketSeverity.MEDIUM
        )
        db.add(
            Ticket(
                employee_id=employee.id,
                category=category,
                subject=f"Demo {category.value} ticket {index + 1}",
                description="Seeded ticket description for the helpdesk demo.",
                severity=severity,
                status=TicketStatus.OPEN if index % 3 else TicketStatus.IN_PROGRESS,
                assigned_to_user_id=hr_user.id if index % 2 == 0 else None,
            )
        )
        ticket_count += 1

    document_count = 0
    for employee in employees:
        for doc_type, title in (
            ("id_proof", "Government ID proof"),
            ("offer_letter", "Signed offer letter"),
        ):
            db.add(
                Document(
                    employee_id=employee.id,
                    doc_type=doc_type,
                    title=title,
                    file_path=f"seed_data/documents/{employee.employee_code}-{doc_type}.pdf",
                    version=1,
                    status=DocumentStatus.ACTIVE,
                    uploaded_by_user_id=admin_user.id,
                )
            )
            document_count += 1

    onboarding_count = 0
    for employee in employees[-3:]:
        checklist = OnboardingChecklist(
            employee_id=employee.id,
            start_date=employee.date_of_joining,
            status=OnboardingStatus.IN_PROGRESS,
        )
        db.add(checklist)
        db.flush()
        for title, owner, status in (
            ("Sign employment contract", "HR", OnboardingStatus.COMPLETED),
            ("Allocate laptop and access", "IT", OnboardingStatus.IN_PROGRESS),
            ("Payroll and bank setup", "Finance", OnboardingStatus.IN_PROGRESS),
            ("Acknowledge HR policies", "Employee", OnboardingStatus.NOT_STARTED),
        ):
            db.add(
                OnboardingTask(
                    checklist_id=checklist.id,
                    title=title,
                    owner=owner,
                    due_date=employee.date_of_joining + timedelta(days=7),
                    status=status,
                )
            )
        onboarding_count += 1

    db.commit()
    return {
        "departments": len(departments),
        "employees": len(employees),
        "users": 2,
        "leave_types": len(leave_types),
        "leave_balances": balance_count,
        "jobs": len(jobs),
        "candidates": len(candidates),
        "applications": len(applications),
        "interviews": interview_count,
        "offers": offer_count,
        "attendance_records": attendance_count,
        "leave_requests": leave_request_count,
        "historical_leave_decisions": historical_count,
        "tickets": ticket_count,
        "documents": document_count,
        "onboarding_checklists": onboarding_count,
        "handoff_rules": len(HANDOFF_RULES),
        "policy_pdfs": len(pdf_paths),
        "policy_chunks": ingestion_result.chunks_created,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed demo HR data")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Clear demo business data first (audit log is preserved)",
    )
    args = parser.parse_args()

    if not inspect(engine).has_table("users"):
        print("Database is not migrated. Run: alembic upgrade head", file=sys.stderr)
        return 1

    with SessionLocal() as db:
        try:
            if args.reset:
                reset_demo_data(db)
                print("Cleared demo business data (audit log preserved).")
            else:
                existing = db.scalar(select(func.count()).select_from(User)) or 0
                if existing:
                    print("Database already contains users; use --reset to reseed.")
                    return 0
            counts = seed(db)
        except Exception:
            db.rollback()
            raise

    print("Seed complete:")
    for key, value in counts.items():
        print(f"  {key:28s} {value}")
    print("\nDemo logins:")
    print(f"  HR admin      {settings.seed_admin_email}")
    print(f"  HR executive  {settings.seed_hr_email}")
    print(f"  Employee      {settings.seed_employee_email}")
    print(
        "  Passwords are in .env (SEED_ADMIN_PASSWORD / SEED_HR_PASSWORD / "
        "SEED_EMPLOYEE_PASSWORD)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
