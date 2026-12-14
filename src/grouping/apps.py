from django.apps import AppConfig


class GroupingConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'grouping'

    def ready(self):
        from grouping.receivers import check_grouping_profile_after_feature_matched
        from grouping.signals import post_grouping_feature_matched

        post_grouping_feature_matched.connect(
            receiver=check_grouping_profile_after_feature_matched,
            dispatch_uid="grouping_check_profile_after_feature_matched",
        )
