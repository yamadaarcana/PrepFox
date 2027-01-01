#!/usr/bin/env bash
# Start PrepFox on loopback and publish it privately in your tailnet.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
PORT="${1:-8504}"
HTTPS_PORT="${2:-8500}"
for value in "$PORT" "$HTTPS_PORT"; do
  [[ "$value" =~ ^[0-9]{1,5}$ ]] && (( 10#$value >= 1 && 10#$value <= 65535 )) || { echo "Invalid port: $value" >&2; exit 2; }
done
[[ "$PORT" != "$HTTPS_PORT" ]] || { echo "Use different Streamlit and Tailscale ports." >&2; exit 2; }
command -v python3 >/dev/null || { echo "Install Python 3.11+." >&2; exit 1; }
python3 -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
.venv/bin/python -c 'import sys; assert sys.version_info >= (3,11), "Move the existing .venv aside, then rerun with Python 3.11+. Preserve .prepfox."'
hash="$(sha256sum requirements.txt | cut -d' ' -f1)"
if [[ ! -f .venv/requirements.sha256 ]] || [[ "$(cat .venv/requirements.sha256)" != "$hash" ]]; then
  .venv/bin/python -m pip install -r requirements.txt
  printf '%s\n' "$hash" > .venv/requirements.sha256
fi
# Abort instead of accidentally proxying another running app.
.venv/bin/python - "$PORT" <<'PY'
import socket,sys
try:
    with socket.socket() as sock: sock.bind(("127.0.0.1",int(sys.argv[1])))
except OSError: sys.exit("Streamlit port is occupied; stop the old PrepFox instance or choose a different port.")
PY
if [[ "${PREPFOX_LOCAL_ONLY:-0}" != 1 ]]; then
  command -v tailscale >/dev/null || { echo "Install and authenticate Tailscale first." >&2; exit 1; }
  sudo -v
  # Keep all existing routes. Never overwrite another dashboard or any Funnel route.
  config="$(sudo tailscale serve status --json)"
  existing="$(printf '%s' "$config" | .venv/bin/python -c '
import json,sys
port=sys.argv[1]; target="http://127.0.0.1:"+sys.argv[2]
d=json.load(sys.stdin) or {}
web=d.get("Web") or {}; tcp=d.get("TCP") or {}; funnel=d.get("AllowFunnel") or {}
matches=[(host,v) for host,v in web.items() if host.rsplit(":",1)[-1]==port]
if any(v and host.rsplit(":",1)[-1]==port for host,v in funnel.items()):
    sys.exit("HTTPS port has a Funnel route; choose a different private port.")
if matches:
    ok=len(matches)==1 and matches[0][1].get("Handlers")=={"/":{"Proxy":target}} and (tcp.get(port) or {}).get("HTTPS")==True
    if not ok: sys.exit("HTTPS port already has a different route; choose another port.")
    print("reuse")
elif port in tcp: sys.exit("HTTPS port is already in use by Tailscale.")
else: print("new")
' "$HTTPS_PORT" "$PORT")"
fi
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port "$PORT" --server.headless true &
pid=$!
backup_pid=""
cleanup() {
  kill "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
  if [[ -n "$backup_pid" ]]; then
    kill -TERM "$backup_pid" 2>/dev/null || true
    wait "$backup_pid" 2>/dev/null || true
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# Wait for this instance to become healthy before enabling the proxy.
.venv/bin/python - "$PORT" "$pid" <<'PY'
import os,sys,time,urllib.request
port,pid=sys.argv[1],int(sys.argv[2])
for _ in range(80):
    try: os.kill(pid,0)
    except OSError: sys.exit("Streamlit exited before it became healthy.")
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health",timeout=1) as r:
            if r.status==200: break
    except Exception: time.sleep(.25)
else: sys.exit("Streamlit did not become healthy in time.")
PY
if [[ "${PREPFOX_LOCAL_ONLY:-0}" != 1 ]]; then
  if [[ "$existing" == new ]]; then
    sudo tailscale serve --bg --https="$HTTPS_PORT" "http://127.0.0.1:$PORT"
  fi
  sudo tailscale serve status
fi
# This worker stays local until the server owner enables private backups.
.venv/bin/python backup.py watch &
backup_pid=$!
echo "PrepFox: http://127.0.0.1:$PORT (Ctrl+C to stop)"
wait "$pid"
