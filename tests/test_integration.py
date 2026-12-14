import pytest
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.db import transaction

from examples.rules import NamePrefixRule
from grouping.models import GroupingBucketMember, GroupingFeature, GroupingProfile
from grouping.registry import grouping
from grouping.rule_registry import grouping_rules


@pytest.fixture
def prefix_profile(transactional_db):
    rule = NamePrefixRule()
    grouping_rules.register(rule)
    grouping.register(Group, include_rules=[rule.rule_name])
    try:
        ct = ContentType.objects.get_for_model(Group)
        profile = GroupingProfile.objects.create(title="Prefix", target_content_type=ct)
        feature = GroupingFeature(
            profile=profile, source_content_type=ct, target_content_type=ct,
            rule_name=rule.rule_name, rule_params={"length": 2},
        )
        feature.full_clean()
        feature.save()
        yield profile
    finally:
        grouping.unregister(Group)
        grouping_rules.unregister(rule.rule_name)


def test_commit_groups_matching_objects_once(prefix_profile):
    members = GroupingBucketMember.objects.filter(bucket__profile=prefix_profile)
    with transaction.atomic():
        first = Group.objects.create(name="EU-west")
        second = Group.objects.create(name="eu-east")
        Group.objects.create(name="x")
        assert not members.exists()
    first.save()
    assert members.count() == 2
    assert set(members.filter(bucket__key="eu").values_list("object_id", flat=True)) == {
        first.pk, second.pk,
    }


def test_rollback_discards_callback(prefix_profile):
    with transaction.atomic():
        Group.objects.create(name="EU-west")
        transaction.set_rollback(True)
    assert not GroupingBucketMember.objects.exists()


def test_update_can_produce_first_match(prefix_profile):
    group = Group.objects.create(name="x")
    assert not GroupingBucketMember.objects.exists()
    group.name = "US-west"
    group.save()
    assert GroupingBucketMember.objects.get().bucket.key == "us"
