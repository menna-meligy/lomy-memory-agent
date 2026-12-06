"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { connectWS } from "@/lib/api";
import { getToken, clearAuth, apiMe, apiLogout, authHeaders } from "@/lib/auth";
import ChatView from "@/components/ChatView";
import RoadmapView from "@/components/RoadmapView";
import SettingsView from "@/components/SettingsView";
import NotesView from "@/components/NotesView";
import MemoryView from "@/components/MemoryView";
import GoalsView from "@/components/GoalsView";
import ConversationSidebar, { type ConvEntry } from "@/components/ConversationSidebar";

const SERVER = "http://localhost:8000";

interface LomyState {
  agent: string;
  muted: boolean;
  phase: string;
  today_conversations: number;
  prayer_streak: number;
  xp: number;
  level: number;
  continuous_mode: boolean;
  listening_requested: boolean;
  agent_online: boolean;
}

interface AgentEvent {
  kind: string;
  msg: string;
  ts: number;
}

interface Message {
  role: "user" | "lomy";
  text: string;
  timestamp: number;
}

const NAV = ["Today", "Chat", "Roadmap", "Goals", "Notes", "Memory", "Settings"] as const;
type NavItem = (typeof NAV)[number];

export default function Home() {
  const router = useRouter();
  const [authChecked, setAuthChecked]   = useState(false);
  const [currentUser, setCurrentUser]   = useState<{ email: string; full_name: string } | null>(null);

  const [state, setState]               = useState<LomyState | null>(null);
  const [messages, setMessages]         = useState<Message[]>([]);
  const [roadmap, setRoadmap]           = useState<any>(null);
  const [events, setEvents]             = useState<AgentEvent[]>([]);
  const [connected, setConnected]       = useState(false);
  const [active, setActive]             = useState<NavItem>("Chat");
  const [speakingText, setSpeakingText] = useState("");
  const [highlightUpTo, setHighlightUpTo] = useState(0);
  const [partialTranscript, setPartialTranscript] = useState("");
  const [profile, setProfile] = useState<any>(null);

  // Conversation history
  const [conversations, setConversations]   = useState<ConvEntry[]>([]);
  const [currentConvId, setCurrentConvId]   = useState<string | null>(null);
  const [activeConvId, setActiveConvId]     = useState<string | null>(null); // null = live
  const [historyMessages, setHistoryMessages] = useState<Message[]>([]);

  // Notes live updates
  const [wsNote, setWsNote] = useState<{ type: "note_new" | "note_update" | "note_deleted"; data: any } | null>(null);

  // Goals
  const [goals, setGoals] = useState<any[]>([]);

  // Auth guard
  useEffect(() => {
    const token = getToken();
    if (!token) { router.replace("/login"); return; }
    apiMe(token)
      .then(user => { setCurrentUser(user); setAuthChecked(true); })
      .catch(() => { clearAuth(); router.replace("/login"); });
  }, [router]);

  // WS connection — only runs once auth is confirmed
  useEffect(() => {
    if (!authChecked) return;
    const cleanup = connectWS(
      (data: unknown) => {
        const msg = data as { type: string; data?: any };

        if (msg.type === "connected") {
          setState(msg.data?.state ?? null);
          setRoadmap(msg.data?.roadmap ?? null);
          setEvents(msg.data?.events ?? []);
          const hist: Message[] = (msg.data?.transcript ?? []).map((m: any) => ({
            role: m.role,
            text: m.text,
            timestamp: m.timestamp,
          }));
          setMessages(hist);
          setConversations(msg.data?.conversations ?? []);
          setCurrentConvId(msg.data?.current_conv_id ?? null);
          setProfile(msg.data?.profile ?? null);
          setGoals(msg.data?.goals ?? []);
        }

        if (msg.type === "state_update") {
          setState(msg.data);
          if (msg.data?.agent !== "speaking") {
            setSpeakingText("");
            setHighlightUpTo(0);
          }
          if (msg.data?.agent !== "listening") {
            setPartialTranscript("");
          }
        }

        if (msg.type === "transcript") {
          setMessages(prev => [...prev, {
            role: msg.data.role,
            text: msg.data.text,
            timestamp: msg.data.timestamp,
          }]);
        }

        if (msg.type === "roadmap_update") setRoadmap(msg.data);

        if (msg.type === "event") {
          setEvents(prev => [...prev.slice(-99), msg.data as AgentEvent]);
        }

        if (msg.type === "tts_chunk") {
          const chunk: string = msg.data?.text ?? "";
          setSpeakingText(prev => prev + chunk);
          setHighlightUpTo(prev => prev + chunk.length);
        }

        if (msg.type === "stt_partial") {
          setPartialTranscript(msg.data?.text ?? "");
        }

        if (msg.type === "system_chip") {
          setEvents(prev => [
            ...prev.slice(-99),
            { kind: "chip", msg: msg.data?.text ?? "", ts: Date.now() / 1000 },
          ]);
        }

        // New conversation created (start of a session)
        if (msg.type === "conversation_new") {
          const entry = msg.data as ConvEntry;
          setCurrentConvId(entry.id);
          // Dedup: if handleNewChat already added it optimistically, just update the entry
          setConversations(prev =>
            prev.find(c => c.id === entry.id)
              ? prev.map(c => c.id === entry.id ? { ...c, ...entry } : c)
              : [entry, ...prev]
          );
        }

        if (msg.type === "conversation_deleted") {
          const { id } = msg.data as { id: string };
          setConversations(prev => prev.filter(c => c.id !== id));
          setActiveConvId(prev => { if (prev === id) setHistoryMessages([]); return prev === id ? null : prev; });
          setCurrentConvId(prev => prev === id ? null : prev);
        }

        if (msg.type === "profile_updated") {
          setProfile(msg.data);
        }

        // Title generated or metadata updated
        if (msg.type === "conversation_update") {
          const { id, title, updated_at, message_count } = msg.data;
          setConversations(prev =>
            prev.map(c =>
              c.id === id
                ? { ...c, title: title ?? c.title, updated_at: updated_at ?? c.updated_at, message_count: message_count ?? c.message_count }
                : c
            )
          );
        }

        if (msg.type === "note_new" || msg.type === "note_update" || msg.type === "note_deleted") {
          setWsNote({ type: msg.type as any, data: msg.data });
        }

        if (msg.type === "goals_update") {
          setGoals(msg.data);
        }
      },
      setConnected,
    );
    return cleanup;
  }, [authChecked]);

  async function handleLogout() {
    const token = getToken();
    if (token) await apiLogout(token);
    router.replace("/login");
  }

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-lomy-dark flex items-center justify-center">
        <div className="text-5xl animate-pulse">🍋</div>
      </div>
    );
  }

  // When user selects a historical conversation, fetch its messages
  async function handleSelectConv(id: string | null) {
    setActiveConvId(id);
    if (id === null) {
      setHistoryMessages([]);
      return;
    }
    try {
      const res = await fetch(`${SERVER}/conversations/${id}`);
      if (res.ok) {
        const conv = await res.json();
        setHistoryMessages(
          (conv.messages ?? []).map((m: any) => ({
            role: m.role,
            text: m.text,
            timestamp: m.timestamp,
          }))
        );
      }
    } catch {
      setHistoryMessages([]);
    }
  }

  async function handleRename(id: string, title: string) {
    // Optimistic
    setConversations(prev => prev.map(c => c.id === id ? { ...c, title } : c));
    try {
      await fetch(`${SERVER}/conversations/${id}/title`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ title }),
      });
    } catch {}
  }

  async function handleNewChat() {
    setActive("Chat");
    setHistoryMessages([]);
    setMessages([]);   // clear live stream so new conv starts empty
    try {
      const res = await fetch(`${SERVER}/conversations/new`, {
        method: "POST",
        headers: authHeaders(),
      });
      const data = await res.json();
      if (data.ok && data.conv_id) {
        const newEntry: ConvEntry = {
          id:            data.conv_id,
          title:         "New Conversation",
          created_at:    Date.now() / 1000,
          updated_at:    Date.now() / 1000,
          message_count: 0,
        };
        setCurrentConvId(data.conv_id);
        // Select the new conv so it's highlighted in the sidebar
        setActiveConvId(data.conv_id);
        setConversations(prev =>
          prev.find(c => c.id === data.conv_id) ? prev : [newEntry, ...prev]
        );
      }
    } catch {}
  }

  async function handleDeleteConv(id: string) {
    // Optimistic: remove immediately
    setConversations(prev => prev.filter(c => c.id !== id));
    if (activeConvId === id) { setActiveConvId(null); setHistoryMessages([]); }
    if (currentConvId === id) setCurrentConvId(null);
    try {
      await fetch(`${SERVER}/conversations/${id}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
    } catch {}
  }

  async function handleCompleteLevel(milestoneId: string) {
    try {
      await fetch(`${SERVER}/roadmap/milestone/${milestoneId}/complete`, { method: "POST" });
      // WS broadcast handles UI update
    } catch {}
  }

  // Show live stream when viewing Live OR when the selected conv IS the current live conv
  const isLiveView = activeConvId === null || activeConvId === currentConvId;
  const displayMessages = isLiveView ? messages : historyMessages;

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Nav sidebar */}
      <aside className="w-56 flex-shrink-0 border-r border-lomy-border bg-lomy-card flex flex-col">
        <div className="p-6 border-b border-lomy-border">
          <div className="flex items-center gap-2">
            <span className="text-2xl">🍋</span>
            <div>
              <p className="font-semibold text-sm">LOMY</p>
              <p className="text-xs text-lomy-muted">لومي</p>
            </div>
          </div>
          {state && (
            <div className="mt-3 flex items-center gap-2">
              <StateIndicator state={state.agent} />
            </div>
          )}
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {NAV.map(item => (
            <button
              key={item}
              onClick={() => setActive(item)}
              className={`w-full text-left px-3 py-2 rounded-lg text-sm transition-colors ${
                active === item
                  ? "bg-lomy-yellow/10 text-lomy-yellow font-medium"
                  : "text-lomy-muted hover:text-white hover:bg-white/5"
              }`}
            >
              {NAV_ICONS[item]} {item}
            </button>
          ))}
        </nav>

        <div className="p-4 border-t border-lomy-border space-y-2">
          {state && (
            <div className="text-xs text-lomy-muted">
              <div className="flex justify-between">
                <span>Level {state.level}</span>
                <span>{state.xp} XP</span>
              </div>
              <div className="mt-1 h-1 rounded-full bg-lomy-border overflow-hidden">
                <div
                  className="h-full rounded-full bg-lomy-yellow/60"
                  style={{ width: `${Math.min(100, (state.xp / 500) * 100)}%` }}
                />
              </div>
            </div>
          )}
          <div className={`flex items-center gap-2 text-xs ${connected ? "text-lomy-green" : "text-red-400"}`}>
            <div className={`w-1.5 h-1.5 rounded-full ${connected ? "bg-lomy-green animate-pulse" : "bg-red-400"}`} />
            {connected ? "Connected" : "Server offline"}
          </div>
          {currentUser && (
            <div className="flex items-center justify-between">
              <span className="text-xs text-lomy-muted truncate max-w-[100px]">{currentUser.email}</span>
              <button
                onClick={handleLogout}
                className="text-xs text-zinc-500 hover:text-red-400 transition-colors ml-1"
                title="Sign out"
              >
                ↩
              </button>
            </div>
          )}
        </div>
      </aside>

      {/* Main content */}
      <main className={`flex-1 ${active === "Chat" ? "overflow-hidden flex" : "overflow-auto p-8"}`}>
        {active === "Today" && <TodayView state={state} profile={profile} messages={messages} roadmap={roadmap} onNav={setActive} onComplete={handleCompleteLevel} />}

        {active === "Chat" && (
          <>
            <ConversationSidebar
              conversations={conversations}
              activeConvId={activeConvId}
              currentConvId={currentConvId}
              onSelect={handleSelectConv}
              onRename={handleRename}
              onNewChat={handleNewChat}
              onDelete={handleDeleteConv}
            />
            <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
              <ChatView
                agentState={state?.agent ?? "idle"}
                agentOnline={state?.agent_online ?? false}
                continuousMode={state?.continuous_mode ?? false}
                messages={displayMessages}
                events={events}
                speakingText={speakingText}
                highlightUpTo={highlightUpTo}
                partialTranscript={partialTranscript}
                readonly={!isLiveView}
                convTitle={!isLiveView ? (conversations.find(c => c.id === activeConvId)?.title) : undefined}
              />
            </div>
          </>
        )}

        {active === "Roadmap" && <RoadmapView roadmap={roadmap} />}
        {active === "Goals" && <GoalsView goals={goals} onGoalsChange={setGoals} />}
        {active === "Notes" && <NotesView wsNote={wsNote} />}
        {active === "Memory" && <MemoryView />}
        {active === "Settings" && <SettingsView />}
        {active !== "Today" && active !== "Chat" && active !== "Roadmap" && active !== "Goals" && active !== "Notes" && active !== "Memory" && active !== "Settings" && (
          <ComingSoon name={active} />
        )}
      </main>
    </div>
  );
}

const NAV_ICONS: Record<NavItem, string> = {
  Today:    "🏠",
  Chat:     "💬",
  Roadmap:  "🗺️",
  Goals:    "🎯",
  Notes:    "📝",
  Memory:   "🧠",
  Settings: "⚙️",
};

function StateIndicator({ state }: { state: string }) {
  const colors: Record<string, string> = {
    idle:      "text-lomy-muted",
    listening: "text-lomy-yellow",
    thinking:  "text-blue-400",
    speaking:  "text-lomy-green",
  };
  const dots: Record<string, string> = {
    idle:      "bg-lomy-muted",
    listening: "bg-lomy-yellow animate-pulse",
    thinking:  "bg-blue-400 animate-pulse",
    speaking:  "bg-lomy-green animate-bounce",
  };
  return (
    <div className={`flex items-center gap-1.5 text-xs ${colors[state] ?? "text-lomy-muted"}`}>
      <div className={`w-1.5 h-1.5 rounded-full ${dots[state] ?? "bg-lomy-muted"}`} />
      <span className="capitalize">{state}</span>
    </div>
  );
}

function TodayView({
  state,
  profile,
  messages,
  roadmap,
  onNav,
  onComplete,
}: {
  state: LomyState | null;
  profile: any;
  messages: Message[];
  roadmap: any;
  onNav: (n: NavItem) => void;
  onComplete: (milestoneId: string) => void;
}) {
  return (
    <div className="max-w-3xl space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-semibold">Good day, {profile?.name ?? "there"} ✨</h1>
        <p className="text-lomy-muted text-sm mt-1">Phase {state?.phase ?? "loading"}</p>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <StatCard label="Agent" value={state?.agent ?? "—"} icon="🎙️" />
        <StatCard label="Level" value={state ? `Level ${state.level}` : "—"} icon="⭐" />
        <StatCard label="XP" value={state ? `${state.xp} XP` : "—"} icon="🏆" />
        <StatCard label="Prayer streak" value={state ? `${state.prayer_streak} days` : "—"} icon="🕌" />
      </div>

      {/* Active milestones from roadmap */}
      {roadmap?.goals?.some((g: any) => g.levels?.some((l: any) => l.status === "current")) && (
        <div className="space-y-2">
          <h2 className="text-sm font-medium text-lomy-muted uppercase tracking-wider">Up next</h2>
          {roadmap.goals.map((goal: any) => {
            const current = goal.levels?.find((l: any) => l.status === "current");
            if (!current) return null;
            return (
              <div key={goal.id} className="lomy-card p-4 flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <span className="text-xl">{goal.emoji}</span>
                  <div>
                    <p className="text-xs text-lomy-muted">{goal.name}</p>
                    <p className="text-sm font-medium">{current.name}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-lomy-yellow">+{current.xp} XP</span>
                  <button
                    onClick={() => onComplete(current.id)}
                    className="text-xs px-3 py-1 rounded-lg bg-lomy-green/20 text-lomy-green hover:bg-lomy-green/30 transition-colors"
                  >
                    Done
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {messages.length > 0 && (
        <div className="lomy-card p-5">
          <div className="flex justify-between items-center mb-3">
            <h2 className="text-sm font-medium text-lomy-muted uppercase tracking-wider">Recent conversation</h2>
            <button onClick={() => onNav("Chat")} className="text-xs text-lomy-yellow hover:underline">
              See all →
            </button>
          </div>
          <div className="space-y-2">
            {messages.slice(-3).map((m, i) => (
              <div key={i} className={`text-sm ${m.role === "user" ? "text-white" : "text-lomy-muted"}`}>
                <span className="font-medium">{m.role === "user" ? "You" : "LOMY"}:</span>{" "}
                <span>{m.text.slice(0, 120)}{m.text.length > 120 ? "…" : ""}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {messages.length === 0 && (
        <div className="lomy-card p-6 text-center">
          <p className="text-lomy-muted text-sm">
            No conversations yet. Say <span className="text-lomy-yellow">"Lomy"</span> to start.
          </p>
        </div>
      )}
    </div>
  );
}

function StatCard({ label, value, icon }: { label: string; value: string; icon: string }) {
  return (
    <div className="lomy-card p-4 flex items-center gap-3">
      <span className="text-xl">{icon}</span>
      <div>
        <p className="text-xs text-lomy-muted">{label}</p>
        <p className="font-medium text-sm capitalize">{value}</p>
      </div>
    </div>
  );
}

function ComingSoon({ name }: { name: string }) {
  return (
    <div className="flex flex-col items-center justify-center h-64 text-center animate-fade-in">
      <p className="text-4xl mb-4">🔒</p>
      <h2 className="text-lg font-medium">{name}</h2>
      <p className="text-lomy-muted text-sm mt-2">Coming in a later phase.</p>
    </div>
  );
}
