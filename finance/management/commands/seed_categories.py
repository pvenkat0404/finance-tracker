from django.core.management.base import BaseCommand

from finance.models import Category

DEFAULT_CATEGORIES = [
    # Income categories
    ("Salary", Category.INCOME, "bi-cash-stack"),
    ("Business", Category.INCOME, "bi-briefcase"),
    ("Freelancing", Category.INCOME, "bi-laptop"),
    ("Investments", Category.INCOME, "bi-graph-up-arrow"),
    ("Other", Category.INCOME, "bi-plus-circle"),
    # Expense categories
    ("Food", Category.EXPENSE, "bi-egg-fried"),
    ("Shopping", Category.EXPENSE, "bi-bag"),
    ("Transportation", Category.EXPENSE, "bi-bus-front"),
    ("Education", Category.EXPENSE, "bi-mortarboard"),
    ("Healthcare", Category.EXPENSE, "bi-heart-pulse"),
    ("Entertainment", Category.EXPENSE, "bi-controller"),
    ("Rent", Category.EXPENSE, "bi-house-door"),
    ("Bills", Category.EXPENSE, "bi-receipt"),
    ("Travel", Category.EXPENSE, "bi-airplane"),
    ("Other", Category.EXPENSE, "bi-three-dots"),
]


class Command(BaseCommand):
    help = "Seeds the default income and expense categories into the database."

    def handle(self, *args, **options):
        created_count = 0
        for name, cat_type, icon in DEFAULT_CATEGORIES:
            _, created = Category.objects.get_or_create(
                name=name,
                type=cat_type,
                defaults={"icon": icon},
            )
            if created:
                created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Done! Created {created_count} new categories "
                f"({len(DEFAULT_CATEGORIES)} total default categories checked)."
            )
        )
