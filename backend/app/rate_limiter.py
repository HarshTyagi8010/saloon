import time
from collections import defaultdict
from typing import Dict, List

_upload_tracker: Dict[int, List[float]] = defaultdict(list)
_generation_tracker: Dict[int, List[float]] = defaultdict(list)


def check_rate_limit(user_id: int, action: str = "upload", max_per_minute: int = 15) -> bool:
    """Sliding window in-memory rate limiter per user."""
    now = time.time()
    tracker = _upload_tracker if action == "upload" else _generation_tracker
    timestamps = tracker[user_id]
    # Keep only timestamps within the last 60 seconds
    valid = [t for t in timestamps if now - t < 60.0]
    tracker[user_id] = valid
    if len(valid) >= max_per_minute:
        return False
    tracker[user_id].append(now)
    return True
