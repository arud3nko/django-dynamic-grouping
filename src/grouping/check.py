"""This module contains utilities for grouping features & grouping profiles check"""

import swapper
from django.db.models import Model

from grouping.models import AbstractGroupingProfile, GroupingFeature, GroupingFeatureMatch
from grouping.registry import grouping
from grouping.rule_registry import GroupingRuleSchemaError, UnknownGroupingRuleError, grouping_rules

GroupingProfile = swapper.load_model("grouping", "GroupingProfile")


def check_grouping_feature_match(
        *,
        feature: GroupingFeature,
        instance: Model,
        model_rules: list[str] | None = None,
    ) -> tuple[bool, Model | None, str | None, dict | None]:
    """
    Check if grouping feature matches given model rules.

    :param feature: `GroupingFeature` instance.
    :param instance: Model instance.
    :param model_rules: Model rules to be checked. Optional (received automatically if not passed).
    :return: Tuple contains bool (did feature matched or not) and optionally matched model instance
        (any model instance, returned by rule or None).
    """

    if not model_rules:
        model_rules = grouping.get_model_rules(instance._meta.model)

    if feature.rule_name not in model_rules:
        return False, None, None, None

    try:
        rule = grouping_rules.get(rule_name=feature.rule_name)
    except UnknownGroupingRuleError:
        return False, None, None, None

    try:
        rule.validate(
            params=feature.rule_params,
            schema_version=feature.rule_params_schema_version,
        )
    except (GroupingRuleSchemaError, ValueError):
        return False, None, None, None

    return rule.check_rule(
        model=instance,
        params=feature.rule_params,
    )


def check_grouping_profile_match(
        *,
        profile: AbstractGroupingProfile,
        matched_object_ct: Model,
        matched_object_id: int,
    ) -> bool:
    """
    Check if grouping profile matches (all/any related grouping feature matched, depending on match mode).

    :param profile: `GroupingProfile` instance.
    :param matched_object_ct: Matched instance content type.
    :param matched_object_id: Matched instance id.
    """

    if profile.match_mode == GroupingProfile.MatchModes.ANY:
        return GroupingFeatureMatch.objects.filter(
            feature__enabled=True,
            feature__profile=profile,
            matched_content_type=matched_object_ct,
            matched_object_id=matched_object_id,
        ).exists()
    elif profile.match_mode == GroupingProfile.MatchModes.ALL:
        all_profile_features_count = profile.features.filter(enabled=True).count()
        matched_features_count = GroupingFeatureMatch.objects.filter(
            feature__enabled=True,
            feature__profile=profile,
            matched_content_type=matched_object_ct,
            matched_object_id=matched_object_id,
        ).values("feature_id").distinct().count()
        return all_profile_features_count > 0 and all_profile_features_count == matched_features_count

    return False
