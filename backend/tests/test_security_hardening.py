import json
from types import SimpleNamespace
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.api.v1.endpoints import auth
from app.core.config import Settings
from app.db.session import get_db_session
from app.models.mock_email import MockEmail
from app.services.ai import _is_safe_remote_url, _resolve_local_upload_path
from app.models.audit import ActivityLog as AuditLog


AUTH_PREFIX = "/api/v1/auth"
TEST_EMAIL = "security-test@example.com"


@pytest.fixture
def settings(monkeypatch):
    test_settings = Settings(
        _env_file=None,
        environment="development",
        enable_mock_emails=True,
        backend_cors_origins=[
            "https://trusted.example",
            "https://secondary.example",
        ],
        smtp_host=None,
        smtp_user=None,
        smtp_password=None,
        smtp_from_email=None,
    )
    # The auth endpoints call get_settings() directly rather than via Depends.
    monkeypatch.setattr(auth, "get_settings", lambda: test_settings)
    return test_settings


@pytest.fixture
def user():
    return SimpleNamespace(
        id=uuid4(),
        email=TEST_EMAIL,
        reset_token=None,
        reset_token_expires=None,
    )


@pytest.fixture
def session(user):
    # Capture actual ORM objects constructed by the endpoint and audit service
    # without requiring a running PostgreSQL server or writing production data.
    db_session = MagicMock(spec=Session)
    db_session.scalar.return_value = user
    db_session.scalars.return_value = []
    return db_session


@pytest.fixture
def client(session, settings):
    test_app = FastAPI()
    test_app.include_router(auth.router, prefix=AUTH_PREFIX)
    test_app.dependency_overrides[get_db_session] = lambda: session

    try:
        with TestClient(test_app) as test_client:
            yield test_client
    finally:
        test_app.dependency_overrides.clear()


def _added_instances(session, model_type):
    return [
        call.args[0]
        for call in session.add.call_args_list
        if call.args and isinstance(call.args[0], model_type)
    ]


def _request_password_reset(client, origin="https://evil.example"):
    return client.post(
        f"{AUTH_PREFIX}/forgot-password",
        json={"email": TEST_EMAIL},
        headers={"Origin": origin},
    )


def _extract_reset_link(body):
    from html.parser import HTMLParser

    class ResetLinkParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.links = []

        def handle_starttag(self, tag, attrs):
            if tag == "a":
                href = dict(attrs).get("href")
                if href:
                    self.links.append(href)

    parser = ResetLinkParser()
    parser.feed(body)
    parser.close()
    assert len(parser.links) == 1
    return parser.links[0]


def test_forgot_password_untrusted_origin_uses_trusted_fallback(
    client, session, settings, user,
):
    response = _request_password_reset(client)

    assert response.status_code == 200
    assert response.json() == {
        "message": "Reset instructions sent to your mailbox.",
    }
    assert user.reset_token
    assert user.reset_token_expires is not None
    session.commit.assert_called()

    emails = _added_instances(session, MockEmail)
    assert len(emails) == 1
    email = emails[0]
    assert email.recipient == TEST_EMAIL

    reset_link = _extract_reset_link(email.body)
    trusted_origin = settings.backend_cors_origins[0].rstrip("/")
    parsed = urlsplit(reset_link)

    assert f"{parsed.scheme}://{parsed.netloc}" == trusted_origin
    assert parsed.path == "/reset-password"
    assert parse_qs(parsed.query) == {"token": [user.reset_token]}
    assert reset_link == f"{trusted_origin}/reset-password?token={user.reset_token}"
    assert "https://evil.example" not in email.body
    assert user.reset_token not in response.text


def test_forgot_password_accepts_explicitly_trusted_origin(
    client, session, settings, user,
):
    trusted_origin = settings.backend_cors_origins[1]
    response = _request_password_reset(client, origin=trusted_origin)

    assert response.status_code == 200
    emails = _added_instances(session, MockEmail)
    assert len(emails) == 1
    assert user.reset_token
    assert _extract_reset_link(emails[0].body) == (
        f"{trusted_origin}/reset-password?token={user.reset_token}"
    )


