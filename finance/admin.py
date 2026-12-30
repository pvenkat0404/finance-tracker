from django.contrib import admin

from .models import Category, Expense, Income, SavingsContribution, SavingsGoal


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "type", "icon")
    list_filter = ("type",)
    search_fields = ("name",)


@admin.register(Income)
class IncomeAdmin(admin.ModelAdmin):
    list_display = ("user", "category", "amount", "date", "description")
    list_filter = ("category", "date")
    search_fields = ("description", "user__username", "user__email")
    date_hierarchy = "date"


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("user", "category", "amount", "date", "description")
    list_filter = ("category", "date")
    search_fields = ("description", "user__username", "user__email")
    date_hierarchy = "date"


@admin.register(SavingsGoal)
class SavingsGoalAdmin(admin.ModelAdmin):
    list_display = ("user", "name", "target_amount", "target_date")
    search_fields = ("name", "user__username")


@admin.register(SavingsContribution)
class SavingsContributionAdmin(admin.ModelAdmin):
    list_display = ("user", "goal", "amount", "date", "note")
    list_filter = ("date",)
    search_fields = ("goal__name", "note", "user__username")
