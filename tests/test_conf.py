"""Tests for grouping conf helpers."""

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings

from grouping.conf import get_grouping_feature_queryset_builder


@override_settings(GROUPING_FEATURES_QUERYSET_BUILDER="grouping.queryset.default_queryset")
def test_get_grouping_feature_queryset_builder_uses_new_setting():
    builder = get_grouping_feature_queryset_builder()
    assert callable(builder)
    assert builder.__module__ == "grouping.queryset"
    assert builder.__name__ == "default_queryset"


@override_settings(GROUPING_FEATURES_QUERYSET_BUILDER="invalid")
def test_get_grouping_feature_queryset_builder_raises_for_invalid_path():
    with pytest.raises(ImproperlyConfigured):
        get_grouping_feature_queryset_builder()
