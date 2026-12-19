from datetime import timedelta

from django.contrib.auth import authenticate, get_user_model
from django.db.models import Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.accounts.models import LoginLog, RoleStageFilePermission, WechatBinding
from apps.accounts.permission_serializers import (
    RoleStageFilePermissionMatrixSerializer,
    buildPermissionMatrixPayload,
)
from apps.accounts.serializers import (
    CustomTokenObtainPairSerializer,
    LoginLogQuerySerializer,
    LoginLogSerializer,
    MeProfileSerializer,
    ResetPasswordSerializer,
    RevocableTokenRefreshSerializer,
    UserCreateSerializer,
    AvatarUploadSerializer,
    UserSerializer,
    UserUpdateSerializer,
    WechatBindSerializer,
    WechatLoginSerializer,
)
from apps.accounts.wechat import (
    WechatApiError,
    consume_bind_ticket,
    create_bind_ticket,
    exchange_code_for_session,
)
from apps.accounts.security import recordLogin, revokeUserTokens
from apps.audit.models import AuditLog
from apps.audit.services import diffValues, recordAudit, recordAuditChanges, snapshot
from apps.common.pagination import StandardPagination
from apps.common.permissions import IsAdminRole, isCustomerRole
from apps.common.response import fail, ok
from apps.orders.serializers import user_display_name

User = get_user_model()

USER_AUDIT_FIELDS = ("username", "first_name", "role", "email", "is_active", "hire_date", "customer")


def _permissionMatrixSnapshot():
    return {
        f"{row.role}.{row.stage}": row.can_view
        for row in RoleStageFilePermission.objects.all()
    }


def issue_auth_payload(user):
    refresh = CustomTokenObtainPairSerializer.get_token(user)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "user": UserSerializer(user).data,
    }


def _loginFailureReason(username):
    user = User.objects.filter(username=username).only("is_active").first() if username else None
    if user is not None and not user.is_active:
        return "AUTH_USER_DISABLED"
    return "AUTH_INVALID_CREDENTIALS"


class LoginView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        username = str(request.data.get("username") or "").strip()[:150]
        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            raise InvalidToken(exc.args[0]) from exc
        except AuthenticationFailed:
            reason = _loginFailureReason(username)
            recordLogin(
                request,
                method=LoginLog.Method.PASSWORD,
                success=False,
                username=username,
                reason=reason,
            )
            if reason == "AUTH_USER_DISABLED":
                return fail("AUTH_USER_DISABLED", "账号已停用", request=request, status=403)
            return fail("AUTH_INVALID_CREDENTIALS", "用户名或密码错误", request=request, status=401)
        except ValidationError:
            recordLogin(
                request, method=LoginLog.Method.PASSWORD, success=False, username=username, reason="VALIDATION_ERROR"
            )
            raise
        recordLogin(request, method=LoginLog.Method.PASSWORD, success=True, user=serializer.user)
        return ok(serializer.validated_data, message="登录成功", request=request)


class RefreshView(TokenRefreshView):
    serializer_class = RevocableTokenRefreshSerializer

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == 200:
            return ok(response.data, message="刷新成功", request=request)
        return response


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return ok(UserSerializer(request.user, context={"request": request}).data, request=request)

    def patch(self, request):
        """本人只能改姓名和邮箱；角色、账号、启用状态等一律忽略。"""
        payload = {k: request.data[k] for k in ("first_name", "email") if k in request.data}
        serializer = MeProfileSerializer(request.user, data=payload, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(
            UserSerializer(request.user, context={"request": request}).data,
            message="保存成功",
            request=request,
        )


class MeAvatarView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = AvatarUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request, status=400)
        upload = serializer.validated_data["file"]
        user = request.user
        if user.avatar:
            user.avatar.delete(save=False)
        user.avatar.save(upload.name, upload, save=True)
        return ok(UserSerializer(user, context={"request": request}).data, message="已更新", request=request)

    def delete(self, request):
        user = request.user
        if user.avatar:
            user.avatar.delete(save=True)
        return ok(UserSerializer(user, context={"request": request}).data, message="已删除", request=request)


class WechatLoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = WechatLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.validated_data["code"]

        try:
            session = exchange_code_for_session(code)
        except WechatApiError as exc:
            return fail(exc.code, exc.message, request=request, status=400)

        openid = session["openid"]
        unionid = session.get("unionid") or ""

        binding = WechatBinding.objects.select_related("user").filter(openid=openid).first()
        if binding:
            user = binding.user
            if not user.is_active:
                recordLogin(
                    request,
                    method=LoginLog.Method.WECHAT,
                    success=False,
                    user=user,
                    reason="AUTH_USER_DISABLED",
                    client="miniapp",
                )
                return fail("AUTH_USER_DISABLED", "账号已停用", request=request, status=403)
            recordLogin(request, method=LoginLog.Method.WECHAT, success=True, user=user, client="miniapp")
            return ok(issue_auth_payload(user), message="登录成功", request=request)

        recordLogin(
            request, method=LoginLog.Method.WECHAT, success=False, reason="WECHAT_NOT_BOUND", client="miniapp"
        )
        bind_ticket = create_bind_ticket(openid, unionid)
        return fail(
            "WECHAT_NOT_BOUND",
            "微信未绑定员工账号",
            errors={"bind_ticket": bind_ticket},
            request=request,
            status=400,
        )


class WechatBindView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = WechatBindSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data["username"]
        password = serializer.validated_data["password"]
        bind_ticket = serializer.validated_data["bind_ticket"]

        ticket_data = consume_bind_ticket(bind_ticket)
        if not ticket_data:
            return fail("WECHAT_BIND_TICKET_INVALID", "绑定凭证无效或已过期，请重新微信登录", request=request)

        openid = ticket_data["openid"]
        unionid = ticket_data.get("unionid") or ""

        if WechatBinding.objects.filter(openid=openid).exists():
            return fail("WECHAT_OPENID_TAKEN", "该微信已绑定其他账号", request=request, status=409)

        user = authenticate(request, username=username, password=password)
        if user is None:
            recordLogin(
                request,
                method=LoginLog.Method.WECHAT_BIND,
                success=False,
                username=username,
                reason=_loginFailureReason(username),
                client="miniapp",
            )
            return fail("AUTH_INVALID_CREDENTIALS", "用户名或密码错误", request=request, status=400)
        if not user.is_active:
            return fail("AUTH_USER_DISABLED", "账号已停用", request=request, status=403)

        if WechatBinding.objects.filter(user=user).exists():
            return fail("WECHAT_ALREADY_BOUND", "该账号已绑定其他微信", request=request, status=409)

        WechatBinding.objects.create(user=user, openid=openid, unionid=unionid or "")
        recordLogin(request, method=LoginLog.Method.WECHAT_BIND, success=True, user=user, client="miniapp")
        return ok(issue_auth_payload(user), message="绑定成功", request=request)


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by("id")
    permission_classes = [IsAuthenticated, IsAdminRole]
    pagination_class = StandardPagination
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_serializer_class(self):
        if self.action == "create":
            return UserCreateSerializer
        if self.action in ("partial_update", "update"):
            return UserUpdateSerializer
        return UserSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        search = (self.request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(username__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )
        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            return self.get_paginated_response(UserSerializer(page, many=True).data)
        return ok(UserSerializer(queryset, many=True).data, request=request)

    def retrieve(self, request, *args, **kwargs):
        return ok(UserSerializer(self.get_object()).data, request=request)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        recordAuditChanges(
            request, user, {}, snapshot(user, USER_AUDIT_FIELDS), action=AuditLog.Action.CREATE, target_label=user.username
        )
        return ok(UserSerializer(user).data, message="账号已创建", request=request, status=201)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        new_role = request.data.get("role", instance.role)
        new_active = request.data.get("is_active", instance.is_active)
        if instance.role == User.Role.ADMIN and (
            new_role != User.Role.ADMIN or new_active is False or str(new_active).lower() == "false"
        ):
            active_admins = User.objects.filter(role=User.Role.ADMIN, is_active=True).exclude(pk=instance.pk)
            if not active_admins.exists():
                return fail(
                    "LAST_ADMIN_PROTECTED",
                    "至少保留一名启用中的管理员",
                    request=request,
                    status=400,
                )
        was_active = instance.is_active
        before = snapshot(instance, USER_AUDIT_FIELDS)
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        if was_active and not user.is_active:
            revokeUserTokens(user)
        recordAuditChanges(request, user, before, snapshot(user, USER_AUDIT_FIELDS), target_label=user.username)
        return ok(UserSerializer(user).data, message="更新成功", request=request)

    @action(detail=True, methods=["post"], url_path="force-logout")
    def force_logout(self, request, pk=None):
        user = self.get_object()
        if user.pk == request.user.pk:
            return fail("USER_FORCE_LOGOUT_SELF", "不能强制下线自己", request=request, status=400)
        revoked = revokeUserTokens(user)
        recordAudit(
            request,
            target_type="user",
            target_id=user.pk,
            action=AuditLog.Action.FORCE_LOGOUT,
            target_label=user.username,
        )
        return ok({"revoked_refresh_tokens": revoked}, message="已强制下线", request=request)

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        user = self.get_object()
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user.set_password(serializer.validated_data["password"])
        user.save(update_fields=["password"])
        recordAudit(
            request,
            target_type="user",
            target_id=user.pk,
            action=AuditLog.Action.RESET_PASSWORD,
            target_label=user.username,
        )
        return ok({}, message="密码已重置", request=request)


class RoleStageFilePermissionView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        return ok({"items": buildPermissionMatrixPayload()}, request=request)

    def put(self, request):
        serializer = RoleStageFilePermissionMatrixSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        items = serializer.validated_data["items"]
        before = _permissionMatrixSnapshot()
        for item in items:
            RoleStageFilePermission.objects.update_or_create(
                role=item["role"],
                stage=item["stage"],
                defaults={"can_view": item["can_view"]},
            )
        changes = diffValues(before, _permissionMatrixSnapshot())
        if changes:
            recordAudit(
                request,
                target_type="stage_file_permission",
                target_id="matrix",
                changes=changes,
                target_label="阶段文件查看权限",
            )
        return ok({"items": buildPermissionMatrixPayload()}, message="权限已更新", request=request)


class LoginLogListView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        query = LoginLogQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data
        since = timezone.now() - timedelta(days=params["days"])
        qs = LoginLog.objects.filter(created_at__gte=since)
        if params["success"] is not None:
            qs = qs.filter(success=params["success"])
        if params["method"]:
            qs = qs.filter(method=params["method"])
        if params["user"]:
            qs = qs.filter(user_id=params["user"])
        keyword = params["search"].strip()
        if keyword:
            qs = qs.filter(Q(username__icontains=keyword) | Q(ip__startswith=keyword))
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(LoginLogSerializer(page, many=True).data)


class MentionableUsersView(APIView):
    """Users that can be @mentioned in stage comments (active, non-customer)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        if isCustomerRole(request.user):
            return fail("FORBIDDEN", "客户角色不可提及用户", request=request, status=403)
        search = (request.query_params.get("search") or "").strip()
        qs = (
            User.objects.filter(is_active=True)
            .exclude(role__in=[User.Role.CUSTOMER, User.Role.BOT])
            .order_by("username")
        )
        if search:
            qs = qs.filter(
                Q(username__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )
        qs = qs[:50]
        data = [
            {
                "id": u.id,
                "username": u.username,
                "display_name": user_display_name(u),
            }
            for u in qs
        ]
        return ok(data, request=request)
