"use client";

import { useEffect, useRef, useState } from "react";

const SERVER = "http://localhost:8000";

const EMOJI_OPTIONS = ["🎯", "🚀", "💪", "📚", "🏃", "🧘", "🎨", "💻", "🌱", "⭐", "🔥", "💡"];

interface Level {
  id: string;
  name: string;
  status: "completed" | "current" | "locked";
  xp: number;
  completed_at?: number | null;
}

interface Goal {
  id: string;
  name: string;
  emoji: string;
  levels: Level[];
}

interface RoadmapData {
  user_name: string;
  user_level: number;
  user_xp: number;
  user_xp_next: number;
  goals: Goal[];
}

interface RoadmapViewProps {
  roadmap: RoadmapData | null;
}

interface XpToast {
  amount: number;
  key: number;
}

export default function RoadmapView({ roadmap }: RoadmapViewProps) {
  const [xpToast, setXpToast] = useState<XpToast | null>(null);
  const [showAddGoal, setShowAddGoal] = useState(false);
  const [newGoalName, setNewGoalName] = useState("");
  const [newGoalEmoji, setNewGoalEmoji] = useState("🎯");

  async function handleCompleteLevel(milestoneId: string) {
    try {
      const res = await fetch(`${SERVER}/roadmap/milestone/${milestoneId}/complete`, { method: "POST" });
      if (res.ok) {
        const data = await res.json();
        if (data.xp_earned > 0) {
          setXpToast({ amount: data.xp_earned, key: Date.now() });
          setTimeout(() => setXpToast(null), 2000);
        }
      }
    } catch {}
  }

  async function handleDeleteGoal(goalId: string) {
    try {
      await fetch(`${SERVER}/roadmap/goal/${goalId}`, { method: "DELETE" });
    } catch {}
  }

  async function handleDeleteMilestone(milestoneId: string) {
    try {
      await fetch(`${SERVER}/roadmap/milestone/${milestoneId}`, { method: "DELETE" });
    } catch {}
  }

  async function handleAddGoal() {
    const name = newGoalName.trim();
    if (!name) return;
    try {
      await fetch(`${SERVER}/roadmap/goal`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, emoji: newGoalEmoji }),
      });
    } catch {}
    setNewGoalName("");
    setNewGoalEmoji("🎯");
    setShowAddGoal(false);
  }

  async function handleRenameGoal(goalId: string, name: string) {
    if (!name.trim()) return;
    try {
      await fetch(`${SERVER}/roadmap/goal/${goalId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.trim() }),
      });
    } catch {}
  }

  async function handleAddMilestone(goalId: string, name: string, xp: number) {
    if (!name.trim()) return;
    try {
      await fetch(`${SERVER}/roadmap/goal/${goalId}/milestone`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.trim(), xp }),
      });
    } catch {}
  }

  if (!roadmap) {
    return (
      <div className="flex items-center justify-center h-64 text-lomy-muted text-sm">
        Loading roadmap...
      </div>
    );
  }

  const xpPct = Math.min(100, Math.round((roadmap.user_xp / roadmap.user_xp_next) * 100));

  return (
    <div className="max-w-5xl space-y-10">
      {/* XP toast */}
      {xpToast && (
        <div
          key={xpToast.key}
          className="fixed top-8 right-8 z-50 bg-lomy-yellow text-lomy-dark font-bold px-4 py-2 rounded-xl shadow-lg text-sm pointer-events-none"
          style={{
            animation: "xpFloat 2s ease-out forwards",
          }}
        >
          +{xpToast.amount} XP
        </div>
      )}

      <style>{`
        @keyframes xpFloat {
          0%   { opacity: 1; transform: translateY(0px) scale(1); }
          60%  { opacity: 1; transform: translateY(-20px) scale(1.1); }
          100% { opacity: 0; transform: translateY(-40px) scale(0.9); }
        }
      `}</style>

      {/* Header */}
      <div className="flex items-end gap-6">
        <div className="flex-1">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold">Roadmap</h1>
            <button
              onClick={() => setShowAddGoal(!showAddGoal)}
              className="text-xs px-3 py-1 rounded-lg bg-lomy-yellow/10 text-lomy-yellow hover:bg-lomy-yellow/20 transition-colors"
            >
              + Add Goal
            </button>
          </div>
          <p className="text-lomy-muted text-sm mt-1">
            {roadmap.user_name} &middot; Level {roadmap.user_level}
          </p>
        </div>
        <div className="max-w-xs w-full">
          <div className="flex justify-between text-xs text-lomy-muted mb-1">
            <span>{roadmap.user_xp} XP</span>
            <span>{roadmap.user_xp_next} XP to next level</span>
          </div>
          <div className="h-2 rounded-full bg-lomy-border overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-lomy-yellow to-lomy-green transition-all duration-700"
              style={{ width: `${xpPct}%` }}
            />
          </div>
        </div>
      </div>

      {/* Add Goal inline form */}
      {showAddGoal && (
        <div className="lomy-card p-4 flex flex-col gap-3">
          <p className="text-sm font-medium">New Goal</p>
          <div className="flex items-center gap-2">
            <div className="flex flex-wrap gap-1">
              {EMOJI_OPTIONS.map(e => (
                <button
                  key={e}
                  onClick={() => setNewGoalEmoji(e)}
                  className={`text-lg w-8 h-8 rounded-md flex items-center justify-center transition-colors ${
                    newGoalEmoji === e ? "bg-lomy-yellow/20 ring-1 ring-lomy-yellow" : "hover:bg-white/5"
                  }`}
                >
                  {e}
                </button>
              ))}
            </div>
          </div>
          <div className="flex gap-2">
            <input
              type="text"
              value={newGoalName}
              onChange={e => setNewGoalName(e.target.value)}
              onKeyDown={e => { if (e.key === "Enter") handleAddGoal(); if (e.key === "Escape") setShowAddGoal(false); }}
              placeholder="Goal name..."
              className="flex-1 bg-lomy-border/30 text-white text-sm px-3 py-2 rounded-lg outline-none focus:ring-1 focus:ring-lomy-yellow placeholder:text-lomy-muted"
              autoFocus
            />
            <button
              onClick={handleAddGoal}
              className="px-4 py-2 text-sm rounded-lg bg-lomy-green/20 text-lomy-green hover:bg-lomy-green/30 transition-colors"
            >
              Add
            </button>
            <button
              onClick={() => setShowAddGoal(false)}
              className="px-3 py-2 text-sm rounded-lg text-lomy-muted hover:text-white hover:bg-white/5 transition-colors"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Goals */}
      {roadmap.goals.map(goal => (
        <GoalPath
          key={goal.id}
          goal={goal}
          onCompleteLevel={handleCompleteLevel}
          onDeleteGoal={handleDeleteGoal}
          onDeleteMilestone={handleDeleteMilestone}
          onRenameGoal={handleRenameGoal}
          onAddMilestone={handleAddMilestone}
        />
      ))}
    </div>
  );
}

function GoalPath({
  goal,
  onCompleteLevel,
  onDeleteGoal,
  onDeleteMilestone,
  onRenameGoal,
  onAddMilestone,
}: {
  goal: Goal;
  onCompleteLevel: (id: string) => void;
  onDeleteGoal: (id: string) => void;
  onDeleteMilestone: (id: string) => void;
  onRenameGoal: (goalId: string, name: string) => void;
  onAddMilestone: (goalId: string, name: string, xp: number) => void;
}) {
  const [hoveringGoal, setHoveringGoal] = useState(false);
  const [editingName, setEditingName] = useState(false);
  const [nameValue, setNameValue] = useState(goal.name);
  const [showAddMs, setShowAddMs] = useState(false);
  const [newMsName, setNewMsName] = useState("");
  const [newMsXp, setNewMsXp] = useState(100);

  const completed = goal.levels.filter(l => l.status === "completed").length;
  const total = goal.levels.length;

  function commitRename() {
    if (nameValue.trim() && nameValue.trim() !== goal.name) {
      onRenameGoal(goal.id, nameValue.trim());
    }
    setEditingName(false);
  }

  function handleAddMs() {
    if (!newMsName.trim()) return;
    onAddMilestone(goal.id, newMsName.trim(), newMsXp);
    setNewMsName("");
    setNewMsXp(100);
    setShowAddMs(false);
  }

  return (
    <div className="lomy-card p-6 space-y-5">
      {/* Goal header */}
      <div
        className="flex items-center justify-between"
        onMouseEnter={() => setHoveringGoal(true)}
        onMouseLeave={() => setHoveringGoal(false)}
      >
        <div className="flex items-center gap-3 flex-1">
          <span className="text-2xl">{goal.emoji}</span>
          <div className="flex-1">
            {editingName ? (
              <input
                type="text"
                value={nameValue}
                onChange={e => setNameValue(e.target.value)}
                onBlur={commitRename}
                onKeyDown={e => { if (e.key === "Enter") commitRename(); if (e.key === "Escape") { setNameValue(goal.name); setEditingName(false); } }}
                className="font-medium bg-transparent border-b border-lomy-yellow outline-none text-white w-full"
                autoFocus
              />
            ) : (
              <p
                className="font-medium cursor-pointer hover:text-lomy-yellow transition-colors"
                onClick={() => setEditingName(true)}
                title="Click to rename"
              >
                {goal.name}
              </p>
            )}
            <p className="text-xs text-lomy-muted">
              {completed} / {total} levels complete
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className="text-xs text-lomy-muted">
            {goal.levels.reduce((s, l) => s + l.xp, 0)} XP total
          </div>
          {hoveringGoal && (
            <button
              onClick={() => { if (window.confirm(`Delete goal "${goal.name}"?`)) onDeleteGoal(goal.id); }}
              className="text-xs text-red-400 hover:text-red-300 px-2 py-1 rounded transition-colors"
              title="Delete goal"
            >
              ×
            </button>
          )}
        </div>
      </div>

      {/* Node track */}
      {goal.levels.length > 0 && (
        <div className="relative">
          {/* SVG connector line */}
          <svg
            className="absolute top-5 left-0 w-full h-2 pointer-events-none"
            preserveAspectRatio="none"
          >
            <defs>
              <linearGradient id={`grad-${goal.id}`} x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#4CAF7D" />
                <stop
                  offset={`${(completed / Math.max(total - 1, 1)) * 100}%`}
                  stopColor="#4CAF7D"
                />
                <stop
                  offset={`${(completed / Math.max(total - 1, 1)) * 100}%`}
                  stopColor="#2A2A38"
                />
                <stop offset="100%" stopColor="#2A2A38" />
              </linearGradient>
            </defs>
            <rect
              x="5%"
              y="3"
              width="90%"
              height="3"
              rx="1.5"
              fill={`url(#grad-${goal.id})`}
            />
          </svg>

          {/* Nodes */}
          <div className="relative flex justify-between items-start">
            {goal.levels.map((level, i) => (
              <LevelNode
                key={level.id}
                level={level}
                index={i}
                total={total}
                onComplete={() => onCompleteLevel(level.id)}
                onDelete={() => onDeleteMilestone(level.id)}
              />
            ))}
          </div>
        </div>
      )}

      {/* Add milestone inline form */}
      {showAddMs ? (
        <div className="flex flex-col gap-2 pt-2 border-t border-lomy-border/40">
          <p className="text-xs text-lomy-muted">New milestone</p>
          <div className="flex gap-2 items-center">
            <input
              type="text"
              value={newMsName}
              onChange={e => setNewMsName(e.target.value)}
              onKeyDown={e => { if (e.key === "Enter") handleAddMs(); if (e.key === "Escape") setShowAddMs(false); }}
              placeholder="Milestone name..."
              className="flex-1 bg-lomy-border/30 text-white text-xs px-3 py-1.5 rounded-lg outline-none focus:ring-1 focus:ring-lomy-yellow placeholder:text-lomy-muted"
              autoFocus
            />
            <input
              type="number"
              value={newMsXp}
              onChange={e => setNewMsXp(Number(e.target.value))}
              className="w-16 bg-lomy-border/30 text-white text-xs px-2 py-1.5 rounded-lg outline-none focus:ring-1 focus:ring-lomy-yellow"
              min={10}
              max={9999}
            />
            <span className="text-xs text-lomy-muted">XP</span>
            <button onClick={handleAddMs} className="text-xs px-3 py-1.5 rounded-lg bg-lomy-green/20 text-lomy-green hover:bg-lomy-green/30 transition-colors">
              Add
            </button>
            <button onClick={() => setShowAddMs(false)} className="text-xs text-lomy-muted hover:text-white transition-colors">
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <button
          onClick={() => setShowAddMs(true)}
          className="text-xs text-lomy-muted hover:text-lomy-yellow transition-colors pt-1"
        >
          + Add milestone
        </button>
      )}
    </div>
  );
}

