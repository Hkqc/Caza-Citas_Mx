"""
notifier.py — Integración con la Bot API de Telegram.
Envía mensajes de texto y fotos (capturas de pantalla como evidencia).
"""

import httpx
from pathlib import Path
from typing import Optional


class TelegramNotifier:
    BASE_URL = "https://api.telegram.org/bot{token}/{method}"

    def __init__(self, token: str, chat_id: str):
        self.token = token
        self.chat_id = chat_id
        self._client = httpx.AsyncClient(timeout=30)

    def _url(self, method: str) -> str:
        return self.BASE_URL.format(token=self.token, method=method)

    async def send_message(self, text: str, parse_mode: str = "HTML") -> bool:
        """Envía un mensaje de texto al chat configurado."""
        try:
            resp = await self._client.post(
                self._url("sendMessage"),
                json={
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": parse_mode,
                },
            )
            resp.raise_for_status()
            return True
        except Exception as e:
            return False

    async def send_photo(
        self,
        photo_path: Path,
        caption: str = "",
        parse_mode: str = "HTML",
    ) -> bool:
        """Envía una foto (captura de pantalla) al chat configurado."""
        try:
            with open(photo_path, "rb") as f:
                resp = await self._client.post(
                    self._url("sendPhoto"),
                    data={
                        "chat_id": self.chat_id,
                        "caption": caption,
                        "parse_mode": parse_mode,
                    },
                    files={"photo": ("screenshot.png", f, "image/png")},
                )
            resp.raise_for_status()
            return True
        except Exception as e:
            return False

    async def test_connection(self) -> tuple[bool, str]:
        """Verifica que el token y chat_id sean válidos."""
        try:
            resp = await self._client.get(self._url("getMe"))
            resp.raise_for_status()
            bot_info = resp.json()
            bot_name = bot_info["result"]["first_name"]
            return True, bot_name
        except Exception as e:
            return False, str(e)

    async def close(self):
        await self._client.aclose()

    async def notify_found(
        self,
        modulo: str,
        screenshot_path: Optional[Path] = None,
    ) -> None:
        """Notificación principal cuando se detectan citas disponibles."""
        emoji = "🚨"
        message = (
            f"{emoji} <b>¡CITA DISPONIBLE EN EL SAT!</b> {emoji}\n\n"
            f"📍 <b>Módulo:</b> {modulo}\n"
            f"🕐 Revisa el portal ahora antes de que se agoten.\n\n"
            f"🔗 <a href='https://citas.sat.gob.mx/'>citas.sat.gob.mx</a>"
        )

        if screenshot_path and screenshot_path.exists():
            await self.send_photo(photo_path=screenshot_path, caption=message)
        else:
            await self.send_message(text=message)

    async def notify_error(self, error_msg: str) -> None:
        """Notifica errores críticos."""
        message = (
            f"⚠️ <b>Error en Caza-Citas MX</b>\n\n"
            f"<code>{error_msg[:300]}</code>"
        )
        await self.send_message(text=message)
