import logging
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    ForgotPasswordOTPForm,
    LoginForm,
    RegisterForm,
    StyledSetPasswordForm,
    VerifyOTPForm,
)
from .models import PasswordResetOTP
from .services import (
    _mask_email,
    get_resend_cooldown_remaining,
    issue_password_reset_otp,
)

logger = logging.getLogger("accounts.views")

SESSION_RESET_RECORD_ID = "password_reset_otp_record_id"
SESSION_RESET_EMAIL = "password_reset_otp_email"
SESSION_RESET_VERIFIED_ID = "password_reset_verified_otp_id"


def _clear_password_reset_session(session):
    """Remove all temporary password reset OTP keys from the user session."""
    for key in (
        SESSION_RESET_RECORD_ID,
        SESSION_RESET_EMAIL,
        SESSION_RESET_VERIFIED_ID,
    ):
        session.pop(key, None)


def register_view(request):
    """Handle new user registration."""
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(
                request,
                f"Welcome, {user.first_name or user.username}! Your account has been created.",
            )
            return redirect("dashboard")
        messages.error(request, "Please correct the errors below.")
    else:
        form = RegisterForm()

    return render(request, "register.html", {"form": form})


def login_view(request):
    """Handle user login using email or username."""
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = LoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(
                request, f"Welcome back, {user.first_name or user.username}!"
            )
            next_url = request.GET.get("next") or request.POST.get("next")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
            return redirect("dashboard")
        messages.error(request, "Login failed. Please check your credentials.")
    else:
        form = LoginForm(request=request)

    return render(request, "login.html", {"form": form})


@login_required
def logout_view(request):
    """Log the user out (POST preferred for CSRF safety)."""
    if request.method == "POST":
        logout(request)
        messages.info(request, "You have been logged out securely.")
    return redirect("accounts:login")


def forgot_password_view(request):
    """Step 1: Enter registered email and receive a 6-digit OTP."""
    if request.method == "POST":
        form = ForgotPasswordOTPForm(request.POST)
        if form.is_valid():
            user = form.get_user()
            record, error_message, cooldown = issue_password_reset_otp(user)
            if error_message or record is None:
                messages.error(
                    request,
                    error_message or "Could not send OTP right now. Please try again.",
                )
                return render(
                    request,
                    "registration/password_reset_form.html",
                    {"form": form, "cooldown_seconds": cooldown},
                    status=429 if cooldown > 0 else 502,
                )

            _clear_password_reset_session(request.session)
            request.session[SESSION_RESET_RECORD_ID] = record.id
            request.session[SESSION_RESET_EMAIL] = record.email
            messages.success(
                request,
                f"A 6-digit verification code has been sent to {_mask_email(record.email)}.",
            )
            return redirect("accounts:password_reset_verify")
    else:
        form = ForgotPasswordOTPForm()

    return render(
        request,
        "registration/password_reset_form.html",
        {"form": form, "cooldown_seconds": 0},
    )


def verify_reset_otp_view(request):
    """Step 2: Verify the 6-digit OTP with expiry, attempt limiting, and resend support."""
    record_id = request.session.get(SESSION_RESET_RECORD_ID)
    email = request.session.get(SESSION_RESET_EMAIL)

    if not record_id or not email:
        messages.info(request, "Please enter your email address to request an OTP.")
        return redirect("accounts:password_reset")

    record = PasswordResetOTP.objects.select_related("user").filter(id=record_id).first()
    if record is None or record.used_at is not None:
        _clear_password_reset_session(request.session)
        messages.error(request, "Your OTP session is no longer valid. Please request a new OTP.")
        return redirect("accounts:password_reset")

    masked_email = _mask_email(record.email)
    cooldown_seconds = get_resend_cooldown_remaining(record.user)
    expiry_seconds = record.seconds_until_expiry

    if request.method == "POST":
        form = VerifyOTPForm(request.POST)
        if form.is_valid():
            candidate_otp = form.cleaned_data["otp"]
            with transaction.atomic():
                locked_record = (
                    PasswordResetOTP.objects.select_for_update()
                    .select_related("user")
                    .filter(id=record_id)
                    .first()
                )
                if locked_record is None or locked_record.used_at is not None:
                    _clear_password_reset_session(request.session)
                    messages.error(
                        request,
                        "Your OTP session is no longer valid. Please request a new OTP.",
                    )
                    return redirect("accounts:password_reset")

                if locked_record.is_invalidated or locked_record.is_locked:
                    logger.info(
                        "Rejected OTP verification for invalidated/locked record (user=%s).",
                        masked_email,
                    )
                    form.add_error(
                        "otp",
                        "This OTP is no longer valid due to too many failed attempts. Please request a new OTP.",
                    )
                elif locked_record.is_expired:
                    locked_record.is_invalidated = True
                    locked_record.save(update_fields=["is_invalidated"])
                    logger.info("Expired OTP rejected for %s.", masked_email)
                    form.add_error(
                        "otp",
                        "This OTP has expired. Please request a new verification code.",
                    )
                elif locked_record.verify_code(candidate_otp):
                    now = timezone.now()
                    locked_record.verified_at = now
                    locked_record.reset_expires_at = now + timedelta(
                        seconds=settings.PASSWORD_RESET_SESSION_EXPIRY_SECONDS
                    )
                    locked_record.is_invalidated = True
                    locked_record.save(
                        update_fields=[
                            "verified_at",
                            "reset_expires_at",
                            "is_invalidated",
                        ]
                    )
                    request.session.pop(SESSION_RESET_RECORD_ID, None)
                    request.session[SESSION_RESET_VERIFIED_ID] = locked_record.id
                    logger.info("Password reset OTP verified for %s.", masked_email)
                    messages.success(
                        request,
                        "Code verified! Please enter your new password below.",
                    )
                    return redirect("accounts:password_reset_new_password")
                else:
                    locked_record.failed_attempts += 1
                    update_fields = ["failed_attempts"]
                    if locked_record.is_locked:
                        locked_record.is_invalidated = True
                        update_fields.append("is_invalidated")
                    locked_record.save(update_fields=update_fields)
                    remaining = locked_record.attempts_remaining
                    logger.warning(
                        "Invalid OTP attempt for %s (%s attempts remaining).",
                        masked_email,
                        remaining,
                    )
                    if remaining == 0:
                        form.add_error(
                            "otp",
                            "Too many incorrect attempts. This OTP has been invalidated — please request a new one.",
                        )
                    else:
                        attempt_word = "attempt" if remaining == 1 else "attempts"
                        form.add_error(
                            "otp",
                            f"Invalid verification code. {remaining} {attempt_word} remaining.",
                        )
                record = locked_record
                expiry_seconds = record.seconds_until_expiry
                cooldown_seconds = get_resend_cooldown_remaining(record.user)
    else:
        form = VerifyOTPForm()

    return render(
        request,
        "registration/password_reset_verify_otp.html",
        {
            "form": form,
            "masked_email": masked_email,
            "expiry_seconds": 0 if record.is_invalidated else expiry_seconds,
            "cooldown_seconds": cooldown_seconds,
            "attempts_remaining": record.attempts_remaining,
            "is_otp_invalid": record.is_invalidated or record.is_expired or record.is_locked,
        },
    )


