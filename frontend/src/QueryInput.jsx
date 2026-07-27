import React, { useState } from "react";

export default function QueryInput({ onSubmit, disabled }) {
  const [value, setValue] = useState("");

  function handleSubmit(e) {
    e.preventDefault();
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    onSubmit(trimmed);
    setValue("");
  }

  return (
    <div className="input-bar">
      <form onSubmit={handleSubmit}>
        <input
          type="text"
          placeholder="Ask about any position - e.g. best AMF in this dataset"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          maxLength={300}
        />
        <button type="submit" disabled={disabled || !value.trim()}>
          Ask
        </button>
      </form>
    </div>
  );
}
