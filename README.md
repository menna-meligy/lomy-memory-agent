# Lomy: voice companion with a persistent-memory harness

Lomy is a personal voice assistant (wake word, local speech-to-text, LLM reply, text-to-speech) built around a long-term memory layer. The memory harness is the part that is tested and documented here; the voice loop, menu-bar stub, FastAPI server and Next.js dashboard are the surrounding application.

## Memory architecture (`agent/memory.py`)

Everything is local except the LLM call used for fact extraction.

- **Episodic store**: every conversation turn (user and assistant) is written to a ChromaDB collection `episodes` with role, timestamp and date metadata.
- **Semantic store**: after each exchange a background thread asks an LLM (Llama 3.3 70B via Groq) for 0-3 concrete facts about the user; each line is saved in a second collection `facts`.
- **Embeddings**: both collections use `all-MiniLM-L6-v2` (sentence-transformers, 384-d), computed on-device.
- **Retrieval** (`search`): the query is embedded and run against both collections; hits are kept only under distance thresholds (facts < 1.3, episodes < 1.2), merged and sorted by distance, capped at `n` (default 4), with at most 2 episodes, and rendered as "What I know about you: ..." / "From past conversations: ...", which is injected into the system prompt.
- **Recent-history window** (`get_recent_history`): the newest N turns (default 16) ordered by timestamp, replayed as the chat history on startup.
- **Startup back-indexing**: a daemon thread indexes JSON chat logs in `data/chats/` into the episodic store; processed file names are recorded in `data/memory/indexed.json` so later startups skip them.

Other pieces: `agent/lomy.py` (voice loop: wake word, mlx-whisper STT, Groq reply, macOS `say` / ElevenLabs TTS, barge-in), `agent/personality_builder.py` (profile-driven system prompt), `server/` (FastAPI: auth, notes, roadmap, chat), `web/` (Next.js dashboard), `lomy.py` (older single-file Anthropic-based prototype).

## Run

```
cp .env.example .env          # add GROQ_API_KEY etc.
make setup
make run                      # server + dashboard
make run-voice                # voice loop (macOS)
```

`data/` is empty in the repo (only `.gitkeep`); it is created and filled at runtime and is git-ignored. See `PRIVACY.md` for what leaves the machine.

## Tests

```
cd agent && pip install -r requirements.txt   # chromadb + sentence-transformers needed for memory tests
python3 -m unittest test_memory -v            # memory harness, synthetic temp store, real Chroma + MiniLM
python3 test_settings_commands.py             # voice-command parsing (hardware stubbed)
python3 test_personality.py                   # prompt builder
```

`test_memory.py` uses a temporary directory with synthetic data and a fake LLM client; it downloads/loads the real MiniLM model, so the first run needs network or a cached model.

## Honest limitations

- The voice loop (microphone, wake word, TTS, barge-in) has no automated tests; hardware-dependent parts are only exercised through stubs in `test_settings_commands.py`. I am not claiming it has been validated beyond personal local use.
- Retrieval thresholds (1.3 / 1.2) are hand-picked, not tuned or evaluated against any benchmark; there is no retrieval-quality evaluation. Chroma's default metric is squared L2, and in a check while writing the tests a loosely worded query ("where do I work and what is my job?") scored 1.49 against a matching fact, i.e. above the 1.3 cutoff and therefore not retrieved; the tests use closer keyword queries.
- Fact extraction has no deduplication, conflict resolution or forgetting: repeated or outdated facts accumulate.
- `get_recent_history` reads all episode metadata to sort by time, which is O(n) per call.
- Memory failures are swallowed (best effort); if ChromaDB or the encoder is missing, memory silently disables itself.
- `agent/test_personality.py` currently has one failing check (`personality.md` contains the word "prayer" in a habit example, which the test forbids). `agent/test_settings_commands.py` must be run from inside `agent/`.
- `server/` and `web/` were not re-run for this release.
