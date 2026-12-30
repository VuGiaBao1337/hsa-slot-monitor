"""Async entrypoint for HSA Exam Slot Monitor (Multi-Account + Discord Bot).

Runs three concurrent components in a single asyncio event loop:
1. FastAPI + Uvicorn local dashboard (127.0.0.1:8000)
2. Discord Gateway WebSocket loop (Slash Commands + !prefix commands)
3. Parallel HSA exam slot scanner loop
"""

from __future__ import annotations

import asyncio
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import signal
import sys

import uvicorn

from src.bot import HSAMonitorBot
from src.config import BotConfig
from src.dashboard import create_dashboard_app

logger = logging.getLogger("hsa_monitor.main")


def load_env_file(env_path: Path) -> None:
    """Load key=value pairs from .env without overriding existing process env vars."""
    if not env_path.is_file():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path=env_path, override=False)
        return
    except ImportError:
        pass

    # Fallback parser if python-dotenv is unavailable
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def setup_logging(log_dir: Path) -> None:
    """Configure console + rotating file logging (no print() used anywhere)."""
    level_name = os.getenv("LOG_LEVEL", "INFO").upper().strip()
    level = getattr(logging, level_name, logging.INFO)

    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "hsa_monitor.log"

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(console_handler)
    root.addHandler(file_handler)

    # Keep third-party HTTP access logs concise
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)


