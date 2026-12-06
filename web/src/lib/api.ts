export const SERVER = "http://localhost:8000";
const WS_BASE = "ws://localhost:8000/ws";

export async function getStatus() {
  const res = await fetch(`${SERVER}/status`, { cache: "no-store" });
  if (!res.ok) throw new Error("Server offline");
  return res.json();
}

/**
 * Managed WebSocket with auto-reconnect.
 * Returns a cleanup function — call it on component unmount.
 */
export function connectWS(
  onMessage: (data: unknown) => void,
  onStatus: (connected: boolean) => void,
): () => void {
  let ws: WebSocket | null = null;
  let dead = false;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;

  function connect() {
    if (dead) return;
    const token = typeof window !== "undefined" ? localStorage.getItem("lomy_token") ?? "" : "";
    const url = token ? `${WS_BASE}?token=${encodeURIComponent(token)}` : WS_BASE;
    ws = new WebSocket(url);

    ws.onopen = () => onStatus(true);

    ws.onmessage = (e) => {
      try { onMessage(JSON.parse(e.data)); } catch {}
    };

    ws.onerror = () => onStatus(false);

    ws.onclose = () => {
      onStatus(false);
      if (!dead) retryTimer = setTimeout(connect, 3000);
    };
  }

  connect();

  return () => {
    dead = true;
    if (retryTimer) clearTimeout(retryTimer);
    if (ws) {
      ws.onclose = null;  // prevent reconnect on cleanup close
      ws.close();
    }
  };
}
