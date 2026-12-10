"""Build chart points in local calendar days."""

from collections import Counter, defaultdict
from datetime import timedelta
from math import isfinite
from statistics import mean

from backend.mood_trends import REASONS

RANGE_DAYS = {"day": 1, "week": 7, "month": 30}


def estimated_score(row):
    score = row.get("valence")
    return score if isinstance(score, (int, float)) and isfinite(score) and -1 <= score <= 1 else None


def daily_mood(rows, tone):
    positive = sum(score >= .25 for _, score in rows)
    negative = sum(score <= -.25 for _, score in rows)
    if positive and negative and min(positive, negative) / len(rows) >= .25:
        return "Mixed"
    if tone >= .25:
        return "Good"
    if tone > -.25:
        return "Okay"
    labels = Counter(row["mood"] for row, score in rows if score <= -.25)
    if labels["low"] == labels["stressed"]:
        return "Difficult"
    return "Stressed" if labels["stressed"] > labels["low"] else "Low"


def major_reason(rows):
    counts = Counter(row["reason"] for row, _ in rows if row.get("reason") in REASONS)
    if not counts:
        return None
    first, count = counts.most_common(1)[0]
    return "Multiple reasons" if sum(value == count for value in counts.values()) > 1 else REASONS[first]


def chart_points(entries, start, span):
    ordered = sorted(entries, key=lambda row: row["at"].timestamp())
    if span == "day":
        return [
            {"timestamp": row["at"].isoformat(), "mood": row["mood"].capitalize(),
             "tone": estimated_score(row), "reason": REASONS.get(row.get("reason")), "count": 1}
            for row in ordered if row["at"].date() == start
        ]
    grouped = defaultdict(list)
    for row in ordered:
        if (score := estimated_score(row)) is not None:
            grouped[row["at"].date()].append((row, score))
    points = []
    for offset in range(RANGE_DAYS[span]):
        date = start + timedelta(days=offset)
        rows = grouped[date]
        tone = mean(score for _, score in rows) if rows else None
        points.append({
            "date": date.isoformat(),
            "tone": round(tone, 3) if rows else None,
            "mood": daily_mood(rows, tone) if rows else None,
            "reason": major_reason(rows),
            "count": len(rows),
        })
    return points
