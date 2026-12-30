from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.db import models
from django.utils import timezone


class PasswordResetOTP(models.Model):
    """Stores a hashed 6-digit password reset OTP with expiry and attempt limits."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="password_reset_otps",
    )
    email = models.EmailField(db_index=True)
    otp_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    verified_at = models.DateTimeField(null=True, blank=True)
    reset_expires_at = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    is_invalidated = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "created_at"]),
            models.Index(fields=["email", "created_at"]),
        ]

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @property
    def is_reset_window_expired(self):
        return bool(self.reset_expires_at and timezone.now() >= self.reset_expires_at)

    @property
    def is_locked(self):
        return self.failed_attempts >= self.max_attempts

    @property
    def attempts_remaining(self):
        return max(0, self.max_attempts - self.failed_attempts)

    @property
    def seconds_until_expiry(self):
        remaining = int((self.expires_at - timezone.now()).total_seconds())
        return max(0, remaining)

    def verify_code(self, raw_otp):
        """Compare candidate OTP against stored salted hash."""
        return check_password(raw_otp, self.otp_hash)

    def __str__(self):
        return f"PasswordResetOTP(user_id={self.user_id}, created={self.created_at:%Y-%m-%d %H:%M})"

