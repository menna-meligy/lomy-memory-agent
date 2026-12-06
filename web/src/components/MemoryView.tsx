"use client";

import { useEffect, useState } from "react";
import { authHeaders } from "@/lib/auth";

const SERVER = "http://localhost:8000";

interface Fact {
  text: string;
  tags: string[];
  ts: number;
}

interface Episode {
  role: string;
  content: string;
  timestamp?: number;
}

type Tab = "facts" | "episodes";

export default function MemoryView() {
  const [tab, setTab]             = useState<Tab>("facts");
  const [facts, setFacts]         = useState<Fact[]>([]);
  const [episodes, setEpisodes]   = useState<Episode[]>([]);
  const [status, setStatus]       = useState<string>("ok");
  const [loading, setLoading]     = useState(true);
  const [clearing, setClearing]   = useState(false);

  useEffect(() => {
    setLoading(true);
    Promise.all([
      fetch(`${SERVER}/memory/facts`,            { headers: authHeaders() }).then(r => r.json()),
      fetch(`${SERVER}/memory/episodes?limit=60`, { headers: authHeaders() }).then(r => r.json()),
    ]).then(([f, e]) => {
      setFacts(f.facts ?? []);
      setEpisodes(e.episodes ?? []);
      setStatus(f.status ?? "ok");
      setLoading(false);
    }).catch(() => setLoading(false));
  }, []);

  async function clearFacts() {
    if (!confirm("Clear all learned facts? This can't be undone.")) return;
    setClearing(true);
    await fetch(`${SERVER}/memory/facts`, { method: "DELETE", headers: authHeaders() });
    setFacts([]);
    setClearing(false);
  }

  const unavailable = status === "memory_unavailable";

  return (
    <div className="max-w-3xl space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Memory</h1>
          <p className="text-lomy-muted text-sm mt-1">
            {unavailable
              ? "Memory not available — agent hasn't run yet"
              : `${facts.length} facts · ${episodes.length} conversation turns`}
          </p>
        </div>
        {tab === "facts" && facts.length > 0 && (
          <button
            onClick={clearFacts}
            disabled={clearing}
            className="text-xs text-zinc-600 hover:text-red-400 transition-colors disabled:opacity-50"
          >
            {clearing ? "Clearing…" : "Clear facts"}
          </button>
        )}
      </div>

      {unavailable && (
        <div className="lomy-card p-6 text-center space-y-2">
          <p className="text-3xl">🧠</p>
          <p className="text-sm text-lomy-muted">
            Memory activates once the voice agent runs at least one conversation.
          </p>
        </div>
      )}

      {!unavailable && (
        <>
          {/* Tabs */}
          <div className="flex gap-1 bg-lomy-card rounded-xl p-1 w-fit">
            {(["facts", "episodes"] as Tab[]).map(t => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`px-4 py-1.5 rounded-lg text-sm font-medium transition-colors capitalize ${
                  tab === t
                    ? "bg-lomy-yellow/20 text-lomy-yellow"
                    : "text-lomy-muted hover:text-white"
                }`}
              >
                {t === "facts" ? `Facts (${facts.length})` : `Conversations (${episodes.length})`}
              </button>
            ))}
          </div>

          {loading ? (
            <div className="text-center text-lomy-muted text-sm py-12">Loading…</div>
          ) : tab === "facts" ? (
            <FactsList facts={facts} />
          ) : (
            <EpisodesList episodes={episodes} />
          )}
        </>
      )}
    </div>
  );
}

function FactsList({ facts }: { facts: Fact[] }) {
  if (facts.length === 0) {
    return (
      <div className="text-center py-16 space-y-2">
        <p className="text-4xl">🧠</p>
        <p className="text-lomy-muted text-sm">
          No facts learned yet. Have some conversations and Lomy will start remembering things about you.
        </p>
      </div>
    );
  }
  return (
    <div className="space-y-2">
      {facts.map((f, i) => (
        <div key={i} className="lomy-card px-4 py-3 flex items-start gap-3">
          <span className="text-lomy-yellow mt-0.5 text-sm flex-shrink-0">●</span>
          <div className="flex-1 min-w-0">
            <p className="text-sm text-white">{f.text}</p>
            {f.tags?.length > 0 && (
              <div className="flex gap-1 mt-1.5 flex-wrap">
                {f.tags.map(tag => (
                  <span key={tag} className="text-xs text-zinc-600 bg-zinc-800 px-1.5 py-0.5 rounded-full">
                    #{tag}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

function EpisodesList({ episodes }: { episodes: Episode[] }) {
  if (episodes.length === 0) {
    return (
      <div className="text-center py-16">
        <p className="text-lomy-muted text-sm">No conversation history indexed yet.</p>
      </div>
    );
  }
  return (
    <div className="space-y-1">
      {[...episodes].reverse().map((ep, i) => {
        const isUser = ep.role === "user";
        return (
          <div key={i} className={`flex gap-2 px-1 py-1 rounded-lg ${isUser ? "" : "bg-lomy-card/40"}`}>
            <span className={`text-xs font-mono mt-0.5 w-12 flex-shrink-0 ${isUser ? "text-lomy-yellow" : "text-lomy-muted"}`}>
              {isUser ? "you" : "lomy"}
            </span>
            <p className="text-sm text-zinc-300 leading-relaxed">
              {ep.content.slice(0, 280)}{ep.content.length > 280 ? "…" : ""}
            </p>
          </div>
        );
      })}
    </div>
  );
}
