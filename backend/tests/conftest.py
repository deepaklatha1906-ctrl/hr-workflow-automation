"""Shared pytest fixtures: isolated SQLite database and authenticated client."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  (register metadata + audit triggers)
from app.core.config import get_settings
from app.core.constants import EmploymentStatus, UserRole
from app.core.rate_limit import login_rate_limiter
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import enable_sqlite_foreign_keys, get_db
from app.main import app
from app.models.employee import Department, Employee
from app.models.user import User

ADMIN_EMAIL = "admin.tests@hrdemo.com"
ADMIN_PASSWORD = "AdminTest@123"
HR_EMAIL = "hr.tests@hrdemo.com"
HR_PASSWORD = "HrTest@123"
EMPLOYEE_EMAIL = "employee.tests@hrdemo.com"
EMPLOYEE_PASSWORD = "EmpTest@123"


@pytest.fixture(autouse=True)
def isolated_checkpoint_path(tmp_path, monkeypatch) -> str:
    """Keep LangGraph checkpoints out of the real data directory during tests."""
    target = tmp_path / "langgraph_checkpoints.db"
    monkeypatch.setattr(get_settings(), "checkpoint_db_path", str(target))
    return str(target)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Create a fresh in-memory database for each test."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    enable_sqlite_foreign_keys(engine)
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )
    session = testing_session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def seeded_db(db_session: Session) -> Session:
    """Two demo login accounts attached to real employee rows."""
    department = Department(
        name="Human Resources",
        code="HR",
        description="People operations",
    )
    db_session.add(department)
    db_session.flush()

    admin_employee = Employee(
        employee_code="EMP-0001",
        first_name="Aarav",
        last_name="Mehta",
        email=ADMIN_EMAIL,
        department_id=department.id,
        designation="HR Director",
        date_of_joining=date(2021, 1, 11),
        status=EmploymentStatus.ACTIVE,
    )
    hr_employee = Employee(
        employee_code="EMP-0002",
        first_name="Diya",
        last_name="Kapoor",
        email=HR_EMAIL,
        department_id=department.id,
        designation="HR Executive",
        date_of_joining=date(2022, 4, 4),
        status=EmploymentStatus.ACTIVE,
    )
    employee = Employee(
        employee_code="EMP-0003",
        first_name="Rohan",
        last_name="Verma",
        email=EMPLOYEE_EMAIL,
        department_id=department.id,
        designation="Software Engineer",
        date_of_joining=date(2023, 7, 17),
        status=EmploymentStatus.ACTIVE,
    )
    db_session.add_all([admin_employee, hr_employee, employee])
    db_session.flush()

    admin = User(
        email=ADMIN_EMAIL,
        hashed_password=hash_password(ADMIN_PASSWORD),
        full_name="Aarav Mehta",
        role=UserRole.HR_ADMIN,
        employee_id=admin_employee.id,
        last_login_at=None,
    )
    hr = User(
        email=HR_EMAIL,
        hashed_password=hash_password(HR_PASSWORD),
        full_name="Diya Kapoor",
        role=UserRole.HR_EXECUTIVE,
        employee_id=hr_employee.id,
        last_login_at=None,
    )
    employee_user = User(
        email=EMPLOYEE_EMAIL,
        hashed_password=hash_password(EMPLOYEE_PASSWORD),
        full_name="Rohan Verma",
        role=UserRole.EMPLOYEE,
        employee_id=employee.id,
        last_login_at=None,
    )
    db_session.add_all([admin, hr, employee_user])
    db_session.commit()
    return db_session


@pytest.fixture()
def client(seeded_db: Session) -> Generator[TestClient, None, None]:
    """FastAPI test client wired to the test database."""

    def override_get_db() -> Generator[Session, None, None]:
        yield seeded_db

    app.dependency_overrides[get_db] = override_get_db
    login_rate_limiter.reset()
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        login_rate_limiter.reset()
