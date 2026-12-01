import time
from typing import Any, Dict, List, Optional
from .config import settings


class EphemeralImageStore:
    def __init__(self, ttl_minutes: int = 15):
        self.ttl_seconds = ttl_minutes * 60
        # job_id_str -> { "created_at": float, "input_refs": list[bytes], "results": {gen_id_str: bytes}, "consumed": bool }
        self._jobs: Dict[str, Dict[str, Any]] = {}

    def set_ttl_minutes(self, minutes: int):
        self.ttl_seconds = minutes * 60

    def store_job_inputs(self, job_id: Any, ref_images: List[bytes]):
        self._cleanup()
        jid = str(job_id)
        if jid not in self._jobs:
            self._jobs[jid] = {
                "created_at": time.time(),
                "input_refs": ref_images,
                "results": {},
                "consumed": False,
            }
        else:
            self._jobs[jid]["input_refs"] = ref_images

    def get_job_inputs(self, job_id: Any) -> List[bytes]:
        self._cleanup()
        jid = str(job_id)
        entry = self._jobs.get(jid)
        if not entry:
            return []
        return entry.get("input_refs", [])

    def store_result(self, job_id: Any, gen_id: Any, image_bytes: bytes):
        self._cleanup()
        jid = str(job_id)
        gid = str(gen_id)
        if jid not in self._jobs:
            self._jobs[jid] = {
                "created_at": time.time(),
                "input_refs": [],
                "results": {},
                "consumed": False,
            }
        self._jobs[jid]["results"][gid] = image_bytes

    def consume_results(self, job_id: Any) -> Optional[Dict[str, bytes]]:
        """
        Retrieves results for job_id and consumes them (deletes on first full read).
        If already read or expired, returns None (caller should raise 410 Gone).
        """
        self._cleanup()
        jid = str(job_id)
        entry = self._jobs.get(jid)
        if not entry:
            return None

        # Check TTL
        if time.time() - entry["created_at"] > self.ttl_seconds:
            self._jobs.pop(jid, None)
            return None

        if entry.get("consumed", False):
            self._jobs.pop(jid, None)
            return None

        # Mark consumed and extract results
        entry["consumed"] = True
        results = dict(entry.get("results", {}))
        # Clear the bytes immediately from memory
        entry["results"] = {}
        entry["input_refs"] = []
        self._jobs.pop(jid, None)
        return results

    def is_expired_or_consumed(self, job_id: Any) -> bool:
        self._cleanup()
        jid = str(job_id)
        entry = self._jobs.get(jid)
        if not entry:
            return True
        if entry.get("consumed", False):
            return True
        if time.time() - entry["created_at"] > self.ttl_seconds:
            return True
        return False

    def clear(self):
        self._jobs.clear()

    def _cleanup(self):
        now = time.time()
        to_del = []
        for jid, data in self._jobs.items():
            if now - data["created_at"] > self.ttl_seconds:
                to_del.append(jid)
        for jid in to_del:
            self._jobs.pop(jid, None)


ephemeral_store = EphemeralImageStore(ttl_minutes=getattr(settings, "job_result_ttl_minutes", 15))
