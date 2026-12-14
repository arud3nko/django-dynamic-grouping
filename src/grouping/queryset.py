"""This module contains queryset utilities"""

from django.db.models import QuerySet


def default_queryset(
        *,
        queryset: QuerySet,
        instance,
        sender,
        source_content_type,
) -> QuerySet:
    """Returns unmodified queryset"""

    return queryset
