import logging
import secrets
import smtplib
import ssl
from datetime import UTC, datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.session import get_db_session
from app.models.mock_email import MockEmail
from app.models.user import User
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    MockEmailRead,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
)
from app.schemas.user import UserRead
from app.services.audit import log_activity
from app.services.auth import login_user, register_user

logger = logging.getLogger(__name__)
router = APIRouter()


def _trusted_frontend_origin(request: Request, settings: Settings) -> str:
    """Return only an explicitly configured frontend origin."""
    allowed_origins = [
        origin.rstrip("/") for origin in settings.backend_cors_origins
    ]
    if not allowed_origins:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No frontend origin configured",
        )

    fallback = allowed_origins[0]
    origin = request.headers.get("origin")

    if origin:
        candidate = origin.rstrip("/")
        if candidate in allowed_origins:
            return allowed_origins[allowed_origins.index(candidate)]
        return fallback

    referer = request.headers.get("referer")
    if referer:
        try:
            parsed = urlsplit(referer)
            if (
                parsed.scheme in {"http", "https"}
                and parsed.hostname
                and parsed.username is None
                and parsed.password is None
            ):
                candidate = f"{parsed.scheme}://{parsed.netloc}"
                if candidate in allowed_origins:
                    return allowed_origins[allowed_origins.index(candidate)]
        except ValueError:
            return fallback

    return fallback


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, session: Session = Depends(get_db_session)) -> Any:
    try:
        return register_user(session, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, session: Session = Depends(get_db_session)) -> Any:
    try:
        return login_user(session, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/me", response_model=UserRead)
def me(current_user: User = Depends(get_current_user)) -> Any:
    return current_user


def send_smtp_email_sync(
    recipient: str,
    subject: str,
    body_html: str,
    settings: Settings,
) -> None:
    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = settings.smtp_from_email or settings.smtp_user
        msg["To"] = recipient
        msg["Subject"] = subject
        msg.attach(MIMEText(body_html, "html", "utf-8"))

        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(settings.smtp_user, settings.smtp_password)
            server.sendmail(settings.smtp_user, recipient, msg.as_string())

        logger.info("Password reset email sent successfully via SMTP.")
    except Exception:
        # SMTP exceptions may contain sensitive message or authentication data.
        logger.error("Failed to send password reset email via SMTP.")


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_db_session),
) -> Any:
    user = session.scalar(select(User).where(User.email == payload.email.lower()))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Email address not found",
        )

    settings = get_settings()
    origin = _trusted_frontend_origin(request, settings)

    token = secrets.token_urlsafe(32)
    user.reset_token = token
    user.reset_token_expires = datetime.now(UTC) + timedelta(minutes=15)
    session.add(user)

    reset_link = f"{origin}/reset-password?token={token}"
    subject = "Đặt lại mật khẩu tài khoản Secondhand Marketplace"
    email_body = f"""
    <html>
        <body style="font-family: sans-serif; padding: 20px; line-height: 1.6;">
            <h2 style="color: #6366f1;">Yêu cầu đặt lại mật khẩu</h2>
            <p>Xin chào,</p>
            <p>Chúng tôi đã nhận được yêu cầu đặt lại mật khẩu cho tài khoản của bạn (<strong>{escape(user.email)}</strong>).</p>
            <p>Vui lòng click vào đường dẫn dưới đây để tiến hành đặt lại mật khẩu:</p>
            <p style="margin: 20px 0;">
                <a href="{escape(reset_link, quote=True)}" style="display: inline-block; padding: 10px 20px; background-color: #6366f1; color: white; text-decoration: none; border-radius: 6px; font-weight: bold;">
                    Đặt lại mật khẩu
                </a>
            </p>
            <p>Đường dẫn này có hiệu lực trong vòng 15 phút.</p>
            <p>Nếu bạn không thực hiện yêu cầu này, vui lòng bỏ qua email này.</p>
        </body>
    </html>
    """

    # Avoid persisting password reset emails when mock emails are disabled.
    if settings.mock_emails_enabled:
        mock_email = MockEmail(
            recipient=user.email,
            subject=subject,
            body=email_body,
        )
        session.add(mock_email)

    session.commit()

    if settings.mock_emails_enabled:
        logger.info("Password reset email stored in the mock mailbox.")

    if settings.smtp_host and settings.smtp_user and settings.smtp_password:
        background_tasks.add_task(
            send_smtp_email_sync,
            user.email,
            subject,
            email_body,
            settings,
        )
    elif not settings.mock_emails_enabled:
        logger.warning("Password reset email delivery is not configured.")

    log_activity(
        session,
        actor_id=str(user.id),
        verb="forgot_password",
        target_type="User",
        target_id=str(user.id),
        details={"token_issued": True},
    )

    return {"message": "Reset instructions sent to your mailbox."}


@router.get("/verify-reset-token/{token}")
def verify_reset_token(
    token: str,
    session: Session = Depends(get_db_session),
) -> Any:
    user = session.scalar(select(User).where(User.reset_token == token))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token",
        )

    now = datetime.now(UTC)
    expires = user.reset_token_expires
    if expires and expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)

    if not expires or expires < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset token has expired",
        )

    return {"email": user.email}


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    session: Session = Depends(get_db_session),
) -> Any:
    user = session.scalar(select(User).where(User.reset_token == payload.token))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token",
        )

    now = datetime.now(UTC)
    expires = user.reset_token_expires
    if expires and expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)

    if not expires or expires < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset token has expired",
        )

    user.password_hash = hash_password(payload.new_password)
    user.reset_token = None
    user.reset_token_expires = None
    session.add(user)
    session.commit()

    log_activity(
        session,
        actor_id=str(user.id),
        verb="reset_password",
        target_type="User",
        target_id=str(user.id),
    )
    return {"message": "Password has been reset successfully."}


@router.get("/mock-emails", response_model=list[MockEmailRead])
def list_mock_emails(
    session: Session = Depends(get_db_session),
) -> Any:
    settings = get_settings()
    if not settings.mock_emails_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden",
        )

    stmt = select(MockEmail).order_by(MockEmail.created_at.desc())
    return list(session.scalars(stmt))
