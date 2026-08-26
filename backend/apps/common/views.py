from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.response import ok


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return ok({"status": "ok"}, request=request)
