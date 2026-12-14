"""Tests for grouping profile match check."""

import pytest
import swapper
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType

from grouping.check import check_grouping_profile_match
from grouping.models import GroupingFeature, GroupingFeatureMatch

GroupingProfile = swapper.load_model("grouping", "GroupingProfile")


def _create_profile(*, group_ct, title, match_mode):
    profile = GroupingProfile.objects.create(
        target_content_type=group_ct,
        title=title,
        match_mode=match_mode,
    )
    return profile


@pytest.mark.django_db
def test_check_grouping_profile_match_any_ignores_disabled_features():
    matched_group = Group.objects.create(name="matched-any")
    source_group = Group.objects.create(name="source-any")
    group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)

    profile = _create_profile(
        group_ct=group_ct,
        title="profile-any",
        match_mode=GroupingProfile.MatchModes.ANY,
    )
    disabled_feature = GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="rule-disabled",
        rule_params={},
        enabled=False,
    )

    GroupingFeatureMatch.objects.create(
        feature=disabled_feature,
        matched_content_type=group_ct,
        matched_object_id=matched_group.id,
        source_content_type=group_ct,
        source_object_id=source_group.id,
    )

    assert check_grouping_profile_match(
        profile=profile,
        matched_object_ct=group_ct,
        matched_object_id=matched_group.id,
    ) is False


@pytest.mark.django_db
def test_check_grouping_profile_match_any_true_with_enabled_feature_match():
    matched_group = Group.objects.create(name="matched-any-enabled")
    source_group = Group.objects.create(name="source-any-enabled")
    group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)

    profile = _create_profile(
        group_ct=group_ct,
        title="profile-any-enabled",
        match_mode=GroupingProfile.MatchModes.ANY,
    )
    feature = GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="rule-any",
        rule_params={},
        enabled=True,
    )

    GroupingFeatureMatch.objects.create(
        feature=feature,
        matched_content_type=group_ct,
        matched_object_id=matched_group.id,
        source_content_type=group_ct,
        source_object_id=source_group.id,
    )

    assert check_grouping_profile_match(
        profile=profile,
        matched_object_ct=group_ct,
        matched_object_id=matched_group.id,
    ) is True


@pytest.mark.django_db
def test_check_grouping_profile_match_all_requires_all_enabled_features_with_distinct_count():
    matched_group = Group.objects.create(name="matched-all")
    source_group_1 = Group.objects.create(name="source-all-1")
    source_group_2 = Group.objects.create(name="source-all-2")
    group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)

    profile = _create_profile(
        group_ct=group_ct,
        title="profile-all",
        match_mode=GroupingProfile.MatchModes.ALL,
    )

    feature_1 = GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="rule-all-1",
        rule_params={},
        enabled=True,
    )
    feature_2 = GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="rule-all-2",
        rule_params={},
        enabled=True,
    )

    GroupingFeatureMatch.objects.create(
        feature=feature_1,
        matched_content_type=group_ct,
        matched_object_id=matched_group.id,
        source_content_type=group_ct,
        source_object_id=source_group_1.id,
    )
    GroupingFeatureMatch.objects.create(
        feature=feature_1,
        matched_content_type=group_ct,
        matched_object_id=matched_group.id,
        source_content_type=group_ct,
        source_object_id=source_group_2.id,
    )

    assert check_grouping_profile_match(
        profile=profile,
        matched_object_ct=group_ct,
        matched_object_id=matched_group.id,
    ) is False

    GroupingFeatureMatch.objects.create(
        feature=feature_2,
        matched_content_type=group_ct,
        matched_object_id=matched_group.id,
        source_content_type=group_ct,
        source_object_id=source_group_1.id,
    )

    assert check_grouping_profile_match(
        profile=profile,
        matched_object_ct=group_ct,
        matched_object_id=matched_group.id,
    ) is True


@pytest.mark.django_db
def test_check_grouping_profile_match_all_false_when_no_enabled_features():
    matched_group = Group.objects.create(name="matched-empty")
    group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)

    profile = _create_profile(
        group_ct=group_ct,
        title="profile-empty",
        match_mode=GroupingProfile.MatchModes.ALL,
    )
    GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="rule-disabled-only",
        rule_params={},
        enabled=False,
    )

    assert check_grouping_profile_match(
        profile=profile,
        matched_object_ct=group_ct,
        matched_object_id=matched_group.id,
    ) is False
