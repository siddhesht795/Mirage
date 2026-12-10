"""Account scoped check-ins, suggestions, and in-app reminders."""

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth.database import db
from auth.router import get_current_user
from ai_backend.local_emotion import NEGATIVE, POSITIVE
from backend.mood_journey import RANGE_DAYS, chart_points
from backend.mood_samples import sample_history
from backend.mood_trends import REASONS, detect_patterns, due_reminder, reason_suggestion

router = APIRouter(prefix="/mood")
checkins = db["mood_checkins"]
preferences = db["mood_preferences"]
log = logging.getLogger(__name__)


class TrackingPreference(BaseModel):
    enabled: bool


class ReminderPreference(BaseModel):
    enabled: bool


class Feedback(BaseModel):
    value: Literal["helped", "didnt_help", "skipped"]


def local_now(zone):
    try:
        return datetime.now(ZoneInfo(zone))
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(status_code=422, detail="Choose a valid time zone.")


async def recent_checkins(user_id, now):
    earliest = (now - timedelta(days=35)).astimezone(UTC)
    cursor = checkins.find({"user_id": user_id, "at": {"$gte": earliest}})
    entries = []
    async for row in cursor:
        row["at"] = row["at"].replace(tzinfo=UTC).astimezone(now.tzinfo)
        entries.append(row)
    return entries


def mood_bucket(result):
    if result.get("status") != "estimated":
        return None
    emotion = result.get("emotion")
    if emotion in {"anger", "annoyance", "fear", "nervousness"}:
        return "stressed"
    if emotion in NEGATIVE:
        return "low"
    if emotion in POSITIVE:
        return "good"
    return "okay" if emotion == "neutral" else None


async def record_chat_observation(user_id, timestamp, zone, reason, future):
    """Record the local classifier result after the chat response is sent."""
    try:
        analysis = await asyncio.wrap_future(future)
        mood = mood_bucket(analysis)
        if mood is None:
            return
        settings = await preferences.find_one({"_id": user_id, "tracking": True})
        if not settings:
            return
        try:
            now = timestamp.astimezone(ZoneInfo(zone))
        except (ValueError, ZoneInfoNotFoundError):
            now = timestamp
        entries = await recent_checkins(user_id, now)
        reason = reason if isinstance(reason, str) and reason in REASONS else None
        entry = {
            "user_id": user_id, "at": now, "mood": mood, "reason": reason,
            "source": "conversation", "valence": analysis.get("valence"), "emotion": analysis.get("emotion"),
        }
        patterns = detect_patterns([*entries, entry], now)
        suggestion = reason_suggestion(entries, patterns, entry)
        if suggestion:
            entry.update(action=suggestion["action"], suggestion=suggestion)
            # A repeated topic in the same day should only produce one card.
            key = f"{user_id}:suggestion:{now.date()}:{reason}"
        else:
            key = f"{user_id}:observation:{now.date()}:{now.hour // 2}:{mood}:{reason}"
        identifier = ObjectId(sha256(key.encode()).digest()[:12])
        await checkins.update_one({"_id": identifier}, {"$setOnInsert": entry}, upsert=True)
    except Exception as exc:
        log.warning("Could not record conversation mood (%s)", type(exc).__name__)


@router.get("/journey")
async def journey(timezone: str, span: Literal["day", "week", "month"] = "day",
                  source: Literal["personal", "sample"] = "personal", day: date | None = None,
                  user=Depends(get_current_user)):
    now = local_now(timezone)
    end = day if span == "day" and day is not None else now.date()
    earliest = now.date() - timedelta(days=29)
    if not earliest <= end <= now.date():
        raise HTTPException(status_code=422, detail="Choose a day within the last 30 days.")
    start = end - timedelta(days=RANGE_DAYS[span] - 1)
    if source == "sample":
        entries = sample_history(now)
        tracking = False
    else:
        settings = await preferences.find_one({"_id": user["sub"]}) or {}
        tracking = settings.get("tracking", False)
        entries = await recent_checkins(user["sub"], now) if tracking else []
    return {
        "points": chart_points(entries, start, span),
        "start": start.isoformat(), "end": end.isoformat(),
        "today": now.date().isoformat(), "earliest": earliest.isoformat(),
        "tracking": tracking,
    }


@router.get("/trends")
async def trends(timezone: str, user=Depends(get_current_user)):
    now = local_now(timezone)
    settings = await preferences.find_one({"_id": user["sub"]}) or {}
    tracking = settings.get("tracking", False)
    entries = await recent_checkins(user["sub"], now) if tracking else []
    patterns = detect_patterns(entries, now)
    reminders_on = settings.get("enabled", False)
    dismissal = settings.get("dismissed_at")
    dismissed_today = (
        dismissal is not None
        and dismissal.replace(tzinfo=UTC).astimezone(now.tzinfo).date() == now.date()
    )
    checked_in_today = any(entry["at"].date() == now.date() for entry in entries)
    pending = [
        entry for entry in entries
        if entry.get("suggestion") and "feedback" not in entry and entry["at"].date() == now.date()
    ]
    latest = max(pending, key=lambda entry: entry["at"], default=None)
    return {
        "tracking": tracking,
        "patterns": patterns,
        "reminders_on": reminders_on,
        "reminder": due_reminder(patterns, now) if reminders_on and not dismissed_today and not checked_in_today else None,
        "support": {"id": str(latest["_id"]), "suggestion": latest["suggestion"], "timestamp": latest["at"].isoformat()} if latest else None,
    }


@router.put("/tracking")
async def set_tracking(request: TrackingPreference, user=Depends(get_current_user)):
    await preferences.update_one({"_id": user["sub"]}, {"$set": {"tracking": request.enabled}}, upsert=True)
    return {"tracking": request.enabled}


@router.put("/checkins/{checkin_id}/feedback")
async def save_feedback(checkin_id: str, request: Feedback, user=Depends(get_current_user)):
    if not ObjectId.is_valid(checkin_id):
        raise HTTPException(status_code=404, detail="Suggestion not found.")
    result = await checkins.update_one(
        {"_id": ObjectId(checkin_id), "user_id": user["sub"], "action": {"$exists": True}},
        {"$set": {"feedback": request.value}},
    )
    if not result.matched_count:
        raise HTTPException(status_code=404, detail="Suggestion not found.")
    return {"saved": True}


@router.put("/reminders")
async def set_reminders(request: ReminderPreference, user=Depends(get_current_user)):
    await preferences.update_one({"_id": user["sub"]}, {"$set": {"enabled": request.enabled}}, upsert=True)
    return {"enabled": request.enabled}


@router.post("/reminders/dismiss")
async def dismiss_reminder(user=Depends(get_current_user)):
    await preferences.update_one(
        {"_id": user["sub"]}, {"$set": {"dismissed_at": datetime.now(UTC)}}, upsert=True
    )
    return {"dismissed": True}
