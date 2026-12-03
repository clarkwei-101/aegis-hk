#!/usr/bin/env bash
# Aegis HK — one-command local startup.
# Starts the FastAPI backend and the Vite dashboard, seeds demo data, prints the URLs.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
VENV="$BACKEND/.venv"
PORT_API="${AEGIS_PORT:-8000}"
PORT_WEB="${AEGIS_WEB_PORT:-5173}"

say() { printf '\033[1;35m> %s\033[0m\n' "$*" >&2; }
ok()  { printf '\033[1;32mOK %s\033[0m\n' "$*" >&2; }
warn(){ printf '\033[1;33m! %s\033[0m\n' "$*" >&2; }
die() { printf '\033[1;31mX %s\033[0m\n' "$*" >&2; exit 1; }

# Is something already listening on this port?
port_busy() {
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1
  else
    (exec 3<>"/dev/tcp/127.0.0.1/$1") >/dev/null 2>&1
  fi
}

# Move to the next free port when the requested one is taken.  A demo that
# refuses to start because an unrelated service owns :8000 is worse than one
# that quietly picks :8001 and says so.
find_free_port() {
  local port="$1" tries=0
  while port_busy "$port"; do
    tries=$((tries + 1))
    if [ "$tries" -gt 20 ]; then
      die "no free port near $1"
    fi
    port=$((port + 1))
    warn "port $1 is already in use - using $port instead"
  done
  echo "$port"
}

PORT_API="$(find_free_port "$PORT_API")"
PORT_WEB="$(find_free_port "$PORT_WEB")"

command -v python3 >/dev/null || die "python3 not found"
command -v node     >/dev/null || die "node not found"

if [ ! -d "$VENV" ]; then
  say "Creating Python virtualenv"
  python3 -m venv "$VENV"
fi
say "Installing backend dependencies"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q -r "$BACKEND/requirements.txt" || die "pip install failed"

if curl -sf --max-time 5 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  ok "Ollama is running on :11434"
  if curl -sf --max-time 5 http://127.0.0.1:11434/api/tags | grep -q 'qwen3:8b'; then
    ok "Model qwen3:8b present"
  else
    warn "Model qwen3:8b not found - persona replies will use the deterministic Cantonese fallback"
    warn "Fix with: ollama pull qwen3:8b"
  fi
else
  warn "Ollama is not reachable on :11434 - persona replies fall back to canned Cantonese"
  warn "Fix with: ollama serve   (or point at the DGX: AEGIS_LLM_BACKEND=openai AEGIS_LLM_URL=http://192.168.1.193:8000)"
fi

if [ ! -d "$FRONTEND/node_modules" ]; then
  say "Installing frontend dependencies"
  (cd "$FRONTEND" && npm install --silent) || die "npm install failed"
fi

mkdir -p "$BACKEND/data"
cleanup() {
  say "Shutting down"
  [ -n "${API_PID:-}" ] && kill "$API_PID" 2>/dev/null || true
  [ -n "${WEB_PID:-}" ] && kill "$WEB_PID" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

say "Starting backend on :$PORT_API"
(cd "$BACKEND" && "$VENV/bin/python" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT_API") &
API_PID=$!

say "Starting dashboard on :$PORT_WEB"
# Bind explicitly to IPv4: Vite's default host resolution binds [::1] only on
# some machines, which makes a 127.0.0.1 health check fail even though the
# server is up.
(cd "$FRONTEND" && VITE_API_PROXY_TARGET="http://127.0.0.1:$PORT_API" \
  npm run dev -- --port "$PORT_WEB" --strictPort --host 127.0.0.1) &
WEB_PID=$!

for i in $(seq 1 60); do
  if curl -sf --max-time 2 "http://127.0.0.1:$PORT_API/api/health" >/dev/null 2>&1; then
    ok "Backend healthy"
    break
  fi
  sleep 1
done

if ! curl -sf --max-time 2 "http://127.0.0.1:$PORT_API/api/health" >/dev/null 2>&1; then
  die "Backend did not become healthy within 60s"
fi

say "Seeding demo data"
curl -sf --max-time 180 -X POST "http://127.0.0.1:$PORT_API/api/demo/seed" \
  -H 'Content-Type: application/json' -d '{"reset": true}' >/dev/null 2>&1 \
  && ok "Demo data seeded" \
  || warn "Demo seeding failed (non-fatal)"

# The dashboard talks to the API through the Vite proxy, so verify that path
# works rather than only the direct one.  Vite needs a moment to boot, so
# give it a generous window before declaring the proxy broken.
for i in $(seq 1 60); do
  if curl -sf --max-time 2 "http://127.0.0.1:$PORT_WEB/api/health" >/dev/null 2>&1; then
    ok "Dashboard proxy reaches the backend"
    break
  fi
  sleep 1
done
if ! curl -sf --max-time 2 "http://127.0.0.1:$PORT_WEB/api/health" >/dev/null 2>&1; then
  warn "Dashboard proxy did not answer - open :$PORT_WEB and check the console"
fi

echo ""
echo "  Aegis HK is running"
echo ""
echo "  Dashboard   http://localhost:$PORT_WEB"
echo "  API         http://127.0.0.1:$PORT_API"
echo "  API docs    http://127.0.0.1:$PORT_API/docs"
echo ""
echo "  Press Ctrl+C to stop both."
echo ""

wait
