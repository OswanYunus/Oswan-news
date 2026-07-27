import React, { useState, useRef, useEffect } from "react";
import QueryInput from "./QueryInput.jsx";
import PlayerCard from "./PlayerCard.jsx";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000/api";

const EXAMPLES = [
  "Who is the best centre back in the current dataset?",
  "Who is the greatest AMF ever?",
  "Best sentre back at this tournament",
  "Messi vs Ronaldo in this dataset",
];

export default function App() {
  // Everything lives in React state only -- nothing is persisted anywhere,
  // so a page reload wipes the conversation, per spec (no sign-in, no history).
  const [feed, setFeed] = useState([]);
  const [busy, setBusy] = useState(false);
  const feedEndRef = useRef(null);

  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [feed, busy]);

  async function runQuery(text) {
    setFeed((f) => [...f, { type: "user", text }]);
    setBusy(true);
    try {
      const res = await fetch(`${API_BASE}/query?q=${encodeURIComponent(text)}`);
      const data = await res.json();
      handleResponse(data);
    } catch (err) {
      setFeed((f) => [
        ...f,
        { type: "system", text: "Couldn't reach the SoccerGPT backend. Is the API server running?" },
      ]);
    } finally {
      setBusy(false);
    }
  }

  function handleResponse(data) {
    if (data.type === "ranking") {
      setFeed((f) => [...f, { type: "ranking", result: data }]);
    } else if (data.type === "source_answer") {
      setFeed((f) => [...f, { type: "source_answer", data }]);
    } else if (data.type === "clarification_needed") {
      setFeed((f) => [...f, { type: "clarification", data }]);
    } else if (data.type === "comparison") {
      setFeed((f) => [...f, { type: "comparison", data }]);
    } else if (data.type === "data_scope_gap") {
      setFeed((f) => [...f, { type: "scope_gap", data }]);
    } else if (data.type === "unsupported" || data.type === "no_data") {
      setFeed((f) => [...f, { type: "system", text: data.message }]);
    } else {
      setFeed((f) => [...f, { type: "system", text: "Something unexpected came back from the API." }]);
    }
  }

  function handleClarifyPick(label, rawQuery) {
    // Re-run the original query with the chosen position folded in, so the
    // resolver has an unambiguous phrase to work with.
    runQuery(`${rawQuery} (${label})`);
  }

  return (
    <div className="app">
      <header className="app-header">
        <p className="kicker">SoccerGPT - MVP</p>
        <h1>Objective GOAT Engine</h1>
        <p>
          Ask about any position. Broad questions use named public sources; dataset-scoped questions use
          measured match data. Every answer should show where it came from.
        </p>
      </header>

      <div className="feed">
        {feed.length === 0 && (
          <div className="feed-empty">
            Try asking something like:
            <div className="examples">
              {EXAMPLES.map((ex) => (
                <button key={ex} className="example-chip" onClick={() => runQuery(ex)}>
                  {ex}
                </button>
              ))}
            </div>
          </div>
        )}

        {feed.map((item, i) => {
          if (item.type === "user") {
            return (
              <div className="user-query" key={i}>
                {item.text}
              </div>
            );
          }
          if (item.type === "ranking") {
            return <PlayerCard key={i} result={item.result} />;
          }
          if (item.type === "clarification") {
            return (
              <div className="system-note" key={i}>
                {item.data.message}
                <div className="clarify-options">
                  {item.data.options.map((opt) => (
                    <button
                      key={opt.code}
                      className="clarify-btn"
                      onClick={() => handleClarifyPick(opt.label, item.data.raw_query)}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>
            );
          }
          if (item.type === "scope_gap") {
            return (
              <div className="system-note scope-gap" key={i}>
                <strong>Data coverage gap</strong>
                <div>{item.data.message}</div>
                {item.data.data_scope?.current_source && (
                  <div className="source-mini">
                    Current source: {item.data.data_scope.current_source.name} (
                    {item.data.data_scope.current_source.coverage})
                  </div>
                )}
              </div>
            );
          }
          if (item.type === "source_answer") {
            return (
              <div className="source-answer" key={i}>
                <div className="source-answer-top">
                  <div>
                    <div className="answer-kicker">Source-backed answer</div>
                    <h2>{item.data.answer_title}</h2>
                  </div>
                  <span className="confidence">{item.data.confidence}</span>
                </div>
                <p>{item.data.short_answer}</p>
                {item.data.candidates?.length > 0 && (
                  <div className="candidate-list">
                    {item.data.candidates.map((candidate) => (
                      <div className="candidate-row" key={`${candidate.rank}-${candidate.name}`}>
                        <span className="candidate-rank">#{candidate.rank}</span>
                        <span>
                          <strong>{candidate.name}</strong>
                          <small>{candidate.note}</small>
                        </span>
                      </div>
                    ))}
                  </div>
                )}
                {item.data.reasoning?.length > 0 && (
                  <div className="reason-list">
                    {item.data.reasoning.map((reason) => (
                      <div className="reason-row" key={reason}>
                        {reason}
                      </div>
                    ))}
                  </div>
                )}
                {item.data.sources?.length > 0 && (
                  <div className="source-list">
                    {item.data.sources.map((source) => (
                      <a href={source.url} target="_blank" rel="noreferrer" key={source.url}>
                        <span>{source.publisher}</span>
                        {source.title}
                      </a>
                    ))}
                  </div>
                )}
                <div className="methodology">{item.data.methodology}</div>
              </div>
            );
          }
          if (item.type === "comparison") {
            return (
              <div className="system-note comparison-note" key={i}>
                <strong>{item.data.message}</strong>
                {item.data.comparison.players.map((p) => (
                  <div className="comparison-player" key={p.player_id}>
                    {p.name} - {p.team}, {p.minutes_total} min, {p.matches_played} matches
                  </div>
                ))}
              </div>
            );
          }
          return (
            <div className="system-note" key={i}>
              {item.text}
            </div>
          );
        })}

        {busy && (
          <div className="loading-line">
            <span className="loading-dot" />
            analysing stats...
          </div>
        )}

        <div ref={feedEndRef} />
      </div>

      <QueryInput onSubmit={runQuery} disabled={busy} />
    </div>
  );
}
