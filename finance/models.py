from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone


class Category(models.Model):
    """Income and Expense categories shared across the application."""

    INCOME = "income"
    EXPENSE = "expense"
    TYPE_CHOICES = [
        (INCOME, "Income"),
        (EXPENSE, "Expense"),
    ]

    name = models.CharField(max_length=60)
    type = models.CharField(max_length=10, choices=TYPE_CHOICES)
    icon = models.CharField(
        max_length=40,
        blank=True,
        default="bi-tag",
        help_text="Bootstrap Icons class name, e.g. bi-cart",
    )

    class Meta:
        verbose_name_plural = "Categories"
        ordering = ["type", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "type"],
                name="unique_category_name_type",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.get_type_display()})"


class Income(models.Model):
    """Tracks an income entry belonging to a specific user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="incomes",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="incomes",
        limit_choices_to={"type": Category.INCOME},
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    date = models.DateField(default=timezone.localdate)
    description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        indexes = [
            models.Index(fields=["user", "date"]),
            models.Index(fields=["user", "category"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="income_amount_positive",
            )
        ]

    def clean(self):
        super().clean()
        if self.category_id and self.category.type != Category.INCOME:
            raise ValidationError({"category": "Please select an income category."})

    def __str__(self):
        return f"{self.user.username} - {self.category.name}: ₹{self.amount} ({self.date})"


class Expense(models.Model):
    """Tracks an expense entry belonging to a specific user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="expenses",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="expenses",
        limit_choices_to={"type": Category.EXPENSE},
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    date = models.DateField(default=timezone.localdate)
    description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        indexes = [
            models.Index(fields=["user", "date"]),
            models.Index(fields=["user", "category"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="expense_amount_positive",
            )
        ]

    def clean(self):
        super().clean()
        if self.category_id and self.category.type != Category.EXPENSE:
            raise ValidationError({"category": "Please select an expense category."})

    def __str__(self):
        return f"{self.user.username} - {self.category.name}: ₹{self.amount} ({self.date})"


class SavingsGoal(models.Model):
    """Represents a user's savings target."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="savings_goals",
    )
    name = models.CharField(max_length=120)
    target_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    target_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["target_date", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(target_amount__gt=0),
                name="savings_goal_target_positive",
            )
        ]

    @property
    def current_amount(self):
        total = self.contributions.aggregate(total=Sum("amount"))["total"]
        return total or Decimal("0.00")

    @property
    def remaining_amount(self):
        remaining = self.target_amount - self.current_amount
        return max(remaining, Decimal("0.00"))

    @property
    def progress_percent(self):
        if self.target_amount <= 0:
            return 0
        pct = (self.current_amount / self.target_amount) * Decimal("100")
        return min(round(float(pct), 1), 100.0)

    @property
    def is_completed(self):
        return self.current_amount >= self.target_amount

    def __str__(self):
        return f"{self.name} (₹{self.current_amount} / ₹{self.target_amount})"


class SavingsContribution(models.Model):
    """Individual deposit/contribution made toward a SavingsGoal."""

    goal = models.ForeignKey(
        SavingsGoal,
        on_delete=models.CASCADE,
        related_name="contributions",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="savings_contributions",
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    date = models.DateField(default=timezone.localdate)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="savings_contribution_amount_positive",
            )
        ]

    def clean(self):
        super().clean()
        if self.goal_id and self.user_id and self.goal.user_id != self.user_id:
            raise ValidationError("You can only contribute to your own savings goals.")

    def __str__(self):
        return f"{self.goal.name}: +₹{self.amount} ({self.date})"
