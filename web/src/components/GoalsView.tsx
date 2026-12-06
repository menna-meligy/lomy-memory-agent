"use client";

import { useState } from "react";
import { CheckCircle2, XCircle, Trash2, Plus, Target } from "lucide-react";

interface Goal {
  id: string;
  text: string;
  status: "open" | "done" | "dropped";
  created_at: number;
  deadline?: string;
  xp_reward: number;
}

const SERVER = "http://localhost:8000";

function relAge(ts: number) {
  const d = Math.floor((Date.now() / 1000 - ts) / 86400);
  if (d === 0) return "today";
  if (d === 1) return "yesterday";
  return `${d} days ago`;
}

export default function GoalsView({ goals, onGoalsChange }: {
  goals: Goal[];
  onGoalsChange: (goals: Goal[]) => void;
}) {
  const [newText, setNewText] = useState("");
  const [adding, setAdding] = useState(false);

  async function addGoal() {
    if (!newText.trim()) return;
    setAdding(true);
    const res = await fetch(`${SERVER}/goals`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: newText.trim() }),
    });
    if (res.ok) setNewText("");
    setAdding(false);
  }

  async function updateStatus(id: string, status: string) {
    await fetch(`${SERVER}/goals/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
  }

  async function deleteGoal(id: string) {
    await fetch(`${SERVER}/goals/${id}`, { method: "DELETE" });
  }

  const open    = goals.filter(g => g.status === "open");
  const done    = goals.filter(g => g.status === "done");
  const dropped = goals.filter(g => g.status === "dropped");

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div className="flex items-center gap-3">
        <Target size={20} className="text-lomy-yellow" />
        <h1 className="text-xl font-semibold">Goals</h1>
        <span className="text-xs text-lomy-muted bg-lomy-card border border-lomy-border rounded-full px-2 py-0.5">
          {open.length} open · {done.length} done
        </span>
      </div>

      {/* Add goal */}
      <div className="flex gap-2">
        <input
          type="text"
          value={newText}
          onChange={e => setNewText(e.target.value)}
          onKeyDown={e => e.key === "Enter" && addGoal()}
          placeholder="Add a goal… or just tell Lomy in conversation"
          className="flex-1 bg-lomy-card border border-lomy-border rounded-xl px-4 py-2.5 text-sm text-white placeholder:text-lomy-muted focus:outline-none focus:border-lomy-yellow"
        />
        <button
          onClick={addGoal}
          disabled={adding || !newText.trim()}
          className="px-4 py-2.5 bg-lomy-yellow text-black text-sm font-semibold rounded-xl hover:opacity-90 disabled:opacity-40 transition-opacity flex items-center gap-1.5"
        >
          <Plus size={14} /> Add
        </button>
      </div>

      {/* Open goals */}
      {open.length > 0 && (
        <div className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-widest text-lomy-muted">Active</h2>
          {open.map(g => (
            <div key={g.id} className="lomy-card px-4 py-3 flex items-start gap-3 group">
              <div className="flex-1 min-w-0">
                <p className="text-sm text-white">{g.text}</p>
                <p className="text-[11px] text-lomy-muted mt-0.5">{relAge(g.created_at)} · {g.xp_reward} XP on completion</p>
              </div>
              <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                <button onClick={() => updateStatus(g.id, "done")} title="Mark done" className="p-1.5 rounded-lg hover:bg-lomy-green/10 text-lomy-muted hover:text-lomy-green transition-colors">
                  <CheckCircle2 size={15} />
                </button>
                <button onClick={() => updateStatus(g.id, "dropped")} title="Drop" className="p-1.5 rounded-lg hover:bg-red-500/10 text-lomy-muted hover:text-red-400 transition-colors">
                  <XCircle size={15} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {open.length === 0 && done.length === 0 && (
        <div className="lomy-card p-8 text-center">
          <p className="text-4xl mb-3">🎯</p>
          <p className="text-lomy-muted text-sm">No goals yet.</p>
          <p className="text-lomy-muted text-xs mt-1">Tell Lomy "I want to finish X by Friday" and she'll track it for you.</p>
        </div>
      )}

      {/* Done goals */}
      {done.length > 0 && (
        <div className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-widest text-lomy-muted">Completed</h2>
          {done.map(g => (
            <div key={g.id} className="lomy-card px-4 py-3 flex items-center gap-3 opacity-60 group">
              <CheckCircle2 size={14} className="text-lomy-green flex-shrink-0" />
              <div className="flex-1 min-w-0">
                <p className="text-sm text-white line-through">{g.text}</p>
                <p className="text-[11px] text-lomy-muted mt-0.5">{relAge(g.created_at)} · +{g.xp_reward} XP</p>
              </div>
              <button onClick={() => deleteGoal(g.id)} className="p-1.5 rounded-lg opacity-0 group-hover:opacity-100 hover:bg-white/5 text-lomy-muted hover:text-white transition-all">
                <Trash2 size={13} />
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Dropped goals */}
      {dropped.length > 0 && (
        <div className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-widest text-lomy-muted">Dropped</h2>
          {dropped.map(g => (
            <div key={g.id} className="lomy-card px-4 py-3 flex items-center gap-3 opacity-40 group">
              <XCircle size={14} className="text-red-400 flex-shrink-0" />
              <p className="text-sm text-white flex-1 line-through">{g.text}</p>
              <button onClick={() => deleteGoal(g.id)} className="p-1.5 rounded-lg opacity-0 group-hover:opacity-100 hover:bg-white/5 text-lomy-muted hover:text-white transition-all">
                <Trash2 size={13} />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
