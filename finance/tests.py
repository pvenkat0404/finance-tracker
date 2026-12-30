from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Category, Expense, Income, SavingsGoal


class FinanceFeatureTests(TestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(
            username="user1", email="u1@example.com", password="StrongPassword123!"
        )
        self.user2 = User.objects.create_user(
            username="user2", email="u2@example.com", password="StrongPassword123!"
        )
        self.inc_cat = Category.objects.create(name="Salary", type=Category.INCOME)
        self.exp_cat = Category.objects.create(name="Food", type=Category.EXPENSE)
        self.today = timezone.localdate()

    def test_income_crud_and_user_isolation(self):
        self.client.force_login(self.user1)
        resp = self.client.post(
            reverse("finance:income_list"),
            {
                "category": self.inc_cat.pk,
                "amount": "50000.00",
                "date": self.today.isoformat(),
                "description": "Monthly Salary",
            },
        )
        self.assertRedirects(resp, reverse("finance:income_list"))
        inc = Income.objects.get(user=self.user1)

        # User 2 cannot edit or delete User 1's income
        self.client.force_login(self.user2)
        self.assertEqual(
            self.client.get(reverse("finance:income_edit", args=[inc.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("finance:income_delete", args=[inc.pk])
            ).status_code,
            404,
        )
        self.assertTrue(Income.objects.filter(pk=inc.pk).exists())

    def test_expense_and_dashboard_render(self):
        Income.objects.create(
            user=self.user1, category=self.inc_cat, amount=Decimal("10000.00"), date=self.today
        )
        Expense.objects.create(
            user=self.user1, category=self.exp_cat, amount=Decimal("2500.00"), date=self.today
        )
        self.client.force_login(self.user1)
        resp = self.client.get(reverse("dashboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "7500.00")

    def test_transactions_csv_export(self):
        Expense.objects.create(
            user=self.user1,
            category=self.exp_cat,
            amount=Decimal("500.00"),
            date=self.today,
            description="Lunch",
        )
        self.client.force_login(self.user1)
        resp = self.client.get(reverse("finance:transactions_export_csv"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "text/csv")
        self.assertContains(resp, "Lunch")

    def test_savings_goal_and_contribution(self):
        self.client.force_login(self.user1)
        goal = SavingsGoal.objects.create(
            user=self.user1, name="Laptop", target_amount=Decimal("50000.00")
        )
        self.client.post(
            reverse("finance:savings_contribute", args=[goal.pk]),
            {"amount": "10000.00", "date": self.today.isoformat(), "note": "First save"},
        )
        self.assertEqual(goal.current_amount, Decimal("10000.00"))
        self.assertEqual(goal.progress_percent, 20.0)

    def test_reports_csv_export(self):
        self.client.force_login(self.user1)
        for period in ("daily", "weekly", "monthly", "yearly"):
            resp = self.client.get(f"{reverse('finance:reports')}?period={period}")
            self.assertEqual(resp.status_code, 200)
        csv_resp = self.client.get(
            f"{reverse('finance:reports_export_csv')}?period=monthly"
        )
        self.assertEqual(csv_resp.status_code, 200)
        self.assertEqual(csv_resp["Content-Type"], "text/csv")
