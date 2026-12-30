import calendar
import csv
from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import ExpenseForm, IncomeForm, SavingsContributionForm, SavingsGoalForm
from .models import Category, Expense, Income, SavingsContribution, SavingsGoal


def _shift_month(year, month, delta):
    """Return (year, month) shifted by `delta` months."""
    total = year * 12 + (month - 1) + delta
    return total // 12, (total % 12) + 1


@login_required
def dashboard_view(request):
    """Main interactive dashboard with summary KPIs, charts, and recent activity."""
    user = request.user
    today = timezone.localdate()

    incomes_qs = Income.objects.filter(user=user)
    expenses_qs = Expense.objects.filter(user=user)

    total_income = incomes_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    total_expenses = expenses_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    total_balance = total_income - total_expenses

    monthly_income = incomes_qs.filter(
        date__year=today.year, date__month=today.month
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    monthly_expenses = expenses_qs.filter(
        date__year=today.year, date__month=today.month
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    monthly_savings = monthly_income - monthly_expenses

    # Last 6 months overview for charts & table
    month_labels = []
    income_series = []
    expense_series = []
    savings_series = []
    monthly_overview = []

    for offset in range(-5, 1):
        y, m = _shift_month(today.year, today.month, offset)
        label = f"{calendar.month_abbr[m]} {y}"
        m_inc = incomes_qs.filter(date__year=y, date__month=m).aggregate(
            total=Sum("amount")
        )["total"] or Decimal("0.00")
        m_exp = expenses_qs.filter(date__year=y, date__month=m).aggregate(
            total=Sum("amount")
        )["total"] or Decimal("0.00")
        m_sav = m_inc - m_exp

        month_labels.append(label)
        income_series.append(float(m_inc))
        expense_series.append(float(m_exp))
        savings_series.append(float(m_sav))
        monthly_overview.append(
            {
                "label": label,
                "income": m_inc,
                "expense": m_exp,
                "savings": m_sav,
            }
        )

    # Expense category breakdown (Pie / Doughnut chart)
    cat_breakdown = (
        expenses_qs.values("category__name")
        .annotate(total=Sum("amount"))
        .order_by("-total")
    )
    cat_labels = [row["category__name"] for row in cat_breakdown]
    cat_values = [float(row["total"]) for row in cat_breakdown]

    # Recent transactions (combine latest income + expenses)
    recent_incomes = [
        {
            "date": item.date,
            "type": "income",
            "category": item.category.name,
            "icon": item.category.icon,
            "description": item.description,
            "amount": item.amount,
            "created_at": item.created_at,
        }
        for item in incomes_qs.select_related("category")[:8]
    ]
    recent_expenses = [
        {
            "date": item.date,
            "type": "expense",
            "category": item.category.name,
            "icon": item.category.icon,
            "description": item.description,
            "amount": item.amount,
            "created_at": item.created_at,
        }
        for item in expenses_qs.select_related("category")[:8]
    ]
    recent_transactions = sorted(
        recent_incomes + recent_expenses,
        key=lambda x: (x["date"], x["created_at"]),
        reverse=True,
    )[:8]

    context = {
        "total_balance": total_balance,
        "total_income": total_income,
        "total_expenses": total_expenses,
        "monthly_income": monthly_income,
        "monthly_expenses": monthly_expenses,
        "monthly_savings": monthly_savings,
        "recent_transactions": recent_transactions,
        "monthly_overview": list(reversed(monthly_overview)),
        "chart_data": {
            "monthLabels": month_labels,
            "incomeSeries": income_series,
            "expenseSeries": expense_series,
            "savingsSeries": savings_series,
            "catLabels": cat_labels,
            "catValues": cat_values,
        },
        "current_month_label": f"{calendar.month_name[today.month]} {today.year}",
    }
    return render(request, "dashboard.html", context)


@login_required
def income_list(request):
    """Display user's income records and handle adding new income."""
    if request.method == "POST":
        form = IncomeForm(request.POST)
        if form.is_valid():
            income = form.save(commit=False)
            income.user = request.user
            income.save()
            messages.success(
                request,
                f"Income of ₹{income.amount:,.2f} ({income.category.name}) added successfully!",
            )
            return redirect("finance:income_list")
        messages.error(request, "Please fix the errors in the form below.")
    else:
        form = IncomeForm()

    incomes = Income.objects.filter(user=request.user).select_related("category")

    # Optional quick filters
    selected_category = request.GET.get("category", "").strip()
    search_query = request.GET.get("q", "").strip()
    if selected_category:
        incomes = incomes.filter(category_id=selected_category)
    if search_query:
        incomes = incomes.filter(description__icontains=search_query)

    all_user_incomes = Income.objects.filter(user=request.user)
    today = timezone.localdate()
    total_income = all_user_incomes.aggregate(total=Sum("amount"))["total"] or Decimal(
        "0.00"
    )
    monthly_income = (
        all_user_incomes.filter(date__year=today.year, date__month=today.month).aggregate(
            total=Sum("amount")
        )["total"]
        or Decimal("0.00")
    )

    context = {
        "form": form,
        "incomes": incomes,
        "income_categories": Category.objects.filter(type=Category.INCOME),
        "selected_category": selected_category,
        "search_query": search_query,
        "total_income": total_income,
        "monthly_income": monthly_income,
        "income_count": all_user_incomes.count(),
    }
    return render(request, "income.html", context)


@login_required
def income_edit(request, pk):
    """Edit an existing income record owned by the current user."""
    income = get_object_or_404(Income, pk=pk, user=request.user)

    if request.method == "POST":
        form = IncomeForm(request.POST, instance=income)
        if form.is_valid():
            form.save()
            messages.success(request, "Income record updated successfully!")
            return redirect("finance:income_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = IncomeForm(instance=income)

    return render(request, "income_edit.html", {"form": form, "income": income})


@login_required
def income_delete(request, pk):
    """Delete an income record owned by the current user (POST only)."""
    income = get_object_or_404(Income, pk=pk, user=request.user)
    if request.method == "POST":
        amount = income.amount
        cat_name = income.category.name
        income.delete()
        messages.success(
            request, f"Deleted income entry: ₹{amount:,.2f} ({cat_name})."
        )
    return redirect("finance:income_list")


# ---------------- Expense CRUD (Step 6) ----------------


@login_required
def expense_list(request):
    """Display user's expense records and handle adding a new expense."""
    if request.method == "POST":
        form = ExpenseForm(request.POST)
        if form.is_valid():
            expense = form.save(commit=False)
            expense.user = request.user
            expense.save()
            messages.success(
                request,
                f"Expense of ₹{expense.amount:,.2f} ({expense.category.name}) added successfully!",
            )
            return redirect("finance:expense_list")
        messages.error(request, "Please fix the errors in the form below.")
    else:
        form = ExpenseForm()

    expenses = Expense.objects.filter(user=request.user).select_related("category")

    selected_category = request.GET.get("category", "").strip()
    search_query = request.GET.get("q", "").strip()
    if selected_category:
        expenses = expenses.filter(category_id=selected_category)
    if search_query:
        expenses = expenses.filter(description__icontains=search_query)

    all_user_expenses = Expense.objects.filter(user=request.user)
    today = timezone.localdate()
    total_expenses = all_user_expenses.aggregate(total=Sum("amount"))[
        "total"
    ] or Decimal("0.00")
    monthly_expenses = (
        all_user_expenses.filter(
            date__year=today.year, date__month=today.month
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    context = {
        "form": form,
        "expenses": expenses,
        "expense_categories": Category.objects.filter(type=Category.EXPENSE),
        "selected_category": selected_category,
        "search_query": search_query,
        "total_expenses": total_expenses,
        "monthly_expenses": monthly_expenses,
        "expense_count": all_user_expenses.count(),
    }
    return render(request, "expenses.html", context)


@login_required
def expense_edit(request, pk):
    """Edit an existing expense record owned by the current user."""
    expense = get_object_or_404(Expense, pk=pk, user=request.user)

    if request.method == "POST":
        form = ExpenseForm(request.POST, instance=expense)
        if form.is_valid():
            form.save()
            messages.success(request, "Expense record updated successfully!")
            return redirect("finance:expense_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = ExpenseForm(instance=expense)

    return render(request, "expense_edit.html", {"form": form, "expense": expense})


@login_required
def expense_delete(request, pk):
    """Delete an expense record owned by the current user (POST only)."""
    expense = get_object_or_404(Expense, pk=pk, user=request.user)
    if request.method == "POST":
        amount = expense.amount
        cat_name = expense.category.name
        expense.delete()
        messages.success(
            request, f"Deleted expense entry: ₹{amount:,.2f} ({cat_name})."
        )
    return redirect("finance:expense_list")


# ---------------- Transaction History & CSV Export (Step 9) ----------------


def _get_filtered_transactions(request):
    """Build filtered and sorted combined income + expense list for request.user."""
    user = request.user
    tx_type = request.GET.get("type", "").strip()
    category_id = request.GET.get("category", "").strip()
    start_date = request.GET.get("start_date", "").strip()
    end_date = request.GET.get("end_date", "").strip()
    search_query = request.GET.get("q", "").strip()
    sort_by = request.GET.get("sort", "date_desc").strip()

    transactions = []

    if tx_type in ("", "income"):
        inc_qs = Income.objects.filter(user=user).select_related("category")
        if category_id:
            inc_qs = inc_qs.filter(category_id=category_id)
        if start_date:
            inc_qs = inc_qs.filter(date__gte=start_date)
        if end_date:
            inc_qs = inc_qs.filter(date__lte=end_date)
        if search_query:
            inc_qs = inc_qs.filter(description__icontains=search_query) | inc_qs.filter(
                category__name__icontains=search_query
            )
        for item in inc_qs.distinct():
            transactions.append(
                {
                    "id": item.pk,
                    "date": item.date,
                    "type": "income",
                    "category": item.category.name,
                    "icon": item.category.icon,
                    "description": item.description,
                    "amount": item.amount,
                    "edit_url_name": "finance:income_edit",
                }
            )

    if tx_type in ("", "expense"):
        exp_qs = Expense.objects.filter(user=user).select_related("category")
        if category_id:
            exp_qs = exp_qs.filter(category_id=category_id)
        if start_date:
            exp_qs = exp_qs.filter(date__gte=start_date)
        if end_date:
            exp_qs = exp_qs.filter(date__lte=end_date)
        if search_query:
            exp_qs = exp_qs.filter(description__icontains=search_query) | exp_qs.filter(
                category__name__icontains=search_query
            )
        for item in exp_qs.distinct():
            transactions.append(
                {
                    "id": item.pk,
                    "date": item.date,
                    "type": "expense",
                    "category": item.category.name,
                    "icon": item.category.icon,
                    "description": item.description,
                    "amount": item.amount,
                    "edit_url_name": "finance:expense_edit",
                }
            )

    if sort_by == "date_asc":
        transactions.sort(key=lambda x: x["date"])
    elif sort_by == "amount_desc":
        transactions.sort(key=lambda x: x["amount"], reverse=True)
    elif sort_by == "amount_asc":
        transactions.sort(key=lambda x: x["amount"])
    else:
        sort_by = "date_desc"
        transactions.sort(key=lambda x: x["date"], reverse=True)

    filters = {
        "type": tx_type,
        "category": category_id,
        "start_date": start_date,
        "end_date": end_date,
        "q": search_query,
        "sort": sort_by,
    }
    return transactions, filters


@login_required
def transactions_view(request):
    """Display searchable, filterable, sortable history of all transactions."""
    transactions, filters = _get_filtered_transactions(request)

    total_in = sum(
        (t["amount"] for t in transactions if t["type"] == "income"), Decimal("0.00")
    )
    total_out = sum(
        (t["amount"] for t in transactions if t["type"] == "expense"), Decimal("0.00")
    )
    net_total = total_in - total_out

    context = {
        "transactions": transactions,
        "filters": filters,
        "categories": Category.objects.all().order_by("type", "name"),
        "total_in": total_in,
        "total_out": total_out,
        "net_total": net_total,
        "query_string": request.GET.urlencode(),
    }
    return render(request, "transactions.html", context)


@login_required
def transactions_export_csv(request):
    """Export the user's currently filtered transactions to CSV."""
    transactions, _ = _get_filtered_transactions(request)

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="transactions.csv"'

    writer = csv.writer(response)
    writer.writerow(["Date", "Type", "Category", "Description", "Amount"])
    for tx in transactions:
        writer.writerow(
            [
                tx["date"].isoformat(),
                tx["type"].capitalize(),
                tx["category"],
                tx["description"],
                f"{tx['amount']:.2f}",
            ]
        )
    return response


# ---------------- Savings Goals (Step 10) ----------------


@login_required
def savings_list(request):
    """Display all savings goals and handle creating new goals."""
    if request.method == "POST":
        form = SavingsGoalForm(request.POST)
        if form.is_valid():
            goal = form.save(commit=False)
            goal.user = request.user
            goal.save()
            messages.success(request, f"Savings goal '{goal.name}' created!")
            return redirect("finance:savings_list")
        messages.error(request, "Please correct the errors in the goal form.")
    else:
        form = SavingsGoalForm()

    goals = SavingsGoal.objects.filter(user=request.user).prefetch_related(
        "contributions"
    )
    total_saved = sum((g.current_amount for g in goals), Decimal("0.00"))
    total_target = sum((g.target_amount for g in goals), Decimal("0.00"))
    completed_count = sum(1 for g in goals if g.is_completed)

    context = {
        "form": form,
        "contrib_form": SavingsContributionForm(),
        "goals": goals,
        "total_saved": total_saved,
        "total_target": total_target,
        "completed_count": completed_count,
        "today_iso": timezone.localdate().isoformat(),
    }
    return render(request, "savings.html", context)


@login_required
def savings_contribute(request, pk):
    """Add a savings contribution to a goal owned by the current user."""
    goal = get_object_or_404(SavingsGoal, pk=pk, user=request.user)
    if request.method == "POST":
        form = SavingsContributionForm(request.POST)
        if form.is_valid():
            contrib = form.save(commit=False)
            contrib.goal = goal
            contrib.user = request.user
            contrib.save()
            messages.success(
                request,
                f"Added ₹{contrib.amount:,.2f} to '{goal.name}'!",
            )
        else:
            messages.error(request, "Please enter a valid positive contribution amount.")
    return redirect("finance:savings_list")


@login_required
def savings_edit(request, pk):
    """Edit an existing savings goal owned by the current user."""
    goal = get_object_or_404(SavingsGoal, pk=pk, user=request.user)
    if request.method == "POST":
        form = SavingsGoalForm(request.POST, instance=goal)
        if form.is_valid():
            form.save()
            messages.success(request, f"Updated savings goal '{goal.name}'!")
            return redirect("finance:savings_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = SavingsGoalForm(instance=goal)
    return render(request, "savings_edit.html", {"form": form, "goal": goal})


@login_required
def savings_delete(request, pk):
    """Delete a savings goal (and its contributions) owned by the current user."""
    goal = get_object_or_404(SavingsGoal, pk=pk, user=request.user)
    if request.method == "POST":
        name = goal.name
        goal.delete()
        messages.success(request, f"Deleted savings goal '{name}'.")
    return redirect("finance:savings_list")


# ---------------- Reports & Analytics (Step 11) ----------------


def _build_report_data(user, period):
    """Aggregate income, expense, category, and savings analytics for the chosen period."""
    today = timezone.localdate()
    period = period if period in ("daily", "weekly", "monthly", "yearly") else "monthly"

    if period == "daily":
        start_date = today
        end_date = today
        period_label = f"Daily Report — {today.strftime('%d %b %Y')}"
    elif period == "weekly":
        start_date = today - timedelta(days=6)
        end_date = today
        period_label = f"Weekly Report — {start_date.strftime('%d %b')} to {end_date.strftime('%d %b %Y')}"
    elif period == "yearly":
        start_date = today.replace(month=1, day=1)
        end_date = today.replace(month=12, day=31)
        period_label = f"Yearly Report — {today.year}"
    else:
        start_date = today.replace(day=1)
        last_day = calendar.monthrange(today.year, today.month)[1]
        end_date = today.replace(day=last_day)
        period_label = f"Monthly Report — {calendar.month_name[today.month]} {today.year}"

    incomes_qs = Income.objects.filter(
        user=user, date__gte=start_date, date__lte=end_date
    ).select_related("category")
    expenses_qs = Expense.objects.filter(
        user=user, date__gte=start_date, date__lte=end_date
    ).select_related("category")

    total_income = incomes_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    total_expenses = expenses_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    net_savings = total_income - total_expenses
    savings_rate = (
        round(float((net_savings / total_income) * Decimal("100")), 1)
        if total_income > 0
        else 0.0
    )

    # Category-wise expense analysis
    raw_cat = (
        expenses_qs.values("category__name")
        .annotate(total=Sum("amount"))
        .order_by("-total")
    )
    expense_by_category = []
    for row in raw_cat:
        share = (
            round(float((row["total"] / total_expenses) * Decimal("100")), 1)
            if total_expenses > 0
            else 0.0
        )
        expense_by_category.append(
            {
                "name": row["category__name"],
                "total": row["total"],
                "share": share,
            }
        )

    # Monthly savings report across the current year
    monthly_savings_rows = []
    year_inc_qs = Income.objects.filter(user=user, date__year=today.year)
    year_exp_qs = Expense.objects.filter(user=user, date__year=today.year)
    for m in range(1, 13):
        m_inc = year_inc_qs.filter(date__month=m).aggregate(total=Sum("amount"))[
            "total"
        ] or Decimal("0.00")
        m_exp = year_exp_qs.filter(date__month=m).aggregate(total=Sum("amount"))[
            "total"
        ] or Decimal("0.00")
        monthly_savings_rows.append(
            {
                "month": calendar.month_abbr[m],
                "income": m_inc,
                "expense": m_exp,
                "savings": m_inc - m_exp,
            }
        )

    return {
        "period": period,
        "period_label": period_label,
        "start_date": start_date,
        "end_date": end_date,
        "total_income": total_income,
        "total_expenses": total_expenses,
        "net_savings": net_savings,
        "savings_rate": savings_rate,
        "expense_by_category": expense_by_category,
        "monthly_savings_rows": monthly_savings_rows,
        "income_count": incomes_qs.count(),
        "expense_count": expenses_qs.count(),
        "incomes": incomes_qs,
        "expenses": expenses_qs,
        "chart_data": {
            "income": float(total_income),
            "expenses": float(total_expenses),
            "catLabels": [c["name"] for c in expense_by_category],
            "catValues": [float(c["total"]) for c in expense_by_category],
            "months": [r["month"] for r in monthly_savings_rows],
            "monthIncome": [float(r["income"]) for r in monthly_savings_rows],
            "monthExpense": [float(r["expense"]) for r in monthly_savings_rows],
        },
        "current_year": today.year,
    }


@login_required
def reports_view(request):
    """Display Daily, Weekly, Monthly, and Yearly financial analytics."""
    period = request.GET.get("period", "monthly").strip().lower()
    context = _build_report_data(request.user, period)
    return render(request, "reports.html", context)


@login_required
def reports_export_csv(request):
    """Download the selected period's financial report as a CSV file."""
    period = request.GET.get("period", "monthly").strip().lower()
    data = _build_report_data(request.user, period)

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="finance_report_{data["period"]}.csv"'
    )
    writer = csv.writer(response)
    writer.writerow([data["period_label"]])
    writer.writerow(["Date Range", f"{data['start_date']} to {data['end_date']}"])
    writer.writerow([])
    writer.writerow(["Metric", "Amount"])
    writer.writerow(["Total Income", f"{data['total_income']:.2f}"])
    writer.writerow(["Total Expenses", f"{data['total_expenses']:.2f}"])
    writer.writerow(["Net Savings", f"{data['net_savings']:.2f}"])
    writer.writerow(["Savings Rate (%)", f"{data['savings_rate']:.1f}"])
    writer.writerow([])
    writer.writerow(["Expense Category Analysis"])
    writer.writerow(["Category", "Total Spent", "Share (%)"])
    for row in data["expense_by_category"]:
        writer.writerow([row["name"], f"{row['total']:.2f}", f"{row['share']:.1f}"])
    writer.writerow([])
    writer.writerow([f"Monthly Savings Report ({data['current_year']})"])
    writer.writerow(["Month", "Income", "Expenses", "Savings"])
    for row in data["monthly_savings_rows"]:
        writer.writerow(
            [
                row["month"],
                f"{row['income']:.2f}",
                f"{row['expense']:.2f}",
                f"{row['savings']:.2f}",
            ]
        )
    return response
