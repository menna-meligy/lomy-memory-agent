"use client";

import { useEffect, useRef, useState } from "react";
import {
  MicOff,
  Settings,
  ShieldCheck,
  Mic,
  ArrowRight,
} from "lucide-react";

interface Message {
  role: "user" | "lomy";
  text: string;
  timestamp: number;
}

interface AgentEvent {
  kind: string;
  msg: string;
  ts: number;
}

interface ChatViewProps {
  agentState: string;
  agentOnline: boolean;
  continuousMode: boolean;
  messages: Message[];
  events: AgentEvent[];
  speakingText?: string;
  highlightUpTo?: number;
  partialTranscript?: string;
  readonly?: boolean;
  convTitle?: string;
}

const SERVER = "http://localhost:8000";

const KIND_COLORS: Record<string, string> = {
  wake:      "text-lomy-yellow",
  stt:       "text-blue-400",
  llm:       "text-purple-400",
  tts:       "text-lomy-green",
  interrupt: "text-red-400",
  state:     "text-lomy-muted",
};

const STATE_LABELS: Record<string, string> = {
  idle:      "Lomy is here",
  listening: "Lomy is listening…",
  thinking:  "Lomy is thinking…",
  speaking:  "Lomy is speaking…",
};

const STATE_DOT: Record<string, string> = {
  idle:      "bg-lomy-green",
  listening: "bg-lomy-yellow animate-pulse",
  thinking:  "bg-purple-400 animate-pulse",
  speaking:  "bg-lomy-green animate-bounce",
};

