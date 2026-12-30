"""
URL configuration for the Personal Finance Tracker project.
"""
from django.contrib import admin
from django.urls import include, path

from finance import views as finance_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("budgets/", include("budgets.urls")),
    path("", include("finance.urls")),
    path("", finance_views.dashboard_view, name="dashboard"),
]
