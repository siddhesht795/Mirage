"""Bounded background work: mood analysis never delays a chat response."""
from concurrent.futures import ThreadPoolExecutor
import logging
import threading
from ai_backend.local_emotion import analyzer

log = logging.getLogger(__name__)
executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mirage-mood")
slots = threading.BoundedSemaphore(16)
health = {"submitted": 0, "analyzed": 0, "saved": 0, "last_error": None}

def start_analysis(text):
    if not slots.acquire(blocking=False):
        return None
    try:
        health["submitted"] += 1
        future = executor.submit(analyzer.analyze, text)
    except Exception:
        slots.release()
        raise
    return future

def finish_analysis(future, persist=None):
    if future is None:
        return
    def finished(done):
        health["analyzed"] += 1
        def save():
            try:
                if persist is not None:
                    persist(done.result())
                    health["saved"] += 1
            except Exception as exc:
                health["last_error"] = type(exc).__name__
                log.exception("Background mood persistence failed")
            finally:
                slots.release()
        if persist is None:
            slots.release()
        else:
            try:
                executor.submit(save)
            except RuntimeError:
                slots.release()
    future.add_done_callback(finished)
