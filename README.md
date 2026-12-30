# Personal Finance Tracker (FinTrack)

A responsive Personal Finance Tracker built with **HTML5, CSS3, JavaScript, Bootstrap 5, Chart.js, Python, Django 5.2 LTS, and MySQL**.

## Features
- **Authentication**: Register, login with email or username, logout, forgot/reset password, PBKDF2 hashing, strict per-user data isolation.
- **Dashboard**: Total Balance, Total Income, Total Expenses, Monthly Savings, Recent Transactions, Income vs Expenses chart, Expense Category doughnut chart, Monthly Savings Trend chart.
- **Income & Expense Management**: Full CRUD with 5 income categories and 10 expense categories.
- **Budget Management**: Overall and category-wise monthly budgets with progress bars and 80% / 100% alerts.
- **Transaction History**: Combined view with search, type/category/date filters, sorting, and CSV export.
- **Savings Goals**: Target amounts/dates, inline contributions, live progress bars, edit/delete.
- **Reports & Analytics**: Daily, weekly, monthly, and yearly reports with charts, category share analysis, monthly savings table, and CSV download.
- **UI**: Modern fintech design with Light & Dark mode toggle.

## Quick Setup (Windows PowerShell)

```powershell
# 1. Create & activate virtual environment
python -m venv C:\Users\<you>\.venvs\finance-tracker
C:\Users\<you>\.venvs\finance-tracker\Scripts\Activate.ps1

# 2. Install dependencies
cd personal-finance-tracker
pip install -r requirements.txt

# 3. Configure .env (copy from .env.example and set DB_PASSWORD & DJANGO_SECRET_KEY)

# 4. Run migrations & seed default categories
python manage.py migrate
python manage.py seed_categories

# 5. Start the server
python manage.py runserver
```

## Running Automated Tests

```powershell
python manage.py check
python manage.py test
```

## Production Deployment Checklist
1. Set `DJANGO_DEBUG=False` in `.env`.
2. Use a strong, unique `DJANGO_SECRET_KEY`.
3. Set `DJANGO_ALLOWED_HOSTS` to your real domain(s).
4. Configure a real SMTP `EMAIL_BACKEND` for password reset emails.
5. Run `python manage.py collectstatic` and serve behind HTTPS (e.g. Gunicorn/Waitress + Nginx).
6. Enable secure cookies (`SESSION_COOKIE_SECURE = True`, `CSRF_COOKIE_SECURE = True`).
