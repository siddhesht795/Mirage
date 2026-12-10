import { useEffect, useState } from "react";
import {
  CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { apiFetch } from "../api";
import "./MoodJourney.css";

const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
const ranges = [["day", "Day"], ["week", "Week"], ["month", "Month"]];
const dateLabel = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });
const fullDate = new Intl.DateTimeFormat(undefined, { weekday: "short", month: "short", day: "numeric" });
const timeLabel = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" });
const calendarDate = value => new Date(`${value}T12:00:00`);
const reasonLabel = point => point.count ? (point.reason || "No clear reason mentioned") : "No observations";

function JourneyTooltip({ active, payload }) {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;
  return (
    <div className="journey-tooltip">
      <p>{point.when}</p>
      <dl>
        <div><dt>Mood</dt><dd>{point.mood}</dd></div>
        <div><dt>Major reason</dt><dd>{reasonLabel(point)}</dd></div>
      </dl>
    </div>
  );
}

export default function EmotionGraph() {
  const [span, setSpan] = useState("day");
  const [source, setSource] = useState("personal");
  const [day, setDay] = useState("");
  const [state, setState] = useState(null);
  const [revision, setRevision] = useState(0);
  const query = new URLSearchParams({ timezone, span, source });
  if (span === "day" && day) query.set("day", day);
  const request = query.toString();
  const current = state?.request === request && state.revision === revision ? state : null;
  const data = current?.data;
  const isDay = span === "day";
  const sample = source === "sample";

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await apiFetch(`http://localhost:8000/mood/journey?${request}`, { signal: controller.signal });
        if (!response.ok) throw new Error("Unable to load journey");
        const data = await response.json();
        if (!controller.signal.aborted) setState({ request, revision, data });
      } catch {
        if (!controller.signal.aborted) setState({ request, revision, error: true });
      }
    }
    load();
    return () => controller.abort();
  }, [request, revision]);

  const points = (data?.points || []).map((point, index) => ({
    ...point,
    x: isDay ? Date.parse(point.timestamp) : index,
    when: isDay ? timeLabel.format(new Date(point.timestamp)) : fullDate.format(calendarDate(point.date)),
  }));
  const hasScores = points.some(point => point.tone !== null);
  const dateBounds = state?.data;
  const domain = isDay && data
    ? [new Date(`${data.start}T00:00:00`).getTime(), new Date(`${data.start}T23:59:59.999`).getTime()]
    : [0, Math.max(points.length - 1, 1)];
  const rangeLabel = data && (isDay ? fullDate.format(calendarDate(data.start))
    : `${dateLabel.format(calendarDate(data.start))} – ${dateLabel.format(calendarDate(data.end))}`);

  return (
    <main className="mood-journey">
      <header className="journey-header">
        <div>
          <h1>Emotional journey</h1>
          <p>{sample ? "Sample data · fictional conversations" : "Estimated mood from your conversations."}</p>
        </div>
        <label className="mood-history-picker">
          <span>Data</span>
          <select aria-label="Data source" value={source} onChange={event => setSource(event.target.value)}>
            <option value="personal">My conversations</option>
            <option value="sample">Sample data</option>
          </select>
        </label>
      </header>
      <section className="journey-chart-section" aria-label="Conversation mood timeline">
        <div className="journey-chart-heading">
          <div>
            <h2>{isDay ? "Mood by time" : "Daily mood"}</h2>
            {rangeLabel && <p>{rangeLabel}</p>}
          </div>
          <div className="journey-controls">
            <div className="journey-ranges" role="group" aria-label="Chart range">
              {ranges.map(([key, text]) => (
                <button key={key} type="button" aria-pressed={span === key} onClick={() => setSpan(key)}>{text}</button>
              ))}
            </div>
            {isDay && dateBounds && (
              <input type="date" aria-label="Chart date" value={day || dateBounds.today}
                min={dateBounds.earliest} max={dateBounds.today}
                onChange={event => {
                  const value = event.target.value;
                  if (!value || (value >= dateBounds.earliest && value <= dateBounds.today)) setDay(value);
                }} />
            )}
            <button type="button" disabled={!current} onClick={() => setRevision(value => value + 1)}>
              {current?.error ? "Try again" : "Refresh"}
            </button>
          </div>
        </div>
        {!current && <p className="journey-state" role="status">Loading mood history…</p>}
        {current?.error && <p className="journey-state" role="alert">Couldn’t load mood history. Check your connection and try again.</p>}
        {data && !hasScores && (
          <p className="journey-state">
            {data.tracking ? "There are no scored mood observations in this range." : "Enable tracking in chat → Mood patterns, or select Sample data to explore the chart."}
          </p>
        )}
        {hasScores && (
          <>
            <div className="journey-chart">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={points} margin={{ top: 14, right: 16, bottom: 8, left: 0 }}>
                  <CartesianGrid vertical={false} stroke="var(--border)" />
                  <XAxis dataKey="x" type="number" domain={domain} allowDecimals={isDay}
                    tickFormatter={x => isDay ? timeLabel.format(x) : (points[x] ? dateLabel.format(calendarDate(points[x].date)) : "")}
                    tickCount={isDay ? 5 : span === "week" ? 7 : 6} minTickGap={22}
                    tick={{ fontSize: 12 }} stroke="var(--muted-foreground)" />
                  <YAxis domain={[-1, 1]} ticks={[-1, 0, 1]}
                    tickFormatter={value => ({ "-1": "Negative", 0: "Neutral", 1: "Positive" })[value]}
                    tick={{ fontSize: 11 }} tickLine={false} axisLine={false} width={60} stroke="var(--muted-foreground)" />
                  <ReferenceLine y={0} stroke="var(--muted-foreground)" strokeDasharray="3 4" />
                  <Tooltip content={<JourneyTooltip />} isAnimationActive={false} />
                  <Line type="linear" dataKey="tone" name="Estimated tone" stroke="var(--primary)"
                    strokeWidth={2} connectNulls={false}
                    dot={{ r: 3.5, fill: "var(--card)", strokeWidth: 2 }} activeDot={{ r: 6 }}
                    isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <p className="journey-caption">{isDay
              ? "Each dot marks one scored observation."
              : "Each dot averages the day’s scored observations. Gaps indicate days without scores."}</p>
          </>
        )}
        {points.some(point => point.count > 0) && (
          <details className="journey-observations">
            <summary>{isDay ? "View observations" : "View daily summaries"}</summary>
            <ul>{points.filter(point => point.count > 0).map(point => (
              <li key={point.x}>
                <span>{point.when}</span>
                <strong>{point.mood}</strong>
                <span>{reasonLabel(point)}</span>
              </li>
            ))}</ul>
          </details>
        )}
      </section>
    </main>
  );
}
