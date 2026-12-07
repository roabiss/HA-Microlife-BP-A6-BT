"""Classification of a blood pressure reading."""

from __future__ import annotations

from typing import Final

HYPERTENSIVE_CRISIS: Final = "hypertensive_crisis"
HYPERTENSION_STAGE_2: Final = "hypertension_stage_2"
HYPERTENSION_STAGE_1: Final = "hypertension_stage_1"
ELEVATED: Final = "elevated"
HYPOTENSION: Final = "hypotension"
NORMAL: Final = "normal"

CATEGORIES: Final = [
    NORMAL,
    ELEVATED,
    HYPERTENSION_STAGE_1,
    HYPERTENSION_STAGE_2,
    HYPERTENSIVE_CRISIS,
    HYPOTENSION,
]


def classify(systolic: int, diastolic: int) -> str:
    """Return the category of a reading.

    The thresholds are checked from the most to the least severe, so a reading
    falls into the worst category either of its two values reaches.
    """
    if systolic >= 180 or diastolic >= 120:
        return HYPERTENSIVE_CRISIS
    if systolic >= 140 or diastolic >= 90:
        return HYPERTENSION_STAGE_2
    if systolic >= 130 or diastolic >= 80:
        return HYPERTENSION_STAGE_1
    if systolic >= 120:
        return ELEVATED
    if systolic < 90 or diastolic < 60:
        return HYPOTENSION
    return NORMAL
