"""Tests for grouping receivers."""

from unittest.mock import patch

import pytest
import swapper
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError

from grouping.models import (
    GroupingBucketMember,
    GroupingFeature,
    GroupingFeatureMatch,
)
from grouping.receivers import check_grouping_profile_after_feature_matched, check_model_grouping_features
from grouping.registry import grouping
from grouping.rule_registry import grouping_rules
from grouping.rules import BaseGroupingRule
from grouping.signals import post_grouping_profile_matched

GroupingBucket = swapper.load_model("grouping", "GroupingBucket")
GroupingProfile = swapper.load_model("grouping", "GroupingProfile")

captured_queryset_builder_calls = []


def _capture_queryset_builder(*, queryset, instance, sender, source_content_type):
    captured_queryset_builder_calls.append(
        {
            "instance_id": instance.id,
            "sender": sender,
            "source_ct_id": source_content_type.id,
        }
    )
    return queryset


def _create_profile(*, group_ct, title, match_mode):
    create_kwargs = {
        "target_content_type": group_ct,
        "title": title,
        "match_mode": match_mode,
    }
    return GroupingProfile.objects.create(**create_kwargs)


class _GroupNameMinLengthRule(BaseGroupingRule):
    @property
    def rule_name(self) -> str:
        return "group_test_name_min_length_rule"

    def get_rule_params_schema(self, version: int) -> dict:
        return {
            "type": "object",
            "properties": {
                "min_length": {
                    "type": "integer",
                    "description": "Minimal group name length.",
                    "validators": {"min": 1},
                },
            },
            "required": ["min_length"],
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
        min_length = params["min_length"]
        is_match = len(model.name) >= min_length
        return is_match, model if is_match else None, None, None


@pytest.fixture(autouse=True)
def _prepare_group_rule():
    rule = _GroupNameMinLengthRule()
    grouping_rules.register(rule, replace=True)
    grouping.unregister(Group)
    grouping.register(model=Group, include_rules=[rule.rule_name])
    yield
    grouping.unregister(Group)
    grouping_rules.unregister(rule.rule_name)


@pytest.mark.django_db
def test_update_without_features_creates_no_matches():
    group = Group.objects.create(name="alpha-group")
    check_model_grouping_features.__wrapped__(sender=Group, instance=group, created=False)
    assert GroupingFeatureMatch.objects.count() == 0


@pytest.mark.django_db
def test_receiver_skips_when_instance_is_not_sender_instance():
    from django.contrib.contenttypes.models import ContentType as ContentTypeModel

    foreign_instance = ContentTypeModel.objects.get_for_model(Group, for_concrete_model=True)

    with patch(
        "grouping.registry.grouping.contains",
        side_effect=AssertionError("grouping.contains must not be called for mismatched sender/instance"),
    ):
        check_model_grouping_features.__wrapped__(
            sender=Group,
            instance=foreign_instance,
            created=True,
        )

    assert GroupingFeatureMatch.objects.count() == 0


@pytest.mark.django_db
def test_receiver_creates_feature_match_for_valid_rule():
    group = Group.objects.create(name="alpha-group")
    target_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)
    profile = _create_profile(
        group_ct=target_ct,
        title="profile-ok",
        match_mode=GroupingProfile.MatchModes.ALL,
    )
    feature = GroupingFeature.objects.create(
        profile=profile,
        target_content_type=target_ct,
        source_content_type=target_ct,
        rule_name="group_test_name_min_length_rule",
        rule_params={"min_length": 5},
    )

    check_model_grouping_features.__wrapped__(sender=Group, instance=group, created=True)

    match = GroupingFeatureMatch.objects.get()
    assert match.feature_id == feature.id
    assert match.matched_object_id == group.id
    assert match.source_object_id == group.id


@pytest.mark.django_db
def test_receiver_skips_feature_when_rule_not_in_model_registry():
    group = Group.objects.create(name="alpha-group")
    target_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)
    profile = _create_profile(
        group_ct=target_ct,
        title="profile-skip-rule",
        match_mode=GroupingProfile.MatchModes.ALL,
    )
    GroupingFeature.objects.create(
        profile=profile,
        target_content_type=target_ct,
        source_content_type=target_ct,
        rule_name="another_rule_name",
        rule_params={},
    )

    check_model_grouping_features.__wrapped__(sender=Group, instance=group, created=True)

    assert GroupingFeatureMatch.objects.count() == 0


