"""Demo seeding script: create/update, safe output, missing config, CLI run."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR, settings
from app.core.security import verify_password
from app.models import User
from scripts import seed_demo


def test_seed_demo_creates_user_with_argon2id_and_no_password_output(
    db: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    password = "Demo-Passw0rd!"
    monkeypatch.setattr(settings, "demo_user_email", "  Demo@Example.COM ")
    monkeypatch.setattr(settings, "demo_user_password", password)

    assert seed_demo.main([]) == 0
    captured = capsys.readouterr()
    combined = captured.out + captured.err
    assert "created" in captured.out
    assert "demo@example.com" in captured.out
    assert password not in combined
    assert "$argon2id$" not in combined

    user = db.execute(select(User).where(User.email == "demo@example.com")).scalar_one()
    assert user.password_hash.startswith("$argon2id$")
    assert verify_password(password, user.password_hash)


def test_seed_demo_updates_existing_user_password(
    db: Session,
    user_factory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    existing = user_factory(email="demo@example.com", display_name="Original")
    old_hash = existing.password_hash
    new_password = "New-Demo-Passw0rd!"

    monkeypatch.setattr(settings, "demo_user_email", "demo@example.com")
    monkeypatch.setattr(settings, "demo_user_password", new_password)

    assert seed_demo.main([]) == 0
    captured = capsys.readouterr()
    combined = captured.out + captured.err
    assert "updated" in captured.out
    assert "demo@example.com" in captured.out
    assert new_password not in combined
    assert "Test-Passw0rd!" not in combined

    db.expire_all()
    updated = db.execute(select(User).where(User.email == "demo@example.com")).scalar_one()
    assert updated.id == existing.id
    assert updated.password_hash != old_hash
    assert updated.password_hash.startswith("$argon2id$")
    assert verify_password(new_password, updated.password_hash)
    assert not verify_password("Test-Passw0rd!", updated.password_hash)


@pytest.mark.parametrize(
    "email,password",
    [
        (None, None),
        ("", "Demo-Passw0rd!"),
        ("demo@example.com", ""),
        ("demo@example.com", None),
    ],
)
def test_seed_demo_missing_config_exits_nonzero(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    email: str | None,
    password: str | None,
) -> None:
    monkeypatch.setattr(settings, "demo_user_email", email)
    monkeypatch.setattr(settings, "demo_user_password", password)
    assert seed_demo.main([]) == 2
    captured = capsys.readouterr()
    assert "DEMO_USER_EMAIL" in captured.err
    assert "DEMO_USER_PASSWORD" in captured.err
    if password:
        assert password not in captured.out + captured.err


@pytest.mark.parametrize(
    "email,password,expected",
    [
        ("not-an-email", "Demo-Passw0rd!", "invalid DEMO_USER_EMAIL"),
        ("demo@example.com", "short", "between 8 and 128"),
        ("demo@example.com", "x" * 129, "between 8 and 128"),
    ],
)
def test_seed_demo_rejects_invalid_values(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    email: str,
    password: str,
    expected: str,
) -> None:
    monkeypatch.setattr(settings, "demo_user_email", email)
    monkeypatch.setattr(settings, "demo_user_password", password)
    assert seed_demo.main([]) == 2
    captured = capsys.readouterr()
    assert expected in captured.err
    if password not in {"short"} and len(password) >= 8:
        assert password not in captured.out + captured.err


def test_seed_demo_module_is_runnable_from_backend_directory(db: Session) -> None:
    env = os.environ.copy()
    env["DEMO_USER_EMAIL"] = "Subprocess@Example.com"
    env["DEMO_USER_PASSWORD"] = "Subprocess-Passw0rd!"
    # conftest.py put the test database URL into DATABASE_URL.
    assert env.get("DATABASE_URL", "").startswith("postgresql")

    result = subprocess.run(
        [sys.executable, "-m", "scripts.seed_demo"],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stderr
    combined = result.stdout + result.stderr
    assert "Subprocess-Passw0rd!" not in combined
    assert "subprocess@example.com" in result.stdout.lower()

    user = db.execute(select(User).where(User.email == "subprocess@example.com")).scalar_one()
    assert user.password_hash.startswith("$argon2id$")
    assert verify_password("Subprocess-Passw0rd!", user.password_hash)
