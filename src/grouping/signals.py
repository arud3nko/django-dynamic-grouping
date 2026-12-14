"""This module contains grouping signals"""

from django import dispatch

pre_grouping_features_check = dispatch.Signal()

post_grouping_feature_matched = dispatch.Signal()

pre_grouping_profile_check = dispatch.Signal()

post_grouping_profile_matched = dispatch.Signal()
