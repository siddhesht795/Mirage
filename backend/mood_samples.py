"""One fictional conversation history, shared across every chart range."""

from datetime import UTC, datetime, time, timedelta
from random import Random


def sample_history(now):
    profiles = [
        ("okay", None, 0.08), ("good", None, 0.68), ("stressed", "work", -0.66),
        ("low", "sleep", -0.55), ("stressed", "exams", -0.72),
        ("low", "loneliness", -0.46), ("good", None, 0.52),
    ]
    rows = []
    for days in range(29, -1, -1):
        date = now.date() - timedelta(days=days)
        midnight = datetime.combine(date, time.min, now.tzinfo)
        rng = Random(date.toordinal())
        today = date == now.date()
        if today:
            elapsed = (now.astimezone(UTC) - midnight.astimezone(UTC)).total_seconds()
            # Spread the sample across elapsed hours, including early in the day.
            count = min(12, max(1, int(elapsed // 60)))
            times = [
                (midnight.astimezone(UTC) + timedelta(seconds=elapsed * (i + 1) / count)).astimezone(now.tzinfo)
                for i in range(count)
            ]
        else:
            times = [midnight + timedelta(minutes=minute) for minute in (465, 560, 690, 795, 920, 1035, 1145, 1280)]
        dominant = profiles[(date.toordinal() // 2 + date.weekday()) % len(profiles)]
        for index, at in enumerate(times):
            mood, reason, center = dominant if index % 4 != 1 else rng.choice(profiles)
            rows.append({"at": at, "mood": mood, "reason": reason,
                         "valence": round(center + rng.uniform(-0.14, 0.14), 2)})
    return rows
