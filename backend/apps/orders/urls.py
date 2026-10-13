from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.orders.views import (
    CommentTranslateView,
    OrderCommentListCreateView,
    OrderMilestoneDetailView,
    OrderMilestoneListCreateView,
    OrderProductionReportDetailView,
    OrderProductionReportListCreateView,
    OrderViewSet,
    ProductionDefectReportTemplateView,
    StageAttachmentDetailView,
    StageAttachmentListCreateView,
    StageAttachmentReviewView,
    StageCommentListCreateView,
    StageFolderDetailView,
    StageFolderListCreateView,
)
from apps.orders.stage_media import (
    StageAttachmentContentView,
    StageFolderArchiveIssueView,
    StageFolderArchiveView,
)

router = DefaultRouter()
router.register("orders", OrderViewSet, basename="order")

urlpatterns = [
    path(
        "orders/production-defect-report-template/",
        ProductionDefectReportTemplateView.as_view(),
        name="production_defect_report_template",
    ),
    path("", include(router.urls)),
    path(
        "orders/<int:order_id>/comments/",
        OrderCommentListCreateView.as_view(),
        name="order_comments",
    ),
    path(
        "orders/<int:order_id>/milestones/",
        OrderMilestoneListCreateView.as_view(),
        name="order_milestones",
    ),
    path(
        "orders/<int:order_id>/milestones/<int:milestone_id>/",
        OrderMilestoneDetailView.as_view(),
        name="order_milestone_detail",
    ),
    path(
        "orders/<int:order_id>/production-reports/",
        OrderProductionReportListCreateView.as_view(),
        name="order_production_reports",
    ),
    path(
        "orders/<int:order_id>/production-reports/<int:report_id>/",
        OrderProductionReportDetailView.as_view(),
        name="order_production_report_detail",
    ),
    path(
        "orders/<int:order_id>/comments/<int:comment_id>/translate/",
        CommentTranslateView.as_view(),
        name="comment_translate",
    ),
    path(
        "orders/<int:order_id>/stages/<str:stage>/folders/",
        StageFolderListCreateView.as_view(),
        name="stage_folders",
    ),
    path(
        "orders/<int:order_id>/stages/<str:stage>/folders/<int:folder_id>/",
        StageFolderDetailView.as_view(),
        name="stage_folder_detail",
    ),
    path(
        "orders/<int:order_id>/stages/<str:stage>/attachments/",
        StageAttachmentListCreateView.as_view(),
        name="stage_attachments",
    ),
    path(
        "orders/<int:order_id>/stages/<str:stage>/attachments/<int:attachment_id>/",
        StageAttachmentDetailView.as_view(),
        name="stage_attachment_detail",
    ),
    path(
        "orders/<int:order_id>/stages/<str:stage>/attachments/<int:attachment_id>/review/",
        StageAttachmentReviewView.as_view(),
        name="stage_attachment_review",
    ),
    path(
        "orders/<int:order_id>/stages/<str:stage>/attachments/<int:attachment_id>/content/",
        StageAttachmentContentView.as_view(),
        name="stage_attachment_content",
    ),
    path(
        "orders/<int:order_id>/stages/<str:stage>/folders/<str:folder_id>/archive/",
        StageFolderArchiveView.as_view(),
        name="stage_folder_archive",
    ),
    path(
        "orders/<int:order_id>/stages/<str:stage>/folders/<str:folder_id>/archive-issue/",
        StageFolderArchiveIssueView.as_view(),
        name="stage_folder_archive_issue",
    ),
    path(
        "orders/<int:order_id>/stages/<str:stage>/comments/",
        StageCommentListCreateView.as_view(),
        name="stage_comments",
    ),
]
