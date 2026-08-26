from rest_framework.pagination import PageNumberPagination

from apps.common.response import ok


class StandardPagination(PageNumberPagination):
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        request = self.request
        return ok(
            {
                "items": data,
                "pagination": {
                    "count": self.page.paginator.count,
                    "page": self.page.number,
                    "page_size": self.get_page_size(request),
                    "total_pages": self.page.paginator.num_pages,
                },
            },
            request=request,
        )
