"""Tests for grouping admin registration."""

from django.contrib import admin
import swapper

from grouping.models import (
    GroupingBucketMember,
    GroupingFeature,
    GroupingFeatureMatch,
)

GroupingBucket = swapper.load_model("grouping", "GroupingBucket")
GroupingProfile = swapper.load_model("grouping", "GroupingProfile")


def test_grouping_models_registered_in_admin_site():
    registered_models = admin.site._registry

    assert GroupingProfile in registered_models
    assert GroupingFeature in registered_models
    assert GroupingFeatureMatch in registered_models
    assert GroupingBucket in registered_models
    assert GroupingBucketMember in registered_models
