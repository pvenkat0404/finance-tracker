import base64
import logging
import math
import re
import secrets
import smtplib
import ssl
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.mail import EmailMultiAlternatives, get_connection
from django.core.mail.utils import DNS_NAME
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from .models import PasswordResetOTP

logger = logging.getLogger("accounts.email")

_VALID_HOSTNAME_RE = re.compile(r"^[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*$")


def ensure_valid_smtp_hostname():
    """
    Ensure Django's SMTP EHLO/HELO hostname is valid ASCII RFC-1123 syntax.
    Prevents Gmail 501 5.5.4 rejections on machines with non-ASCII hostnames.
    """
    fqdn = DNS_NAME.get_fqdn() or ""
    if not _VALID_HOSTNAME_RE.match(fqdn):
        fallback = getattr(settings, "EMAIL_LOCAL_HOSTNAME", "financetracker.local")
        DNS_NAME._fqdn = fallback
        logger.info(
            "Replaced non-RFC-1123 local SMTP hostname with '%s'.",
            fallback,
        )

PLACEHOLDER_VALUES = {
    "your_email@gmail.com",
    "your_16_char_app_password",
    "replace-this-with-a-long-random-secret-key",
    "noreply@financetracker.local",
}


def _mask_email(email):
    """Mask email for safe operational logging."""
    if not email or "@" not in email:
        return "<invalid>"
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "***"
    else:
        masked_local = local[0] + "***" + local[-1]
    return f"{masked_local}@{domain}"


def generate_otp():
    """Generate a cryptographically secure random 6-digit OTP."""
    return f"{secrets.randbelow(1_000_000):06d}"


def get_resend_cooldown_remaining(user):
    """Return remaining cooldown seconds before another OTP may be sent."""
    cooldown = settings.PASSWORD_RESET_OTP_RESEND_COOLDOWN_SECONDS
    latest = (
        PasswordResetOTP.objects.filter(user=user)
        .order_by("-created_at")
        .first()
    )
    if not latest:
        return 0
    elapsed = (timezone.now() - latest.created_at).total_seconds()
    remaining = math.ceil(cooldown - elapsed)
    return max(0, remaining)


def validate_email_configuration():
    """
    Validate active Django email configuration before attempting delivery.
    Returns (is_valid: bool, error_message: str | None).
    Never includes secrets or credentials in logs or messages.
    """
    backend = getattr(settings, "EMAIL_BACKEND", "")
    is_smtp = "smtp" in backend.lower()

    if not is_smtp:
        # Explicit non-SMTP backend (e.g., locmem in tests or explicitly chosen provider/console)
        return True, None

    host = (getattr(settings, "EMAIL_HOST", "") or "").strip()
    port = getattr(settings, "EMAIL_PORT", None)
    use_tls = bool(getattr(settings, "EMAIL_USE_TLS", False))
    use_ssl = bool(getattr(settings, "EMAIL_USE_SSL", False))
    user = (getattr(settings, "EMAIL_HOST_USER", "") or "").strip()
    password = (getattr(settings, "EMAIL_HOST_PASSWORD", "") or "").strip()
    from_email = (getattr(settings, "DEFAULT_FROM_EMAIL", "") or "").strip()

    if not host:
        logger.error("SMTP configuration error: EMAIL_HOST is missing.")
        return False, "Email delivery is not configured properly. Please contact support."

    if not port:
        logger.error("SMTP configuration error: EMAIL_PORT is missing.")
        return False, "Email delivery is not configured properly. Please contact support."

    if use_tls and use_ssl:
        logger.error(
            "SMTP configuration error: EMAIL_USE_TLS and EMAIL_USE_SSL cannot both be True."
        )
        return False, "Email delivery is misconfigured. Please contact support."

    if not user or user.lower() in PLACEHOLDER_VALUES:
        logger.error(
            "SMTP configuration error: EMAIL_HOST_USER is missing or still set to a placeholder."
        )
        return (
            False,
            "Email service is not configured yet. Please set valid SMTP credentials in the server environment.",
        )

    if not password or password.lower() in PLACEHOLDER_VALUES:
        logger.error(
            "SMTP configuration error: EMAIL_HOST_PASSWORD is missing or still set to a placeholder."
        )
        return (
            False,
            "Email service is not configured yet. Please set valid SMTP credentials in the server environment.",
        )

    if not from_email or from_email.lower() in PLACEHOLDER_VALUES:
        logger.error(
            "SMTP configuration error: DEFAULT_FROM_EMAIL is missing or still set to a placeholder."
        )
        return False, "Sender email address is not configured properly."

    if "gmail.com" in host.lower() and host.lower() != "smtp.gmail.com":
        logger.error(
            "SMTP configuration error: EMAIL_HOST='%s' appears misconfigured for Gmail (expected 'smtp.gmail.com').",
            host,
        )
        return False, "Email server host is misconfigured. Please contact the administrator."

    if host.lower() == "smtp.gmail.com":
        if "@" not in user or any(ch.isspace() for ch in user):
            logger.error(
                "SMTP configuration error: EMAIL_HOST_USER is not a valid Gmail address."
            )
            return False, "Email sender username is misconfigured. Please contact the administrator."
        if len(password) != 16 or not password.isalnum():
            logger.warning(
                "SMTP configuration warning: Gmail App Passwords are normally 16 alphanumeric characters (current length=%s).",
                len(password),
            )

    return True, None


