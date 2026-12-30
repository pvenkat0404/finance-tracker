from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views
from .forms import StyledSetPasswordForm

app_name = "accounts"

urlpatterns = [
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    # Forgot & Reset Password Flow (6-digit OTP)
    path(
        "password-reset/",
        views.forgot_password_view,
        name="password_reset",
    ),
    path(
        "password-reset/verify/",
        views.verify_reset_otp_view,
        name="password_reset_verify",
    ),
    path(
        "password-reset/resend/",
        views.resend_reset_otp_view,
        name="password_reset_resend",
    ),
    path(
        "password-reset/new-password/",
        views.reset_password_after_otp_view,
        name="password_reset_new_password",
    ),
    # Legacy link-based routes retained for backwards compatibility
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="registration/password_reset_done.html",
        ),
        name="password_reset_done",
    ),
    path(
        "reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="registration/password_reset_confirm.html",
            form_class=StyledSetPasswordForm,
            success_url=reverse_lazy("accounts:password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
    path(
        "reset/done/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="registration/password_reset_complete.html",
        ),
        name="password_reset_complete",
    ),
]
