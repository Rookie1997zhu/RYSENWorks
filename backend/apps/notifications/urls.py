from django.urls import path

from apps.notifications.push_views import AppPushDeviceView
from apps.notifications.subscribe_views import WechatSubscribeView
from apps.notifications.views import (
    NotificationListView,
    NotificationMarkOrderReadView,
    NotificationMarkReadView,
    NotificationUnreadCountView,
)

urlpatterns = [
    path("notifications/", NotificationListView.as_view(), name="notification_list"),
    path("notifications/unread-count/", NotificationUnreadCountView.as_view(), name="notification_unread"),
    path("notifications/read-all/", NotificationMarkReadView.as_view(), name="notification_read_all"),
    path(
        "notifications/read-order/<int:order_id>/",
        NotificationMarkOrderReadView.as_view(),
        name="notification_read_order",
    ),
    path("notifications/push-devices/", AppPushDeviceView.as_view(), name="notification_push_devices"),
    path("notifications/<int:pk>/read/", NotificationMarkReadView.as_view(), name="notification_read"),
    path("notifications/wechat/subscribe/", WechatSubscribeView.as_view(), name="notification_wechat_subscribe"),
]