def _probe_smtp_auth_rejection():
    """
    When single-step AUTH PLAIN triggers SMTPServerDisconnected on Gmail,
    run a 2-step AUTH LOGIN probe (no email sent, no secrets logged) to
    detect whether the server is actually rejecting credentials with 535.
    Returns (is_auth_error: bool, smtp_code: int | None).
    """
    host = getattr(settings, "EMAIL_HOST", "")
    port = getattr(settings, "EMAIL_PORT", 587)
    use_tls = bool(getattr(settings, "EMAIL_USE_TLS", False))
    use_ssl = bool(getattr(settings, "EMAIL_USE_SSL", False))
    timeout = min(int(getattr(settings, "EMAIL_TIMEOUT", 15)), 10)
    user = getattr(settings, "EMAIL_HOST_USER", "")
    password = getattr(settings, "EMAIL_HOST_PASSWORD", "")
    local_hostname = getattr(settings, "EMAIL_LOCAL_HOSTNAME", "financetracker.local")

    try:
        ensure_valid_smtp_hostname()
        ctx = ssl.create_default_context()
        if use_ssl:
            client = smtplib.SMTP_SSL(
                host, port, timeout=timeout, local_hostname=local_hostname, context=ctx
            )
        else:
            client = smtplib.SMTP(
                host, port, timeout=timeout, local_hostname=local_hostname
            )
        with client as server:
            server.ehlo(local_hostname)
            if use_tls and not use_ssl:
                server.starttls(context=ctx)
                server.ehlo(local_hostname)
            code, _ = server.docmd("AUTH", "LOGIN")
            if code != 334:
                return False, code
            code, _ = server.docmd(base64.b64encode(user.encode("utf-8")).decode("ascii"))
            if code != 334:
                return code in (534, 535), code
            code, _ = server.docmd(base64.b64encode(password.encode("utf-8")).decode("ascii"))
            return code in (534, 535), code
    except smtplib.SMTPAuthenticationError as exc:
        return True, getattr(exc, "smtp_code", 535)
    except Exception:
        return False, None


