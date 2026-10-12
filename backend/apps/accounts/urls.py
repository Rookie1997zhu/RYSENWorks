from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.accounts.views import (
    LoginLogListView,
    LoginView,
    MeAvatarView,
    MeView,
    MentionableUsersView,
    RefreshView,
    RoleStageFilePermissionView,
    UserViewSet,
    WechatBindView,
    WechatLoginView,
)

auth_urlpatterns = [
    path("login/", LoginView.as_view(), name="auth_login"),
    path("refresh/", RefreshView.as_view(), name="auth_refresh"),
    path("me/", MeView.as_view(), name="auth_me"),
    path("me/avatar/", MeAvatarView.as_view(), name="auth_me_avatar"),
    path("wechat/login/", WechatLoginView.as_view(), name="auth_wechat_login"),
    path("wechat/bind/", WechatBindView.as_view(), name="auth_wechat_bind"),
]

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")

user_urlpatterns = [
    path("users/mentionable/", MentionableUsersView.as_view(), name="users_mentionable"),
    path("stage-file-permissions/", RoleStageFilePermissionView.as_view(), name="stage_file_permissions"),
    *router.urls,
]

console_urlpatterns = [
    path("login-logs/", LoginLogListView.as_view(), name="console_login_logs"),
]