export default function ChatView({
  agentState,
  agentOnline,
  continuousMode,
  messages,
  events,
  speakingText = "",
  highlightUpTo = 0,
  partialTranscript = "",
  readonly = false,
  convTitle,
}: ChatViewProps) {
  const bottomRef      = useRef<HTMLDivElement>(null);
  const eventsRef      = useRef<HTMLDivElement>(null);
  const [starting, setStarting]         = useState(false);
  const [showLog, setShowLog]           = useState(false);
  const [composerText, setComposerText] = useState("");

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, agentState]);

  useEffect(() => {
    if (eventsRef.current) {
      eventsRef.current.scrollTop = eventsRef.current.scrollHeight;
    }
  }, [events]);

  async function startChat() {
    setStarting(true);
    try { await fetch(`${SERVER}/chat/start`, { method: "POST" }); } catch {}
    setStarting(false);
  }

  async function stopChat() {
    try { await fetch(`${SERVER}/chat/stop`, { method: "POST" }); } catch {}
  }

  async function handleComposerSubmit() {
    if (!composerText.trim()) return;
    try {
      await fetch(`${SERVER}/chat/text`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: composerText.trim() }),
      });
    } catch {}
    setComposerText("");
  }

  async function handleLoop() {
    try { await fetch(`${SERVER}/chat/loop`, { method: "POST" }); } catch {}
  }

  const isActive = continuousMode || ["listening", "thinking", "speaking"].includes(agentState);

  const chipEvents = events.filter(e => e.kind === "chip");
  type MsgItem  = { kind: "msg";  msg: Message; idx: number };
  type ChipItem = { kind: "chip"; text: string; ts: number };
  type ChatItem = MsgItem | ChipItem;

  const chatItems: ChatItem[] = [
    ...messages.map((msg, idx): MsgItem => ({ kind: "msg", msg, idx })),
    ...chipEvents.map((e): ChipItem => ({ kind: "chip", text: e.msg, ts: e.ts })),
  ].sort((a, b) => {
    const ta = a.kind === "msg" ? a.msg.timestamp : a.ts;
    const tb = b.kind === "msg" ? b.msg.timestamp : b.ts;
    return ta - tb;
  });

  const logEvents = events.filter(e => e.kind !== "chip");

  return (
    <div className="flex-1 min-h-0 flex flex-col">

      {/* ── Header ── */}
      <div className="flex-shrink-0 flex items-center justify-between px-4 py-3 border-b border-lomy-border">
        <div className="flex items-center gap-2 min-w-0">
          {readonly && convTitle ? (
            <span className="text-sm font-medium truncate">{convTitle}</span>
          ) : (
            <>
              <div className={`w-2 h-2 rounded-full flex-shrink-0 ${STATE_DOT[agentState] ?? "bg-lomy-green"}`} />
              <span className="text-sm font-medium">
                {agentOnline ? (STATE_LABELS[agentState] ?? "Lomy is here") : "Lomy is offline"}
              </span>
            </>
          )}
        </div>

        <div className="flex items-center gap-2">
          <div className="px-2.5 py-0.5 rounded-full border border-lomy-border bg-lomy-card text-xs text-lomy-muted">
            Mixed ع/EN
          </div>

          {/* Record / stop button */}
          <button
            onClick={isActive ? stopChat : startChat}
            disabled={!agentOnline || starting}
            title={isActive ? "Stop listening" : "Start talking"}
            className={`w-8 h-8 rounded-full flex items-center justify-center transition-all disabled:opacity-50 ${
              isActive
                ? "bg-red-500/20 text-red-400 ring-1 ring-red-500/40 animate-pulse"
                : "bg-lomy-yellow/10 text-lomy-yellow hover:bg-lomy-yellow/20"
            }`}
          >
            {isActive ? <MicOff size={15} /> : <Mic size={15} />}
          </button>

          {/* Settings */}
          <button
            title="Settings"
            className="w-8 h-8 rounded-full flex items-center justify-center text-lomy-muted hover:text-white hover:bg-white/5 transition-colors"
          >
            <Settings size={15} />
          </button>
        </div>
      </div>

      {/* ── Message list ── */}
      <div className="flex-1 overflow-y-auto min-h-0 px-4 py-4 space-y-3">
        {messages.length === 0 && !isActive && (
          <div className="flex flex-col items-center justify-center h-48 text-center">
            <span className="text-5xl mb-3">🍋</span>
            <p className="text-lomy-muted text-sm">
              {agentOnline ? "Press the mic and speak." : "Start the voice agent first."}
            </p>
          </div>
        )}

        {chatItems.map((item) => {
          if (item.kind === "chip") {
            return <SystemChip key={`chip-${item.ts}`} text={item.text} />;
          }
          const { msg, idx } = item;
          return (
            <MessageBubble
              key={idx}
              msg={msg}
              prev={messages[idx - 1]}
            />
          );
        })}

        {!readonly && agentState === "listening" && (
          <div className="flex justify-end">
            <div className="max-w-sm space-y-1">
              <div className="flex items-center gap-2 px-4 py-2.5 rounded-2xl rounded-br-sm border-dashed border border-purple-500/40 text-sm">
                <WaveIndicator />
                <span className="text-lomy-muted">{partialTranscript || "…"}</span>
              </div>
              <div className="text-[10px] text-lomy-muted text-right">listening · ع/EN</div>
            </div>
          </div>
        )}

        {!readonly && agentState === "thinking" && (
          <div className="flex items-end gap-3">
            <Avatar />
            <div className="bg-lomy-card border border-lomy-border rounded-2xl rounded-bl-sm px-4 py-3 flex items-center gap-1.5">
              <span className="text-sm text-lomy-muted">Lomy is checking</span>
              <span className="flex items-center gap-0.5">
                {[0, 1, 2].map(i => (
                  <span
                    key={i}
                    className="inline-block w-1 h-1 rounded-full bg-lomy-muted animate-pulse"
                    style={{ animationDelay: `${i * 0.15}s` }}
                  />
                ))}
              </span>
            </div>
          </div>
        )}

        {!readonly && agentState === "speaking" && speakingText && (
          <SpeakingBubble speakingText={speakingText} highlightUpTo={highlightUpTo} />
        )}

        <div ref={bottomRef} />
      </div>

      {/* ── Readonly banner ── */}
      {readonly && (
        <div className="flex-shrink-0 flex items-center justify-center py-2 border-t border-lomy-border bg-lomy-card/50">
          <span className="text-[11px] text-lomy-muted">
            Viewing past conversation — click <span className="text-lomy-yellow">Live</span> to return
          </span>
        </div>
      )}

      {/* ── Under the hood ── */}
      <div className="flex-shrink-0 border-t border-lomy-border px-4 pt-2">
        <button
          onClick={() => setShowLog(v => !v)}
          className="flex items-center gap-2 text-xs text-lomy-muted hover:text-white transition-colors mb-2"
        >
          <span>{showLog ? "▾" : "▸"}</span>
          Under the hood
        </button>

        {showLog && (
          <div
            ref={eventsRef}
            className="h-24 overflow-y-auto font-mono text-xs space-y-0.5 bg-black/30 rounded-xl p-3 border border-lomy-border mb-2"
          >
            {logEvents.length === 0 && (
              <span className="text-lomy-muted">No events yet — start talking.</span>
            )}
            {logEvents.map((e, i) => (
              <div key={i} className="flex gap-2">
                <span className="text-lomy-muted flex-shrink-0">
                  {new Date(e.ts * 1000).toLocaleTimeString([], {
                    hour: "2-digit",
                    minute: "2-digit",
                    second: "2-digit",
                  })}
                </span>
                <span className={`flex-shrink-0 ${KIND_COLORS[e.kind] ?? "text-lomy-muted"}`}>
                  [{e.kind}]
                </span>
                <span className="text-white/80 break-all">{e.msg}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ── Composer ── */}
      {!readonly && (
        <div className="flex-shrink-0 px-4 py-3">
          <div
            className={`flex items-center gap-2 px-4 py-2.5 rounded-2xl border border-lomy-border bg-lomy-card ${
              !agentOnline ? "opacity-60" : ""
            }`}
          >
            <input
              type="text"
              value={composerText}
              onChange={e => setComposerText(e.target.value)}
              onKeyDown={e => { if (e.key === "Enter") handleComposerSubmit(); }}
              placeholder="Type to Lomy…"
              disabled={!agentOnline}
              className="flex-1 bg-transparent text-sm outline-none placeholder:text-lomy-muted disabled:cursor-not-allowed"
            />
            <button
              onClick={handleComposerSubmit}
              disabled={!agentOnline || !composerText.trim()}
              className="p-1 rounded-lg text-lomy-muted hover:text-lomy-yellow disabled:opacity-40 transition-colors"
            >
              <ArrowRight size={15} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Sub-components ─────────────────────────────────────────────────────

function SpeakingBubble({ speakingText, highlightUpTo }: { speakingText: string; highlightUpTo: number }) {
  const spoken  = speakingText.slice(0, highlightUpTo);
  const pending = speakingText.slice(highlightUpTo);
  return (
    <div className="flex items-end gap-3">
      <Avatar />
      <div className="max-w-sm space-y-1">
        <div className="bg-lomy-card border border-lomy-border rounded-2xl rounded-bl-sm px-4 py-2.5 text-sm leading-relaxed">
          {spoken && <span className="bg-lomy-yellow/30 rounded px-0.5">{spoken}</span>}
          <span>{pending}</span>
        </div>
        <div className="text-[10px] text-lomy-muted">speaking · ع</div>
      </div>
    </div>
  );
}

function SystemChip({ text }: { text: string }) {
  return (
    <div className="flex justify-center py-1">
      <div className="bg-lomy-yellow/10 border border-lomy-yellow/20 text-lomy-yellow text-xs rounded-full px-3 py-1">
        ⚡ {text}
      </div>
    </div>
  );
}

function MessageBubble({ msg, prev }: { msg: Message; prev?: Message }) {
  const isUser   = msg.role === "user";
  const showTime = !prev || msg.timestamp - prev.timestamp > 60;
  const time     = new Date(msg.timestamp * 1000).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <div className="space-y-1">
      {showTime && (
        <p className="text-center text-xs text-lomy-muted py-1">{time}</p>
      )}

      {isUser ? (
        <div className="flex justify-end">
          <div className="max-w-sm space-y-1">
            <div className="px-4 py-2.5 rounded-2xl rounded-br-sm text-sm leading-relaxed bg-purple-500/10 border border-purple-500/20">
              {msg.text}
            </div>
            <div className="flex items-center gap-1 justify-end text-[10px] text-lomy-muted">
              <ShieldCheck size={10} className="text-purple-400" />
              <span>verified · {time} · ع/EN</span>
            </div>
          </div>
        </div>
      ) : (
        <div className="flex items-end gap-3">
          <Avatar />
          <div className="max-w-sm bg-lomy-card border border-lomy-border rounded-2xl rounded-bl-sm px-4 py-2.5 text-sm leading-relaxed">
            {msg.text}
          </div>
        </div>
      )}
    </div>
  );
}

function Avatar() {
  return (
    <div className="w-7 h-7 rounded-full bg-lomy-yellow/20 flex items-center justify-center text-sm flex-shrink-0 mb-0.5">
      🍋
    </div>
  );
}

function WaveIndicator() {
  return (
    <div className="flex gap-0.5 items-center h-4 flex-shrink-0">
      {[0, 1, 2, 3, 4].map(i => (
        <div
          key={i}
          className="w-0.5 rounded-full bg-lomy-yellow animate-pulse"
          style={{ height: `${6 + (i % 3) * 4}px`, animationDelay: `${i * 0.08}s` }}
        />
      ))}
    </div>
  );
}
