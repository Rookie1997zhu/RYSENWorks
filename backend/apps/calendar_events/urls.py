from django.urls import path

from apps.calendar_events.views import (
    CalendarHolidayCreateView,
    CalendarHolidayDetailView,
    CalendarHolidayListView,
    CalendarHolidaySyncView,
)

urlpatterns = [
    path("holidays/", CalendarHolidayListView.as_view(), name="calendar_holiday_list"),
    path("holidays/create/", CalendarHolidayCreateView.as_view(), name="calendar_holiday_create"),
    path("holidays/sync/", CalendarHolidaySyncView.as_view(), name="calendar_holiday_sync"),
    path("holidays/<int:holiday_id>/", CalendarHolidayDetailView.as_view(), name="calendar_holiday_detail"),
]
