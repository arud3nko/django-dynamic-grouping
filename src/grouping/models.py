"""This module contains `grouping` app models"""

import swapper
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Model
from django.utils.translation import gettext_lazy as _


class GroupingFeature(models.Model):
    """This class contains grouping feature model fields"""

    profile = models.ForeignKey(
        to=swapper.get_model_name("grouping", "GroupingProfile"),
        on_delete=models.CASCADE,
        related_name="features",
        null=False,
        blank=False,
    )
    target_content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="grouping_feature_target_set",
    )
    source_content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="grouping_feature_source_set",
    )
    rule_name = models.CharField(
        max_length=64,
        blank=False,
        null=False,
    )
    rule_params = models.JSONField(
        verbose_name=_("Rule params"),
        default=dict,
    )
    rule_params_schema_version = models.PositiveSmallIntegerField(
        default=1,
        verbose_name=_("Rule params schema version")
    )
    enabled = models.BooleanField(
        default=True,
    )

    class Meta:
        ordering = ["id"]
        constraints = []

    def __str__(self):
        """String representation of grouping feature model"""

        return (f"(#{self.pk}) Group {self.target_content_type.name} by {self.source_content_type.name} "
                f"model for profile #{self.profile.title}."
                f"Schema version {self.rule_params_schema_version}")

    def clean(self):
        """Validates feature cross-model invariants."""

        super().clean()

        if (
            self.profile_id
            and self.target_content_type_id
            and self.profile.target_content_type_id != self.target_content_type_id
        ):
            raise ValidationError(
                {"target_content_type": _("Feature target content type must match profile target content type.")}
            )

        if self.rule_name:
            from grouping.rule_registry import GroupingRuleSchemaError, UnknownGroupingRuleError, grouping_rules

            try:
                rule = grouping_rules.get(self.rule_name)
            except UnknownGroupingRuleError as exc:
                raise ValidationError({"rule_name": _("Unknown grouping rule.")}) from exc

            try:
                rule.validate(
                    params=self.rule_params,
                    schema_version=self.rule_params_schema_version,
                )
            except (GroupingRuleSchemaError, ValueError) as exc:
                raise ValidationError({"rule_params": str(exc)}) from exc


class GroupingFeatureMatch(models.Model):
    """This class contains grouping feature match model fields"""

    feature = models.ForeignKey(
        GroupingFeature,
        on_delete=models.CASCADE,
    )
    matched_content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="grouping_feature_match_matched_set",
    )
    matched_object_id = models.PositiveBigIntegerField()
    matched_content_object = GenericForeignKey(
        "matched_content_type",
        "matched_object_id"
    )
    source_content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="grouping_feature_match_source_set",
    )
    source_object_id = models.PositiveBigIntegerField()
    source_content_object = GenericForeignKey(
        "source_content_type",
        "source_object_id"
    )
    bucket_key = models.CharField(
        max_length=255,
        default="",
        blank=True,
    )
    bucket_meta = models.JSONField(
        default=dict,
        blank=True,
    )

    class Meta:
        indexes = [
            models.Index(fields=["matched_content_type", "matched_object_id"]),
            models.Index(fields=["source_content_type", "source_object_id"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "feature",
                    "matched_content_type",
                    "matched_object_id",
                    "source_content_type",
                    "source_object_id",
                ],
                name="grouping_feature_match_uq_feature_matched_source",
            ),
        ]

    def __str__(self):
        """String representation of grouping feature match model"""

        return f"{self.matched_content_object} matched grouping feature {self.feature} with source {self.source_content_object}"

    def clean(self):
        """Validates feature match cross-model invariants."""

        super().clean()

        errors = {}

        if (
            self.feature_id
            and self.matched_content_type_id
            and self.feature.target_content_type_id != self.matched_content_type_id
        ):
            errors["matched_content_type"] = _("Matched content type must match feature target content type.")

        if (
            self.feature_id
            and self.source_content_type_id
            and self.feature.source_content_type_id != self.source_content_type_id
        ):
            errors["source_content_type"] = _("Source content type must match feature source content type.")

        if errors:
            raise ValidationError(errors)


class AbstractGroupingProfile(models.Model):
    """This class contains grouping profile model fields"""

    class MatchModes(models.TextChoices):
        ALL = "all", _("All features required")
        ANY = "any", _("Any feature is enough")

    target_content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        help_text=_("Content type whose objects are grouped by this profile."),
    )
    title = models.CharField(
        max_length=128,
        help_text=_("Grouping profile display title."),
    )
    match_mode = models.CharField(
        max_length=16,
        choices=MatchModes.choices,
        default=MatchModes.ALL,
        help_text=_("How feature matches are combined when assigning objects to buckets."),
    )
    enabled = models.BooleanField(
        default=True,
        help_text=_("Whether this grouping profile is enabled."),
    )

    class Meta:
        abstract=True
        constraints = [
            models.UniqueConstraint(
                fields=["target_content_type", "title"],
                name="grouping_profile_uq_target_title",
            ),
        ]

    def __str__(self):
        """String representation of grouping profile model"""
        return f"(#{self.pk}) {self.title}"


class GroupingProfile(AbstractGroupingProfile):
    class Meta(AbstractGroupingProfile.Meta):
        swappable = swapper.swappable_setting("grouping", "GroupingProfile")


class AbstractGroupingBucket(models.Model):
    """This class contains grouping bucket model fields"""

    _GroupingProfile = swapper.get_model_name("grouping", "GroupingProfile")

    profile = models.ForeignKey(
        to=_GroupingProfile,
        on_delete=models.CASCADE,
        help_text=_("Grouping profile that owns this bucket."),
    )
    key = models.CharField(
        max_length=255,
        help_text=_("Stable bucket key calculated by grouping rules."),
    )
    label = models.CharField(
        max_length=255,
        help_text=_("Human-readable bucket label."),
    )
    meta = models.JSONField(
        default=dict,
        help_text=_("Additional bucket metadata."),
    )

    class Meta:
        abstract = True
        indexes = [
            models.Index(fields=["profile", "key"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "key"],
                name="grouping_bucket_uq_profile_key",
            )
        ]

    def __str__(self):
        """String representation of grouping bucket model"""
        return f"(#{self.pk}) {self.label}"

    @classmethod
    def build_extra_bucket_attrs(
            cls,
            profile: AbstractGroupingProfile,
            matched_features: list[GroupingFeatureMatch],
            matched_object: Model,
    ) -> dict:
        """Override this method to add extra GroupingBucket model attributes"""

        return {}


class GroupingBucket(AbstractGroupingBucket):
    class Meta(AbstractGroupingBucket.Meta):
        swappable = swapper.swappable_setting("grouping", "GroupingBucket")


class GroupingBucketMember(models.Model):
    """This class contains grouping bucket member model fields"""

    bucket = models.ForeignKey(
        to=swapper.get_model_name("grouping", "GroupingBucket"),
        on_delete=models.CASCADE,
    )
    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
    )
    object_id = models.PositiveBigIntegerField()
    content_object = GenericForeignKey(
        "content_type",
        "object_id"
    )

    class Meta:
        indexes = [
            models.Index(fields=["content_type", "object_id"]),
            models.Index(fields=["bucket"])
        ]
        constraints = [
            models.UniqueConstraint(
                fields = ["bucket", "content_type", "object_id"],
                name="grouping_bucket_member_uq_bucket_content_type_object_id",
            )
        ]

    def __str__(self):
        """String representation of grouping bucket model"""

        return f"(#{self.pk}) {self.content_type} {self.object_id}"
