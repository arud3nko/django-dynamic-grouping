"""Tests for grouping models."""

import pytest
import swapper
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError

from grouping.models import GroupingFeature, GroupingFeatureMatch
from grouping.rule_registry import grouping_rules
from grouping.rules import BaseGroupingRule

GroupingProfile = swapper.load_model("grouping", "GroupingProfile")


def _create_profile(*, group_ct, title):
    profile = GroupingProfile.objects.create(
        target_content_type=group_ct,
        title=title,
    )
    return profile


class _AlwaysTrueRule(BaseGroupingRule):
    @property
    def rule_name(self) -> str:
        return "group_test_always_true_rule"

    def get_rule_params_schema(self, version: int) -> dict:
        return {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        }

    @property
    def actual_rule_params_schema(self) -> dict:
        return self.get_rule_params_schema(self.actual_rule_params_schema_version)

    @property
    def actual_rule_params_schema_version(self) -> int:
        return 1

    def migrate_rule_params(self, params: dict, from_schema_version: int, to_schema_version: int):
        return params

    def check_rule(self, model, params: dict):
        return True, model


@pytest.fixture(autouse=True)
def _register_test_rule():
    rule = _AlwaysTrueRule()
    grouping_rules.register(rule, replace=True)
    yield
    grouping_rules.unregister(rule.rule_name)


@pytest.mark.django_db
def test_grouping_feature_clean_requires_target_equal_profile_target():
    group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)
    profile = _create_profile(group_ct=group_ct, title="profile-target-check")

    wrong_ct = ContentType.objects.get_for_model(ContentType, for_concrete_model=True)
    feature = GroupingFeature(
        profile=profile,
        target_content_type=wrong_ct,
        source_content_type=group_ct,
        rule_name="group_test_always_true_rule",
        rule_params={},
    )

    with pytest.raises(ValidationError) as exc_info:
        feature.full_clean()
    assert "target_content_type" in exc_info.value.message_dict


@pytest.mark.django_db
def test_grouping_feature_match_clean_requires_cts_consistent_with_feature():
    group = Group.objects.create(name="g-consistency")
    group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)
    profile = _create_profile(group_ct=group_ct, title="profile-consistency")
    feature = GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="group_test_always_true_rule",
        rule_params={},
    )

    wrong_ct = ContentType.objects.get_for_model(ContentType, for_concrete_model=True)
    match = GroupingFeatureMatch(
        feature=feature,
        matched_content_type=wrong_ct,
        matched_object_id=group.id,
        source_content_type=group_ct,
        source_object_id=group.id,
    )
    with pytest.raises(ValidationError) as exc_info:
        match.full_clean()
    assert "matched_content_type" in exc_info.value.message_dict

    match2 = GroupingFeatureMatch(
        feature=feature,
        matched_content_type=group_ct,
        matched_object_id=group.id,
        source_content_type=wrong_ct,
        source_object_id=group.id,
    )
    with pytest.raises(ValidationError) as exc_info:
        match2.full_clean()
    assert "source_content_type" in exc_info.value.message_dict


@pytest.mark.django_db
def test_grouping_feature_match_clean_happy_path():
    group = Group.objects.create(name="g-happy-path")
    group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)
    profile = _create_profile(group_ct=group_ct, title="profile-ok-clean")
    feature = GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="group_test_always_true_rule",
        rule_params={},
    )

    match = GroupingFeatureMatch(
        feature=feature,
        matched_content_type=group_ct,
        matched_object_id=group.id,
        source_content_type=group_ct,
        source_object_id=group.id,
    )
    match.full_clean()
