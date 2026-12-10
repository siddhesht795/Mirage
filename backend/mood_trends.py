"""Rules for finding recurring mood signals and offering optional support."""

from collections import defaultdict
from datetime import datetime, time, timedelta

LOW_MOODS = {"low", "stressed"}
REASONS = {
    "exams": "exam stress",
    "work": "work pressure",
    "sleep": "poor sleep",
    "relationships": "relationship stress",
    "money": "money worries",
    "health": "health concerns",
    "loneliness": "loneliness",
}
ACTIONS = {
    "walk": "Take a five-minute walk if you feel up to it.",
    "pause": "Put your current task aside for two minutes and take a quiet break.",
    "small_step": "Write down one small thing you could do next.",
    "practice": "Pick one exam topic and try a single practice question. You can ask MIRAGE to walk through it with you.",
    "prioritize": "Write down the task that needs attention first and one thing you can set aside for now.",
    "reach_out": "If you feel up to it, send a short message to someone you’d like to talk to.",
}
FIRST_ACTION = {"exams": "practice", "work": "prioritize", "loneliness": "reach_out"}
GENERAL_ACTIONS = ("walk", "pause", "small_step")


def daily_checkins(entries):
    """Count each date once per group, using the latest check-in for that date."""
    return {entry["at"].date(): entry for entry in sorted(entries, key=lambda row: row["at"])}


def detect_patterns(entries, now):
    by_window = defaultdict(list)
    by_weekday = defaultdict(list)
    by_reason = defaultdict(list)
    for entry in entries:
        at = entry["at"]
        if at > now:
            continue
        age = (now.date() - at.date()).days
        if age < 14:
            by_window[at.hour // 2 * 2].append(entry)
        if age < 35:
            by_weekday[at.weekday()].append(entry)
            if entry.get("reason") and entry["mood"] in LOW_MOODS:
                by_reason[entry["reason"]].append(entry)

    patterns = []
    for hour, group in sorted(by_window.items()):
        days = daily_checkins(group)
        low = sum(entry["mood"] in LOW_MOODS for entry in days.values())
        if low >= 3 and low / len(days) >= 0.6:
            start = time(hour).strftime("%H:%M")
            end = time((hour + 2) % 24).strftime("%H:%M")
            patterns.append({"kind": "time", "hour": hour,
                             "evidence": f"Difficult mood signals appeared on {low} of {len(days)} observed days between {start} and {end}."})
    for weekday, group in sorted(by_weekday.items()):
        days = daily_checkins(group)
        low = sum(entry["mood"] in LOW_MOODS for entry in days.values())
        if low >= 3 and low / len(days) >= 0.6:
            name = (datetime(2024, 1, 1) + timedelta(days=weekday)).strftime("%A")
            patterns.append({"kind": "weekday", "weekday": weekday,
                             "evidence": f"Difficult mood signals appeared on {low} of {len(days)} observed {name}s."})
    for reason, group in sorted(by_reason.items()):
        count = len(daily_checkins(group))
        if count >= 3:
            patterns.append({"kind": "reason", "reason": reason,
                             "evidence": f"{REASONS[reason].capitalize()} appeared with difficult mood signals on {count} separate days."})
    return patterns


def reason_suggestion(entries, patterns, checkin):
    if checkin["mood"] not in LOW_MOODS or not checkin.get("reason"):
        return None
    reason = checkin["reason"]
    pattern = next((p for p in patterns if p.get("reason") == reason), None)
    if pattern is None:
        return None

    latest_feedback = {}
    for entry in sorted(entries, key=lambda row: row["at"], reverse=True):
        if entry.get("reason") == reason and entry.get("action") and entry.get("feedback") in {"helped", "didnt_help"}:
            latest_feedback.setdefault(entry["action"], entry["feedback"])
    helpful = next((action for action, vote in latest_feedback.items() if vote == "helped"), None)
    candidates = (FIRST_ACTION.get(reason), *GENERAL_ACTIONS)
    action = helpful or next((action for action in candidates if action and action not in latest_feedback), None)
    if action is None:
        return None
    return {
        "action": action,
        "text": ACTIONS[action],
        "evidence": pattern["evidence"],
        "helped_before": helpful is not None,
    }


def due_reminder(patterns, now):
    return next((
        pattern for pattern in patterns
        if pattern.get("hour") == now.hour // 2 * 2 or pattern.get("weekday") == now.weekday()
    ), None)


