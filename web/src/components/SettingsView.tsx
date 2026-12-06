"use client";

import { useEffect, useState } from "react";
import { authHeaders } from "@/lib/auth";

const SERVER = "http://localhost:8000";

interface Profile {
  name: string;
  nickname: string;
  language: string;
  city: string;
  timezone: string;
  interests: string[];
  assistant_name: string;
  identity_statement: string;
  wake_words: string[];
  tts_rate: number;
  elevenlabs_voice_id: string;
  tone: string;
  relationship: string;
  pushback_level: string;
  humor: string;
  custom_prompt_block: string;
  custom_rules: string[];
}

const DEFAULT: Profile = {
  name: "",
  nickname: "",
  language: "bilingual",
  city: "",
  timezone: "UTC",
  interests: [],
  assistant_name: "Lomy",
  identity_statement: "",
  wake_words: [],
  tts_rate: 185,
  elevenlabs_voice_id: "",
  tone: "friend",
  relationship: "friend",
  pushback_level: "medium",
  humor: "on",
  custom_prompt_block: "",
  custom_rules: [],
};

export default function SettingsView() {
  const [profile, setProfile] = useState<Profile>(DEFAULT);
  const [saved, setSaved] = useState(false);
  const [loading, setLoading] = useState(true);
  const [interestsRaw, setInterestsRaw] = useState("");
  const [customRulesRaw, setCustomRulesRaw] = useState("");
  const [wakeWordsRaw, setWakeWordsRaw] = useState("");

  useEffect(() => {
    fetch(`${SERVER}/profile`, { headers: authHeaders() })
      .then((r) => r.json())
      .then((p: Profile) => {
        setProfile(p);
        setInterestsRaw((p.interests || []).join(", "));
        setCustomRulesRaw((p.custom_rules || []).join("\n"));
        setWakeWordsRaw((p.wake_words || []).join(", "));
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, []);

  function set<K extends keyof Profile>(key: K, value: Profile[K]) {
    setProfile((prev) => ({ ...prev, [key]: value }));
    setSaved(false);
  }

  async function save() {
    const payload: Profile = {
      ...profile,
      interests: interestsRaw
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      custom_rules: customRulesRaw
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean),
      wake_words: wakeWordsRaw
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    };
    await fetch(`${SERVER}/profile`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(payload),
    });
    setSaved(true);
    setTimeout(() => setSaved(false), 2500);
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64 text-zinc-500 text-sm">
        loading profile…
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto px-4 py-8 space-y-8">
      <h1 className="text-xl font-semibold text-white">Settings</h1>

      <Section title="Identity">
        <Row label="Your name">
          <Input value={profile.name} onChange={(v) => set("name", v)} placeholder="Alex" />
        </Row>
        <Row label="Nickname (how Lomy calls you)">
          <Input value={profile.nickname} onChange={(v) => set("nickname", v)} placeholder="يا منة" />
        </Row>
        <Row label="Assistant name">
          <Input value={profile.assistant_name} onChange={(v) => set("assistant_name", v)} placeholder="لومي" />
        </Row>
        <Row label="Identity statement">
          <Input
            value={profile.identity_statement}
            onChange={(v) => set("identity_statement", v)}
            placeholder="your best friend in a journey where you turn all your dreams into reality"
          />
        </Row>
        <Row label="Wake words (comma-separated)">
          <Input
            value={wakeWordsRaw}
            onChange={setWakeWordsRaw}
            placeholder="لومي, lomy, loomy"
          />
        </Row>
        <Row label="City">
          <Input value={profile.city} onChange={(v) => set("city", v)} placeholder="Paris" />
        </Row>
        <Row label="Timezone">
          <Input value={profile.timezone} onChange={(v) => set("timezone", v)} placeholder="Europe/Paris" />
        </Row>
        <Row label="Interests (comma-separated)">
          <Input
            value={interestsRaw}
            onChange={setInterestsRaw}
            placeholder="product design, coding, music"
          />
        </Row>
      </Section>

      <Section title="Language">
        <Row label="Language mode">
          <Select
            value={profile.language}
            onChange={(v) => set("language", v)}
            options={[
              { value: "bilingual", label: "Bilingual (Arabic + English)" },
              { value: "arabic", label: "Arabic only" },
              { value: "english", label: "English only" },
            ]}
          />
        </Row>
      </Section>

      <Section title="Personality">
        <Row label="Tone">
          <Select
            value={profile.tone}
            onChange={(v) => set("tone", v)}
            options={[
              { value: "friend", label: "صاحب/ة مقرب/ة — warm friend" },
              { value: "mentor", label: "Mentor — wise, honest" },
              { value: "direct", label: "Direct — blunt, no filler" },
              { value: "funny", label: "Funny — playful, witty" },
              { value: "serious", label: "Serious — calm, focused" },
            ]}
          />
        </Row>
        <Row label="Relationship style">
          <Select
            value={profile.relationship}
            onChange={(v) => set("relationship", v)}
            options={[
              { value: "friend", label: "Friend" },
              { value: "coach", label: "Coach — action-focused" },
              { value: "accountability_partner", label: "Accountability partner" },
            ]}
          />
        </Row>
        <Row label="Push-back level">
          <Select
            value={profile.pushback_level}
            onChange={(v) => set("pushback_level", v)}
            options={[
              { value: "low", label: "Low — mostly goes with you" },
              { value: "medium", label: "Medium — pushes back when needed" },
              { value: "high", label: "High — challenges you directly" },
            ]}
          />
        </Row>
        <Row label="Humor">
          <Select
            value={profile.humor}
            onChange={(v) => set("humor", v)}
            options={[
              { value: "on", label: "On — always there when it fits" },
              { value: "subtle", label: "Subtle — dry, understated" },
              { value: "off", label: "Off — keep it serious" },
            ]}
          />
        </Row>
      </Section>

      <Section title="Voice">
        <Row label="TTS speed (words/min)">
          <div className="flex items-center gap-3">
            <input
              type="range"
              min={120}
              max={280}
              step={5}
              value={profile.tts_rate}
              onChange={(e) => set("tts_rate", Number(e.target.value))}
              className="flex-1 accent-lomy-yellow"
            />
            <span className="text-zinc-300 text-sm w-8 text-right">{profile.tts_rate}</span>
          </div>
        </Row>
        <Row label="ElevenLabs voice ID (optional)">
          <Input
            value={profile.elevenlabs_voice_id}
            onChange={(v) => set("elevenlabs_voice_id", v)}
            placeholder="leave empty for macOS say"
          />
        </Row>
      </Section>

      <Section title="Advanced">
        <Row label="Custom system prompt block">
          <textarea
            value={profile.custom_prompt_block}
            onChange={(e) => set("custom_prompt_block", e.target.value)}
            placeholder="Any extra instructions Lomy should follow..."
            rows={4}
            className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm text-white placeholder-zinc-500 focus:outline-none focus:border-lomy-yellow resize-none"
          />
        </Row>
        <Row label="Extra rules (one per line)">
          <textarea
            value={customRulesRaw}
            onChange={(e) => setCustomRulesRaw(e.target.value)}
            placeholder={"always remind me to drink water\nnever discuss politics"}
            rows={3}
            className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm text-white placeholder-zinc-500 focus:outline-none focus:border-lomy-yellow resize-none"
          />
        </Row>
      </Section>

      <div className="flex items-center gap-4 pt-2">
        <button
          onClick={save}
          className="px-5 py-2 bg-lomy-yellow text-black text-sm font-semibold rounded-lg hover:opacity-90 transition-opacity"
        >
          Save & apply
        </button>
        {saved && (
          <span className="text-green-400 text-sm">Saved — Lomy will reload on next turn.</span>
        )}
      </div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-4">
      <h2 className="text-xs font-semibold uppercase tracking-widest text-zinc-500">{title}</h2>
      <div className="space-y-3">{children}</div>
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[180px_1fr] items-start gap-3">
      <span className="text-sm text-zinc-400 pt-2">{label}</span>
      <div>{children}</div>
    </div>
  );
}

function Input({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
}) {
  return (
    <input
      type="text"
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm text-white placeholder-zinc-500 focus:outline-none focus:border-lomy-yellow"
    />
  );
}

function Select({
  value,
  onChange,
  options,
}: {
  value: string;
  onChange: (v: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-lomy-yellow"
    >
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}
