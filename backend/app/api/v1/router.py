"""Version 1 API router."""

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    approvals,
    attendance,
    audit,
    auth,
    dashboard,
    departments,
    documents,
    employees,
    handoff_rules,
    health,
    leave,
    me,
    onboarding,
    policies,
    recruitment,
    tickets,
    workflows,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(employees.router)
api_router.include_router(departments.router)
api_router.include_router(dashboard.router)
api_router.include_router(admin.router)
api_router.include_router(approvals.router)
api_router.include_router(leave.router)
api_router.include_router(attendance.router)
api_router.include_router(me.router)
api_router.include_router(workflows.router)
api_router.include_router(audit.router)
api_router.include_router(tickets.router)
api_router.include_router(policies.router)
api_router.include_router(recruitment.router)
api_router.include_router(documents.router)
api_router.include_router(onboarding.router)
api_router.include_router(handoff_rules.router)
