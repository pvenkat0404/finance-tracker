import calendar

from django import forms
from django.utils import timezone

from finance.models import Category

from .models import Budget

MONTH_CHOICES = [(i, calendar.month_name[i]) for i in range(1, 13)]


class BudgetForm(forms.ModelForm):
    """Form to create or update an overall or category-wise monthly budget."""

    month = forms.ChoiceField(
        choices=MONTH_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = Budget
        fields = ("category", "month", "year", "amount")
        widgets = {
            "category": forms.Select(attrs={"class": "form-select"}),
            "year": forms.NumberInput(
                attrs={"class": "form-control", "min": "2000", "max": "2100"}
            ),
            "amount": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "0.00",
                    "step": "0.01",
                    "min": "0.01",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(
            type=Category.EXPENSE
        ).order_by("name")
        self.fields["category"].empty_label = "Overall Monthly Budget (All Categories)"
        self.fields["category"].required = False

        today = timezone.localdate()
        if not self.instance.pk:
            self.initial.setdefault("month", today.month)
            self.initial.setdefault("year", today.year)

    def clean_month(self):
        return int(self.cleaned_data["month"])

    def clean_amount(self):
        amount = self.cleaned_data.get("amount")
        if amount is None or amount <= 0:
            raise forms.ValidationError("Budget amount must be greater than zero.")
        return amount