def send_password_reset_otp_email(user, otp):
    """
    Send the 6-digit password reset OTP email using Django's configured email backend.
    Returns (sent: bool, error_message: str | None).
    Never logs the OTP, password, or credentials.
    """
    is_valid, config_error = validate_email_configuration()
    if not is_valid:
        return False, config_error

    expiry_minutes = max(1, settings.PASSWORD_RESET_OTP_EXPIRY_SECONDS // 60)
    masked = _mask_email(user.email)
    from_email = settings.DEFAULT_FROM_EMAIL or settings.EMAIL_HOST_USER
    is_smtp = "smtp" in getattr(settings, "EMAIL_BACKEND", "").lower()

    context = {
        "user": user,
        "otp": otp,
        "expiry_minutes": expiry_minutes,
    }

    subject = render_to_string(
        "registration/password_reset_otp_subject.txt", context
    ).strip()
    text_body = render_to_string(
        "registration/password_reset_otp_email.txt", context
    )
    html_body = render_to_string(
        "registration/password_reset_otp_email.html", context
    )

    stage = "connect_and_auth"
    connection = None
    try:
        ensure_valid_smtp_hostname()
        connection = get_connection(fail_silently=False)
        connection.open()

        stage = "send_message"
        message = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=from_email,
            to=[user.email],
            connection=connection,
        )
        message.attach_alternative(html_body, "text/html")
        sent_count = message.send(fail_silently=False)

        if sent_count != 1:
            logger.error(
                "Email provider did not accept password reset OTP for %s (sent_count=%s).",
                masked,
                sent_count,
            )
            return False, "Unable to send the OTP email right now. Please try again shortly."

        logger.info(
            "Password reset OTP email accepted by backend (%s) for %s.",
            settings.EMAIL_BACKEND,
            masked,
        )
        return True, None

    except smtplib.SMTPAuthenticationError as exc:
        logger.error(
            "SMTP authentication failed while sending OTP to %s (host=%s, port=%s, code=%s). "
            "Verify EMAIL_HOST_USER matches the Google account and EMAIL_HOST_PASSWORD is a valid 16-char App Password.",
            masked,
            getattr(settings, "EMAIL_HOST", ""),
            getattr(settings, "EMAIL_PORT", ""),
            getattr(exc, "smtp_code", "unknown"),
        )
        return (
            False,
            "Email service authentication failed. Please verify the SMTP username and App Password.",
        )
    except smtplib.SMTPServerDisconnected:
        if is_smtp and stage == "connect_and_auth":
            is_auth_error, probe_code = _probe_smtp_auth_rejection()
            if is_auth_error:
                logger.error(
                    "SMTP authentication rejected while sending OTP to %s (host=%s, port=%s, code=%s; "
                    "server dropped initial AUTH PLAIN connection). "
                    "Verify EMAIL_HOST_USER and regenerate your Google App Password in .env.",
                    masked,
                    getattr(settings, "EMAIL_HOST", ""),
                    getattr(settings, "EMAIL_PORT", ""),
                    probe_code,
                )
                return (
                    False,
                    "Email service authentication failed. Please verify the SMTP username and App Password.",
                )
        logger.error(
            "SMTP server disconnected unexpectedly during '%s' while sending OTP to %s (host=%s, port=%s).",
            stage,
            masked,
            getattr(settings, "EMAIL_HOST", ""),
            getattr(settings, "EMAIL_PORT", ""),
        )
        return (
            False,
            "Could not connect to the email server. Please try again in a few moments.",
        )
    except smtplib.SMTPRecipientsRefused:
        logger.error("SMTP server refused recipient address %s.", masked)
        return (
            False,
            "The email server rejected this email address. Please check it and try again.",
        )
    except smtplib.SMTPSenderRefused as exc:
        logger.error(
            "SMTP server refused sender address (code=%s). Check DEFAULT_FROM_EMAIL.",
            getattr(exc, "smtp_code", "unknown"),
        )
        return (
            False,
            "Email sender configuration was rejected by the mail server. Please contact the administrator.",
        )
    except (smtplib.SMTPConnectError, TimeoutError, OSError) as exc:
        logger.error(
            "SMTP connection/network failure during '%s' while sending OTP to %s (host=%s, port=%s): %s",
            stage,
            masked,
            getattr(settings, "EMAIL_HOST", ""),
            getattr(settings, "EMAIL_PORT", ""),
            type(exc).__name__,
        )
        return (
            False,
            "Could not connect to the email server. Please try again in a few moments.",
        )
    except smtplib.SMTPException as exc:
        logger.error(
            "SMTP error during '%s' while sending OTP to %s (code=%s): %s",
            stage,
            masked,
            getattr(exc, "smtp_code", "unknown"),
            type(exc).__name__,
        )
        return (
            False,
            "Failed to deliver the OTP email. Please try again later.",
        )
    except Exception as exc:
        logger.exception(
            "Unexpected error during '%s' while sending password reset OTP to %s: %s",
            stage,
            masked,
            type(exc).__name__,
        )
        return (
            False,
            "An unexpected error occurred while sending the OTP. Please try again later.",
        )
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass


def issue_password_reset_otp(user):
    """
    Enforce cooldown, generate and email a fresh OTP, and store ONLY its salted hash
    if the email provider accepts the message.

    Returns (otp_record: PasswordResetOTP | None, error_message: str | None, cooldown_seconds: int).
    """
    cooldown_remaining = get_resend_cooldown_remaining(user)
    if cooldown_remaining > 0:
        logger.info(
            "OTP resend blocked by cooldown for %s (%ss remaining).",
            _mask_email(user.email),
            cooldown_remaining,
        )
        return (
            None,
            f"Please wait {cooldown_remaining} seconds before requesting a new OTP.",
            cooldown_remaining,
        )

    otp = generate_otp()
    sent, error_message = send_password_reset_otp_email(user, otp)
    if not sent:
        return None, error_message, 0

    now = timezone.now()
    expires_at = now + timedelta(seconds=settings.PASSWORD_RESET_OTP_EXPIRY_SECONDS)
    otp_hash = make_password(otp)

    with transaction.atomic():
        PasswordResetOTP.objects.filter(
            user=user,
            used_at__isnull=True,
            is_invalidated=False,
        ).update(is_invalidated=True)

        record = PasswordResetOTP.objects.create(
            user=user,
            email=user.email.strip().lower(),
            otp_hash=otp_hash,
            expires_at=expires_at,
            max_attempts=settings.PASSWORD_RESET_OTP_MAX_ATTEMPTS,
        )

    return record, None, settings.PASSWORD_RESET_OTP_RESEND_COOLDOWN_SECONDS

