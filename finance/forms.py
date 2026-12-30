from django import forms
from django.utils import timezone

from .models import Category, Expense, Income, SavingsContribution, SavingsGoal


class IncomeForm(forms.ModelForm):
    """Form for adding and editing user income records."""

    class Meta:
        model = Income
        fields = ("category", "amount", "date", "description")
        widgets = {
            "category": forms.Select(attrs={"class": "form-select"}),
            "amount": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "0.00",
                    "step": "0.01",
                    "min": "0.01",
                }
            ),
            "date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"},
                format="%Y-%m-%d",
            ),
            "description": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Optional note (e.g. Monthly salary)",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(
            type=Category.INCOME
        ).order_by("name")
        self.fields["category"].empty_label = "Select income category"
        if not self.instance.pk and not self.initial.get("date"):
            self.initial["date"] = timezone.localdate()

    def clean_amount(self):
        amount = self.cleaned_data.get("amount")
        if amount is None or amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        return amount


class ExpenseForm(forms.ModelForm):
    """Form for adding and editing user expense records."""

    class Meta:
        model = Expense
        fields = ("category", "amount", "date", "description")
        widgets = {
            "category": forms.Select(attrs={"class": "form-select"}),
            "amount": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "0.00",
                    "step": "0.01",
                    "min": "0.01",
                }
            ),
            "date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"},
                format="%Y-%m-%d",
            ),
            "description": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Optional note (e.g. Grocery shopping)",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(
            type=Category.EXPENSE
        ).order_by("name")
        self.fields["category"].empty_label = "Select expense category"
        if not self.instance.pk and not self.initial.get("date"):
            self.initial["date"] = timezone.localdate()

    def clean_amount(self):
        amount = self.cleaned_data.get("amount")
        if amount is None or amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        return amount


class SavingsGoalForm(forms.ModelForm):
    """Form for creating and editing a user's savings goal."""

    class Meta:
        model = SavingsGoal
        fields = ("name", "target_amount", "target_date", "notes")
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. Emergency Fund"}
            ),
            "target_amount": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "0.00",
                    "step": "0.01",
                    "min": "0.01",
                }
            ),
            "target_date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"},
                format="%Y-%m-%d",
            ),
            "notes": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 2,
                    "placeholder": "Optional notes about this goal...",
                }
            ),
        }

    def clean_target_amount(self):
        amount = self.cleaned_data.get("target_amount")
        if amount is None or amount <= 0:
            raise forms.ValidationError("Target amount must be greater than zero.")
        return amount


class SavingsContributionForm(forms.ModelForm):
    """Form for adding a deposit/contribution toward a savings goal."""

    class Meta:
        model = SavingsContribution
        fields = ("amount", "date", "note")
        widgets = {
            "amount": forms.NumberInput(
                attrs={
                    "class": "form-control form-control-sm",
                    "placeholder": "Amount",
                    "step": "0.01",
                    "min": "0.01",
                }
            ),
            "date": forms.DateInput(
                attrs={"class": "form-control form-control-sm", "type": "date"},
                format="%Y-%m-%d",
            ),
            "note": forms.TextInput(
                attrs={
                    "class": "form-control form-control-sm",
                    "placeholder": "Note (optional)",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.initial.get("date"):
            self.initial["date"] = timezone.localdate()

    def clean_amount(self):
        amount = self.cleaned_data.get("amount")
        if amount is None or amount <= 0:
            raise forms.ValidationError("Contribution must be greater than zero.")
        return amount
