from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from finance.models import Category, Expense

from .models import Budget


class BudgetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="bob", email="bob@example.com", password="StrongPassword123!"
        )
        self.food = Category.objects.create(name="Food", type=Category.EXPENSE)
        self.today = timezone.localdate()

    def test_budget_80_and_100_warnings(self):
        self.client.force_login(self.user)
        Budget.objects.create(
            user=self.user,
            category=self.food,
            month=self.today.month,
            year=self.today.year,
            amount=Decimal("1000.00"),
        )
        Expense.objects.create(
            user=self.user,
            category=self.food,
            amount=Decimal("850.00"),
            date=self.today,
        )
        resp = self.client.get(reverse("budgets:budget_list"))
        self.assertContains(resp, "Near Limit")

        Expense.objects.create(
            user=self.user,
            category=self.food,
            amount=Decimal("300.00"),
            date=self.today,
        )
        resp = self.client.get(reverse("budgets:budget_list"))
        self.assertContains(resp, "Exceeded")
