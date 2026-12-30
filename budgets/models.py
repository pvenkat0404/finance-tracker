from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from finance.models import Category


class Budget(models.Model):
    """
    Monthly budget for a user.
    - If `category` is NULL, it represents the user's overall monthly budget.
    - If `category` is set, it represents a category-wise monthly budget.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="budgets",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="budgets",
        null=True,
        blank=True,
        limit_choices_to={"type": Category.EXPENSE},
        help_text="Leave blank for an overall monthly budget.",
    )
    month = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(2000), MaxValueValidator(2100)]
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "-month", "category__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "category", "month", "year"],
                name="unique_user_category_month_year_budget",
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="budget_amount_positive",
            ),
            models.CheckConstraint(
                condition=Q(month__gte=1) & Q(month__lte=12),
                name="budget_month_valid_range",
            ),
        ]

    def clean(self):
        super().clean()
        if self.category_id and self.category.type != Category.EXPENSE:
            raise ValidationError(
                {"category": "Budgets can only be set for expense categories."}
            )

    @property
    def label(self):
        return self.category.name if self.category else "Overall Monthly Budget"

    def __str__(self):
        return f"{self.user.username} - {self.label} ({self.month:02d}/{self.year}): ₹{self.amount}"
