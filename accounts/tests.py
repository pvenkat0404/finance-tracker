import re
import smtplib
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import PasswordResetOTP
from .services import generate_otp


class AccountsAuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="alice",
            email="alice@example.com",
            password="StrongPassword123!",
            first_name="Alice",
        )

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("dashboard"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next=/")

    def test_login_with_email(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"email_or_username": "alice@example.com", "password": "StrongPassword123!"},
        )
        self.assertRedirects(response, reverse("dashboard"))

    def test_duplicate_email_rejected_on_register(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "first_name": "Alice2",
                "last_name": "Test",
                "username": "alice2",
                "email": "alice@example.com",
                "password1": "StrongPassword123!",
                "password2": "StrongPassword123!",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="alice2").exists())

    def test_logout_post(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("accounts:login"))


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="noreply@example.com",
)
class ForgotPasswordOTPTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="bob",
            email="bob@example.com",
            password="OldPassword123!",
            first_name="Bob",
        )

    def _extract_otp_from_outbox(self, index=-1):
        body = mail.outbox[index].body
        match = re.search(r"\b(\d{6})\b", body)
        self.assertIsNotNone(match, f"No 6-digit OTP found in email body: {body}")
        return match.group(1)

    def test_generate_otp_format(self):
        for _ in range(20):
            code = generate_otp()
            self.assertEqual(len(code), 6)
            self.assertTrue(code.isdigit())

    def test_full_otp_reset_and_login_flow(self):
        # 1. Request OTP
        with self.assertLogs("accounts", level="INFO") as log_ctx:
            response = self.client.post(
                reverse("accounts:password_reset"),
                {"email": "bob@example.com"},
            )
        self.assertRedirects(response, reverse("accounts:password_reset_verify"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["bob@example.com"])

        otp = self._extract_otp_from_outbox()

        # Verify OTP is NOT stored in plaintext and NOT logged
        record = PasswordResetOTP.objects.get(user=self.user)
        self.assertNotEqual(record.otp_hash, otp)
        self.assertNotIn(otp, record.otp_hash)
        self.assertTrue(record.verify_code(otp))
        for log_line in log_ctx.output:
            self.assertNotIn(otp, log_line)

        # Verify expiry window is ~5 minutes
        delta = (record.expires_at - record.created_at).total_seconds()
        self.assertGreaterEqual(delta, 299)
        self.assertLessEqual(delta, 301)

        # 2. Verify OTP
        response = self.client.post(
            reverse("accounts:password_reset_verify"),
            {"otp": otp},
        )
        self.assertRedirects(response, reverse("accounts:password_reset_new_password"))

        # 3. Reset password
        new_password = "BrandNewPassword456!"
        response = self.client.post(
            reverse("accounts:password_reset_new_password"),
            {"new_password1": new_password, "new_password2": new_password},
        )
        self.assertRedirects(response, reverse("accounts:password_reset_complete"))

        # Verify password is stored hashed and OTP is marked used
        self.user.refresh_from_db()
        record.refresh_from_db()
        self.assertIsNotNone(record.used_at)
        self.assertNotEqual(self.user.password, new_password)
        self.assertTrue(self.user.check_password(new_password))
        self.assertFalse(self.user.check_password("OldPassword123!"))

        # 4. Login with new password succeeds; old password fails
        fail_login = self.client.post(
            reverse("accounts:login"),
            {"email_or_username": "bob@example.com", "password": "OldPassword123!"},
        )
        self.assertEqual(fail_login.status_code, 200)

        ok_login = self.client.post(
            reverse("accounts:login"),
            {"email_or_username": "bob@example.com", "password": new_password},
        )
        self.assertRedirects(ok_login, reverse("dashboard"))

    def test_unregistered_email_returns_error(self):
        response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": "nobody@example.com"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No active account is registered with this email address.")
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(PasswordResetOTP.objects.count(), 0)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST="smtp.gmail.com",
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_USE_SSL=False,
        EMAIL_HOST_USER="",
        EMAIL_HOST_PASSWORD="",
        DEFAULT_FROM_EMAIL="",
    )
    def test_missing_smtp_credentials_fails_clearly(self):
        with self.assertLogs("accounts.email", level="ERROR") as log_ctx:
            response = self.client.post(
                reverse("accounts:password_reset"),
                {"email": "bob@example.com"},
            )
        self.assertEqual(response.status_code, 502)
        self.assertContains(response, "Email service is not configured yet", status_code=502)
        self.assertEqual(PasswordResetOTP.objects.count(), 0)
        self.assertTrue(any("EMAIL_HOST_USER" in line for line in log_ctx.output))

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST="smtp.gmail.com",
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_USE_SSL=False,
        EMAIL_HOST_USER="sender@gmail.com",
        EMAIL_HOST_PASSWORD="super-secret-app-password",
        DEFAULT_FROM_EMAIL="sender@gmail.com",
    )
    def test_smtp_auth_failure_does_not_leak_secret_or_create_otp(self):
        with (
            patch(
                "accounts.services.get_connection",
                return_value=type(
                    "DummyConn",
                    (),
                    {
                        "open": lambda self: (_ for _ in ()).throw(
                            smtplib.SMTPAuthenticationError(535, b"Bad credentials")
                        ),
                        "close": lambda self: None,
                    },
                )(),
            ),
        ):
            with self.assertLogs("accounts.email", level="ERROR") as log_ctx:
                response = self.client.post(
                    reverse("accounts:password_reset"),
                    {"email": "bob@example.com"},
                )

        self.assertEqual(response.status_code, 502)
        self.assertContains(response, "Email service authentication failed", status_code=502)
        self.assertEqual(PasswordResetOTP.objects.count(), 0)
        combined_logs = "\n".join(log_ctx.output)
        self.assertNotIn("super-secret-app-password", combined_logs)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST="smtp.gmail.com",
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_USE_SSL=False,
        EMAIL_HOST_USER="sender@gmail.com",
        EMAIL_HOST_PASSWORD="abcdabcdabcdabcd",
        DEFAULT_FROM_EMAIL="sender@gmail.com",
    )
    def test_smtp_disconnect_with_535_probe_reports_auth_failure(self):
        with (
            patch(
                "accounts.services.get_connection",
                side_effect=lambda **kwargs: type(
                    "DummyConn",
                    (),
                    {
                        "open": lambda self: (_ for _ in ()).throw(
                            smtplib.SMTPServerDisconnected("Connection unexpectedly closed")
                        ),
                        "close": lambda self: None,
                    },
                )(),
            ),
            patch(
                "accounts.services._probe_smtp_auth_rejection",
                return_value=(True, 535),
            ),
        ):
            with self.assertLogs("accounts.email", level="ERROR") as log_ctx:
                response = self.client.post(
                    reverse("accounts:password_reset"),
                    {"email": "bob@example.com"},
                )

        self.assertEqual(response.status_code, 502)
        self.assertContains(response, "Email service authentication failed", status_code=502)
        self.assertEqual(PasswordResetOTP.objects.count(), 0)
        combined_logs = "\n".join(log_ctx.output)
        self.assertIn("535", combined_logs)
        self.assertNotIn("abcdabcdabcdabcd", combined_logs)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST="user.gmail.com",
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_USE_SSL=False,
        EMAIL_HOST_USER="sender@gmail.com",
        EMAIL_HOST_PASSWORD="abcdabcdabcdabcd",
        DEFAULT_FROM_EMAIL="sender@gmail.com",
    )
    def test_misconfigured_gmail_host_rejected(self):
        with self.assertLogs("accounts.email", level="ERROR") as log_ctx:
            response = self.client.post(
                reverse("accounts:password_reset"),
                {"email": "bob@example.com"},
            )
        self.assertEqual(response.status_code, 502)
        self.assertContains(response, "Email server host is misconfigured", status_code=502)
        self.assertTrue(any("smtp.gmail.com" in line for line in log_ctx.output))

    def test_expired_otp_rejected(self):
        self.client.post(
            reverse("accounts:password_reset"),
            {"email": "bob@example.com"},
        )
        otp = self._extract_otp_from_outbox()
        record = PasswordResetOTP.objects.get(user=self.user)
        record.expires_at = timezone.now() - timedelta(seconds=1)
        record.save(update_fields=["expires_at"])

        response = self.client.post(
            reverse("accounts:password_reset_verify"),
            {"otp": otp},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This OTP has expired")

    def test_cooldown_and_resend_invalidates_old_otp(self):
        self.client.post(
            reverse("accounts:password_reset"),
            {"email": "bob@example.com"},
        )
        first_otp = self._extract_otp_from_outbox(0)

        # Immediate resend blocked by 60s cooldown
        response = self.client.post(
            reverse("accounts:password_reset_resend"),
            follow=True,
        )
        self.assertContains(response, "Please wait")
        self.assertEqual(len(mail.outbox), 1)

        # Simulate 61 seconds elapsed
        first_record = PasswordResetOTP.objects.get(user=self.user)
        first_record.created_at = timezone.now() - timedelta(seconds=61)
        first_record.save(update_fields=["created_at"])

        response = self.client.post(reverse("accounts:password_reset_resend"))
        self.assertRedirects(response, reverse("accounts:password_reset_verify"))
        self.assertEqual(len(mail.outbox), 2)
        second_otp = self._extract_otp_from_outbox(1)

        # First OTP is now invalidated
        first_record.refresh_from_db()
        self.assertTrue(first_record.is_invalidated)

        # Second OTP succeeds
        response = self.client.post(
            reverse("accounts:password_reset_verify"),
            {"otp": second_otp},
        )
        self.assertRedirects(response, reverse("accounts:password_reset_new_password"))

    def test_max_failed_attempts_locks_otp(self):
        self.client.post(
            reverse("accounts:password_reset"),
            {"email": "bob@example.com"},
        )
        real_otp = self._extract_otp_from_outbox()
        wrong_otp = "000000" if real_otp != "000000" else "999999"

        for _ in range(5):
            response = self.client.post(
                reverse("accounts:password_reset_verify"),
                {"otp": wrong_otp},
            )
            self.assertEqual(response.status_code, 200)

        record = PasswordResetOTP.objects.get(user=self.user)
        self.assertEqual(record.failed_attempts, 5)
        self.assertTrue(record.is_invalidated)

        # Even correct OTP is now rejected
        response = self.client.post(
            reverse("accounts:password_reset_verify"),
            {"otp": real_otp},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "no longer valid due to too many failed attempts")

    def test_cannot_access_new_password_page_without_otp_verification(self):
        response = self.client.get(reverse("accounts:password_reset_new_password"))
        self.assertRedirects(response, reverse("accounts:password_reset"))
