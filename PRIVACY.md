# LOMY — Privacy & Data

## What leaves this machine

| Service | What's sent | When | Key env var |
|---|---|---|---|
| Groq (Llama 3.3 70B) | Conversation turns + memory context; also each exchange for fact extraction | Every reply (`agent/`) | `GROQ_API_KEY` |
| Anthropic (Claude) | Conversation turns (legacy single-file prototype `lomy.py` only) | Every reply | `ANTHROPIC_API_KEY` |
| OpenAI (Whisper API) | Raw audio clip | Each utterance, if `OPENAI_API_KEY` set | `OPENAI_API_KEY` |
| ElevenLabs | Text of LOMY's reply | Each reply | `ELEVENLABS_API_KEY` |
| Aladhan API | City name + date | Prayer time lookups | none |

## What stays on-device

- **Voiceprint** (`data/voiceprint.npy`) — speaker embedding, never uploaded
- **Conversation transcripts** — JSON files under `data/chats/` and `data/conversations/`, local only
- **Memory** — ChromaDB under `data/memory/chroma/`, local only (embeddings computed locally with MiniLM)
- **Notes** — markdown files in `~/LOMY/notes/`, local only
- **Audio clips** — deleted immediately after transcription unless `KEEP_AUDIO=true`

## Speaker verification

Speaker verification (Resemblyzer embeddings) runs entirely on-device. No audio is streamed to the cloud for verification. Only audio that passes verification is sent to OpenAI Whisper (if API STT is enabled). If using local `mlx-whisper` or `faster-whisper`, nothing is sent to OpenAI.

## Offline mode

Set `OPENAI_API_KEY=` (blank) to use local `mlx-whisper` for STT — no audio ever leaves the machine. The only remaining network calls are the LLM (Groq), ElevenLabs (TTS), and Aladhan (prayer times).

## Panic mute

A hotkey (configurable) immediately kills the mic and pauses all scheduled checks. No audio is captured or sent while muted.
