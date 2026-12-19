from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.utils import timezone
from rest_framework import serializers

from apps.common.html_sanitize import html_has_content, sanitize_html
from apps.orders.rich_media_urls import normalizeRichMediaHtml, resignRichMediaHtml

from .models import Announcement, AnnouncementAttachment


def stateOf(item, today=None) -> str:
    today = today or timezone.localdate()
    if item.starts_on > today:
        return "pending"
    if item.ends_on and item.ends_on < today:
        return "expired"
    return "active"


class AttachmentSerializer(serializers.ModelSerializer):
    """不返回文件地址：附件只能走带登录的下载接口。"""

    class Meta:
        model = AnnouncementAttachment
        fields = ("id", "original_name", "size")


class AnnouncementSerializer(serializers.ModelSerializer):
    attachments = AttachmentSerializer(many=True, read_only=True)
    state = serializers.SerializerMethodField()

    class Meta:
        model = Announcement
        fields = (
            "id", "title", "body_html", "starts_on", "ends_on", "popup", "link_url", "attachments", "state",
        )

    def get_state(self, obj):
        return stateOf(obj)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["body_html"] = resignRichMediaHtml(data["body_html"], self.context.get("request"))
        return data

    def validate_body_html(self, value):
        cleaned = sanitize_html(normalizeRichMediaHtml(value))
        if not html_has_content(cleaned):
            raise serializers.ValidationError("请填写正文")
        return cleaned

    def validate_link_url(self, value):
        if value:
            try:
                URLValidator(schemes=["http", "https"])(value)
            except ValidationError:
                raise serializers.ValidationError("链接须以 http:// 或 https:// 开头")
        return value

    def validate(self, attrs):
        starts = attrs.get("starts_on", getattr(self.instance, "starts_on", None))
        ends = attrs.get("ends_on", getattr(self.instance, "ends_on", None))
        if starts and ends and ends < starts:
            raise serializers.ValidationError({"ends_on": ["结束日期不能早于开始日期"]})
        return attrs
