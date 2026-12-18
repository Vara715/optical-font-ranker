"""Optical Font & Weight Similarity Ranker prototype for TypeInPic assessment."""

from .catalog import FontCatalog, FontCut, discover_default_fonts
from .baseline import BaselineFontMatcher
from .improved import ImprovedFontMatcher, MatchPrediction

__all__ = [
    "BaselineFontMatcher",
    "FontCatalog",
    "FontCut",
    "ImprovedFontMatcher",
    "MatchPrediction",
    "discover_default_fonts",
]
