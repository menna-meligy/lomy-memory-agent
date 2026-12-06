"use client";

import { useEffect, useState, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";

const API = "http://localhost:8000";

function VerifyInner() {
  const params = useSearchParams();
  const token  = params.get("token") ?? "";
  const [status, setStatus] = useState<"loading" | "ok" | "error">("loading");
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!token) { setStatus("error"); setMessage("No token provided."); return; }
    fetch(`${API}/auth/verify/${token}`)
      .then(r => r.json())
      .then(data => {
        if (data.ok) {
          setStatus("ok");
          setMessage(data.email || "");
        } else {
          setStatus("error");
          setMessage(data.error || "Verification failed.");
        }
      })
      .catch(() => { setStatus("error"); setMessage("Could not reach server."); });
  }, [token]);

  return (
    <div className="min-h-screen bg-lomy-dark flex items-center justify-center p-4">
      <div className="w-full max-w-sm text-center">
        {status === "loading" && (
          <>
            <div className="text-5xl mb-4 animate-pulse">🍋</div>
            <p className="text-zinc-400 text-sm">Verifying…</p>
          </>
        )}

        {status === "ok" && (
          <>
            <div className="text-5xl mb-4">✅</div>
            <h1 className="text-xl font-bold text-white mb-2">Email verified!</h1>
            <p className="text-zinc-400 text-sm mb-6">
              {message ? `${message} is now verified.` : "Your account is ready."}
            </p>
            <Link
              href="/login"
              className="inline-block bg-lomy-yellow text-black font-bold px-6 py-3 rounded-xl text-sm hover:opacity-90 transition-opacity"
            >
              Sign in
            </Link>
          </>
        )}

        {status === "error" && (
          <>
            <div className="text-5xl mb-4">❌</div>
            <h1 className="text-xl font-bold text-white mb-2">Verification failed</h1>
            <p className="text-zinc-400 text-sm mb-6">{message}</p>
            <Link
              href="/signup"
              className="inline-block bg-lomy-yellow text-black font-bold px-6 py-3 rounded-xl text-sm hover:opacity-90 transition-opacity"
            >
              Try signing up again
            </Link>
          </>
        )}
      </div>
    </div>
  );
}

export default function VerifyPage() {
  return (
    <Suspense fallback={
      <div className="min-h-screen bg-lomy-dark flex items-center justify-center">
        <div className="text-5xl animate-pulse">🍋</div>
      </div>
    }>
      <VerifyInner />
    </Suspense>
  );
}
