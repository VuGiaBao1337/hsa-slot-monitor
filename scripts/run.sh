#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SESSION_NAME="hsa-bot"
PYTHON_BIN="${PYTHON_BIN:-python3}"

acquire_wakelock() {
    if command -v termux-wake-lock >/dev/null 2>&1; then
        termux-wake-lock || true
        echo "[INFO] Acquired termux-wake-lock."
    fi
}

release_wakelock() {
    if command -v termux-wake-unlock >/dev/null 2>&1; then
        termux-wake-unlock || true
        echo "[INFO] Released termux-wake-unlock."
    fi
}

check_env() {
    if [[ ! -f "${SCRIPT_DIR}/.env" ]]; then
        echo "[INFO] Chưa có .env — mở trình cài đặt nhanh 3 bước (không cần sửa file)..."
        "${PYTHON_BIN}" "${SCRIPT_DIR}/main.py" --setup
    fi
}

cmd_start() {
    check_env
    if ! command -v tmux >/dev/null 2>&1; then
        echo "[ERROR] tmux is not installed."
        echo "        Install on Termux: pkg install tmux"
        echo "        Or run in foreground: ./run.sh fg"
        exit 1
    fi

    if tmux has-session -t "${SESSION_NAME}" 2>/dev/null; then
        echo "[INFO] Session '${SESSION_NAME}' is already running."
        echo "       Attach: ./run.sh attach  |  Logs: ./run.sh logs"
        exit 0
    fi

    acquire_wakelock
    tmux new-session -d -s "${SESSION_NAME}" -c "${SCRIPT_DIR}" \
        "exec ${PYTHON_BIN} main.py"

    echo "[OK] HSA Exam Slot Monitor started in tmux session '${SESSION_NAME}'."
    echo "     Dashboard : http://127.0.0.1:8000"
    echo "     Attach    : ./run.sh attach  (detach with Ctrl+B then D)"
    echo "     Logs      : ./run.sh logs"
    echo "     Stop      : ./run.sh stop"
}

cmd_fg() {
    check_env
    acquire_wakelock
    trap release_wakelock EXIT INT TERM
    cd "${SCRIPT_DIR}"
    exec "${PYTHON_BIN}" main.py
}

cmd_stop() {
    if command -v tmux >/dev/null 2>&1 && tmux has-session -t "${SESSION_NAME}" 2>/dev/null; then
        tmux send-keys -t "${SESSION_NAME}" C-c
        sleep 2
        if tmux has-session -t "${SESSION_NAME}" 2>/dev/null; then
            tmux kill-session -t "${SESSION_NAME}"
        fi
        echo "[OK] Stopped tmux session '${SESSION_NAME}'."
    else
        echo "[INFO] Session '${SESSION_NAME}' is not running."
    fi
    release_wakelock
}

cmd_attach() {
    if ! command -v tmux >/dev/null 2>&1; then
        echo "[ERROR] tmux is not installed."
        exit 1
    fi
    exec tmux attach-session -t "${SESSION_NAME}"
}

cmd_status() {
    if command -v tmux >/dev/null 2>&1 && tmux has-session -t "${SESSION_NAME}" 2>/dev/null; then
        echo "[RUNNING] tmux session '${SESSION_NAME}' is active."
        echo "          Dashboard: http://127.0.0.1:8000"
    else
        echo "[STOPPED] tmux session '${SESSION_NAME}' is not running."
    fi
}

cmd_logs() {
    LOG_FILE="${SCRIPT_DIR}/hsa_monitor.log"
    if [[ ! -f "${LOG_FILE}" ]]; then
        echo "[INFO] Log file not created yet: ${LOG_FILE}"
        exit 0
    fi
    exec tail -n 80 -f "${LOG_FILE}"
}

ACTION="${1:-start}"
case "${ACTION}" in
    setup)  "${PYTHON_BIN}" "${SCRIPT_DIR}/main.py" --setup ;;
    start)  cmd_start ;;
    fg)     cmd_fg ;;
    stop)   cmd_stop ;;
    attach) cmd_attach ;;
    status) cmd_status ;;
    logs)   cmd_logs ;;
    *)
        echo "Usage: $0 {setup|start|fg|stop|attach|status|logs}"
        exit 1
        ;;
esac