async def run_app() -> None:
    base_dir = Path(__file__).resolve().parent
    load_env_file(base_dir / ".env")
    setup_logging(base_dir)

    try:
        config = BotConfig.from_env()
    except ValueError as exc:
        logger.critical("Configuration error: %s", exc)
        raise SystemExit(1) from exc

    # Resolve relative DB path next to main.py so tmux/cwd differences never split state
    db_path = Path(config.db_path)
    if not db_path.is_absolute():
        config.db_path = str(base_dir / db_path)

    bot = HSAMonitorBot(config=config)
    await bot.start()

    app = create_dashboard_app(bot)
    uv_config = uvicorn.Config(
        app=app,
        host=config.dashboard_host,
        port=config.dashboard_port,
        log_config=None,
        access_log=False,
    )
    server = uvicorn.Server(uv_config)
    # Disable uvicorn's own signal handlers so we coordinate graceful shutdown centrally
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

    shutdown_event = asyncio.Event()

    def _request_shutdown(sig_name: str) -> None:
        if not shutdown_event.is_set():
            logger.info("Received signal %s — shutting down gracefully...", sig_name)
            shutdown_event.set()
            server.should_exit = True
            bot._stop_event.set()
            bot._wake_event.set()
            bot.recaptcha.cancel_wait()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _request_shutdown, sig.name)
        except NotImplementedError:
            pass

    logger.info(
        "Starting HSA Exam Slot Monitor | Dashboard: http://%s:%d | DB: %s",
        config.dashboard_host,
        config.dashboard_port,
        config.db_path,
    )

    server_task = asyncio.create_task(server.serve(), name="uvicorn_dashboard")
    dc_task = asyncio.create_task(bot.discord_gateway_loop(), name="discord_gateway")
    dc_log_task = asyncio.create_task(bot.discord_log_flush_loop(), name="discord_log_stream")
    scan_task = asyncio.create_task(bot.scan_loop(), name="hsa_scan_loop")
    tasks = [server_task, dc_task, dc_log_task, scan_task]

    try:
        done, pending = await asyncio.wait(
            tasks,
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in done:
            if not task.cancelled() and task.exception() is not None:
                logger.error(
                    "Task %s exited unexpectedly: %s",
                    task.get_name(),
                    task.exception(),
                    exc_info=task.exception(),
                )
        server.should_exit = True
        bot._stop_event.set()
        bot._wake_event.set()
        bot.recaptcha.cancel_wait()

        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
    finally:
        await bot.close()
        logger.info("HSA Exam Slot Monitor exited cleanly.")


async def run_check() -> int:
    """Quick preflight check (`python main.py --check`) for config, Pillow, and live HSA API."""
    base_dir = Path(__file__).resolve().parent
    load_env_file(base_dir / ".env")
    setup_logging(base_dir)

    logger.info("=== HSA Exam Slot Monitor — Preflight Check ===")
    try:
        config = BotConfig.from_env()
        logger.info(
            "[OK] .env config loaded (mode=%s, discord_bot=%s, webhook=%s, profiles=%s)",
            config.api_mode,
            bool(config.discord_token),
            bool(config.discord_webhook_url),
            ",".join(config.default_profiles),
        )
    except ValueError as exc:
        logger.error("[FAIL] Config error: %s", exc)
        return 1

    try:
        import PIL  # noqa: F401

        logger.info("[OK] Pillow installed — Dashboard photo formatter ready")
    except ImportError:
        logger.warning("[WARN] Pillow not installed — run `pip install Pillow` to use photo formatter")

    db_path = Path(config.db_path)
    if not db_path.is_absolute():
        config.db_path = str(base_dir / db_path)

    bot = HSAMonitorBot(config=config)
    try:
        await bot.start()
        res = await bot.run_scan_once(triggered_by="preflight_check")
        if res.get("status") == "ok":
            logger.info(
                "[OK] Live HSA API reachable: slots=%d available=%d duration=%.2fs skew=%sms",
                res["slots"],
                res["available"],
                res["duration"],
                f"{bot._clock_skew_ms:+.0f}" if bot._clock_skew_ms is not None else "n/a",
            )
            return 0
        logger.error("[FAIL] Live HSA scan returned: %s", res)
        return 1
    finally:
        await bot.close()


def run_setup_wizard() -> int:
    """Zero-file-editing interactive first-run wizard (`python3 main.py --setup`).

    Only asks for the 3 Discord identifiers needed to connect; every other setting
    (profiles, filters, pairs, scan speed, live log streaming) is configured inside Discord.
    """
    base_dir = Path(__file__).resolve().parent
    env_path = base_dir / ".env"

    sys.stdout.write("\n=== HSA Exam Slot Monitor — Setup Nhanh (Không cần sửa file) ===\n")
    sys.stdout.write("Chỉ cần dán 3 thông tin Discord bên dưới. Mọi cấu hình còn lại\n")
    sys.stdout.write("(tài khoản, địa điểm, ca đẹp, tốc độ quét, log) đều chỉnh trực tiếp trong Discord!\n\n")
    sys.stdout.flush()

    token = input("1/2 Dán DISCORD_TOKEN (Bot Token từ Developer Portal): ").strip()
    if not token:
        sys.stdout.write("[LỖI] DISCORD_TOKEN không được để trống.\n")
        return 1

    channel_id = input("2/2 Dán DISCORD_CHANNEL_ID (Enter để bot TỰ TẠO kênh khi bạn mời vào server!): ").strip()
    uid = input("Dán DISCORD_UID (Enter để bot TỰ NHẬN chủ server làm Owner!): ").strip()
    log_mode = input("Tự đẩy log về Discord? [info=mọi log / warning=cảnh báo+lỗi / off] (Enter = info): ").strip().lower()
    if log_mode not in ("info", "warning", "error", "off"):
        log_mode = "info"

    env_content = (
        "# Generated automatically by `python3 main.py --setup`\n"
        "# Mọi thiết lập khác hãy chỉnh trực tiếp bằng lệnh /today, /config, /logs, /profiles, /filter, /pair trong Discord!\n"
        f"DISCORD_TOKEN={token}\n"
        f"DISCORD_CHANNEL_ID={channel_id}\n"
        f"DISCORD_UID={uid}\n"
        "AUTO_SETUP_SERVER=true\n"
        f"LOG_STREAM_LEVEL={log_mode}\n"
        "DEFAULT_PROFILES=acc1\n"
        "TARGET_PAIRS=702+704,703+705\n"
        "TERMUX_AUTO_OPEN_URL=false\n"
    )
    env_path.write_text(env_content, encoding="utf-8")
    try:
        os.chmod(env_path, 0o600)
    except OSError:
        pass

    sys.stdout.write(f"\n[OK] Đã lưu {env_path} thành công! Chế độ đẩy log Discord: {log_mode}\n")
    sys.stdout.write("Từ giờ bạn không cần sửa bất kỳ file nào nữa — mở Discord gõ /help, /config, /logs là xong!\n\n")
    sys.stdout.flush()
    return 0


def main() -> None:
    if "--setup" in sys.argv[1:]:
        raise SystemExit(run_setup_wizard())
    if "--check" in sys.argv[1:]:
        raise SystemExit(asyncio.run(run_check()))
    try:
        asyncio.run(run_app())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