@require_POST
def resend_reset_otp_view(request):
    """POST-only endpoint to resend a new OTP after the 60-second cooldown."""
    email = request.session.get(SESSION_RESET_EMAIL)
    record_id = request.session.get(SESSION_RESET_RECORD_ID)

    user = None
    if record_id:
        existing = PasswordResetOTP.objects.select_related("user").filter(id=record_id).first()
        if existing and existing.user.is_active:
            user = existing.user
    elif email:
        from django.contrib.auth.models import User

        user = User.objects.filter(email__iexact=email, is_active=True).first()

    if user is None:
        _clear_password_reset_session(request.session)
        messages.error(request, "Session expired. Please enter your email address again.")
        return redirect("accounts:password_reset")

    record, error_message, cooldown = issue_password_reset_otp(user)
    if error_message or record is None:
        messages.error(
            request,
            error_message or "Could not resend OTP right now. Please try again.",
        )
        return redirect("accounts:password_reset_verify")

    request.session[SESSION_RESET_RECORD_ID] = record.id
    request.session[SESSION_RESET_EMAIL] = record.email
    request.session.pop(SESSION_RESET_VERIFIED_ID, None)
    messages.success(
        request,
        f"A new 6-digit verification code has been sent to {_mask_email(record.email)}.",
    )
    return redirect("accounts:password_reset_verify")


def reset_password_after_otp_view(request):
    """Step 3: Set a new securely hashed password after OTP verification."""
    verified_id = request.session.get(SESSION_RESET_VERIFIED_ID)
    if not verified_id:
        messages.info(request, "Please verify your email with an OTP before resetting your password.")
        return redirect("accounts:password_reset")

    record = (
        PasswordResetOTP.objects.select_related("user")
        .filter(
            id=verified_id,
            verified_at__isnull=False,
            used_at__isnull=True,
        )
        .first()
    )

    if record is None or record.is_reset_window_expired or not record.user.is_active:
        _clear_password_reset_session(request.session)
        return render(
            request,
            "registration/password_reset_confirm.html",
            {"validlink": False},
        )

    user = record.user
    if request.method == "POST":
        form = StyledSetPasswordForm(user=user, data=request.POST)
        if form.is_valid():
            with transaction.atomic():
                locked = (
                    PasswordResetOTP.objects.select_for_update()
                    .filter(
                        id=record.id,
                        verified_at__isnull=False,
                        used_at__isnull=True,
                    )
                    .first()
                )
                if locked is None or locked.is_reset_window_expired:
                    _clear_password_reset_session(request.session)
                    return render(
                        request,
                        "registration/password_reset_confirm.html",
                        {"validlink": False},
                    )
                # SetPasswordForm.save() hashes the password via user.set_password()
                form.save()
                now = timezone.now()
                locked.used_at = now
                locked.save(update_fields=["used_at"])
                PasswordResetOTP.objects.filter(
                    user=user,
                    used_at__isnull=True,
                ).exclude(id=locked.id).update(is_invalidated=True)

            _clear_password_reset_session(request.session)
            logger.info("Password reset completed via OTP for %s.", _mask_email(user.email))
            return redirect("accounts:password_reset_complete")
    else:
        form = StyledSetPasswordForm(user=user)

    return render(
        request,
        "registration/password_reset_confirm.html",
        {"form": form, "validlink": True},
    )
