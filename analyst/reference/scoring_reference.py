"""Reference checks for the screening rules stated in Addendum No. 1.

This is a test oracle for the documented block aggregation and thresholds,
not the production questionnaire engine. It deliberately does not implement
question-level weights because the supplied project documents do not contain
the complete 22-question weight tables.
"""

from collections.abc import Mapping, Sequence

SUMMED_BLOCKS = ("A", "Б", "Г")


def sum_screening_blocks(block_scores: Mapping[str, int]) -> int:
    """Return A + Б + Г. Block В is intentionally excluded from the sum.

    All three summed block values must be supplied. Values must be integers;
    booleans are rejected even though bool is a subclass of int in Python.
    """
    missing = [block for block in SUMMED_BLOCKS if block not in block_scores]
    if missing:
        raise ValueError(f"Missing required block score(s): {', '.join(missing)}")

    total = 0
    for block in SUMMED_BLOCKS:
        value = block_scores[block]
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"Block score for {block} must be an integer")
        if value < 0:
            raise ValueError(f"Block score for {block} cannot be negative")
        total += value
    return total


def classify_screening(total_score: int, red_flag_codes: Sequence[str] = ()) -> str:
    """Classify a total using draft thresholds; red flags always override.

    Thresholds are draft values from Addendum No. 1 and remain subject to
    confirmation by the medical curator.
    """
    if isinstance(total_score, bool) or not isinstance(total_score, int):
        raise TypeError("total_score must be an integer")
    if total_score < 0:
        raise ValueError("total_score cannot be negative")

    if red_flag_codes:
        return "red_flag"
    if total_score <= 4:
        return "low"
    if total_score <= 10:
        return "medium"
    return "high"
