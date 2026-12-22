# -*- coding: utf-8 -*-
"""Specialized site adapters for Revs Novel Studio."""
from .ao3 import AO3Adapter
from .royalroad import RoyalRoadAdapter
from .scribblehub import ScribbleHubAdapter
from .wordpress_madara import WordPressTemplateAdapter
from .xenforo import XenForoAdapter

__all__ = [
    "AO3Adapter",
    "RoyalRoadAdapter",
    "ScribbleHubAdapter",
    "WordPressTemplateAdapter",
    "XenForoAdapter",
]
