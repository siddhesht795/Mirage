import asyncio
import unittest
from concurrent.futures import Future
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from backend import mood_routes
from backend.mood_journey import chart_points
from backend.mood_samples import sample_history


class ConversationTrendsTests(unittest.IsolatedAsyncioTestCase):
    async def test_repeated_reason_reuses_feedback_without_duplicate_card(self):
        now = datetime(2026, 12, 10, 18, tzinfo=UTC)
        history = [
            {"at": now - timedelta(days=days), "mood": "stressed", "reason": "exams",
             "action": "walk", "feedback": "helped"}
            for days in (2, 4)
        ]
        score = Future()
        score.set_result({"status": "estimated", "emotion": "nervousness"})
        with (
            patch.object(mood_routes, "preferences") as preferences,
            patch.object(mood_routes, "recent_checkins", AsyncMock(return_value=history)),
            patch.object(mood_routes, "checkins") as collection,
        ):
            preferences.find_one = AsyncMock(return_value={"tracking": True})
            collection.update_one = AsyncMock()
            await asyncio.gather(*(
                mood_routes.record_chat_observation("account", now, "UTC", "exams", score)
                for _ in range(2)
            ))
            first, second = collection.update_one.await_args_list
            self.assertEqual(first.args[0], second.args[0])
            saved = first.args[1]["$setOnInsert"]
            self.assertEqual(saved["suggestion"]["action"], "walk")
            self.assertTrue(saved["suggestion"]["helped_before"])
            self.assertEqual(saved["source"], "conversation")

    async def test_opt_out_and_uncertain_estimate_do_not_write(self):
        score = Future()
        score.set_result({"status": "estimated", "emotion": "sadness"})
        uncertain = Future()
        uncertain.set_result({"status": "uncertain", "emotion": "sadness"})
        with (
            patch.object(mood_routes, "preferences") as preferences,
            patch.object(mood_routes, "checkins") as collection,
        ):
            preferences.find_one = AsyncMock(return_value=None)
            collection.update_one = AsyncMock()
            for result in (score, uncertain):
                await mood_routes.record_chat_observation("account", datetime.now(UTC), "UTC", "exams", result)
            collection.update_one.assert_not_awaited()
            preferences.find_one.assert_awaited_once()

    def test_single_sample_history_fills_each_range(self):
        now = datetime(2026, 12, 10, 18, tzinfo=UTC)
        entries = sample_history(now)
        self.assertEqual(len(entries), 244)
        self.assertTrue(all(entry["at"] <= now for entry in entries))
        today = chart_points(entries, now.date(), "day")
        week = chart_points(entries, now.date() - timedelta(days=6), "week")
        month = chart_points(entries, now.date() - timedelta(days=29), "month")
        self.assertEqual(len(today), 12)
        self.assertEqual(len(month), 30)
        self.assertEqual(week, month[-7:])
        self.assertTrue(all(point["count"] for point in month))
        self.assertEqual(week[-1]["count"], len(today))

    def test_daily_average_preserves_mixed_moods_reason_ties_and_gaps(self):
        now = datetime(2026, 12, 10, 18, tzinfo=UTC)
        entries = [
            {"at": now, "mood": "stressed", "reason": "exams", "valence": -.6},
            {"at": now - timedelta(hours=1), "mood": "good", "reason": "work", "valence": .8},
            {"at": now - timedelta(hours=2), "mood": "low", "reason": "sleep"},
        ]
        week = chart_points(entries, now.date() - timedelta(days=6), "week")
        self.assertIsNone(week[-2]["tone"])
        self.assertEqual(week[-1]["tone"], .1)
        self.assertEqual(week[-1]["mood"], "Mixed")
        self.assertEqual(week[-1]["reason"], "Multiple reasons")
        self.assertEqual(week[-1]["count"], 2)
