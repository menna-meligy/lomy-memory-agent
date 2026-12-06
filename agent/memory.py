import json
import threading
import time
from pathlib import Path


_ENCODER = None
_ENCODER_LOCK = threading.Lock()


def _get_encoder():
    """Load all-MiniLM-L6-v2 once per process and share it between stores."""
    global _ENCODER
    with _ENCODER_LOCK:
        if _ENCODER is None:
            from sentence_transformers import SentenceTransformer
            _ENCODER = SentenceTransformer("all-MiniLM-L6-v2")
        return _ENCODER


class MemoryStore:
    def __init__(self, data_dir: Path, start_indexing: bool = True):
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

        try:
            import chromadb
            from chromadb.config import Settings
            self._client = chromadb.PersistentClient(
                path=str(data_dir / "chroma"),
                settings=Settings(anonymized_telemetry=False),
            )
            self._episodes = self._client.get_or_create_collection("episodes")
            self._facts    = self._client.get_or_create_collection("facts")
            self._ok = True
        except Exception:
            self._ok = False
            return

        try:
            self._encoder = _get_encoder()
        except Exception:
            self._ok = False
            return

        self._index_file = data_dir / "indexed.json"
        if start_indexing:
            threading.Thread(target=self._index_existing_chats, daemon=True).start()

    # ── Helpers ──────────────────────────────────────────────────────────

    def _embed(self, text: str) -> list:
        return self._encoder.encode(text, show_progress_bar=False).tolist()

    def _load_indexed(self) -> set:
        if self._index_file.exists():
            try:
                return set(json.loads(self._index_file.read_text()))
            except Exception:
                pass
        return set()

    def _save_indexed(self, indexed: set):
        try:
            self._index_file.write_text(json.dumps(list(indexed)))
        except Exception:
            pass

    def _index_existing_chats(self):
        chats_dir = self.data_dir.parent / "chats"
        if not chats_dir.exists():
            return
        indexed = self._load_indexed()
        for f in sorted(chats_dir.glob("*.json")):
            if f.name in indexed:
                continue
            try:
                msgs = json.loads(f.read_text())
                for msg in msgs:
                    role = msg.get("role", "")
                    text = (msg.get("text") or "").strip()
                    ts   = float(msg.get("timestamp") or time.time())
                    if text and role in ("user", "lomy"):
                        with self._lock:
                            self._add_episode(role, text, ts)
                indexed.add(f.name)
            except Exception:
                pass
        self._save_indexed(indexed)

    def _add_episode(self, role: str, text: str, timestamp: float):
        doc_id = f"{role}_{int(timestamp * 1000)}"
        try:
            self._episodes.add(
                ids=[doc_id],
                documents=[text],
                embeddings=[self._embed(text)],
                metadatas=[{
                    "role": role,
                    "timestamp": timestamp,
                    "date": time.strftime("%Y-%m-%d", time.localtime(timestamp)),
                }],
            )
        except Exception:
            pass

    # ── Public API ────────────────────────────────────────────────────────

    def save_turn(self, role: str, text: str, timestamp: float):
        if not self._ok:
            return
        try:
            with self._lock:
                self._add_episode(role, text, timestamp)
        except Exception:
            pass

    def save_fact(self, fact: str, tags: list | None = None):
        if not self._ok:
            return
        try:
            doc_id = f"fact_{int(time.time() * 1000)}"
            self._facts.add(
                ids=[doc_id],
                documents=[fact],
                embeddings=[self._embed(fact)],
                metadatas=[{
                    "tags": ",".join(tags or []),
                    "timestamp": time.time(),
                    "source": "extracted",
                }],
            )
        except Exception:
            pass

    def search(self, query: str, n: int = 4) -> str:
        if not self._ok or not query.strip():
            return ""
        try:
            emb = self._embed(query)
            results: list[tuple[str, str, float]] = []

            facts_count = self._facts.count()
            if facts_count > 0:
                fr = self._facts.query(
                    query_embeddings=[emb],
                    n_results=min(n, facts_count),
                    include=["documents", "distances"],
                )
                for doc, dist in zip(fr["documents"][0], fr["distances"][0]):
                    if dist < 1.3:
                        results.append(("fact", doc, dist))

            ep_count = self._episodes.count()
            if ep_count > 0:
                er = self._episodes.query(
                    query_embeddings=[emb],
                    n_results=min(n, ep_count),
                    include=["documents", "distances", "metadatas"],
                )
                for doc, dist, meta in zip(
                    er["documents"][0],
                    er["distances"][0],
                    er["metadatas"][0],
                ):
                    if dist < 1.2:
                        role = meta.get("role", "")
                        results.append(("episode", f"{role}: {doc}", dist))

            if not results:
                return ""

            results.sort(key=lambda x: x[2])
            results = results[:n]

            facts    = [r[1] for r in results if r[0] == "fact"]
            episodes = [r[1] for r in results if r[0] == "episode"][:2]

            parts = []
            if facts:
                parts.append("What I know about you: " + ". ".join(facts))
            if episodes:
                parts.append("From past conversations: " + ". ".join(episodes))
            return " ".join(parts)

        except Exception:
            return ""

    def extract_and_save(self, user_text: str, lomy_text: str, groq_client):
        """Extract facts in a background thread; returns the thread (None if memory is off)."""
        if not self._ok:
            return None

        def _run():
            try:
                resp = groq_client.chat.completions.create(
                    model="llama-3.3-70b-versatile",
                    max_tokens=150,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "Extract 0-3 short factual statements about the user from this exchange. "
                                "Only extract concrete facts: name, location, job, project, goal, preference, habit. "
                                "Skip small talk, emotions, questions. "
                                "Return one fact per line. Return nothing if no facts worth saving."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"User: {user_text}\nAssistant: {lomy_text}",
                        },
                    ],
                )
                content = resp.choices[0].message.content or ""
                for line in content.strip().splitlines():
                    fact = line.strip().lstrip("-•*123456789. ").strip()
                    if fact and len(fact) > 10:
                        self.save_fact(fact)
            except Exception:
                pass

        t = threading.Thread(target=_run, daemon=True)
        t.start()
        return t

    def get_recent_history(self, n_turns: int = 16) -> list[dict]:
        if not self._ok:
            return []
        try:
            count = self._episodes.count()
            if count == 0:
                return []
            # Chroma's get() has no ordering: read timestamps, pick the newest ids, then fetch them.
            meta = self._episodes.get(include=["metadatas"])
            newest = sorted(
                zip(meta["ids"], meta["metadatas"]),
                key=lambda x: float(x[1].get("timestamp", 0)),
            )[-n_turns:]
            res = self._episodes.get(ids=[i for i, _ in newest], include=["documents", "metadatas"])
            pairs = list(zip(res["documents"], res["metadatas"]))
            pairs.sort(key=lambda x: float(x[1].get("timestamp", 0)))
            history = []
            for doc, meta in pairs:
                role     = meta.get("role", "user")
                api_role = "assistant" if role == "lomy" else "user"
                history.append({"role": api_role, "content": doc})
            return history
        except Exception:
            return []

    def load_profile(self) -> str:
        try:
            p = self.data_dir.parent / "profile.json"
            if not p.exists():
                return ""
            data = json.loads(p.read_text())
            parts = []
            if data.get("name"):       parts.append(data["name"])
            if data.get("city"):       parts.append(f"based in {data['city']}")
            if data.get("interests"):  parts.append(f"interests: {', '.join(data['interests'])}")
            return (", ".join(parts) + ".") if parts else ""
        except Exception:
            return ""
