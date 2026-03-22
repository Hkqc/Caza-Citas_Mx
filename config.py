"""
config.py — Gestión de configuración persistente en JSON.
"""

import json
import os
from pathlib import Path
from typing import Optional

CONFIG_FILE = Path(__file__).parent / "config.json"

DEFAULT_CONFIG = {
    "rfc": "",
    "estado": "",
    "modulo": "",
    "telegram_token": "",
    "telegram_chat_id": "",
    "intervalo_minutos": 5,
    "headless": True,
    "max_reintentos": 3,
}


def load_config() -> dict:
    """Carga la configuración desde config.json. Crea el archivo si no existe."""
    if not CONFIG_FILE.exists():
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG.copy()

    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Rellenar claves faltantes con defaults
    merged = {**DEFAULT_CONFIG, **data}
    return merged


def save_config(config: dict) -> None:
    """Persiste la configuración en config.json."""
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def validate_config(config: dict) -> list[str]:
    """Devuelve lista de campos requeridos vacíos."""
    required = ["rfc", "estado", "modulo", "telegram_token", "telegram_chat_id"]
    return [k for k in required if not config.get(k)]


def prompt_setup(console) -> dict:
    """Solicita al usuario los datos de configuración de forma interactiva."""
    from rich.prompt import Prompt, IntPrompt

    console.print("\n[bold yellow]⚙  Configuración inicial de Caza-Citas MX[/]\n")

    config = load_config()

    config["rfc"] = Prompt.ask(
        "[cyan]RFC del contribuyente[/]",
        default=config["rfc"] or "",
    ).strip().upper()

    config["estado"] = Prompt.ask(
        "[cyan]Estado (ej: Ciudad de México)[/]",
        default=config["estado"] or "",
    ).strip()

    config["modulo"] = Prompt.ask(
        "[cyan]Módulo / Sede SAT (ej: Módulo Centro CDMX)[/]",
        default=config["modulo"] or "",
    ).strip()

    config["telegram_token"] = Prompt.ask(
        "[cyan]Token del Bot de Telegram[/]",
        default=config["telegram_token"] or "",
        password=True,
    ).strip()

    config["telegram_chat_id"] = Prompt.ask(
        "[cyan]Chat ID de Telegram[/]",
        default=config["telegram_chat_id"] or "",
    ).strip()

    config["intervalo_minutos"] = IntPrompt.ask(
        "[cyan]Intervalo de revisión (minutos)[/]",
        default=config.get("intervalo_minutos", 5),
    )

    headless_str = Prompt.ask(
        "[cyan]Modo headless (sin ventana)[/]",
        choices=["s", "n"],
        default="s" if config.get("headless", True) else "n",
    )
    config["headless"] = headless_str == "s"

    save_config(config)
    console.print("\n[bold green]✔  Configuración guardada.[/]\n")
    return config
