.PHONY: run run-server run-web run-agent run-voice setup setup-agent setup-server setup-web help

PYTHON := python3
AGENT_VENV := agent/.venv
SERVER_VENV := server/.venv

help:
	@echo ""
	@echo "  🍋 LOMY — build commands"
	@echo ""
	@echo "  make setup      Install all dependencies (run once)"
	@echo "  make run        Start server + dashboard (agent stub is a separate process)"
	@echo "  make run-agent  Start menu-bar agent stub (run in a separate terminal)"
	@echo "  make run-server Start FastAPI server only"
	@echo "  make run-web    Start Next.js dashboard only"
	@echo ""

# ── Setup ─────────────────────────────────────────────────────────────

setup: setup-agent setup-server setup-web
	@echo ""
	@echo "✅  All dependencies installed."
	@echo "    Copy .env.example to .env and fill in your API keys."
	@echo "    Then run: make run"

setup-agent:
	@echo "→ Installing agent dependencies..."
	$(PYTHON) -m venv $(AGENT_VENV)
	$(AGENT_VENV)/bin/pip install -q --upgrade pip
	$(AGENT_VENV)/bin/pip install -q rumps requests websockets
	@echo "  (Full agent deps — mlx-whisper, resemblyzer, etc. — install manually when needed)"

setup-server:
	@echo "→ Installing server dependencies..."
	$(PYTHON) -m venv $(SERVER_VENV)
	$(SERVER_VENV)/bin/pip install -q --upgrade pip
	$(SERVER_VENV)/bin/pip install -q -r server/requirements.txt

setup-web:
	@echo "→ Installing web dependencies..."
	cd web && npm install --silent

# ── Run ───────────────────────────────────────────────────────────────

run:
	@echo "🍋 Starting LOMY (server + dashboard)..."
	@echo "   Agent stub: run 'make run-agent' in a separate terminal."
	@echo ""
	@trap 'kill 0' SIGINT; \
		(cd server && ../$(SERVER_VENV)/bin/uvicorn main:app --port 8000 --reload 2>&1 | sed 's/^/[server] /') & \
		(cd web && npm run dev 2>&1 | sed 's/^/[web]    /') & \
		wait

run-agent:
	@echo "🍋 Starting menu-bar icon..."
	$(AGENT_VENV)/bin/python agent/stub.py

run-voice:
	@echo "🍋 Starting Phase 1 voice loop..."
	$(AGENT_VENV)/bin/python agent/lomy.py

run-server:
	cd server && ../$(SERVER_VENV)/bin/uvicorn main:app --port 8000 --reload

run-web:
	cd web && npm run dev
