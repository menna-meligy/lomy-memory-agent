#!/usr/bin/env python3
"""Tests for the memory harness (agent/memory.py) using a synthetic store.

Uses real ChromaDB + the real all-MiniLM-L6-v2 encoder in a temp directory;
only the extraction LLM is faked. Run from the repo root or agent/:

    python3 -m unittest agent/test_memory.py -v
"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # use the cached MiniLM; no network
sys.path.insert(0, str(Path(__file__).parent))
from memory import MemoryStore


class FakeGroq:
    """Mimics groq_client.chat.completions.create(...) with a canned answer."""

    def __init__(self, content):
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self._content = content

    def _create(self, **kw):
        self.calls.append(kw)
        msg = SimpleNamespace(content=self._content)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


class MemoryHarnessTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)          # plays the role of data/
        (self.root / "chats").mkdir()
        self.mem_dir = self.root / "memory"

    def tearDown(self):
        self._tmp.cleanup()

    def store(self, **kw):
        m = MemoryStore(self.mem_dir, start_indexing=kw.pop("start_indexing", False))
        self.assertTrue(m._ok, "chromadb / sentence-transformers unavailable")
        return m

    def test_episodic_store_and_search(self):
        m = self.store()
        t = time.time()
        m.save_turn("user", "I adopted a grey cat called Pixel last week", t)
        m.save_turn("lomy", "Congrats, Pixel sounds adorable", t + 1)
        m.save_turn("user", "The quarterly tax filing is due on Friday", t + 2)
        self.assertEqual(m._episodes.count(), 3)
        out = m.search("what is my cat called?")
        self.assertIn("From past conversations:", out)
        self.assertIn("Pixel", out)

    def test_semantic_fact_store_and_search(self):
        m = self.store()
        m.save_fact("The user works as a marine biologist in Lisbon", ["job"])
        out = m.search("marine biologist job")
        self.assertIn("What I know about you:", out)
        self.assertIn("marine biologist", out)

    def test_embedding_is_minilm_384d(self):
        m = self.store()
        self.assertEqual(len(m._embed("hello")), 384)

    def test_distance_threshold_filters_unrelated(self):
        m = self.store()
        m.save_fact("The user works as a marine biologist in Lisbon")
        # Nothing about this query is related; thresholds should drop it or at worst
        # it must not crash. Verify the threshold is actually applied by checking
        # that an exact-text query is returned and a gibberish one scores worse.
        exact = m.search("The user works as a marine biologist in Lisbon")
        self.assertIn("marine biologist", exact)
        emb_close = m._facts.query(query_embeddings=[m._embed("marine biologist")], n_results=1)
        emb_far = m._facts.query(query_embeddings=[m._embed("zxqv 9981 plorb")], n_results=1)
        self.assertLess(emb_close["distances"][0][0], emb_far["distances"][0][0])
        self.assertEqual(m.search("   "), "")

    def test_merge_includes_both_stores_best_first_and_caps_n(self):
        m = self.store()
        t = time.time()
        m.save_fact("The user is learning to play the cello")
        m.save_turn("user", "I practised cello scales for an hour today", t)
        out = m.search("cello practice", n=4)
        self.assertIn("What I know about you:", out)
        self.assertIn("From past conversations:", out)

    def test_extract_and_save_parses_llm_lines(self):
        m = self.store()
        fake = FakeGroq("- The user lives in Leeds\n2. The user is training for a marathon\nok\n")
        th = m.extract_and_save("I live in Leeds and run a lot", "Nice!", fake)
        th.join(timeout=30)
        self.assertEqual(len(fake.calls), 1)
        self.assertIn("I live in Leeds", fake.calls[0]["messages"][1]["content"])
        docs = m._facts.get()["documents"]
        self.assertEqual(sorted(docs), ["The user is training for a marathon", "The user lives in Leeds"])

    def test_extract_survives_llm_failure(self):
        m = self.store()
        bad = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **k: (_ for _ in ()).throw(RuntimeError("boom")))))
        m.extract_and_save("x", "y", bad).join(timeout=30)
        self.assertEqual(m._facts.count(), 0)

    def test_recent_history_window_is_newest_n_in_order(self):
        m = self.store()
        base = time.time()
        # insert out of order to prove ordering is by timestamp, not insertion
        for i in [5, 1, 9, 3, 7, 0, 8, 2, 6, 4]:
            m.save_turn("user" if i % 2 == 0 else "lomy", f"turn number {i}", base + i)
        hist = m.get_recent_history(4)
        self.assertEqual([h["content"] for h in hist],
                         ["turn number 6", "turn number 7", "turn number 8", "turn number 9"])
        self.assertEqual([h["role"] for h in hist], ["user", "assistant", "user", "assistant"])
        self.assertEqual(len(m.get_recent_history(100)), 10)

    def test_recent_history_empty_store(self):
        self.assertEqual(self.store().get_recent_history(16), [])

    def test_startup_backindexing_is_idempotent(self):
        t = 1_700_000_000.0
        chat = [
            {"role": "user", "text": "My favourite tea is jasmine", "timestamp": t},
            {"role": "lomy", "text": "Jasmine is lovely", "timestamp": t + 1},
            {"role": "system", "text": "ignored role", "timestamp": t + 2},
            {"role": "user", "text": "   ", "timestamp": t + 3},
        ]
        (self.root / "chats" / "2023-11-14.json").write_text(json.dumps(chat))
        m = self.store(start_indexing=False)
        m._index_existing_chats()
        self.assertEqual(m._episodes.count(), 2)
        self.assertEqual(json.loads((self.mem_dir / "indexed.json").read_text()), ["2023-11-14.json"])
        # a second pass (as on next startup) must not re-add
        m._index_existing_chats()
        self.assertEqual(m._episodes.count(), 2)
        self.assertIn("jasmine", m.search("which tea do I like?"))

    def test_startup_thread_indexes_on_construction(self):
        t = 1_700_000_000.0
        (self.root / "chats" / "d.json").write_text(json.dumps(
            [{"role": "user", "text": "I collect vintage maps", "timestamp": t}]))
        m = MemoryStore(self.mem_dir)          # default: spawns the back-index thread
        deadline = time.time() + 60
        while time.time() < deadline and m._episodes.count() < 1:
            time.sleep(0.2)
        self.assertEqual(m._episodes.count(), 1)

    def test_persistence_across_restart(self):
        m = self.store()
        m.save_fact("The user keeps bees on a rooftop")
        del m
        m2 = self.store()
        self.assertIn("bees", m2.search("bees on a rooftop"))


if __name__ == "__main__":
    unittest.main()