@pytest.mark.django_db
def test_receiver_skips_feature_when_rule_not_registered_globally():
    group = Group.objects.create(name="alpha-group")
    target_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)
    profile = _create_profile(
        group_ct=target_ct,
        title="profile-unknown-rule",
        match_mode=GroupingProfile.MatchModes.ALL,
    )
    GroupingFeature.objects.create(
        profile=profile,
        target_content_type=target_ct,
        source_content_type=target_ct,
        rule_name="missing_rule_name",
        rule_params={},
    )

    grouping.unregister(Group)
    grouping.register(model=Group, include_rules=["missing_rule_name"])
    try:
        check_model_grouping_features.__wrapped__(sender=Group, instance=group, created=True)
        assert GroupingFeatureMatch.objects.count() == 0
    finally:
        grouping.unregister(Group)
        grouping.register(model=Group, include_rules=["group_test_name_min_length_rule"])


@pytest.mark.django_db
def test_receiver_skips_feature_when_params_invalid():
    group = Group.objects.create(name="alpha-group")
    target_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)
    profile = _create_profile(
        group_ct=target_ct,
        title="profile-invalid-params",
        match_mode=GroupingProfile.MatchModes.ALL,
    )
    GroupingFeature.objects.create(
        profile=profile,
        target_content_type=target_ct,
        source_content_type=target_ct,
        rule_name="group_test_name_min_length_rule",
        rule_params={"min_length": "bad"},
    )

    check_model_grouping_features.__wrapped__(sender=Group, instance=group, created=True)
    assert GroupingFeatureMatch.objects.count() == 0


@pytest.mark.django_db
def test_receiver_skips_when_model_not_registered():
    group = Group.objects.create(name="alpha-group")
    grouping.unregister(Group)
    try:
        check_model_grouping_features.__wrapped__(sender=Group, instance=group, created=True)
        assert GroupingFeatureMatch.objects.count() == 0
    finally:
        grouping.register(model=Group, include_rules=["group_test_name_min_length_rule"])


@pytest.mark.django_db
def test_receiver_ignores_integrity_error_on_duplicate_match():
    group = Group.objects.create(name="alpha-group")
    target_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)
    profile = _create_profile(
        group_ct=target_ct,
        title="profile-dup-match",
        match_mode=GroupingProfile.MatchModes.ALL,
    )
    GroupingFeature.objects.create(
        profile=profile,
        target_content_type=target_ct,
        source_content_type=target_ct,
        rule_name="group_test_name_min_length_rule",
        rule_params={"min_length": 5},
    )

    original_create = GroupingFeatureMatch.objects.create

    def fake_create(*args, **kwargs):
        raise IntegrityError("duplicate")

    GroupingFeatureMatch.objects.create = fake_create
    try:
        check_model_grouping_features.__wrapped__(sender=Group, instance=group, created=True)
    finally:
        GroupingFeatureMatch.objects.create = original_create

    assert GroupingFeatureMatch.objects.count() == 0


@pytest.mark.django_db
def test_receiver_passes_context_to_grouping_feature_queryset_builder():
    group = Group.objects.create(name="alpha-group-builder")
    target_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)
    profile = _create_profile(
        group_ct=target_ct,
        title="profile-builder-context",
        match_mode=GroupingProfile.MatchModes.ALL,
    )
    GroupingFeature.objects.create(
        profile=profile,
        target_content_type=target_ct,
        source_content_type=target_ct,
        rule_name="group_test_name_min_length_rule",
        rule_params={"min_length": 5},
    )

    captured_queryset_builder_calls.clear()

    with patch("grouping.receivers.get_grouping_feature_queryset_builder", return_value=_capture_queryset_builder):
        check_model_grouping_features.__wrapped__(sender=Group, instance=group, created=True)

    assert len(captured_queryset_builder_calls) == 1
    call = captured_queryset_builder_calls[0]
    assert call["instance_id"] == group.id
    assert call["sender"] is Group
    assert call["source_ct_id"] == target_ct.id


