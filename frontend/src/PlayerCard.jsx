import React, { useState } from "react";
import { motion } from "framer-motion";

function initials(name) {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((n) => n[0])
    .join("")
    .toUpperCase();
}

function formatValue(stat) {
  if (stat.value === null || stat.value === undefined) return "—";
  if (stat.display === "percent") return `${stat.value}%`;
  return stat.value;
}

export default function PlayerCard({ result, onExpandPlayer }) {
  const [expanded, setExpanded] = useState(false);
  const {
    top_result,
    runners_up,
    position_label,
    ranking_method,
    min_minutes_threshold,
    qualified_count,
    data_source,
    data_scope_note,
  } = result;
  const sourceText =
    typeof data_source === "string"
      ? data_source
      : `${data_source?.name || "Unknown source"} - ${data_source?.coverage || "coverage not specified"}`;

  const headlineStats = Object.entries(top_result.stats).filter(([, s]) => s.headline);
  const otherStats = Object.entries(top_result.stats).filter(([, s]) => !s.headline);

  return (
    <motion.div
      className="player-card"
      initial={{ opacity: 0, y: 24, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
    >
      <div className="rank-badge">#1 - {position_label}</div>

      <div className="player-card-top">
        <div className="player-avatar">{initials(top_result.name)}</div>
        <div className="player-identity">
          <div className="position-tag">{position_label}</div>
          <h2>{top_result.name}</h2>
          <div className="team-line">
            {top_result.team}
            <span className="dot">·</span>
            {top_result.minutes_total} min
            <span className="dot">·</span>
            {top_result.matches_played} matches
          </div>
        </div>
      </div>

      <div className="stat-grid">
        {headlineStats.map(([key, stat]) => (
          <motion.div
            key={key}
            className="stat-cell"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.15 }}
          >
            <div className="stat-value">{formatValue(stat)}</div>
            <div className="stat-label">{stat.label}</div>
          </motion.div>
        ))}
      </div>

      <div className="card-footer">
        <button className="expand-btn" onClick={() => setExpanded((e) => !e)}>
          {expanded ? "Hide full breakdown" : "See dataset breakdown"}
        </button>
      </div>

      {expanded && (
        <motion.div
          className="drawer"
          initial={{ opacity: 0, height: 0 }}
          animate={{ opacity: 1, height: "auto" }}
          transition={{ duration: 0.25 }}
        >
          {otherStats.map(([key, stat]) => (
            <div className="drawer-row" key={key}>
              <span className="label">{stat.label}</span>
              <span className="value">{formatValue(stat)}</span>
            </div>
          ))}
          <div className="drawer-row">
            <span className="label">Composite score</span>
            <span className="value">{top_result.composite_score}</span>
          </div>

          {runners_up && runners_up.length > 0 && (
            <details className="runners-up">
              <summary>Next {runners_up.length} in the ranking</summary>
              {runners_up.map((p, i) => (
                <div className="runner-row" key={p.player_id}>
                  <span>
                    <span className="rank">#{i + 2}</span>
                    {p.name} <span style={{ color: "var(--line-dim)" }}>({p.team})</span>
                  </span>
                  <span style={{ fontFamily: "var(--font-mono)" }}>{p.composite_score}</span>
                </div>
              ))}
            </details>
          )}

          <div className="methodology">
            Ranked by {ranking_method === "weighted composite z-score across template stats"
              ? "a weighted composite of the stats above, normalised across all qualifying players"
              : ranking_method}. Minimum {min_minutes_threshold} minutes played to qualify ({qualified_count}{" "}
            players met that bar). Source: {sourceText}. {data_scope_note} No panel-voted awards
            factor into this ranking; only measured performance data.
          </div>
        </motion.div>
      )}
    </motion.div>
  );
}
