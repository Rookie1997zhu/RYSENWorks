from django.db import models


class WeatherDaily(models.Model):
    """每天一条的天气记录（东莞），每天自动收集，供工作台查历史、以后做出货影响分析。

    数据来自 Open-Meteo 历史接口（再分析数据），刚过去几天的值可能还有微调，
    所以 is_final=False 的行会在下次收集时被重新取回。
    """

    location = models.CharField(max_length=32, default="dongguan")
    date = models.DateField()
    weather_code = models.PositiveSmallIntegerField(null=True, blank=True, help_text="WMO 天气码")
    temp_max_c = models.FloatField(null=True, blank=True)
    temp_min_c = models.FloatField(null=True, blank=True)
    temp_mean_c = models.FloatField(null=True, blank=True)
    humidity_mean_pct = models.FloatField(null=True, blank=True)
    precipitation_mm = models.FloatField(null=True, blank=True)
    wind_max_kmh = models.FloatField(null=True, blank=True)
    wind_gust_max_kmh = models.FloatField(null=True, blank=True)
    is_final = models.BooleanField(default=False)
    fetched_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(fields=["location", "date"], name="workspace_weather_loc_date_uniq"),
        ]

    def __str__(self):
        return f"{self.location} {self.date}"