@pytest.mark.django_db
def test_profile_match_receiver_creates_static_bucket_for_any_mode():
    matched_group = Group.objects.create(name="matched-any-profile")
    source_group = Group.objects.create(name="source-any-profile")
    group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)

    profile = _create_profile(
        group_ct=group_ct,
        title="profile-any-bucket",
        match_mode=GroupingProfile.MatchModes.ANY,
    )
    feature = GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="group_test_name_min_length_rule",
        rule_params={"min_length": 3},
        enabled=True,
    )
    feature_match = GroupingFeatureMatch.objects.create(
        feature=feature,
        matched_content_type=group_ct,
        matched_object_id=matched_group.id,
        source_content_type=group_ct,
        source_object_id=source_group.id,
    )

    check_grouping_profile_after_feature_matched.__wrapped__(instance=feature_match)

    bucket = GroupingBucket.objects.get(profile=profile)
    assert bucket.key == "default"
    assert bucket.label == profile.title
    assert GroupingBucketMember.objects.filter(
        bucket=bucket,
        content_type=group_ct,
        object_id=matched_group.id,
    ).exists()


@pytest.mark.django_db
def test_profile_match_receiver_sends_post_profile_match_signal_when_matched():
    calls = []

    def _listener(sender, **kwargs):
        calls.append((sender, kwargs))

    post_grouping_profile_matched.connect(_listener, dispatch_uid="test_post_profile_matched_listener")
    try:
        matched_group = Group.objects.create(name="matched-signal")
        source_group = Group.objects.create(name="source-signal")
        group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)

        profile = _create_profile(
            group_ct=group_ct,
            title="profile-signal",
            match_mode=GroupingProfile.MatchModes.ANY,
        )
        feature = GroupingFeature.objects.create(
            profile=profile,
            target_content_type=group_ct,
            source_content_type=group_ct,
            rule_name="group_test_name_min_length_rule",
            rule_params={"min_length": 3},
            enabled=True,
        )
        feature_match = GroupingFeatureMatch.objects.create(
            feature=feature,
            matched_content_type=group_ct,
            matched_object_id=matched_group.id,
            source_content_type=group_ct,
            source_object_id=source_group.id,
        )

        check_grouping_profile_after_feature_matched.__wrapped__(instance=feature_match)
    finally:
        post_grouping_profile_matched.disconnect(dispatch_uid="test_post_profile_matched_listener")

    assert len(calls) == 1
    assert calls[0][1]["profile"].id == profile.id
    assert calls[0][1]["matched_object_id"] == matched_group.id


@pytest.mark.django_db
def test_profile_match_receiver_does_not_send_post_profile_match_signal_when_not_matched():
    calls = []

    def _listener(sender, **kwargs):
        calls.append((sender, kwargs))

    post_grouping_profile_matched.connect(_listener, dispatch_uid="test_post_profile_not_matched_listener")
    try:
        matched_group = Group.objects.create(name="matched-no-signal")
        source_group = Group.objects.create(name="source-no-signal")
        group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)

        profile = _create_profile(
            group_ct=group_ct,
            title="profile-no-signal",
            match_mode=GroupingProfile.MatchModes.ALL,
        )
        feature_1 = GroupingFeature.objects.create(
            profile=profile,
            target_content_type=group_ct,
            source_content_type=group_ct,
            rule_name="group_test_name_min_length_rule",
            rule_params={"min_length": 3},
            enabled=True,
        )
        GroupingFeature.objects.create(
            profile=profile,
            target_content_type=group_ct,
            source_content_type=group_ct,
            rule_name="group_test_name_min_length_rule_2",
            rule_params={"min_length": 3},
            enabled=True,
        )
        feature_match = GroupingFeatureMatch.objects.create(
            feature=feature_1,
            matched_content_type=group_ct,
            matched_object_id=matched_group.id,
            source_content_type=group_ct,
            source_object_id=source_group.id,
        )

        check_grouping_profile_after_feature_matched.__wrapped__(instance=feature_match)
    finally:
        post_grouping_profile_matched.disconnect(dispatch_uid="test_post_profile_not_matched_listener")

    assert calls == []


