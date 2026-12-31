"""Registration, sign-in, sign-out and password recovery."""
from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import auth_rate_limiter, client_address
from app.core.security import (burn_password_check, clear_session_cookie, current_user, needs_rehash, rehash,
                               start_session, utcnow, verify_password)
from app.db.session import get_db
from app.models import AuthSession, User
from app.schemas.account import ForgotIn, LoginIn, MessageOut, RegisterIn, ResetIn, SessionOut, UserOut
from app.services import accounts
from app.services.admin_log import log_activity
from app.services.mailer import send_password_reset

router = APIRouter(prefix="/auth", tags=["auth"])

FAIL_WINDOW = 600
IP_MAX_FAILURES = 40        # many students can share one campus address
EMAIL_MAX_FAILURES = 30     # slows guessing spread over many addresses
_FAIL_MSG = "Too many failed sign-in attempts. Wait about {wait} and try again."


@router.get("/options")
def options(settings: Settings = Depends(get_settings)):
    """What the sign-in pages need to know before anyone is signed in."""
    return {"registration_enabled": settings.registration_enabled,
            "email_domains": settings.registration_domain_list,
            "reset_by_email": settings.email_configured,
            "campus_name": settings.campus_name, "campus_short_name": settings.campus_short_name}


@router.post("/register", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db),
             settings: Settings = Depends(get_settings)):
    """Create a STUDENT account and sign in. There is no way to ask for another role here."""
    auth_rate_limiter.check(f"register:{client_address(request, settings)}", settings.register_limit_per_hour, 3600,
                            message="Too many registrations from this network. Try again in about {wait}.",
                            code="too_many_attempts")
    user = accounts.register_student(
        db, settings, email=body.email, password=body.password, full_name=body.full_name,
        student_number=body.student_number, department=body.department, year_of_study=body.year_of_study)
    user.last_login_at = utcnow()
    exp = start_session(db, response, user, settings)
    db.commit()
    return SessionOut(user=UserOut.model_validate(user), expires_at=exp)


@router.post("/login", response_model=SessionOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db),
          settings: Settings = Depends(get_settings)):
    email = body.email.strip().lower()
    ip = client_address(request, settings)
    pair_key, ip_key, email_key = f"login:{ip}:{email}", f"login-ip:{ip}", f"login-email:{email}"
    limits = ((pair_key, settings.login_max_failures), (ip_key, IP_MAX_FAILURES), (email_key, EMAIL_MAX_FAILURES))
    for key, limit in limits:
        auth_rate_limiter.peek(key, limit, FAIL_WINDOW, message=_FAIL_MSG, code="too_many_attempts")

    user = accounts.find_by_email(db, email)
    if user and user.password_hash:
        valid = verify_password(body.password, user.password_hash)
    else:
        burn_password_check(body.password)
        valid = False
    if not valid or not user.is_active:
        for key, _ in limits:
            auth_rate_limiter.hit(key)
        raise AppError(401, "invalid_credentials", "Email or password is incorrect, or the account is disabled.")
    # Only someone who knows the password learns which portal the account belongs to.
    kind = user.role if user.role in ("admin", "teacher") else "student"
    if body.portal and kind != body.portal:
        raise AppError(403, "wrong_portal", {
            "admin": "This is an administrator account. Use the administrator sign-in.",
            "teacher": "This is a teacher account. Use the teacher sign-in.",
            "student": "This is a student account. Use the student sign-in.",
        }[kind])
    auth_rate_limiter.clear(pair_key)
    if needs_rehash(user.password_hash):
        user.password_hash = rehash(body.password)
    user.last_login_at = utcnow()
    exp = start_session(db, response, user, settings)
    if user.role in ("admin", "teacher"):
        log_activity(db, user, f"{user.role}.sign_in", f"users:{user.id}")
    db.commit()
    return SessionOut(user=UserOut.model_validate(user), expires_at=exp)


@router.post("/logout", response_model=MessageOut)
def logout(request: Request, response: Response, db: Session = Depends(get_db),
           settings: Settings = Depends(get_settings)):
    """End this session on the server and clear the cookie. Safe to call when already signed out."""
    clear_session_cookie(response, settings)
    try:
        current_user(request, db)
    except AppError:
        return MessageOut(message="You are signed out.")
    session = db.get(AuthSession, request.state.session_id)
    session.revoked_at = utcnow()
    db.commit()
    return MessageOut(message="You are signed out.")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.post("/forgot-password", response_model=MessageOut)
def forgot_password(body: ForgotIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db),
                    settings: Settings = Depends(get_settings)):
    """Always answers the same, whether or not the account exists."""
    email = body.email.strip().lower()
    msg = "Too many reset requests. Try again in about {wait}."
    auth_rate_limiter.check(f"forgot:{client_address(request, settings)}", 20, 3600, message=msg,
                            code="too_many_attempts")
    auth_rate_limiter.check(f"forgot-email:{email}", 3, 3600, message=msg, code="too_many_attempts")
    if not settings.email_configured:
        return MessageOut(message="Email is not set up on this server. Ask a CampusLens administrator for a "
                                  "password-reset link.")
    user = accounts.find_by_email(db, email)
    if user and user.is_active:
        link = accounts.issue_reset_link(db, settings, user)
        db.commit()
        tasks.add_task(send_password_reset, settings, user.email, link)
    return MessageOut(message="If an account exists for that email, a reset link is on its way. "
                              f"It works for {settings.password_reset_ttl_minutes} minutes.")


@router.post("/reset-password", response_model=MessageOut)
def reset_password(body: ResetIn, request: Request, response: Response, db: Session = Depends(get_db),
                   settings: Settings = Depends(get_settings)):
    auth_rate_limiter.check(f"reset:{client_address(request, settings)}", 30, 3600,
                            message="Too many attempts. Try again in about {wait}.", code="too_many_attempts")
    accounts.redeem_reset_token(db, body.token, body.password)
    clear_session_cookie(response, settings)
    return MessageOut(message="Your password is set. Sign in with it now.")
