from rest_framework import serializers

from apps.calendar_events.models import CalendarHoliday


class CalendarHolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = CalendarHoliday
        fields = (
            "id",
            "date",
            "name",
            "day_type",
            "source",
            "source_key",
            "is_hidden",
            "is_admin_override",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "source",
            "source_key",
            "is_admin_override",
            "created_at",
            "updated_at",
        )


class CalendarHolidayWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = CalendarHoliday
        fields = ("date", "name", "day_type", "is_hidden")

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("名称不能为空")
        return value


class CalendarHolidayQuerySerializer(serializers.Serializer):
    from_date = serializers.DateField(required=False)
    to_date = serializers.DateField(required=False)
    include_hidden = serializers.BooleanField(required=False, default=False)


class HolidaySyncSerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=2000, max_value=2100)
