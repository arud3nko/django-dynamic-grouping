import swapper
from django.contrib import admin

from grouping.models import (
    GroupingBucketMember,
    GroupingFeature,
    GroupingFeatureMatch,
)

GroupingBucket = swapper.load_model("grouping", "GroupingBucket")
GroupingProfile = swapper.load_model("grouping", "GroupingProfile")

class GroupingFeatureInline(admin.TabularInline):
    model = GroupingFeature
    extra = 0
    fields = (
        "source_content_type",
        "rule_name",
        "rule_params_schema_version",
        "enabled",
    )
    readonly_fields = ("rule_params_schema_version",)


class GroupingBucketInline(admin.TabularInline):
    model = GroupingBucket
    extra = 0
    fields = ("key", "label")


@admin.register(GroupingProfile)
class GroupingProfileAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "target_content_type",
        "match_mode",
        "enabled",
        "features_count",
        "buckets_count",
    )
    list_filter = ("enabled", "match_mode", "target_content_type")
    search_fields = ("title", "target_content_type__app_label", "target_content_type__model")
    inlines = (GroupingFeatureInline, GroupingBucketInline)

    @admin.display(description="Features")
    def features_count(self, obj: GroupingProfile) -> int:
        return obj.features.count()

    @admin.display(description="Buckets")
    def buckets_count(self, obj: GroupingProfile) -> int:
        return GroupingBucket.objects.filter(profile=obj).count()


class GroupingFeatureMatchInline(admin.TabularInline):
    model = GroupingFeatureMatch
    extra = 0
    fields = (
        "matched_content_type",
        "matched_object_id",
        "source_content_type",
        "source_object_id",
    )


@admin.register(GroupingFeature)
class GroupingFeatureAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "profile",
        "target_content_type",
        "source_content_type",
        "rule_name",
        "rule_params_schema_version",
        "enabled",
    )
    list_filter = (
        "enabled",
        "target_content_type",
        "source_content_type",
        "rule_name",
        "rule_params_schema_version",
    )
    search_fields = (
        "profile__title",
        "rule_name",
        "target_content_type__app_label",
        "target_content_type__model",
        "source_content_type__app_label",
        "source_content_type__model",
    )
    autocomplete_fields = ("profile",)
    inlines = (GroupingFeatureMatchInline,)


@admin.register(GroupingFeatureMatch)
class GroupingFeatureMatchAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "feature",
        "matched_content_type",
        "matched_object_id",
        "source_content_type",
        "source_object_id",
    )
    list_filter = ("matched_content_type", "source_content_type")
    search_fields = (
        "feature__profile__title",
        "matched_object_id",
        "source_object_id",
    )
    autocomplete_fields = ("feature",)


class GroupingBucketMemberInline(admin.TabularInline):
    model = GroupingBucketMember
    extra = 0
    fields = ("content_type", "object_id")


@admin.register(GroupingBucket)
class GroupingBucketAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "profile",
        "key",
        "label",
    )
    list_filter = ("profile__target_content_type", )
    search_fields = ("key", "label", "profile__title")
    autocomplete_fields = ("profile",)
    inlines = (GroupingBucketMemberInline,)


@admin.register(GroupingBucketMember)
class GroupingBucketMemberAdmin(admin.ModelAdmin):
    list_display = ("id", "bucket", "content_type", "object_id")
    list_filter = ("content_type", "bucket__profile__target_content_type")
    search_fields = ("bucket__profile__title", "bucket__label", "object_id")
    autocomplete_fields = ("bucket",)
