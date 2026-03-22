"""
main.py — Entry point de Caza-Citas MX.
TUI en tiempo real con Rich + motor de polling asíncrono.

Uso:
  python main.py              # Monitoreo continuo
  python main.py --setup      # Reconfigurar credenciales
  python main.py --test       # Probar conexión a Telegram
"""

import asyncio
import argparse
import sys
from datetime import datetime
from collections import deque
from pathlib import Path

from rich.console import Console
from rich.live import Live
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

from config import load_config, save_config, validate_config, prompt_setup
from scraper import SATScraper
from notifier import TelegramNotifier

# ── Constantes de presentación ───────────────────────────────────────────────
APP_NAME = "Caza-Citas MX"
APP_VERSION = "1.0.0"
MAX_LOG_LINES = 20

console = Console()

# ── TUI Layout ───────────────────────────────────────────────────────────────

def build_header() -> Panel:
    title = Text(justify="center")
    title.append(f" {APP_NAME} ", style="bold white on dark_red")
    title.append(f" v{APP_VERSION}", style="dim")
    return Panel(title, box=box.HEAVY, style="red")


def build_status_panel(cfg: dict, status: str, attempts: int, found: int) -> Panel:
    table = Table(box=None, show_header=False, padding=(0, 1))
    table.add_column("Key", style="bold cyan", width=18)
    table.add_column("Value", style="white")

    table.add_row("RFC",     cfg.get("rfc", "—"))
    table.add_row("Estado",  cfg.get("estado", "—"))
    table.add_row("Módulo",  cfg.get("modulo", "—"))
    table.add_row("Intervalo", f"{cfg.get('intervalo_minutos', 5)} min")
    table.add_row("Intentos", str(attempts))
    table.add_row("Encontradas", f"[bold green]{found}[/]" if found else "0")

    status_color = {
        "esperando": "yellow",
        "buscando":  "blue",
        "encontrado": "bold green",
        "error":     "bold red",
    }.get(status, "white")

    table.add_row("Estado actual", f"[{status_color}]{status.upper()}[/]")

    return Panel(table, title="[bold]Configuración & Estado[/]", border_style="cyan", box=box.ROUNDED)


def build_log_panel(logs: deque) -> Panel:
    text = Text()
    for ts, level, msg in logs:
        color = {
            "info":    "white",
            "success": "bold green",
            "warn":    "yellow",
            "error":   "bold red",
        }.get(level, "white")
        text.append(f"[{ts}] ", style="dim")
        text.append(f"{msg}\n", style=color)
    return Panel(text, title="[bold]Log de actividad[/]", border_style="green", box=box.ROUNDED)


def make_layout(cfg: dict, logs: deque, status: str, attempts: int, found: int) -> Layout:
    layout = Layout()
    layout.split_column(
        Layout(build_header(), size=3),
        Layout(name="body"),
    )
    layout["body"].split_row(
        Layout(build_status_panel(cfg, status, attempts, found), name="status", ratio=1),
        Layout(build_log_panel(logs), name="log", ratio=2),
    )
    return layout


# ── Motor de polling ─────────────────────────────────────────────────────────