def test_forgot_password_audit_log_excludes_raw_reset_token(
    client, session, user,
):
    response = _request_password_reset(client)

    assert response.status_code == 200
    raw_token = user.reset_token
    assert isinstance(raw_token, str)
    assert raw_token

    # Exercise the real log_activity implementation, not a mocked audit call.
    entries = [
        entry for entry in _added_instances(session, AuditLog)
        if entry.verb == "forgot_password"
    ]
    assert len(entries) == 1
    entry = entries[0]
    assert str(entry.actor_id) == str(user.id)
    assert entry.target_type == "User"
    assert str(entry.target_id) == str(user.id)

    # Inspect every mapped column, including JSON or serialized audit details.
    columns = {
        attribute.key: getattr(entry, attribute.key)
        for attribute in inspect(AuditLog).column_attrs
    }
    serialized_entry = json.dumps(columns, ensure_ascii=False, default=str)
    assert raw_token not in serialized_entry
    assert raw_token not in response.text


@pytest.mark.parametrize(
    ("environment", "enable_mock_emails"),
    [
        pytest.param("production", None, id="production-default"),
        pytest.param("PRODUCTION", None, id="production-case-insensitive"),
        pytest.param("production", False, id="production-explicitly-disabled"),
        pytest.param("development", False, id="development-explicitly-disabled"),
    ],
)
def test_mock_emails_forbidden_when_disabled(
    client, session, settings, environment, enable_mock_emails,
):
    settings.environment = environment
    settings.enable_mock_emails = enable_mock_emails

    assert settings.mock_emails_enabled is False
    response = client.get(f"{AUTH_PREFIX}/mock-emails")

    assert response.status_code == 403
    assert response.json() == {"detail": "Forbidden"}
    session.scalars.assert_not_called()


def test_mock_emails_available_in_development_by_default(
    client, session, settings,
):
    settings.environment = "development"
    settings.enable_mock_emails = None

    assert settings.mock_emails_enabled is True
    response = client.get(f"{AUTH_PREFIX}/mock-emails")

    assert response.status_code == 200
    assert response.json() == []
    session.scalars.assert_called_once()


@pytest.mark.parametrize(
    ("environment", "enable_mock_emails"),
    [
        ("production", None),
        ("development", False),
    ],
)
def test_forgot_password_does_not_store_disabled_mock_emails(
    client, session, settings, user, environment, enable_mock_emails,
):
    settings.environment = environment
    settings.enable_mock_emails = enable_mock_emails

    response = _request_password_reset(client)

    assert response.status_code == 200
    assert user.reset_token
    assert _added_instances(session, MockEmail) == []
    assert user.reset_token not in response.text


@pytest.mark.parametrize(
    "image_url",
    [
        "../../.env",
        "/static/uploads/../../.env",
    ],
)
def test_resolve_local_upload_path_blocks_traversal(tmp_path, image_url):
    uploads_root = tmp_path / "static" / "uploads"
    uploads_root.mkdir(parents=True)

    assert _resolve_local_upload_path(image_url, uploads_root) is None


@pytest.mark.parametrize(
    "image_url",
    [
        "/static/uploads/item.jpg",
        "static/uploads/item.jpg",
    ],
)
def test_resolve_local_upload_path_accepts_valid_upload(tmp_path, image_url):
    uploads_root = tmp_path / "static" / "uploads"
    uploads_root.mkdir(parents=True)
    expected = uploads_root / "item.jpg"
    expected.write_bytes(b"test-image")

    result = _resolve_local_upload_path(image_url, uploads_root)

    assert result == expected.resolve()
    assert result.is_relative_to(uploads_root.resolve())


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        pytest.param(
            "http://169.254.169.254/latest/meta-data/",
            False,
            id="reject-link-local-metadata",
        ),
        pytest.param(
            "http://127.0.0.1:8000",
            False,
            id="reject-loopback",
        ),
        pytest.param(
            "file:///etc/passwd",
            False,
            id="reject-file-scheme",
        ),
        pytest.param(
            "https://cdn.example.com/item.jpg",
            True,
            id="accept-public-https-url",
        ),
    ],
)
def test_is_safe_remote_url(url, expected):
    # Pure validation only: no DNS lookup or outbound request is performed.
    assert _is_safe_remote_url(url) is expected
