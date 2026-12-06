"use client";

import { useEffect, useRef, useState } from "react";
import { authHeaders } from "@/lib/auth";

const SERVER = "http://localhost:8000";

const CATEGORIES = [
  "💡 Ideas",
  "✅ Tasks",
  "📚 Learnings",
  "🎯 Goals",
  "💬 Insights",
  "🔧 Tech",
  "💼 Work",
  "❤️ Personal",
];

const CAT_COLORS: Record<string, string> = {
  "💡 Ideas":      "bg-yellow-500/15 text-yellow-300 border-yellow-500/20",
  "✅ Tasks":      "bg-green-500/15  text-green-300  border-green-500/20",
  "📚 Learnings":  "bg-blue-500/15   text-blue-300   border-blue-500/20",
  "🎯 Goals":      "bg-purple-500/15 text-purple-300 border-purple-500/20",
  "💬 Insights":   "bg-pink-500/15   text-pink-300   border-pink-500/20",
  "🔧 Tech":       "bg-cyan-500/15   text-cyan-300   border-cyan-500/20",
  "💼 Work":       "bg-orange-500/15 text-orange-300 border-orange-500/20",
  "❤️ Personal":   "bg-red-500/15    text-red-300    border-red-500/20",
};

interface Note {
  id: string;
  text: string;
  category: string;
  tags: string[];
  summary: string;
  source: string;
  created_at: number;
}

interface NotesViewProps {
  /** Pass live updates from the parent's WebSocket handler */
  wsNote?: { type: "note_new" | "note_update" | "note_deleted"; data: any } | null;
}

