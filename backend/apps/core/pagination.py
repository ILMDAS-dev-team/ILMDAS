"""Page-numbered lists for public screens.

The answer carries page numbers rather than URLs, so the frontend builds its own links:
``{count, page, total_pages, page_size, next, previous, results}``. A page past the
end answers 404.
"""

from __future__ import annotations

from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class NumberedPagination(PageNumberPagination):
    page_size = 12

    def get_paginated_response(self, data):
        page = self.page
        if page is None:  # only called after paginate_queryset found a page
            raise RuntimeError("get_paginated_response called before paginate_queryset")
        return Response(
            {
                "count": page.paginator.count,
                "page": page.number,
                "total_pages": page.paginator.num_pages,
                "page_size": self.page_size,
                "next": page.next_page_number() if page.has_next() else None,
                "previous": page.previous_page_number() if page.has_previous() else None,
                "results": data,
            }
        )
