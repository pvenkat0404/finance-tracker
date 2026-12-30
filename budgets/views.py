import calendar
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from finance.models import Expense

from .forms import BudgetForm, MONTH_CHOICES
from .models import Budget


@login_required
def budget_list(request):
    """Display monthly & category-wise budgets with live spending progress bars."""
    today = timezone.localdate()
    try:
        selected_month = int(request.GET.get("month", today.month))
        if not 1 <= selected_month <= 12:
            selected_month = today.month
    except (TypeError, ValueError):
        selected_month = today.month

    try:
        selected_year = int(request.GET.get("year", today.year))
    except (TypeError, ValueError):
        selected_year = today.year

    if request.method == "POST":
        form = BudgetForm(request.POST)
        if form.is_valid():
            category = form.cleaned_data["category"]
            month = form.cleaned_data["month"]
            year = form.cleaned_data["year"]
            amount = form.cleaned_data["amount"]

            # Update existing budget if same user+category+month+year exists
            existing = Budget.objects.filter(
                user=request.user, category=category, month=month, year=year
            ).first()
            if existing:
                existing.amount = amount
                existing.save()
                messages.success(
                    request, f"Updated budget for {existing.label} ({calendar.month_name[month]} {year})."
                )
            else:
                budget = form.save(commit=False)
                budget.user = request.user
                budget.save()
                messages.success(
                    request, f"Created budget for {budget.label} ({calendar.month_name[month]} {year})."
                )
            return redirect(f"/budgets/?month={month}&year={year}")
        messages.error(request, "Please correct the errors in the budget form.")
    else:
        form = BudgetForm(initial={"month": selected_month, "year": selected_year})

    budgets_qs = (
        Budget.objects.filter(
            user=request.user, month=selected_month, year=selected_year
        )
        .select_related("category")
        .order_by("category__name")
    )
    expenses_qs = Expense.objects.filter(
        user=request.user, date__year=selected_year, date__month=selected_month
    )

    budget_items = []
    warnings_80 = []
    warnings_100 = []

    for budget in budgets_qs:
        if budget.category is None:
            spent = expenses_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        else:
            spent = expenses_qs.filter(category=budget.category).aggregate(
                total=Sum("amount")
            )["total"] or Decimal("0.00")

        raw_pct = (spent / budget.amount) * Decimal("100") if budget.amount > 0 else Decimal("0")
        pct = round(float(raw_pct), 1)
        bar_width = min(pct, 100.0)
        remaining = budget.amount - spent

        if pct >= 100:
            status = "exceeded"
            bar_class = "bg-danger"
            warnings_100.append(budget.label)
        elif pct >= 80:
            status = "warning"
            bar_class = "bg-warning"
            warnings_80.append(budget.label)
        else:
            status = "ok"
            bar_class = "bg-success"

        budget_items.append(
            {
                "budget": budget,
                "spent": spent,
                "remaining": remaining,
                "percent": pct,
                "bar_width": bar_width,
                "status": status,
                "bar_class": bar_class,
            }
        )

    total_budgeted = sum(
        (item["budget"].amount for item in budget_items if item["budget"].category is not None),
        Decimal("0.00"),
    )
    total_spent_month = expenses_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    context = {
        "form": form,
        "budget_items": budget_items,
        "warnings_80": warnings_80,
        "warnings_100": warnings_100,
        "selected_month": selected_month,
        "selected_year": selected_year,
        "selected_month_name": calendar.month_name[selected_month],
        "month_choices": MONTH_CHOICES,
        "total_budgeted": total_budgeted,
        "total_spent_month": total_spent_month,
    }
    return render(request, "budgets.html", context)


@login_required
def budget_edit(request, pk):
    """Edit an existing budget belonging to the current user."""
    budget = get_object_or_404(Budget, pk=pk, user=request.user)
    if request.method == "POST":
        form = BudgetForm(request.POST, instance=budget)
        if form.is_valid():
            updated = form.save()
            messages.success(request, f"Budget for {updated.label} updated!")
            return redirect(f"/budgets/?month={updated.month}&year={updated.year}")
        messages.error(request, "Please correct the errors below.")
    else:
        form = BudgetForm(instance=budget)

    return render(request, "budget_edit.html", {"form": form, "budget": budget})


@login_required
def budget_delete(request, pk):
    """Delete a budget belonging to the current user (POST only)."""
    budget = get_object_or_404(Budget, pk=pk, user=request.user)
    month, year = budget.month, budget.year
    if request.method == "POST":
        label = budget.label
        budget.delete()
        messages.success(request, f"Deleted budget: {label}.")
    return redirect(f"/budgets/?month={month}&year={year}")