function LevelNode({
  level,
  index,
  total,
  onComplete,
  onDelete,
}: {
  level: Level;
  index: number;
  total: number;
  onComplete: () => void;
  onDelete: () => void;
}) {
  const [hovering, setHovering] = useState(false);
  const isCompleted = level.status === "completed";
  const isCurrent = level.status === "current";
  const isLocked = level.status === "locked";

  const nodeClass = isCompleted
    ? "bg-lomy-green border-lomy-green text-white shadow-[0_0_12px_rgba(76,175,125,0.5)]"
    : isCurrent
    ? "bg-lomy-yellow border-lomy-yellow text-lomy-dark shadow-[0_0_16px_rgba(245,213,71,0.4)] animate-pulse cursor-pointer hover:scale-110"
    : "bg-lomy-card border-lomy-border text-lomy-muted";

  const maxWidth = total > 6 ? "max-w-[90px]" : "max-w-[120px]";

  return (
    <div
      className={`flex flex-col items-center gap-2 ${maxWidth} text-center relative`}
      onMouseEnter={() => setHovering(true)}
      onMouseLeave={() => setHovering(false)}
    >
      {/* Delete button (hover) */}
      {hovering && !isCompleted && (
        <button
          onClick={e => { e.stopPropagation(); onDelete(); }}
          className="absolute -top-2 -right-1 w-4 h-4 rounded-full bg-red-500/80 text-white text-xs flex items-center justify-center z-20 hover:bg-red-500 transition-colors"
          title="Delete milestone"
        >
          ×
        </button>
      )}

      <div
        className={`w-10 h-10 rounded-full border-2 flex items-center justify-center text-sm font-bold z-10 transition-all ${nodeClass}`}
        onClick={() => { if (isCurrent) onComplete(); }}
        title={isCurrent ? "Click to mark complete" : undefined}
      >
        {isCompleted ? "✓" : isLocked ? "🔒" : index + 1}
      </div>
      <div>
        <p
          className={`text-xs leading-tight font-medium ${
            isLocked ? "text-lomy-muted" : "text-white"
          }`}
        >
          {level.name}
        </p>
        <p className="text-xs text-lomy-muted mt-0.5">+{level.xp} XP</p>
      </div>
    </div>
  );
}
