from django.urls import path

from apps.approvals.views import (
    ApprovalAttachmentDetailView,
    ApprovalAttachmentView,
    ApprovalCalendarView,
    ApprovalCollectionView,
    ApprovalDecisionView,
    ApprovalDetailView,
    ApprovalSummaryView,
    ApprovalTranslationView,
    ApprovalWithdrawalView,
    LeaveBalanceView,
)

urlpatterns = [
    path("approvals/", ApprovalCollectionView.as_view(), name="approval_list"),
    path("approvals/leave-balance/", LeaveBalanceView.as_view(), name="approval_leave_balance"),
    path("approvals/summary/", ApprovalSummaryView.as_view(), name="approval_summary"),
    path("approvals/calendar/", ApprovalCalendarView.as_view(), name="approval_calendar"),
    path("approvals/<int:pk>/", ApprovalDetailView.as_view(), name="approval_detail"),
    path("approvals/<int:pk>/decision/", ApprovalDecisionView.as_view(), name="approval_decision"),
    path("approvals/<int:pk>/withdrawal/", ApprovalWithdrawalView.as_view(), name="approval_withdrawal"),
    path("approvals/<int:pk>/translation/", ApprovalTranslationView.as_view(), name="approval_translation"),
    path("approvals/<int:pk>/attachments/", ApprovalAttachmentView.as_view(), name="approval_attachments"),
    path(
        "approvals/<int:pk>/attachments/<int:aid>/",
        ApprovalAttachmentDetailView.as_view(),
        name="approval_attachment_detail",
    ),
]