class CazaCitas:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.logs: deque = deque(maxlen=MAX_LOG_LINES)
        self.attempts = 0
        self.found = 0
        self.status = "esperando"
        self._stop_event = asyncio.Event()

        self.scraper = SATScraper(
            rfc=cfg["rfc"],
            estado=cfg["estado"],
            modulo=cfg["modulo"],
            headless=cfg.get("headless", True),
            log_callback=self._log,
        )
        self.notifier = TelegramNotifier(
            token=cfg["telegram_token"],
            chat_id=cfg["telegram_chat_id"],
        )

    def _log(self, msg: str, level: str = "info") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.logs.append((ts, level, msg))

    async def run(self) -> None:
        self._log(f"Iniciando {APP_NAME}...", "info")
        await self.scraper.start()
        interval = self.cfg.get("intervalo_minutos", 5) * 60
        restart_every = 10  # reiniciar navegador cada N intentos

        try:
            with Live(
                make_layout(self.cfg, self.logs, self.status, self.attempts, self.found),
                console=console,
                refresh_per_second=2,
                screen=True,
            ) as live:
                while not self._stop_event.is_set():
                    self.status = "buscando"
                    self.attempts += 1
                    live.update(
                        make_layout(self.cfg, self.logs, self.status, self.attempts, self.found)
                    )

                    disponible, screenshot = await self.scraper.check_availability()

                    if disponible:
                        self.status = "encontrado"
                        self.found += 1
                        self._log("¡CITA DISPONIBLE! Notificando por Telegram...", "success")
                        live.update(
                            make_layout(self.cfg, self.logs, self.status, self.attempts, self.found)
                        )
                        await self.notifier.notify_found(
                            modulo=self.cfg["modulo"],
                            screenshot_path=screenshot,
                        )
                        self._log("Notificación enviada. Esperando antes del siguiente intento...", "success")
                    else:
                        self.status = "esperando"

                    # Reiniciar navegador periódicamente para evitar bloqueos
                    if self.attempts % restart_every == 0:
                        self._log(f"Reinicio preventivo del navegador (intento #{self.attempts})", "warn")
                        await self.scraper.restart_browser()

                    live.update(
                        make_layout(self.cfg, self.logs, self.status, self.attempts, self.found)
                    )

                    # Espera con visualización de cuenta regresiva
                    self._log(f"Siguiente revisión en {self.cfg['intervalo_minutos']} min.", "info")
                    for remaining in range(interval, 0, -5):
                        if self._stop_event.is_set():
                            break
                        live.update(
                            make_layout(self.cfg, self.logs, self.status, self.attempts, self.found)
                        )
                        await asyncio.sleep(min(5, remaining))

        except KeyboardInterrupt:
            pass
        finally:
            self._log("Cerrando Caza-Citas MX...", "warn")
            await self.scraper.close()
            await self.notifier.close()


# ── Comando: test de Telegram ─────────────────────────────────────────────────

async def test_telegram(cfg: dict) -> None:
    console.print("\n[bold]Probando conexión con Telegram...[/]")
    notifier = TelegramNotifier(cfg["telegram_token"], cfg["telegram_chat_id"])
    ok, info = await notifier.test_connection()
    if ok:
        console.print(f"[green]✔  Bot conectado: {info}[/]")
        sent = await notifier.send_message(
            "✅ <b>Caza-Citas MX</b> — Prueba de conexión exitosa."
        )
        console.print("[green]✔  Mensaje de prueba enviado.[/]" if sent else "[red]✘  No se pudo enviar el mensaje.[/]")
    else:
        console.print(f"[red]✘  Error: {info}[/]")
    await notifier.close()


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description=f"{APP_NAME} — Monitor de citas SAT con alertas Telegram",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument("--setup", action="store_true", help="Reconfigurar credenciales")
    parser.add_argument("--test",  action="store_true", help="Probar bot de Telegram")
    args = parser.parse_args()

    if args.setup:
        prompt_setup(console)
        sys.exit(0)

    cfg = load_config()
    missing = validate_config(cfg)

    if missing:
        console.print(f"[yellow]⚠  Configuración incompleta. Campos faltantes: {', '.join(missing)}[/]")
        cfg = prompt_setup(console)

    if args.test:
        asyncio.run(test_telegram(cfg))
        sys.exit(0)

    # Banner de inicio
    console.print(
        Panel.fit(
            f"[bold red]{APP_NAME} v{APP_VERSION}[/]\n"
            f"[dim]RFC: {cfg['rfc']} | Módulo: {cfg['modulo']}[/]\n"
            f"[dim]Presiona Ctrl+C para detener.[/]",
            border_style="red",
        )
    )

    cazador = CazaCitas(cfg)
    try:
        asyncio.run(cazador.run())
    except KeyboardInterrupt:
        console.print("\n[yellow]Detenido por el usuario.[/]")


if __name__ == "__main__":
    main()
