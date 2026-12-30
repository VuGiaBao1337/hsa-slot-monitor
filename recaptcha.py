"""Manual reCAPTCHA token coordinator for HSA Exam Slot Monitor.

Acquiring ``X-Recaptcha-Token`` (only needed if auth + reCAPTCHA are enabled on HSA)
is a manual user-driven flow:
1. Optional one-time fallback from the ``HSA_RECAPTCHA`` environment variable.
2. Live manual delivery via Discord command ``/recaptcha <token>`` or ``!recaptcha <token>``.

No automated CAPTCHA solving or bypassing is performed.
"""

from __future__ import annotations

import asyncio
import importlib.util
import logging
import os
import time
from typing import Any

logger = logging.getLogger("hsa_monitor.recaptcha")

HSA_LOGIN_URL = "https://id.hsa.edu.vn"


def is_playwright_available() -> bool:
    """Return True if optional Playwright package is installed."""
    return importlib.util.find_spec("playwright") is not None


def mask_token(token: str) -> str:
    """Return a log-safe masked preview of a reCAPTCHA token."""
    cleaned = token.strip()
    if len(cleaned) <= 12:
        return "***"
    return f"{cleaned[:6]}...{cleaned[-4:]} (len={len(cleaned)})"


def build_manual_instructions(reason: str = "") -> str:
    """Build concise Vietnamese Markdown instructions for Discord /recaptcha."""
    header = "🔐 **Cần X-Recaptcha-Token để đăng nhập HSA**"
    if reason:
        header = f"{header}\n*Lý do: {reason}*"

    return (
        f"{header}\n\n"
        "**Cách lấy token thủ công:**\n"
        f"1. Mở trình duyệt Chrome và truy cập `{HSA_LOGIN_URL}`\n"
        "2. Mở **DevTools (F12)** → tab **Network** (chọn Fetch/XHR)\n"
        "3. Hoàn thành đăng nhập trên trang web\n"
        "4. Chọn request `login` (`/v1/auth/login` hoặc `sign-in`) → **Request Headers**\n"
        "5. Sao chép giá trị của header `x-recaptcha-token`\n"
        "6. Gửi lệnh cho Discord Bot:\n"
        "`/recaptcha token:<token_vừa_copy>` hoặc `!recaptcha <token_vừa_copy>`\n\n"
        "*Lưu ý: Token reCAPTCHA hết hạn nhanh (~1-2 phút), hãy gửi ngay sau khi copy.*"
    )


class RecaptchaCoordinator:
    """Coordinates manual ``X-Recaptcha-Token`` acquisition without blocking the loop."""

    def __init__(self, env_var: str = "HSA_RECAPTCHA") -> None:
        self._env_var = env_var
        self._used_env_tokens: set[str] = set()
        self._pending_future: asyncio.Future[str] | None = None
        self._queued_token: str | None = None
        self._awaiting_since: float | None = None
        self._awaiting_reason: str = ""
        self._playwright_available = is_playwright_available()
        logger.debug(
            "RecaptchaCoordinator initialized (playwright_installed=%s)",
            self._playwright_available,
        )

    @property
    def is_awaiting(self) -> bool:
        return self._pending_future is not None and not self._pending_future.done()

    @property
    def awaiting_since(self) -> float | None:
        return self._awaiting_since

    @property
    def awaiting_reason(self) -> str:
        return self._awaiting_reason

    def status_dict(self) -> dict[str, Any]:
        return {
            "awaiting_token": self.is_awaiting,
            "awaiting_since": self._awaiting_since,
            "reason": self._awaiting_reason if self.is_awaiting else "",
            "has_queued_token": self._queued_token is not None,
            "playwright_available": self._playwright_available,
            "mode": "manual_discord",
        }

    def consume_env_token(self) -> str | None:
        raw = os.getenv(self._env_var, "").strip()
        if not raw:
            return None
        if raw in self._used_env_tokens:
            return None
        self._used_env_tokens.add(raw)
        logger.info("Using fallback token from %s (%s)", self._env_var, mask_token(raw))
        return raw

    def submit_token(self, token: str) -> tuple[bool, str]:
        cleaned = token.strip()
        if not cleaned:
            return False, "Token trống. Hãy gửi đúng định dạng: !recaptcha <token>"
        if len(cleaned) < 20:
            return False, "Token quá ngắn, có vẻ chưa copy đủ giá trị header x-recaptcha-token."

        logger.info("Received manual X-Recaptcha-Token (%s)", mask_token(cleaned))

        if self._pending_future is not None and not self._pending_future.done():
            self._pending_future.set_result(cleaned)
            self._awaiting_since = None
            self._awaiting_reason = ""
            return True, "Đã nhận token và đang tiến hành đăng nhập lại..."

        self._queued_token = cleaned
        return True, "Đã lưu token. Bot sẽ sử dụng token này cho lần đăng nhập tiếp theo."

    def pop_queued_token(self) -> str | None:
        token = self._queued_token
        self._queued_token = None
        return token

    async def wait_for_token(
        self,
        reason: str = "Phiên đăng nhập hết hạn",
        timeout: float | None = None,
        stop_event: asyncio.Event | None = None,
    ) -> str | None:
        queued = self.pop_queued_token()
        if queued:
            return queued

        env_token = self.consume_env_token()
        if env_token:
            return env_token

        loop = asyncio.get_running_loop()
        if self._pending_future is None or self._pending_future.done():
            self._pending_future = loop.create_future()
        self._awaiting_since = time.time()
        self._awaiting_reason = reason

        logger.warning("Waiting for manual X-Recaptcha-Token via Discord (reason=%s)", reason)

        wait_tasks: list[asyncio.Task[Any]] = [asyncio.ensure_future(self._pending_future)]
        stop_task: asyncio.Task[bool] | None = None
        if stop_event is not None:
            stop_task = asyncio.create_task(stop_event.wait())
            wait_tasks.append(stop_task)

        try:
            done, _ = await asyncio.wait(
                wait_tasks,
                timeout=timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if stop_task is not None and stop_task in done:
                return None
            if wait_tasks[0] in done and not wait_tasks[0].cancelled():
                return wait_tasks[0].result()
            return None
        finally:
            if stop_task is not None and not stop_task.done():
                stop_task.cancel()
                try:
                    await stop_task
                except asyncio.CancelledError:
                    pass
            if self._pending_future is not None and self._pending_future.done():
                self._awaiting_since = None
                self._awaiting_reason = ""

    def cancel_wait(self) -> None:
        if self._pending_future is not None and not self._pending_future.done():
            self._pending_future.cancel()
        self._awaiting_since = None
        self._awaiting_reason = ""
