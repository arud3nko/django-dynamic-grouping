"""Tests for grouping rule schema and params validation."""

import pytest
import swapper
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError

from grouping.models import GroupingFeature
from grouping.rule_registry import GroupingRuleSchemaError, grouping_rules
from grouping.rules import BaseGroupingRule

GroupingProfile = swapper.load_model("grouping", "GroupingProfile")


def _create_profile(*, target_ct, title):
    profile = GroupingProfile.objects.create(
        target_content_type=target_ct,
        title=title,
    )
    return profile


class _RuleWithIntegerParam(BaseGroupingRule):
    @property
    def rule_name(self) -> str:
        return "group_test_int_param_rule"

    def get_rule_params_schema(self, version: int) -> dict:
        return {
            "type": "object",
            "properties": {
                "min_length": {
                    "type": "integer",
                    "description": "Minimal length.",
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
        return True, model


@pytest.fixture(autouse=True)
def _register_param_rule():
    rule = _RuleWithIntegerParam()
    grouping_rules.register(rule, replace=True)
    yield
    grouping_rules.unregister(rule.rule_name)


@pytest.mark.django_db
def test_grouping_feature_clean_rejects_unknown_rule():
    target_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)
    profile = _create_profile(target_ct=target_ct, title="Unknown rule profile")

    feature = GroupingFeature(
        profile=profile,
        target_content_type=target_ct,
        source_content_type=target_ct,
        rule_name="missing_rule",
        rule_params={},
    )

    with pytest.raises(ValidationError) as exc_info:
        feature.full_clean()
    assert "rule_name" in exc_info.value.message_dict


@pytest.mark.django_db
def test_grouping_feature_clean_validates_rule_params_type():
    target_ct = ContentType.objects.get_for_model(Group, for_concrete_model=True)
    profile = _create_profile(target_ct=target_ct, title="Invalid params profile")

    feature = GroupingFeature(
        profile=profile,
        target_content_type=target_ct,
        source_content_type=target_ct,
        rule_name="group_test_int_param_rule",
        rule_params={"min_length": "10"},
    )

    with pytest.raises(ValidationError, match="min_length"):
        feature.full_clean()


class _BadSchemaRule(BaseGroupingRule):
    @property
    def rule_name(self) -> str:
        return "bad_schema_rule_for_tests"

    def get_rule_params_schema(self, version: int) -> dict:
        return {
            "type": "object",
            "properties": {},
            "additionalProperties": True,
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
        return False, None


def test_rule_registry_rejects_ambiguous_schema():
    with pytest.raises(GroupingRuleSchemaError, match="additionalProperties"):
        grouping_rules.register(_BadSchemaRule())


class _BadPropertyMetadataRule(BaseGroupingRule):
    @property
    def rule_name(self) -> str:
        return "bad_property_metadata_rule_for_tests"

    def get_rule_params_schema(self, version: int) -> dict:
        return {
            "type": "object",
            "properties": {
                "x": {
                    "type": "number",
                },
            },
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
        return False, None


def test_rule_registry_rejects_property_without_description_and_validators():
    with pytest.raises(GroupingRuleSchemaError, match="description"):
        grouping_rules.register(_BadPropertyMetadataRule())
