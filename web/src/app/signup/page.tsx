"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { apiSignup } from "@/lib/auth";

// ── Preset data ───────────────────────────────────────────────────────

const INTEREST_PRESETS = [
  "Coding","Design","Music","Writing","Reading","Art","Photography",
  "Fitness","Running","Travel","Cooking","Finance","Business",
  "Startups","Marketing","Science","Philosophy","History","Gaming",
  "Movies","Languages","Islam","Meditation","Productivity","Anime",
];

const TIMEZONES = [
  "Africa/Cairo","America/New_York","America/Los_Angeles","America/Chicago",
  "America/Toronto","Europe/London","Europe/Paris","Europe/Berlin",
  "Asia/Dubai","Asia/Riyadh","Asia/Kolkata","Asia/Tokyo","Asia/Singapore",
  "Australia/Sydney","Pacific/Auckland","UTC",
];

const TONE_OPTIONS = [
  { value:"friend",  emoji:"😊", label:"Friend",  desc:"Warm, casual, genuinely invested" },
  { value:"mentor",  emoji:"🎓", label:"Mentor",  desc:"Wise, direct, honest guidance" },
  { value:"direct",  emoji:"⚡", label:"Direct",  desc:"Blunt, no filler, straight to it" },
  { value:"funny",   emoji:"😄", label:"Funny",   desc:"Playful, witty, real jokes" },
  { value:"serious", emoji:"🧘", label:"Serious", desc:"Calm, focused, minimal jokes" },
];

const REL_OPTIONS = [
  { value:"friend",                 emoji:"🤝", label:"Best friend",    desc:"Present, not prescriptive" },
  { value:"coach",                  emoji:"🏋️", label:"Coach",          desc:"Action-focused, helps you ship" },
  { value:"accountability_partner", emoji:"📋", label:"Accountability", desc:"Tracks goals, calls patterns" },
];

const PUSHBACK_OPTIONS = [
  { value:"low",    emoji:"🤝", label:"Low",    desc:"Mostly goes with you" },
  { value:"medium", emoji:"⚖️", label:"Medium", desc:"Pushes back when needed" },
  { value:"high",   emoji:"🔥", label:"High",   desc:"Challenges you directly" },
];

const HUMOR_OPTIONS = [
  { value:"on",     emoji:"😂", label:"On",     desc:"Always there when it fits" },
  { value:"subtle", emoji:"😏", label:"Subtle", desc:"Dry, understated only" },
  { value:"off",    emoji:"😑", label:"Off",    desc:"Keep it serious" },
];

// ── Password strength ─────────────────────────────────────────────────

function passwordStrength(pw: string): { score: number; label: string; color: string } {
  if (pw.length === 0) return { score: 0, label: "", color: "" };
  if (pw.length < 6)   return { score: 1, label: "Too short", color: "bg-red-500" };
  let s = 0;
  if (pw.length >= 8) s++;
  if (/[A-Z]/.test(pw)) s++;
  if (/[0-9]/.test(pw)) s++;
  if (/[^A-Za-z0-9]/.test(pw)) s++;
  if (s <= 1) return { score: 1, label: "Weak", color: "bg-red-400" };
  if (s === 2) return { score: 2, label: "Fair", color: "bg-yellow-400" };
  if (s === 3) return { score: 3, label: "Good", color: "bg-green-400" };
  return { score: 4, label: "Strong", color: "bg-lomy-yellow" };
}

// ── Sub-components ────────────────────────────────────────────────────

function ProgressDots({ step, total }: { step: number; total: number }) {
  return (
    <div className="flex items-center gap-2 justify-center mb-8">
      {Array.from({ length: total }, (_, i) => (
        <div
          key={i}
          className={`rounded-full transition-all duration-300 ${
            i + 1 === step
              ? "w-6 h-2 bg-lomy-yellow"
              : i + 1 < step
              ? "w-2 h-2 bg-lomy-yellow/50"
              : "w-2 h-2 bg-zinc-700"
          }`}
        />
      ))}
    </div>
  );
}

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <div className="flex justify-between items-baseline">
        <label className="text-xs font-medium text-zinc-400">{label}</label>
        {hint && <span className="text-xs text-zinc-600">{hint}</span>}
      </div>
      {children}
    </div>
  );
}

