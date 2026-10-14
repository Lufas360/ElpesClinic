from drf_spectacular.utils import OpenApiParameter, inline_serializer
from rest_framework import serializers
from rest_framework.views import APIView

from apps.core.pagination import Pagination

# Query parameters every ListAPIView accepts (apps/core/pagination.py).
PAGE_PARAMETERS = [
    OpenApiParameter("page", int, description="1-based page number"),
    OpenApiParameter("page_size", int, description="Rows per page, at most 200 (default 50)"),
]


def paginated(serializer_class):
    """OpenAPI shape of a ListAPIView response: {count, next, previous, results}."""
    name = serializer_class.__name__.removesuffix("Serializer")
    return inline_serializer(
        name=f"Paginated{name}List",
        fields={
            "count": serializers.IntegerField(),
            "next": serializers.URLField(allow_null=True),
            "previous": serializers.URLField(allow_null=True),
            "results": serializer_class(many=True),
        },
    )


class ListAPIView(APIView):
    """Paginates a selector's queryset with the shared Pagination (page, page_size).
    Document it with `parameters=[*PAGE_PARAMETERS, ...]` and `responses=paginated(Serializer)`."""

    def paginate(self, request, queryset, serializer_class):
        paginator = Pagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(serializer_class(page, many=True).data)
