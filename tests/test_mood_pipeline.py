import json
import threading
import unittest
from fastapi import BackgroundTasks
from concurrent.futures import Future
from unittest.mock import patch
from ai_backend import rag

class NonblockingMoodPipeline(unittest.TestCase):
    def test_all_roles_route_only_personal_safe_mood_to_trends(self):
        for content_type, personal_mood, expected in (
            ("safe", True, 1),
            ("safe", False, 0),
            ("suicidal", True, 0),
        ):
            with self.subTest(content_type=content_type, personal_mood=personal_mood):
                background = BackgroundTasks()
                output = json.dumps({
                    "content_type": content_type,
                    "reply_text": "Test reply",
                    "personal_mood": personal_mood,
                    "mood_reason": "exams",
                })
                with (
                    patch.object(rag, "start_analysis", return_value=Future()),
                    patch.object(rag, "finish_analysis"),
                    patch.object(rag, "build_memory_context", return_value=""),
                    patch.object(rag, "call_llm", return_value=output),
                ):
                    for role in ("companion", "teacher", "assistant"):
                        rag.reply("An example message", "account-A", role, background=background)
                self.assertEqual(len(background.tasks), 3 * expected)

    def test_reply_does_not_wait_for_analysis_and_persists_afterward(self):
        future = Future()
        stored = threading.Event()
        mood = {"status":"estimated", "emotion":"joy", "confidence":0.8, "valence":0.7, "avatar_emotion":"happy"}
        with patch.object(rag, "start_analysis", return_value=future), patch.object(rag, "build_memory_context", return_value=""), patch.object(rag, "call_llm", return_value=json.dumps({"content_type":"safe", "reply_text":"Hello", "gesture":"none"})) as llm, patch.object(rag, "store_message", side_effect=lambda *args: stored.set()) as save:
            # The real completion scheduler releases a slot; balance it for this injected job.
            from ai_backend.mood_jobs import slots
            slots.acquire()
            result = rag.reply("I am happy today", "account-A", "assistant")
            self.assertEqual(result["mood_analysis"]["status"], "pending")
            self.assertFalse(stored.is_set())
            llm.assert_called_once()
            future.set_result(mood)
            self.assertTrue(stored.wait(3))
            self.assertEqual(save.call_args.args[0], "account-A")
            self.assertEqual(save.call_args.args[2], mood)

    def test_no_analysis_capacity_does_not_block_reply(self):
        with patch.object(rag, "start_analysis", return_value=None), patch.object(rag, "build_memory_context", return_value=""), patch.object(rag, "call_llm", return_value=json.dumps({"content_type":"safe", "reply_text":"Hello"})):
            result = rag.reply("Hello", "account-A", "assistant")
            self.assertEqual(result["mood_analysis"]["status"], "busy")
            self.assertIsNone(result["intensity"])

if __name__ == "__main__": unittest.main()