function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={`w-full bg-lomy-card border border-lomy-border rounded-xl px-4 py-3 text-sm text-white placeholder-zinc-600 focus:outline-none focus:border-lomy-yellow transition-colors ${props.className ?? ""}`}
    />
  );
}

function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      {...props}
      className={`w-full bg-lomy-card border border-lomy-border rounded-xl px-4 py-3 text-sm text-white placeholder-zinc-600 focus:outline-none focus:border-lomy-yellow transition-colors resize-none ${props.className ?? ""}`}
    />
  );
}

function CardSelect<T extends string>({
  options,
  value,
  onChange,
  cols = 3,
}: {
  options: { value: T; emoji: string; label: string; desc: string }[];
  value: T;
  onChange: (v: T) => void;
  cols?: number;
}) {
  return (
    <div className={`grid gap-2 grid-cols-${cols}`}>
      {options.map(o => (
        <button
          key={o.value}
          type="button"
          onClick={() => onChange(o.value)}
          className={`p-3 rounded-xl border text-left transition-all ${
            value === o.value
              ? "border-lomy-yellow bg-lomy-yellow/10"
              : "border-lomy-border bg-lomy-card hover:border-zinc-600"
          }`}
        >
          <div className="text-xl mb-1">{o.emoji}</div>
          <div className="text-xs font-semibold text-white">{o.label}</div>
          <div className="text-xs text-zinc-500 leading-tight mt-0.5">{o.desc}</div>
        </button>
      ))}
    </div>
  );
}

function TagInput({
  value,
  onChange,
  presets,
  placeholder,
}: {
  value: string[];
  onChange: (v: string[]) => void;
  presets: string[];
  placeholder?: string;
}) {
  const [input, setInput] = useState("");

  function add(tag: string) {
    const t = tag.trim();
    if (t && !value.includes(t)) onChange([...value, t]);
  }

  function remove(tag: string) {
    onChange(value.filter(t => t !== tag));
  }

  function handleKey(e: React.KeyboardEvent<HTMLInputElement>) {
    if ((e.key === "Enter" || e.key === ",") && input.trim()) {
      e.preventDefault();
      add(input);
      setInput("");
    }
    if (e.key === "Backspace" && !input && value.length) {
      remove(value[value.length - 1]);
    }
  }

  return (
    <div className="space-y-3">
      {/* Preset chips */}
      <div className="flex flex-wrap gap-1.5">
        {presets.map(p => (
          <button
            key={p}
            type="button"
            onClick={() => value.includes(p) ? remove(p) : add(p)}
            className={`px-2.5 py-1 rounded-full text-xs font-medium transition-all ${
              value.includes(p)
                ? "bg-lomy-yellow text-black"
                : "bg-zinc-800 text-zinc-400 hover:bg-zinc-700 hover:text-white"
            }`}
          >
            {p}
          </button>
        ))}
      </div>
      {/* Selected + custom input */}
      <div className="flex flex-wrap gap-1.5 min-h-[40px] bg-lomy-card border border-lomy-border rounded-xl px-3 py-2 focus-within:border-lomy-yellow transition-colors">
        {value.filter(t => !presets.includes(t)).map(t => (
          <span key={t} className="inline-flex items-center gap-1 bg-lomy-yellow/20 text-lomy-yellow text-xs px-2 py-0.5 rounded-full">
            {t}
            <button type="button" onClick={() => remove(t)} className="hover:text-white">×</button>
          </span>
        ))}
        <input
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={handleKey}
          placeholder={value.length === 0 ? (placeholder ?? "Type + Enter to add…") : ""}
          className="flex-1 min-w-[120px] bg-transparent text-sm text-white placeholder-zinc-600 focus:outline-none"
        />
      </div>
    </div>
  );
}

// ── Main component ────────────────────────────────────────────────────

const TOTAL_STEPS = 5;

type FormState = {
  // Step 1
  full_name: string;
  email: string;
  password: string;
  confirm: string;
  // Step 2
  assistant_name: string;
  identity_statement: string;
  wake_words: string;
  // Step 3
  name: string;
  nickname: string;
  language: "bilingual" | "arabic" | "english";
  language_detail: string;
  city: string;
  timezone: string;
  interests: string[];
  // Step 4
  tone: string;
  relationship: string;
  pushback_level: string;
  humor: string;
  // Step 5
  tts_rate: number;
  elevenlabs_voice_id: string;
  custom_prompt_block: string;
  custom_rules: string;
};

