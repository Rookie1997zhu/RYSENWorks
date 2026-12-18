from django.urls import path

from . import views_cashflow, views_costs, views_ledger, views_payouts, views_payroll

urlpatterns = [
    path("ledger/", views_ledger.LedgerView.as_view()),
    path("ledger/settle/", views_ledger.LedgerSettleView.as_view()),
    path("ledger/export/", views_ledger.LedgerExportView.as_view()),
    path("ledger/<int:order_id>/", views_ledger.LedgerOrderView.as_view()),
    path("ledger/<int:order_id>/payments/", views_ledger.OrderPaymentsView.as_view()),
    path("payments/<int:pk>/", views_ledger.PaymentDetailView.as_view()),
    path("sales/<int:year>/<int:month>/", views_costs.SalesView.as_view()),
    path("expenses/", views_costs.ExpenseListView.as_view()),
    path("expenses/<int:pk>/", views_costs.ExpenseDetailView.as_view()),
    path("payouts/", views_payouts.PayoutListView.as_view()),
    path("payouts/<int:pk>/", views_payouts.PayoutDetailView.as_view()),
    path("cashflow/", views_cashflow.CashflowView.as_view()),
    path("cashflow/unassigned/", views_cashflow.UnassignedView.as_view()),
    path("cashflow/entries/", views_cashflow.EntryListView.as_view()),
    path("cashflow/entries/<int:pk>/", views_cashflow.EntryDetailView.as_view()),
    path("cashflow/settings/", views_cashflow.SettingsView.as_view()),
    path("attachments/", views_costs.AttachmentListView.as_view()),
    path("summary/", views_costs.SummaryView.as_view()),
    path("report/export/", views_costs.ReportExportView.as_view()),
    path("payroll/<int:year>/<int:month>/", views_payroll.PayrollMonthView.as_view()),
    path("payroll/<int:year>/<int:month>/<int:employee_id>/", views_payroll.PayView.as_view()),
    path("employees/", views_payroll.EmployeeListView.as_view()),
    path("employees/<int:pk>/", views_payroll.EmployeeDetailView.as_view()),
    path("attendance/", views_payroll.AttendanceListView.as_view()),
    path("attendance/<int:pk>/", views_payroll.AttendanceDetailView.as_view()),
    path("attachments/<int:pk>/", views_costs.AttachmentDetailView.as_view()),
    path("attachments/<int:pk>/download/", views_costs.AttachmentDownloadView.as_view()),
]