export default function NotesView({ wsNote }: NotesViewProps) {
  const [notes, setNotes]           = useState<Note[]>([]);
  const [filter, setFilter]         = useState<string>("All");
  const [newText, setNewText]       = useState("");
  const [adding, setAdding]         = useState(false);
  const [loading, setLoading]       = useState(true);
  const textareaRef                 = useRef<HTMLTextAreaElement>(null);

  // Load on mount
  useEffect(() => {
    fetch(`${SERVER}/notes`, { headers: authHeaders() })
      .then(r => r.json())
      .then((data: Note[]) => { setNotes(data); setLoading(false); })
      .catch(() => setLoading(false));
  }, []);

  // Live WebSocket updates from parent
  useEffect(() => {
    if (!wsNote) return;
    if (wsNote.type === "note_new") {
      setNotes(prev => {
        if (prev.find(n => n.id === wsNote.data.id)) return prev;
        return [wsNote.data, ...prev];
      });
    }
    if (wsNote.type === "note_update") {
      setNotes(prev => prev.map(n => n.id === wsNote.data.id ? wsNote.data : n));
    }
    if (wsNote.type === "note_deleted") {
      setNotes(prev => prev.filter(n => n.id !== wsNote.data.id));
    }
  }, [wsNote]);

  // Auto-focus textarea when adding
  useEffect(() => {
    if (adding) textareaRef.current?.focus();
  }, [adding]);

  async function submitNote() {
    const text = newText.trim();
    if (!text) return;
    setNewText("");
    setAdding(false);
    try {
      await fetch(`${SERVER}/notes`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ text, source: "manual" }),
      });
      // Optimistic add happens via WS; if no WS fallback, reload
    } catch {}
  }

  async function deleteNote(id: string) {
    setNotes(prev => prev.filter(n => n.id !== id));
    try {
      await fetch(`${SERVER}/notes/${id}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
    } catch {}
  }

  const filtered = filter === "All" ? notes : notes.filter(n => n.category === filter);

  const counts: Record<string, number> = { All: notes.length };
  for (const c of CATEGORIES) counts[c] = notes.filter(n => n.category === c).length;

  return (
    <div className="max-w-4xl space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Notes</h1>
          <p className="text-lomy-muted text-sm mt-1">
            {notes.length} note{notes.length !== 1 ? "s" : ""} · auto-categorized by Lomy
          </p>
        </div>
        <button
          onClick={() => setAdding(a => !a)}
          className="flex items-center gap-2 bg-lomy-yellow text-black font-bold px-4 py-2 rounded-xl text-sm hover:opacity-90 transition-opacity"
        >
          <span className="text-base leading-none">+</span>
          New note
        </button>
      </div>

      {/* New note input */}
      {adding && (
        <div className="lomy-card p-4 space-y-3">
          <textarea
            ref={textareaRef}
            value={newText}
            onChange={e => setNewText(e.target.value)}
            onKeyDown={e => {
              if ((e.metaKey || e.ctrlKey) && e.key === "Enter") submitNote();
              if (e.key === "Escape") { setAdding(false); setNewText(""); }
            }}
            placeholder="Type your note… Cmd+Enter to save, Esc to cancel"
            rows={3}
            className="w-full bg-lomy-dark border border-lomy-border rounded-xl px-4 py-3 text-sm text-white placeholder-zinc-600 focus:outline-none focus:border-lomy-yellow transition-colors resize-none"
          />
          <div className="flex gap-2 justify-end">
            <button
              onClick={() => { setAdding(false); setNewText(""); }}
              className="px-4 py-2 rounded-xl text-sm text-lomy-muted hover:text-white transition-colors"
            >
              Cancel
            </button>
            <button
              onClick={submitNote}
              disabled={!newText.trim()}
              className="px-4 py-2 bg-lomy-yellow text-black font-bold rounded-xl text-sm hover:opacity-90 transition-opacity disabled:opacity-40"
            >
              Save
            </button>
          </div>
        </div>
      )}

      {/* Category filters */}
      <div className="flex flex-wrap gap-2">
        {["All", ...CATEGORIES].map(cat => (
          <button
            key={cat}
            onClick={() => setFilter(cat)}
            className={`px-3 py-1.5 rounded-full text-xs font-medium border transition-colors ${
              filter === cat
                ? "bg-lomy-yellow/20 text-lomy-yellow border-lomy-yellow/40"
                : "bg-lomy-card border-lomy-border text-lomy-muted hover:text-white"
            }`}
          >
            {cat}
            {(counts[cat] ?? 0) > 0 && (
              <span className="ml-1.5 opacity-60">{counts[cat]}</span>
            )}
          </button>
        ))}
      </div>

      {/* Notes grid */}
      {loading ? (
        <div className="text-center text-lomy-muted text-sm py-12">Loading…</div>
      ) : filtered.length === 0 ? (
        <div className="text-center py-16 space-y-2">
          <p className="text-4xl">📝</p>
          <p className="text-lomy-muted text-sm">
            {filter === "All" ? "No notes yet. Add one above or tell Lomy to save something." : `No ${filter} notes yet.`}
          </p>
        </div>
      ) : (
        <div className="columns-1 sm:columns-2 gap-4 space-y-4">
          {filtered.map(note => (
            <NoteCard key={note.id} note={note} onDelete={deleteNote} />
          ))}
        </div>
      )}
    </div>
  );
}

function NoteCard({ note, onDelete }: { note: Note; onDelete: (id: string) => void }) {
  const catClass = CAT_COLORS[note.category] ?? "bg-zinc-800 text-zinc-400 border-zinc-700";
  const date     = new Date(note.created_at * 1000);
  const dateStr  = date.toLocaleDateString(undefined, { month: "short", day: "numeric" });

  return (
    <div className="lomy-card p-4 space-y-3 break-inside-avoid group">
      {/* Category badge + delete */}
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          {note.category ? (
            <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs border font-medium ${catClass}`}>
              {note.category}
            </span>
          ) : (
            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs border bg-zinc-800/50 text-zinc-600 border-zinc-700 animate-pulse">
              categorizing…
            </span>
          )}
          {note.source === "lomy" && (
            <span className="text-xs text-lomy-muted">🍋 saved by Lomy</span>
          )}
        </div>
        <button
          onClick={() => onDelete(note.id)}
          className="opacity-0 group-hover:opacity-100 transition-opacity text-zinc-600 hover:text-red-400 text-sm"
          title="Delete"
        >
          ✕
        </button>
      </div>

      {/* Note text */}
      <p className="text-sm text-white leading-relaxed whitespace-pre-wrap">{note.text}</p>

      {/* Summary (if different from text) */}
      {note.summary && note.summary !== note.text && (
        <p className="text-xs text-lomy-muted italic">{note.summary}</p>
      )}

      {/* Tags + date */}
      <div className="flex items-center justify-between gap-2 pt-1">
        <div className="flex gap-1 flex-wrap">
          {note.tags.map(tag => (
            <span key={tag} className="text-xs text-zinc-600 bg-zinc-800 px-2 py-0.5 rounded-full">
              #{tag}
            </span>
          ))}
        </div>
        <span className="text-xs text-zinc-700 flex-shrink-0">{dateStr}</span>
      </div>
    </div>
  );
}
