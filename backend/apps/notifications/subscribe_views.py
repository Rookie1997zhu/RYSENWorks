from django.contrib.auth import get_user_model
from django.db.models import F
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.accounts.models import WechatBinding
from apps.common.response import fail, ok
from apps.notifications.models import WechatSubscribeGrant
from apps.notifications.wechat_subscribe import get_configured_subscribe_templates

User = get_user_model()


def _build_templates_payload(user) -> list[dict]:
    configured = get_configured_subscribe_templates()
    grants = {
        g.template_key: g.remaining
        for g in WechatSubscribeGrant.objects.filter(user=user, template_key__in=configured.keys())
    }
    return [
        {
            "key": key,
            "template_id": template_id,
            "remaining": int(grants.get(key, 0)),
        }
        for key, template_id in configured.items()
    ]


class WechatSubscribeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not WechatBinding.objects.filter(user=request.user).exists():
            return fail("WECHAT_NOT_BOUND", "请先绑定微信", request=request, status=400)
        return ok({"templates": _build_templates_payload(request.user)}, request=request)

    def post(self, request):
        if not WechatBinding.objects.filter(user=request.user).exists():
            return fail("WECHAT_NOT_BOUND", "请先绑定微信", request=request, status=400)

        accepted = request.data.get("accepted") or []
        if not isinstance(accepted, list) or not accepted:
            return fail(
                "VALIDATION_ERROR",
                "请提供 accepted 列表",
                errors={"accepted": "必填"},
                request=request,
            )

        valid_keys = set(WechatSubscribeGrant.TemplateKey.values)
        invalid = [key for key in accepted if key not in valid_keys]
        if invalid:
            return fail(
                "VALIDATION_ERROR",
                "存在无效的模板 key",
                errors={"accepted": invalid},
                request=request,
            )

        configured = get_configured_subscribe_templates()
        for key in accepted:
            if key not in configured:
                continue
            grant, _created = WechatSubscribeGrant.objects.get_or_create(
                user=request.user,
                template_key=key,
                defaults={"remaining": 0},
            )
            WechatSubscribeGrant.objects.filter(pk=grant.pk).update(remaining=F("remaining") + 1)

        return ok(
            {"templates": _build_templates_payload(request.user)},
            message="授权成功",
            request=request,
        )
