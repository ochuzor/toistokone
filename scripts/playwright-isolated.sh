#!/usr/bin/env bash
set -euo pipefail

root_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
runtime_name="toistokone-playwright-isolated-${UID}"
runtime_dir="/tmp/$runtime_name"
state_file="$runtime_dir/state"
backend_port=8100
frontend_port=5273

usage() {
  echo "Usage: scripts/playwright-isolated.sh {start|status|stop}" >&2
}

prepare_runtime_dir() {
  if [[ -L "$runtime_dir" ]]; then
    echo "Refusing to use symlinked runtime directory: $runtime_dir" >&2
    exit 1
  fi
  mkdir -p -m 700 "$runtime_dir"
  chmod 700 "$runtime_dir"
}

load_state() {
  if [[ ! -f "$state_file" ]]; then
    echo "The isolated Playwright environment is not running." >&2
    return 1
  fi
  # The file is created by this script in a user-only runtime directory.
  # shellcheck disable=SC1090
  source "$state_file"
}

port_available() {
  "$root_dir/.venv/bin/python" - "$1" <<'PY'
import socket
import sys

with socket.socket() as socket_to_test:
    try:
        socket_to_test.bind(("127.0.0.1", int(sys.argv[1])))
    except OSError:
        raise SystemExit(1)
PY
}

process_belongs_to_fixture() {
  local process_id="$1"
  local expected_name="$2"
  local command
  command="$(ps -p "$process_id" -o args= 2>/dev/null || true)"
  [[ "$command" == *"$expected_name:$workspace"* ]]
}

stop_process_group() {
  local process_id="$1"
  local expected_name="$2"
  local child_pid_file="$3"
  local child_process_id=""
  if ! kill -0 "$process_id" 2>/dev/null; then
    return
  fi
  if ! process_belongs_to_fixture "$process_id" "$expected_name"; then
    echo "Refusing to stop process $process_id because it is not this isolated fixture." >&2
    return
  fi
  if [[ -f "$child_pid_file" ]]; then
    child_process_id="$(<"$child_pid_file")"
    if [[ "$child_process_id" =~ ^[0-9]+$ ]] && [[ "$(ps -p "$child_process_id" -o ppid= 2>/dev/null | tr -d ' ')" == "$process_id" ]]; then
      kill -TERM "$child_process_id" 2>/dev/null || true
    fi
  fi
  kill -TERM -- "-$process_id" 2>/dev/null || true
  for _ in {1..30}; do
    kill -0 "$process_id" 2>/dev/null || return 0
    sleep 0.1
  done
  if process_belongs_to_fixture "$process_id" "$expected_name"; then
    kill -KILL -- "-$process_id" 2>/dev/null || true
  fi
  return 0
}

start() {
  prepare_runtime_dir
  if [[ -f "$state_file" ]]; then
    echo "An isolated Playwright environment is already recorded. Run '$0 status' or '$0 stop'." >&2
    exit 1
  fi
  if ! port_available "$backend_port" || ! port_available "$frontend_port"; then
    echo "Ports $backend_port and $frontend_port must both be free for the isolated Playwright environment." >&2
    exit 1
  fi

  workspace="$(mktemp -d "${TMPDIR:-/tmp}/toistokone-playwright.XXXXXX")"
  if ! "$root_dir/.venv/bin/python" -m backend.playwright_fixture --workspace "$workspace"; then
    rm -rf "$workspace"
    exit 1
  fi

  (
    cd "$root_dir"
    exec setsid bash -c 'env CONTENT_DB_PATH="$2" USER_DB_PATH="$3" APP_ENV=development ALLOWED_HOSTS=localhost,127.0.0.1 ADMIN_USERNAME=playwright "$1" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8100 & child="$!"; echo "$child" > "$4"; wait "$child"' \
      "toistokone-playwright-backend:$workspace" "$root_dir/.venv/bin/python" "$workspace/data/content.sqlite" "$workspace/data/users.sqlite" "$workspace/backend-child.pid"
  ) >"$workspace/backend.log" 2>&1 &
  backend_pid=$!
  (
    cd "$root_dir"
    exec setsid bash -c 'env VITE_DEV_PORT=5273 VITE_API_PROXY_TARGET=http://127.0.0.1:8100 npm --prefix frontend run dev & child="$!"; echo "$child" > "$1"; wait "$child"' \
      "toistokone-playwright-frontend:$workspace" "$workspace/frontend-child.pid"
  ) >"$workspace/frontend.log" 2>&1 &
  frontend_pid=$!
  cat >"$state_file" <<EOF
workspace=$workspace
backend_pid=$backend_pid
frontend_pid=$frontend_pid
EOF

  for _ in {1..100}; do
    if curl --fail --silent --show-error "http://127.0.0.1:$backend_port/api/health" >/dev/null 2>&1 \
      && curl --fail --silent --show-error "http://127.0.0.1:$frontend_port" >/dev/null 2>&1; then
      echo "Isolated Playwright environment is ready: http://127.0.0.1:$frontend_port"
      echo "Test sign-in: playwright / playwright-test-password"
      echo "Stop it with: $0 stop"
      return
    fi
    sleep 0.1
  done
  echo "The isolated environment did not become ready. Logs: $workspace" >&2
  stop
  exit 1
}

status() {
  prepare_runtime_dir
  load_state || exit 1
  if process_belongs_to_fixture "$backend_pid" toistokone-playwright-backend \
    && process_belongs_to_fixture "$frontend_pid" toistokone-playwright-frontend \
    && curl --fail --silent "http://127.0.0.1:$backend_port/api/health" >/dev/null \
    && curl --fail --silent "http://127.0.0.1:$frontend_port" >/dev/null; then
    echo "Isolated Playwright environment is running: http://127.0.0.1:$frontend_port"
    echo "Workspace: $workspace"
    return
  fi
  echo "The recorded isolated Playwright environment is not healthy. Run '$0 stop' to clean it up." >&2
  exit 1
}

stop() {
  prepare_runtime_dir
  load_state || exit 0
  if [[ "$workspace" != /tmp/toistokone-playwright.* ]]; then
    echo "Refusing to remove an unexpected fixture workspace: $workspace" >&2
    exit 1
  fi
  stop_process_group "$frontend_pid" toistokone-playwright-frontend "$workspace/frontend-child.pid"
  stop_process_group "$backend_pid" toistokone-playwright-backend "$workspace/backend-child.pid"
  rm -rf "$workspace"
  rm -f "$state_file"
  rmdir "$runtime_dir" 2>/dev/null || true
  echo "Isolated Playwright environment stopped."
}

case "${1:-}" in
  start) start ;;
  status) status ;;
  stop) stop ;;
  *) usage; exit 2 ;;
esac
