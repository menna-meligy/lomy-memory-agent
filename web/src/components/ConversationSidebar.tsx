"use client";

import { useEffect, useRef, useState } from "react";
import { Pencil, Check, MessageSquarePlus, Trash2, Radio } from "lucide-react";

export interface ConvEntry {
  id: string;
  title: string;
  created_at: number;
  updated_at: number;
  message_count: number;
}

interface Props {
  conversations: ConvEntry[];
  activeConvId: string | null;       // null = live feed
  currentConvId: string | null;      // id the server is actively recording to
  onSelect: (id: string | null) => void;
  onRename: (id: string, title: string) => void;
  onNewChat: () => void;
  onDelete: (id: string) => void;
}

function relativeDate(ts: number): string {
  const now = Date.now() / 1000;
  const diff = now - ts;
  if (diff < 60)    return "just now";
  if (diff < 3600)  return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  const d = new Date(ts * 1000);
  return d.toLocaleDateString([], { month: "short", day: "numeric" });
}

export default function ConversationSidebar({
  conversations,
  activeConvId,
  currentConvId,
  onSelect,
  onRename,
  onNewChat,
  onDelete,
}: Props) {
  const isLive = activeConvId === null || activeConvId === currentConvId;

  const sorted = [...conversations].sort((a, b) => b.created_at - a.created_at);

  return (
    <div className="w-48 flex-shrink-0 flex flex-col border-r border-lomy-border overflow-hidden">

      {/* Header */}
      <div className="px-3 py-2.5 border-b border-lomy-border flex-shrink-0">
        <span className="text-xs font-medium text-lomy-muted uppercase tracking-wider">Chats</span>
      </div>

      {/* New Chat — always pinned below header */}
      <button
        onClick={onNewChat}
        className="w-full flex items-center gap-2 px-3 py-2.5 text-left border-b border-lomy-border text-lomy-yellow hover:bg-lomy-yellow/10 transition-colors flex-shrink-0"
      >
        <MessageSquarePlus size={13} className="flex-shrink-0" />
        <span className="text-xs font-medium">New Chat</span>
      </button>

      {/* Conversations — scrollable middle, newest first */}
      <div className="flex-1 overflow-y-auto min-h-0">
        {sorted.length === 0 ? (
          <p className="text-[10px] text-lomy-muted text-center mt-6 px-3">
            No conversations yet.
          </p>
        ) : (
          sorted.map(conv => (
            <ConvRow
              key={conv.id}
              conv={conv}
              isActive={activeConvId === conv.id}
              isLive={conv.id === currentConvId}
              onSelect={() => onSelect(conv.id)}
              onRename={onRename}
              onDelete={onDelete}
            />
          ))
        )}
      </div>

      {/* Live feed — always pinned at bottom */}
      <button
        onClick={() => onSelect(null)}
        className={`w-full flex items-center gap-2 px-3 py-2.5 text-left border-t border-lomy-border flex-shrink-0 transition-colors ${
          isLive
            ? "bg-lomy-yellow/10 text-lomy-yellow"
            : "text-lomy-muted hover:bg-white/5 hover:text-white"
        }`}
      >
        <Radio
          size={12}
          className={`flex-shrink-0 ${currentConvId ? "animate-pulse" : ""}`}
        />
        <div className="flex flex-col">
          <span className="text-xs font-medium">Live feed</span>
          <span className="text-[10px] opacity-60">real-time session</span>
        </div>
      </button>

    </div>
  );
}

function ConvRow({
  conv,
  isActive,
  isLive,
  onSelect,
  onRename,
  onDelete,
}: {
  conv: ConvEntry;
  isActive: boolean;
  isLive: boolean;
  onSelect: () => void;
  onRename: (id: string, title: string) => void;
  onDelete: (id: string) => void;
}) {
  const [editing, setEditing]       = useState(false);
  const [draft, setDraft]           = useState(conv.title);
  const [confirmDelete, setConfirm] = useState(false);
  const inputRef                    = useRef<HTMLInputElement>(null);
  const confirmTimer                = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (!editing) setDraft(conv.title);
  }, [conv.title, editing]);

  useEffect(() => {
    if (editing) inputRef.current?.focus();
  }, [editing]);

  useEffect(() => {
    if (confirmDelete) {
      confirmTimer.current = setTimeout(() => setConfirm(false), 3000);
    }
    return () => { if (confirmTimer.current) clearTimeout(confirmTimer.current); };
  }, [confirmDelete]);

  function commitRename() {
    const trimmed = draft.trim();
    if (trimmed && trimmed !== conv.title) onRename(conv.id, trimmed);
    else setDraft(conv.title);
    setEditing(false);
  }

  function handleDeleteClick(e: React.MouseEvent) {
    e.stopPropagation();
    if (confirmDelete) onDelete(conv.id);
    else setConfirm(true);
  }

  const msgLabel = conv.message_count === 0 ? "empty" : `${conv.message_count} msg`;

  return (
    <div
      className={`group relative flex flex-col gap-0.5 px-3 py-2.5 border-b border-lomy-border/50 transition-colors cursor-pointer ${
        isActive ? "bg-white/5 text-white" : "text-lomy-muted hover:bg-white/5 hover:text-white"
      }`}
      onClick={() => !editing && onSelect()}
    >
      {editing ? (
        <div className="flex items-center gap-1" onClick={e => e.stopPropagation()}>
          <input
            ref={inputRef}
            value={draft}
            onChange={e => setDraft(e.target.value)}
            onKeyDown={e => {
              if (e.key === "Enter")  commitRename();
              if (e.key === "Escape") { setDraft(conv.title); setEditing(false); }
            }}
            onBlur={commitRename}
            className="flex-1 bg-transparent border-b border-lomy-yellow text-xs outline-none text-white min-w-0"
          />
          <button onMouseDown={e => { e.preventDefault(); commitRename(); }} className="text-lomy-green flex-shrink-0">
            <Check size={11} />
          </button>
        </div>
      ) : (
        <div className="flex items-center gap-1">
          {/* Live recording dot on the conv itself */}
          {isLive && (
            <span className="w-1.5 h-1.5 rounded-full bg-lomy-green animate-pulse flex-shrink-0" />
          )}
          <span className="text-xs font-medium truncate flex-1 min-w-0 leading-snug">
            {conv.title}
          </span>
          <div className="flex items-center gap-0.5 flex-shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
            <button
              onClick={e => { e.stopPropagation(); setEditing(true); }}
              className="text-lomy-muted hover:text-lomy-yellow p-0.5"
              title="Rename"
            >
              <Pencil size={9} />
            </button>
            <button
              onClick={handleDeleteClick}
              className={`p-0.5 transition-colors ${
                confirmDelete ? "text-red-400 animate-pulse" : "text-lomy-muted hover:text-red-400"
              }`}
              title={confirmDelete ? "Click again to confirm" : "Delete"}
            >
              <Trash2 size={9} />
            </button>
          </div>
        </div>
      )}

      <div className="flex items-center justify-between gap-1">
        <span className="text-[10px] opacity-50">{relativeDate(conv.created_at)}</span>
        <span className={`text-[10px] ${conv.message_count === 0 ? "opacity-30 italic" : "opacity-50"}`}>
          {msgLabel}
        </span>
      </div>
    </div>
  );
}
