from collections.abc import Callable

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

GROUPING_FEATURE_QUERYSET_BUILDER_SETTING = "GROUPING_FEATURES_QUERYSET_BUILDER"


def get_grouping_feature_queryset_builder() -> Callable:
    """Return configured grouping feature queryset builder."""

    builder_path = getattr(
        settings,
        GROUPING_FEATURE_QUERYSET_BUILDER_SETTING,
        "grouping.queryset.default_queryset",
    )

    try:
        return import_string(builder_path)
    except (ValueError, ImportError, AttributeError) as exc:
        raise ImproperlyConfigured(
            f"{GROUPING_FEATURE_QUERYSET_BUILDER_SETTING} must be a valid import path to a callable."
        ) from exc
