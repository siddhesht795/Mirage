import { useEffect, useState } from "react";
import { ChevronDown, HeartHandshake } from "lucide-react";
import { apiFetch } from "../api";
import "./MoodCheckin.css";

const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
const localQuery = new URLSearchParams({ timezone });
const feedbackOptions = [
  ["helped", "Helped"],
  ["didnt_help", "Didn’t help"],
  ["skipped", "Skip"],
];

async function moodRequest(path, { method = "GET", body, signal } = {}) {
  const response = await apiFetch(`http://localhost:8000/mood${path}`, {
    method,
    signal,
    ...(body && {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });
  if (!response.ok) throw new Error("The check-in service couldn’t complete that request.");
  return response.json();
}

function Suggestion({ suggestion, busy, onFeedback }) {
  return (
    <div className="mood-suggestion">
      <h3>{suggestion.helped_before ? "Something that helped before" : "One thing to try"}</h3>
      <p>{suggestion.text}</p>
      <p className="mood-detail">{suggestion.evidence}</p>
      <div className="mood-actions">
        {feedbackOptions.map(([value, label]) => (
          <button type="button" key={value} disabled={busy} onClick={() => onFeedback(value)}>
            {label}
          </button>
        ))}
      </div>
    </div>
  );
}

export default function MoodCheckin() {
  const [open, setOpen] = useState(false);
  const [trends, setTrends] = useState(null);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState(false);
  const current = trends;
  const remindersOn = current?.reminders_on;
  const tracking = current?.tracking;
  const result = current?.support;

  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      try {
        const data = await moodRequest(`/trends?${localQuery}`, { signal: controller.signal });
        if (!controller.signal.aborted) {
          setTrends(data);
          setLoadError(false);
        }
      } catch {
        if (!controller.signal.aborted) setLoadError(true);
      }
    };
    load();
    const timer = tracking ? setInterval(() => {
      if (!document.hidden) load();
    }, 5_000) : null;
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [revision, tracking]);

  async function run(action, failure) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
    } catch {
      setError(failure);
    } finally {
      setBusy(false);
    }
  }

  function toggleTracking() {
    run(async () => {
      await moodRequest("/tracking", { method: "PUT", body: { enabled: !tracking } });
      setRevision(value => value + 1);
    }, "Couldn’t update conversation tracking. Try again.");
  }

  function toggleReminders() {
    run(async () => {
      await moodRequest("/reminders", { method: "PUT", body: { enabled: !remindersOn } });
      setRevision(value => value + 1);
    }, "Couldn’t update reminders. Try again.");
  }

  function dismiss() {
    run(async () => {
      await moodRequest("/reminders/dismiss", { method: "POST" });
      setRevision(value => value + 1);
    }, "Couldn’t dismiss this reminder. Try again.");
  }

  function feedback(value) {
    run(async () => {
      await moodRequest(`/checkins/${result.id}/feedback`, { method: "PUT", body: { value } });
      setRevision(value => value + 1);
      setNotice(value === "skipped" ? "Suggestion skipped." : "Feedback saved.");
    }, "Couldn’t save your feedback. Try again.");
  }

  return (
    <section className="mood-checkin" aria-label="Mood patterns">
      <button type="button" className="mood-toggle" aria-expanded={open}
        aria-controls="companion-mood-panel" onClick={() => setOpen(!open)}>
        <HeartHandshake size={18} aria-hidden="true" />
        <span>Mood patterns</span>
        <ChevronDown size={16} aria-hidden="true" />
      </button>
      {current?.reminder && (
        <div className="mood-reminder">
          <p><strong>How are things going?</strong> {current.reminder.evidence} You can talk about what’s on your mind in chat.</p>
          <div className="mood-actions">
            <button type="button" disabled={busy} onClick={dismiss}>Dismiss today</button>
          </div>
        </div>
      )}
      {result && (
        <div className="mood-panel">
          <Suggestion suggestion={result.suggestion} busy={busy} onFeedback={feedback} />
        </div>
      )}
      {error && <p className="mood-error" role="alert">{error}</p>}
      <p className="mood-status" role="status">{notice || (busy ? "Working…" : "")}</p>
      {open && (
        <div id="companion-mood-panel" className="mood-panel">
          <label className="mood-opt-in">
            <input type="checkbox" checked={Boolean(tracking)} disabled={busy || !trends}
              onChange={toggleTracking} />
            Look for patterns in my conversations
          </label>
          <p className="mood-detail">MIRAGE uses estimated moods and reasons you mention in chat. Estimates can be wrong.</p>
          <div className="mood-patterns">
            <h3>Your patterns</h3>
            {loadError ? (
              <div><p>Couldn’t load your patterns.</p>
                <button type="button" onClick={() => setRevision(value => value + 1)}>Retry</button>
              </div>
            ) : current?.patterns.length ? (
              <ul>{current.patterns.map(pattern => <li key={pattern.evidence}>{pattern.evidence}</li>)}</ul>
            ) : (
              <p className="mood-detail">{tracking ? "As you talk on different days, recurring patterns can appear here." : trends ? "Turn on conversation tracking to see patterns here." : "Loading your preferences…"}</p>
            )}
            <label className="mood-opt-in">
              <input type="checkbox" checked={Boolean(remindersOn)} disabled={busy || !tracking}
                onChange={toggleReminders} />
              Remind me in chat when a time or weekday pattern matches
            </label>
          </div>
        </div>
      )}
    </section>
  );
}