const INITIAL: FormState = {
  full_name: "", email: "", password: "", confirm: "",
  assistant_name: "", identity_statement: "", wake_words: "",
  name: "", nickname: "", language: "bilingual", language_detail: "",
  city: "", timezone: "", interests: [],
  tone: "friend", relationship: "friend", pushback_level: "medium", humor: "on",
  tts_rate: 185, elevenlabs_voice_id: "", custom_prompt_block: "", custom_rules: "",
};

export default function SignupPage() {
  const router = useRouter();
  const [step, setStep] = useState(1);
  const [form, setForm] = useState<FormState>(INITIAL);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState<{ emailSent: boolean; devLink?: string } | null>(null);

  function set<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm(f => ({ ...f, [key]: value }));
    setError("");
  }

  // Auto-populate wake_words when assistant_name changes
  function handleAssistantName(v: string) {
    set("assistant_name", v);
    if (v.trim()) {
      const ascii = v.trim().toLowerCase().replace(/\s+/g, "");
      const existing = form.wake_words.split(",").map(s => s.trim()).filter(Boolean);
      const words = Array.from(new Set([v.trim(), ascii, ...existing])).filter(Boolean);
      set("wake_words", words.join(", "));
    }
  }

  // Auto-populate name from full_name
  function handleFullName(v: string) {
    set("full_name", v);
    if (!form.name && v.trim()) {
      set("name", v.trim().split(" ")[0]);
    }
  }

  const pw = passwordStrength(form.password);

  function validateStep(): string {
    if (step === 1) {
      if (!form.full_name.trim()) return "Full name is required.";
      if (!form.email.trim() || !/\S+@\S+\.\S+/.test(form.email)) return "Valid email is required.";
      if (form.password.length < 8) return "Password must be at least 8 characters.";
      if (form.password !== form.confirm) return "Passwords don't match.";
    }
    if (step === 2) {
      if (!form.assistant_name.trim()) return "Give your companion a name.";
    }
    if (step === 3) {
      if (!form.name.trim()) return "Your name is required.";
    }
    return "";
  }

  function nextStep() {
    const err = validateStep();
    if (err) { setError(err); return; }
    setError("");
    setStep(s => Math.min(s + 1, TOTAL_STEPS));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const err = validateStep();
    if (err) { setError(err); return; }
    setLoading(true);
    setError("");
    try {
      const profile = {
        name: form.name.trim() || form.full_name.split(" ")[0],
        nickname: form.nickname.trim() || form.name.trim(),
        language: form.language,
        language_detail: form.language_detail.trim(),
        city: form.city.trim(),
        timezone: form.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone,
        interests: form.interests,
        assistant_name: form.assistant_name.trim(),
        identity_statement: form.identity_statement.trim(),
        wake_words: form.wake_words.split(",").map(s => s.trim()).filter(Boolean),
        tone: form.tone,
        relationship: form.relationship,
        pushback_level: form.pushback_level,
        humor: form.humor,
        tts_rate: form.tts_rate,
        elevenlabs_voice_id: form.elevenlabs_voice_id.trim(),
        custom_prompt_block: form.custom_prompt_block.trim(),
        custom_rules: form.custom_rules.split("\n").map(s => s.trim()).filter(Boolean),
      };
      const res = await apiSignup({
        email: form.email.trim(),
        full_name: form.full_name.trim(),
        password: form.password,
        profile,
      });
      if (!res.ok) {
        setError(res.error || "Signup failed.");
      } else {
        setDone({ emailSent: res.email_sent, devLink: res.dev_verify_link });
      }
    } catch {
      setError("Could not reach server. Is it running?");
    } finally {
      setLoading(false);
    }
  }

  // Done screen
  if (done) {
    return (
      <div className="min-h-screen bg-lomy-dark flex items-center justify-center p-4">
        <div className="w-full max-w-sm text-center">
          <div className="text-5xl mb-4">📬</div>
          <h1 className="text-xl font-bold text-white mb-2">
            {done.emailSent ? "Check your inbox!" : "Almost there!"}
          </h1>
          <p className="text-zinc-400 text-sm mb-4">
            {done.emailSent
              ? `We sent a verification link to ${form.email}.`
              : "SMTP isn't configured — use the link below to verify:"}
          </p>
          {done.devLink && (
            <div className="bg-lomy-yellow/10 border border-lomy-yellow/30 rounded-xl p-4 mb-6 text-left">
              <p className="text-xs text-lomy-yellow font-semibold mb-2">DEV MODE — verify link:</p>
              <a
                href={done.devLink}
                className="text-xs text-lomy-yellow underline break-all"
              >
                {done.devLink}
              </a>
            </div>
          )}
          <Link
            href="/login"
            className="inline-block bg-lomy-yellow text-black font-bold px-6 py-3 rounded-xl text-sm hover:opacity-90 transition-opacity"
          >
            Go to login
          </Link>
        </div>
      </div>
    );
  }

  const isLast = step === TOTAL_STEPS;

  return (
    <div className="min-h-screen bg-lomy-dark flex items-center justify-center p-4">
      <div className="w-full max-w-lg">
        {/* Header */}
        <div className="text-center mb-6">
          <div className="text-4xl mb-2">🍋</div>
          <h1 className="text-xl font-bold text-white">Create your account</h1>
        </div>

        <ProgressDots step={step} total={TOTAL_STEPS} />

        <form onSubmit={handleSubmit}>
          <div className="bg-lomy-card border border-lomy-border rounded-2xl p-6 space-y-5">

            {/* ── Step 1: Account ─────────────────────────────────── */}
            {step === 1 && (
              <>
                <StepHeader
                  title="Create your account"
                  desc="Basic account details — takes 30 seconds."
                />
                <Field label="Full name">
                  <Input
                    autoFocus
                    autoComplete="name"
                    placeholder="Jane Doe"
                    value={form.full_name}
                    onChange={e => handleFullName(e.target.value)}
                  />
                </Field>
                <Field label="Email">
                  <Input
                    type="email"
                    autoComplete="email"
                    placeholder="you@example.com"
                    value={form.email}
                    onChange={e => set("email", e.target.value)}
                  />
                </Field>
                <Field label="Password" hint={pw.label}>
                  <Input
                    type="password"
                    autoComplete="new-password"
                    placeholder="At least 8 characters"
                    value={form.password}
                    onChange={e => set("password", e.target.value)}
                  />
                  {form.password && (
                    <div className="flex gap-1 mt-1.5">
                      {[1,2,3,4].map(i => (
                        <div
                          key={i}
                          className={`h-1 flex-1 rounded-full transition-all ${
                            pw.score >= i ? pw.color : "bg-zinc-800"
                          }`}
                        />
                      ))}
                    </div>
                  )}
                </Field>
                <Field label="Confirm password">
                  <Input
                    type="password"
                    autoComplete="new-password"
                    placeholder="Repeat password"
                    value={form.confirm}
                    onChange={e => set("confirm", e.target.value)}
                  />
                  {form.confirm && form.confirm !== form.password && (
                    <p className="text-xs text-red-400 mt-1">Passwords don&apos;t match.</p>
                  )}
                </Field>
              </>
            )}

            {/* ── Step 2: Your companion ──────────────────────────── */}
            {step === 2 && (
              <>
                <StepHeader
                  title="Name your companion"
                  desc="This is the AI you'll talk to every day. Make it yours."
                />
                <Field label="Companion name" hint="What should it call itself?">
                  <Input
                    autoFocus
                    placeholder="لومي · Nova · Aria · Max…"
                    value={form.assistant_name}
                    onChange={e => handleAssistantName(e.target.value)}
                  />
                </Field>
                <Field label="Identity statement" hint="optional">
                  <Input
                    placeholder="your best friend in a journey where you turn your dreams into reality"
                    value={form.identity_statement}
                    onChange={e => set("identity_statement", e.target.value)}
                  />
                  <p className="text-xs text-zinc-600 mt-1">
                    Your companion introduces itself as: &ldquo;I am [name] — [this].&rdquo;
                  </p>
                </Field>
                <Field label="Wake words" hint="comma-separated">
                  <Input
                    placeholder="لومي, lomy, hey lomy"
                    value={form.wake_words}
                    onChange={e => set("wake_words", e.target.value)}
                  />
                  <p className="text-xs text-zinc-600 mt-1">
                    Say any of these to activate your companion.
                  </p>
                </Field>
              </>
            )}

            {/* ── Step 3: About you ───────────────────────────────── */}
            {step === 3 && (
              <>
                <StepHeader
                  title="Help your companion know you"
                  desc="The more it knows, the more it sounds like it actually gets you."
                />
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Your name">
                    <Input
                      autoFocus
                      placeholder="Alex"
                      value={form.name}
                      onChange={e => set("name", e.target.value)}
                    />
                  </Field>
                  <Field label="Nickname (how it addresses you)">
                    <Input
                      placeholder="يا منة · bro · Sarah"
                      value={form.nickname}
                      onChange={e => set("nickname", e.target.value)}
                    />
                  </Field>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="City">
                    <Input
                      placeholder="Paris"
                      value={form.city}
                      onChange={e => set("city", e.target.value)}
                    />
                  </Field>
                  <Field label="Timezone">
                    <div className="flex gap-2">
                      <select
                        value={form.timezone}
                        onChange={e => set("timezone", e.target.value)}
                        className="flex-1 bg-lomy-card border border-lomy-border rounded-xl px-3 py-3 text-sm text-white focus:outline-none focus:border-lomy-yellow"
                      >
                        <option value="">Select…</option>
                        {TIMEZONES.map(tz => (
                          <option key={tz} value={tz}>{tz}</option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={() => set("timezone", Intl.DateTimeFormat().resolvedOptions().timeZone)}
                        title="Detect timezone"
                        className="px-3 bg-zinc-800 border border-lomy-border rounded-xl text-sm hover:bg-zinc-700 transition-colors"
                      >
                        📍
                      </button>
                    </div>
                  </Field>
                </div>
                <Field label="Language">
                  <div className="grid grid-cols-3 gap-2">
                    {[
                      { value:"bilingual", emoji:"🌍", label:"Bilingual" },
                      { value:"arabic",    emoji:"🇪🇬", label:"Arabic" },
                      { value:"english",   emoji:"🇬🇧", label:"English" },
                    ].map(o => (
                      <button
                        key={o.value}
                        type="button"
                        onClick={() => set("language", o.value as FormState["language"])}
                        className={`p-3 rounded-xl border text-center transition-all ${
                          form.language === o.value
                            ? "border-lomy-yellow bg-lomy-yellow/10"
                            : "border-lomy-border bg-zinc-900 hover:border-zinc-600"
                        }`}
                      >
                        <div className="text-xl">{o.emoji}</div>
                        <div className="text-xs font-medium text-white mt-1">{o.label}</div>
                      </button>
                    ))}
                  </div>
                </Field>
                {form.language === "bilingual" && (
                  <Field label="Language detail" hint="optional">
                    <Textarea
                      rows={2}
                      placeholder="e.g. I speak Egyptian Arabic mixed with English and use Arabizi: 3=ع 7=ح"
                      value={form.language_detail}
                      onChange={e => set("language_detail", e.target.value)}
                    />
                  </Field>
                )}
                <Field label="Interests" hint={`${form.interests.length} selected`}>
                  <TagInput
                    value={form.interests}
                    onChange={v => set("interests", v)}
                    presets={INTEREST_PRESETS}
                    placeholder="Pick from above or type your own…"
                  />
                </Field>
              </>
            )}

            {/* ── Step 4: Personality ─────────────────────────────── */}
            {step === 4 && (
              <>
                <StepHeader
                  title="Shape the personality"
                  desc="How should your companion show up? Be honest — you can always change this."
                />
                <Field label="Tone">
                  <CardSelect options={TONE_OPTIONS} value={form.tone} onChange={v => set("tone", v)} cols={3} />
                </Field>
                <Field label="Relationship style">
                  <CardSelect options={REL_OPTIONS} value={form.relationship} onChange={v => set("relationship", v)} cols={3} />
                </Field>
                <Field label="How much should it push back?">
                  <CardSelect options={PUSHBACK_OPTIONS} value={form.pushback_level} onChange={v => set("pushback_level", v)} cols={3} />
                </Field>
                <Field label="Humor">
                  <CardSelect options={HUMOR_OPTIONS} value={form.humor} onChange={v => set("humor", v)} cols={3} />
                </Field>
              </>
            )}

            {/* ── Step 5: Advanced + confirm ──────────────────────── */}
            {step === 5 && (
              <>
                <StepHeader
                  title="Almost ready"
                  desc="Optional extras — skip if you want, or fine-tune later in Settings."
                />
                <Field label="Custom instructions" hint="optional">
                  <Textarea
                    rows={3}
                    placeholder="Any extra rules or context for your companion…"
                    value={form.custom_prompt_block}
                    onChange={e => set("custom_prompt_block", e.target.value)}
                  />
                </Field>
                <Field label="Extra rules (one per line)" hint="optional">
                  <Textarea
                    rows={2}
                    placeholder={"always remind me to drink water\nnever discuss politics"}
                    value={form.custom_rules}
                    onChange={e => set("custom_rules", e.target.value)}
                  />
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="TTS speed (wpm)">
                    <div className="flex items-center gap-3">
                      <input
                        type="range" min={120} max={280} step={5}
                        value={form.tts_rate}
                        onChange={e => set("tts_rate", Number(e.target.value))}
                        className="flex-1 accent-lomy-yellow"
                      />
                      <span className="text-xs text-zinc-400 w-8 text-right">{form.tts_rate}</span>
                    </div>
                  </Field>
                  <Field label="ElevenLabs voice ID" hint="optional">
                    <Input
                      placeholder="leave empty for macOS say"
                      value={form.elevenlabs_voice_id}
                      onChange={e => set("elevenlabs_voice_id", e.target.value)}
                    />
                  </Field>
                </div>

                {/* Summary card */}
                <div className="bg-zinc-900/60 rounded-xl p-4 border border-zinc-800 space-y-1 text-xs text-zinc-400">
                  <div className="font-semibold text-zinc-300 mb-2">Your setup:</div>
                  <div><span className="text-zinc-500">Companion:</span> {form.assistant_name || "—"}</div>
                  <div><span className="text-zinc-500">User:</span> {form.name || form.full_name.split(" ")[0] || "—"}{form.nickname ? ` (${form.nickname})` : ""}</div>
                  <div><span className="text-zinc-500">Language:</span> {form.language}{form.city ? ` · ${form.city}` : ""}</div>
                  <div><span className="text-zinc-500">Tone:</span> {form.tone} · {form.relationship} · pushback {form.pushback_level} · humor {form.humor}</div>
                  {form.interests.length > 0 && (
                    <div><span className="text-zinc-500">Interests:</span> {form.interests.slice(0, 5).join(", ")}{form.interests.length > 5 ? ` +${form.interests.length - 5}` : ""}</div>
                  )}
                </div>
              </>
            )}

            {/* Error */}
            {error && (
              <div className="bg-red-500/10 border border-red-500/20 rounded-xl px-4 py-3 text-sm text-red-400">
                {error}
              </div>
            )}
          </div>

          {/* Navigation */}
          <div className="flex items-center gap-3 mt-4">
            {step > 1 && (
              <button
                type="button"
                onClick={() => { setError(""); setStep(s => s - 1); }}
                className="flex-1 py-3 border border-lomy-border text-zinc-400 text-sm font-medium rounded-xl hover:border-zinc-600 hover:text-white transition-colors"
              >
                Back
              </button>
            )}
            {!isLast ? (
              <button
                type="button"
                onClick={nextStep}
                className="flex-1 py-3 bg-lomy-yellow text-black text-sm font-bold rounded-xl hover:opacity-90 transition-opacity"
              >
                Continue
              </button>
            ) : (
              <button
                type="submit"
                disabled={loading}
                className="flex-1 py-3 bg-lomy-yellow text-black text-sm font-bold rounded-xl hover:opacity-90 transition-opacity disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {loading ? "Creating account…" : "Create account"}
              </button>
            )}
          </div>

          {step === 1 && (
            <p className="text-center text-sm text-zinc-500 mt-4">
              Already have an account?{" "}
              <Link href="/login" className="text-lomy-yellow hover:underline font-medium">
                Sign in
              </Link>
            </p>
          )}
        </form>
      </div>
    </div>
  );
}

function StepHeader({ title, desc }: { title: string; desc: string }) {
  return (
    <div className="mb-1">
      <h2 className="text-base font-bold text-white">{title}</h2>
      <p className="text-xs text-zinc-500 mt-0.5">{desc}</p>
    </div>
  );
}