@pytest.mark.django_db
def test_profile_match_receiver_creates_dynamic_bucket_when_feature_match_has_bucket_key():
    matched_group = Group.objects.create(name="matched-dynamic-profile")
    source_group = Group.objects.create(name="source-dynamic-profile")
    group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)

    profile = _create_profile(
        group_ct=group_ct,
        title="profile-dynamic-bucket",
        match_mode=GroupingProfile.MatchModes.ANY,
    )
    feature = GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="group_test_name_min_length_rule",
        rule_params={"min_length": 3},
        enabled=True,
    )
    feature_match = GroupingFeatureMatch.objects.create(
        feature=feature,
        matched_content_type=group_ct,
        matched_object_id=matched_group.id,
        source_content_type=group_ct,
        source_object_id=source_group.id,
        bucket_key="permit-42",
        bucket_meta={"source": "example"},
    )

    check_grouping_profile_after_feature_matched.__wrapped__(instance=feature_match)

    bucket = GroupingBucket.objects.get(profile=profile, key="permit-42")
    assert bucket.label == "permit-42"
    assert bucket.meta == {"dynamic_meta": [{"source": "example"}]}


@pytest.mark.django_db
def test_profile_match_receiver_skips_when_profile_not_matched():
    matched_group = Group.objects.create(name="matched-all-profile")
    source_group = Group.objects.create(name="source-all-profile")
    group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)

    profile = _create_profile(
        group_ct=group_ct,
        title="profile-all-bucket",
        match_mode=GroupingProfile.MatchModes.ALL,
    )
    feature_1 = GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="group_test_name_min_length_rule",
        rule_params={"min_length": 3},
        enabled=True,
    )
    GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="group_test_name_min_length_rule_2",
        rule_params={"min_length": 3},
        enabled=True,
    )
    feature_match = GroupingFeatureMatch.objects.create(
        feature=feature_1,
        matched_content_type=group_ct,
        matched_object_id=matched_group.id,
        source_content_type=group_ct,
        source_object_id=source_group.id,
    )

    check_grouping_profile_after_feature_matched.__wrapped__(instance=feature_match)

    assert GroupingBucket.objects.count() == 0


@pytest.mark.django_db
def test_profile_match_receiver_applies_extra_bucket_attrs_only_on_create():
    matched_group = Group.objects.create(name="matched-extra-bucket")
    source_group = Group.objects.create(name="source-extra-bucket")
    group_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)

    profile = _create_profile(
        group_ct=group_ct,
        title="profile-extra-bucket",
        match_mode=GroupingProfile.MatchModes.ANY,
    )
    feature = GroupingFeature.objects.create(
        profile=profile,
        target_content_type=group_ct,
        source_content_type=group_ct,
        rule_name="group_test_name_min_length_rule",
        rule_params={"min_length": 3},
        enabled=True,
    )
    feature_match = GroupingFeatureMatch.objects.create(
        feature=feature,
        matched_content_type=group_ct,
        matched_object_id=matched_group.id,
        source_content_type=group_ct,
        source_object_id=source_group.id,
        bucket_key="same-key",
        bucket_meta={"source": "example"},
    )

    original_method = GroupingBucket.build_extra_bucket_attrs

    @classmethod
    def _extra_builder(_cls, profile, matched_features, matched_object=None):
        return {"label": f"{profile.title}-custom"}

    GroupingBucket.build_extra_bucket_attrs = _extra_builder
    try:
        check_grouping_profile_after_feature_matched.__wrapped__(instance=feature_match)
        first_bucket = GroupingBucket.objects.get(profile=profile, key="same-key")
        first_bucket_id = first_bucket.id
        assert first_bucket.label == f"{profile.title}-custom"

        check_grouping_profile_after_feature_matched.__wrapped__(instance=feature_match)
        second_bucket = GroupingBucket.objects.get(profile=profile, key="same-key")
        assert second_bucket.id == first_bucket_id
    finally:
        GroupingBucket.build_extra_bucket_attrs = original_method
