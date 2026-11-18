import json

from rest_framework import serializers

from apps.analytics.models import BehaviorEvent, BehaviorWeeklyReport

MAX_EVENTS_PER_BATCH = 50
MAX_META_BYTES = 2048
MAX_DURATION_MS = 30 * 60 * 1000

CLIENT_EVENT_TYPES = [
    BehaviorEvent.EventType.PAGEVIEW,
    BehaviorEvent.EventType.PAGE_STAY,
    BehaviorEvent.EventType.ACTION,
    BehaviorEvent.EventType.SEARCH,
    BehaviorEvent.EventType.API,
    BehaviorEvent.EventType.ERROR,
    BehaviorEvent.EventType.RAGE_CLICK,
]


def _truncate(value, limit):
    return (value or "")[:limit]


class BehaviorEventInputSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=CLIENT_EVENT_TYPES)
    route = serializers.CharField(required=False, allow_blank=True, default="", trim_whitespace=True)
    target = serializers.CharField(required=False, allow_blank=True, default="", trim_whitespace=True)
    duration_ms = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    status_code = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=999)
    meta = serializers.DictField(required=False, default=dict)

    def validate_route(self, value):
        return _truncate(value, 255)

    def validate_target(self, value):
        return _truncate(value, 255)

    def validate_duration_ms(self, value):
        if value is None:
            return None
        return min(value, MAX_DURATION_MS)

    def validate_meta(self, value):
        encoded = json.dumps(value, ensure_ascii=False, default=str)
        if len(encoded.encode("utf-8")) > MAX_META_BYTES:
            raise serializers.ValidationError(f"meta 不能超过 {MAX_META_BYTES} 字节")
        return value


class BehaviorEventBatchSerializer(serializers.Serializer):
    session_key = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    client = serializers.ChoiceField(
        choices=[
            BehaviorEvent.Client.WEB,
            BehaviorEvent.Client.MINIAPP,
            BehaviorEvent.Client.ANDROID,
        ],
        required=False,
        default=BehaviorEvent.Client.WEB,
    )
    events = BehaviorEventInputSerializer(many=True)

    def validate_events(self, value):
        if not value:
            raise serializers.ValidationError("events 不能为空")
        if len(value) > MAX_EVENTS_PER_BATCH:
            raise serializers.ValidationError(f"单批最多 {MAX_EVENTS_PER_BATCH} 条")
        return value


class BehaviorEventListSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True, default="")

    class Meta:
        model = BehaviorEvent
        fields = (
            "id",
            "user",
            "username",
            "role",
            "session_key",
            "event_type",
            "route",
            "target",
            "duration_ms",
            "status_code",
            "meta",
            "client",
            "created_at",
        )
        read_only_fields = fields


class RangeQuerySerializer(serializers.Serializer):
    days = serializers.IntegerField(required=False, default=7, min_value=1, max_value=90)


class RankingQuerySerializer(RangeQuerySerializer):
    RANKING_DIMENSIONS = ["page", "action", "search", "api", "error", "rage_click", "user", "client"]
    SORT_FIELDS = ["count", "avg_duration_ms", "error_count", "user_count"]

    dimension = serializers.ChoiceField(choices=RANKING_DIMENSIONS)
    sort = serializers.ChoiceField(choices=SORT_FIELDS, required=False, default="count")
    limit = serializers.IntegerField(required=False, default=20, min_value=1, max_value=500)


class EventListQuerySerializer(RangeQuerySerializer):
    event_type = serializers.ChoiceField(
        choices=BehaviorEvent.EventType.choices, required=False, allow_blank=True, default=""
    )
    user = serializers.IntegerField(required=False, allow_null=True, default=None)
    search = serializers.CharField(required=False, allow_blank=True, default="")


class BehaviorWeeklyReportSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.username", read_only=True, default="")

    class Meta:
        model = BehaviorWeeklyReport
        fields = (
            "id",
            "week_start",
            "week_end",
            "status",
            "summary",
            "stats_snapshot",
            "error",
            "provider",
            "model_name",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class WeeklyReportCreateSerializer(serializers.Serializer):
    week_start = serializers.DateField(required=False, allow_null=True, default=None)
