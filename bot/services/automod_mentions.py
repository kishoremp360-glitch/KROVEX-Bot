"""Shared AutoMod mention occurrence parsing."""

from __future__ import annotations

import re
from typing import Optional

MENTION_OCCURRENCE_PATTERN = re.compile(
    r"<@(?:!?|&)\d+>|(?<!\w)@(?:everyone|here)\b",
    re.IGNORECASE,
)


def count_mention_occurrences(content: Optional[str]) -> int:
    """Count each user, role, @everyone, and @here token occurrence."""
    return sum(1 for _ in MENTION_OCCURRENCE_PATTERN.finditer(content or ""))
