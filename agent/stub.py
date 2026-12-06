#!/usr/bin/env python3
"""LOMY Agent — Phase 0 stub. Menu-bar icon + status. No voice yet."""
import subprocess
import threading
import time

import rumps
import requests

SERVER = "http://localhost:8000"
DASHBOARD = "http://localhost:5173"


class LomyMenuBar(rumps.App):
    def __init__(self):
        super().__init__("🍋", quit_button=None)
        self._muted = False
        self._server_ok = False

        self.status_item = rumps.MenuItem("● Connecting...", callback=None)
        self.mute_item = rumps.MenuItem("Mute mic", callback=self.toggle_mute)

        self.menu = [
            self.status_item,
            rumps.separator,
            rumps.MenuItem("Open Dashboard", callback=self.open_dashboard),
            rumps.separator,
            self.mute_item,
            rumps.separator,
            rumps.MenuItem("Quit LOMY", callback=rumps.quit_application),
        ]

        threading.Thread(target=self._poll_server, daemon=True).start()

    @rumps.clicked("Open Dashboard")
    def open_dashboard(self, _):
        subprocess.Popen(["open", DASHBOARD])

    def toggle_mute(self, _):
        self._muted = not self._muted
        self.mute_item.title = "Unmute mic" if self._muted else "Mute mic"
        self.title = "🍋🔇" if self._muted else "🍋"

    def _poll_server(self):
        while True:
            try:
                r = requests.get(f"{SERVER}/status", timeout=2)
                data = r.json()
                state = data.get("agent", "idle")
                self._server_ok = True
                self.status_item.title = f"● {state.capitalize()}"
            except Exception:
                self._server_ok = False
                self.status_item.title = "● Server offline"
            time.sleep(5)


if __name__ == "__main__":
    LomyMenuBar().run()
