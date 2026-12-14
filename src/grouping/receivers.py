"""This module contains signal receivers"""

import swapper
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError
from django.db.models import Model

from grouping.check import check_grouping_feature_match, check_grouping_profile_match
from grouping.conf import get_grouping_feature_queryset_builder
from grouping.decorators import on_transaction_commit
from grouping.models import GroupingBucketMember, GroupingFeatureMatch
from grouping.signals import (
    post_grouping_feature_matched,
    post_grouping_profile_matched,
    pre_grouping_features_check,
    pre_grouping_profile_check,
)

GroupingBucket = swapper.load_model("grouping", "GroupingBucket")


@on_transaction_commit
def check_model_grouping_features(
        sender: type[Model],
        instance: Model,
        created: bool,
        **_kwargs,
):
    """
    Signal receiver that creates a GroupingFeatureMatch when a model instance is saved to the database
    and satisfies the configured rules.

    Direct use is discouraged, connect your model through :py:func:`grouping.registry.grouping.register` instead.
    """

    pre_grouping_features_check.send(
        sender=check_model_grouping_features,
        source_content_type=sender,
        source_object=instance,
    )

    if not isinstance(instance, sender):
        # Note on this statement: `grouping` expects the `instance` to be an instance of `sender`.
        # The sender's _meta is used instead of instance's _meta to allow subclasses models.
        return

    from grouping.models import GroupingFeature, GroupingFeatureMatch
    from grouping.registry import grouping

    if not grouping.contains(sender._meta.model):
        return

    model_rules = grouping.get_model_rules(sender._meta.model)

    source_ct = ContentType.objects.get_for_model(sender, for_concrete_model=True)

    _grouping_features_for_model = GroupingFeature.objects.filter(
        source_content_type=source_ct,
        enabled=True,
        profile__enabled=True,
    ).all()

    grouping_features_for_model = get_grouping_feature_queryset_builder()(
        queryset=_grouping_features_for_model,
        instance=instance,
        sender=sender,
        source_content_type=source_ct,
    )

    for grouping_feature in grouping_features_for_model:
        is_rule_satisfied, matched_object, bucket_key, bucket_meta = check_grouping_feature_match(
            feature=grouping_feature,
            instance=instance,
            model_rules=model_rules,
        )
        if is_rule_satisfied and matched_object is not None:
            try:
                match = GroupingFeatureMatch.objects.create(
                    feature=grouping_feature,
                    matched_content_object=matched_object,
                    source_content_object=instance,
                    bucket_key=bucket_key or "",
                    bucket_meta=bucket_meta or {},
                )
            except IntegrityError:
                continue
            else:
                post_grouping_feature_matched.send(
                    sender=check_model_grouping_features,
                    instance=match,
                    source_content_type=sender,
                    source_object=instance,
                    matched_object=matched_object,
                    feature=grouping_feature,
                )

@on_transaction_commit
def check_grouping_profile_after_feature_matched(
        instance: GroupingFeatureMatch,
        **_kwargs,
):
    """
    Signal receiver that creates/updates GroupingBucket membership when a GroupingFeatureMatch instance
    is saved and all the grouping profile requirements are satisfied.

    Direct use is discouraged, connect your model through :py:func:`grouping.registry.grouping.register` instead.

    :param instance: `GroupingFeatureMatch` instance
    """

    pre_grouping_profile_check.send(
        sender=check_grouping_profile_after_feature_matched,
        matched_feature=instance,
    )
    is_profile_matched = check_grouping_profile_match(
        profile=instance.feature.profile,
        matched_object_ct=instance.matched_content_type,
        matched_object_id=instance.matched_object_id,
    )

    if not is_profile_matched:
        return

    post_grouping_profile_matched.send(
        sender=check_grouping_profile_after_feature_matched,
        profile=instance.feature.profile,
        matched_content_type=instance.matched_content_type,
        matched_object_id=instance.matched_object_id,
        source_content_type=instance.source_content_type,
        source_object_id=instance.source_object_id,
        matched_feature=instance,
    )

    matched_features = GroupingFeatureMatch.objects.filter(
        feature__enabled=True,
        feature__profile=instance.feature.profile,
        matched_content_type=instance.matched_content_type,
        matched_object_id=instance.matched_object_id,
    ).order_by("feature_id")
    dynamic_keys = [k for k in matched_features.values_list("bucket_key", flat=True) if k]
    dynamic_meta = [m for m in matched_features.values_list("bucket_meta", flat=True) if m]
    bucket_key = "_".join(dynamic_keys) if dynamic_keys else "default"
    bucket_label = bucket_key if dynamic_keys else instance.feature.profile.title

    try:
        extras = {}

        if hasattr(GroupingBucket, "build_extra_bucket_attrs"):
            extras = GroupingBucket.build_extra_bucket_attrs(
                profile=instance.feature.profile,
                matched_features=matched_features,
                matched_object=instance.matched_content_object,
            )

        defaults = {
            "label": bucket_label,
            "meta": {"dynamic_meta": dynamic_meta} if dynamic_meta else {},
        }
        defaults.update(extras)

        concrete_field_names = {
            field.name for field in GroupingBucket._meta.concrete_fields
        }
        lookup_extras = {
            key: value
            for key, value in extras.items()
            if key in concrete_field_names and key not in {"label", "meta"}
        }

        bucket, _ = GroupingBucket.objects.get_or_create(
            profile=instance.feature.profile,
            key=bucket_key,
            **lookup_extras,
            defaults=defaults,
        )
        GroupingBucketMember.objects.get_or_create(
            bucket=bucket,
            content_type=instance.matched_content_type,
            object_id=instance.matched_object_id,
        )
    except IntegrityError:
        return
