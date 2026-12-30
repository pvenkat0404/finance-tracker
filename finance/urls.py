from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("income/", views.income_list, name="income_list"),
    path("income/<int:pk>/edit/", views.income_edit, name="income_edit"),
    path("income/<int:pk>/delete/", views.income_delete, name="income_delete"),
    path("expenses/", views.expense_list, name="expense_list"),
    path("expenses/<int:pk>/edit/", views.expense_edit, name="expense_edit"),
    path("expenses/<int:pk>/delete/", views.expense_delete, name="expense_delete"),
    path("transactions/", views.transactions_view, name="transactions"),
    path(
        "transactions/export/csv/",
        views.transactions_export_csv,
        name="transactions_export_csv",
    ),
    path("savings/", views.savings_list, name="savings_list"),
    path("savings/<int:pk>/contribute/", views.savings_contribute, name="savings_contribute"),
    path("savings/<int:pk>/edit/", views.savings_edit, name="savings_edit"),
    path("savings/<int:pk>/delete/", views.savings_delete, name="savings_delete"),
    path("reports/", views.reports_view, name="reports"),
    path("reports/export/csv/", views.reports_export_csv, name="reports_export_csv"),
]
