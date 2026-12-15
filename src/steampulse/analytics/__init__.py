"""Data Science modules: NLP milestone extraction, hybrid sales estimation, and trend analysis."""

from steampulse.analytics.milestone_extractor import (
    analyze_announcement,
    extract_milestone_from_text,
    summarize_dev_activity,
)
from steampulse.analytics.sales_estimator import (
    MIN_CALIBRATION_ANCHORS,
    CalibrationMetrics,
    HybridSalesEstimator,
)
from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer

__all__ = [
    "MIN_CALIBRATION_ANCHORS",
    "CalibrationMetrics",
    "HybridSalesEstimator",
    "MarketTrendAnalyzer",
    "analyze_announcement",
    "extract_milestone_from_text",
    "summarize_dev_activity",
]
