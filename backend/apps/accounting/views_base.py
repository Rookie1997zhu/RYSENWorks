from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.permissions import IsAdminRole
from apps.common.response import fail


class AccountingView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]


def notFound(request):
    return fail("NOT_FOUND", "记录不存在", request=request, status=404)
