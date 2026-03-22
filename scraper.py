"""
scraper.py — Motor de scraping con Playwright para el portal del SAT.
Navega a citas.sat.gob.mx y detecta disponibilidad de citas.
"""

import asyncio
import random
from datetime import datetime
from pathlib import Path
from typing import Optional, Callable

from playwright.async_api import (
    async_playwright,
    Page,
    Browser,
    BrowserContext,
    TimeoutError as PWTimeout,
)

# ── Constantes del portal SAT ────────────────────────────────────────────────
SAT_URL = "https://citas.sat.gob.mx/"
SCREENSHOTS_DIR = Path(__file__).parent / "screenshots"

# Selectores (actualizar si el SAT cambia su markup)
SEL_REGISTRAR_CITA  = "a[href*='registrar'], button:has-text('Registrar Cita')"
SEL_RFC_INPUT       = "input[id*='rfc'], input[name*='rfc'], input[placeholder*='RFC']"
SEL_CONTINUAR       = "button:has-text('Continuar'), input[value='Continuar']"
SEL_ESTADO_SELECT   = "select[id*='estado'], select[name*='estado']"
SEL_MODULO_SELECT   = "select[id*='modulo'], select[name*='modulo'], select[id*='oficina']"
SEL_FECHA_DISPONIBLE = (
    "td.disponible, "
    "td[class*='available'], "
    "div[class*='available'], "
    "button[class*='disponible'], "
    "span[class*='disponible'], "
    ".fc-day:not(.fc-day-disabled):not(.fc-past)"   # FullCalendar
)
SEL_NO_CITAS = (
    "*:has-text('no hay citas'), "
    "*:has-text('no disponible'), "
    "*:has-text('sin disponibilidad'), "
    "*:has-text('No existen citas')"
)

# User-Agents realistas
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.4 Safari/605.1.15",
]


class SATScraper:
    def __init__(
        self,
        rfc: str,
        estado: str,
        modulo: str,
        headless: bool = True,
        log_callback: Optional[Callable[[str, str], None]] = None,
    ):
        self.rfc = rfc
        self.estado = estado
        self.modulo = modulo
        self.headless = headless
        self.log = log_callback or (lambda msg, lvl: print(f"[{lvl}] {msg}"))
        SCREENSHOTS_DIR.mkdir(exist_ok=True)

        self._playwright = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None

    # ── Ciclo de vida del navegador ──────────────────────────────────────────

    async def start(self) -> None:
        """Lanza el navegador con configuración anti-detección."""
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self.headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-infobars",
                "--disable-dev-shm-usage",
                "--lang=es-MX,es",
            ],
        )
        ua = random.choice(USER_AGENTS)
        self._context = await self._browser.new_context(
            user_agent=ua,
            locale="es-MX",
            timezone_id="America/Mexico_City",
            viewport={"width": 1366, "height": 768},
            java_script_enabled=True,
            extra_http_headers={
                "Accept-Language": "es-MX,es;q=0.9,en;q=0.8",
            },
        )
        # Evitar detección de webdriver
        await self._context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        self._page = await self._context.new_page()
        self.log("Navegador iniciado correctamente.", "info")

    async def close(self) -> None:
        """Cierra el navegador limpiamente."""
        if self._page:
            await self._page.close()
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    # ── Lógica de scraping ───────────────────────────────────────────────────

    async def _human_delay(self, min_s: float = 1.2, max_s: float = 3.5) -> None:
        """Pausa aleatoria para simular comportamiento humano."""
        await asyncio.sleep(random.uniform(min_s, max_s))

    async def _safe_fill(self, selector: str, value: str) -> None:
        await self._page.wait_for_selector(selector, timeout=10_000)
        await self._page.fill(selector, value)
        await self._human_delay(0.5, 1.2)

    async def _safe_select(self, selector: str, label: str) -> bool:
        """Selecciona una opción por texto visible (partial match)."""
        try:
            await self._page.wait_for_selector(selector, timeout=10_000)
            options = await self._page.query_selector_all(f"{selector} option")
            for opt in options:
                text = (await opt.inner_text()).strip()
                if label.lower() in text.lower():
                    val = await opt.get_attribute("value")
                    await self._page.select_option(selector, value=val)
                    await self._human_delay()
                    return True
            return False
        except PWTimeout:
            return False

    async def take_screenshot(self, tag: str = "disponible") -> Path:
        """Captura la pantalla actual y la guarda en /screenshots."""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = SCREENSHOTS_DIR / f"{tag}_{ts}.png"
        await self._page.screenshot(path=str(path), full_page=False)
        return path

    async def check_availability(self) -> tuple[bool, Optional[Path]]:
        """
        Navega el flujo del SAT y verifica disponibilidad de citas.
        Retorna (disponible: bool, screenshot_path: Path | None).
        """
        page = self._page
        screenshot = None

        try:
            self.log(f"Navegando a {SAT_URL}", "info")
            await page.goto(SAT_URL, wait_until="domcontentloaded", timeout=30_000)
            await self._human_delay()

            # ── Paso 1: Click en "Registrar Cita" ──
            self.log("Buscando botón 'Registrar Cita'...", "info")
            try:
                await page.wait_for_selector(SEL_REGISTRAR_CITA, timeout=8_000)
                await page.click(SEL_REGISTRAR_CITA)
                await self._human_delay()
            except PWTimeout:
                self.log("No se encontró el botón de registro. Reintentando desde home.", "warn")
                await page.goto(SAT_URL + "app/appointment", wait_until="domcontentloaded")
                await self._human_delay()

            # ── Paso 2: Ingresar RFC ──
            self.log(f"Ingresando RFC: {self.rfc}", "info")
            try:
                await self._safe_fill(SEL_RFC_INPUT, self.rfc)
                await page.click(SEL_CONTINUAR)
                await self._human_delay(2, 4)
            except PWTimeout:
                self.log("No se encontró campo de RFC. El portal pudo haber cambiado.", "warn")

            # ── Paso 3: Seleccionar Estado ──
            self.log(f"Seleccionando estado: {self.estado}", "info")
            estado_ok = await self._safe_select(SEL_ESTADO_SELECT, self.estado)
            if not estado_ok:
                self.log(f"Estado '{self.estado}' no encontrado en el selector.", "warn")

            # ── Paso 4: Seleccionar Módulo ──
            self.log(f"Seleccionando módulo: {self.modulo}", "info")
            modulo_ok = await self._safe_select(SEL_MODULO_SELECT, self.modulo)
            if not modulo_ok:
                self.log(f"Módulo '{self.modulo}' no encontrado en el selector.", "warn")

            if estado_ok or modulo_ok:
                await page.click(SEL_CONTINUAR)
                await self._human_delay(2, 5)

            # ── Paso 5: Detectar disponibilidad ──
            self.log("Analizando disponibilidad de citas...", "info")

            # Verificar mensaje de "sin citas"
            no_citas_el = await page.query_selector(SEL_NO_CITAS)
            if no_citas_el:
                self.log("Sin disponibilidad detectada en esta revisión.", "info")
                return False, None

            # Buscar fechas disponibles en el calendario
            disponibles = await page.query_selector_all(SEL_FECHA_DISPONIBLE)

            if disponibles:
                self.log(
                    f"¡{len(disponibles)} espacio(s) disponible(s) encontrado(s)!", "success"
                )
                screenshot = await self.take_screenshot("DISPONIBLE")
                return True, screenshot

            # Segunda heurística: texto en la página
            content = await page.content()
            keywords = ["disponible", "selecciona", "elige una fecha", "available"]
            if any(kw in content.lower() for kw in keywords):
                self.log("Palabras clave de disponibilidad encontradas.", "success")
                screenshot = await self.take_screenshot("DISPONIBLE_kw")
                return True, screenshot

            self.log("Sin citas disponibles en esta revisión.", "info")
            return False, None

        except PWTimeout as e:
            self.log(f"Timeout durante la navegación: {e}", "error")
            try:
                screenshot = await self.take_screenshot("error_timeout")
            except Exception:
                pass
            return False, None

        except Exception as e:
            self.log(f"Error inesperado: {e}", "error")
            return False, None

    async def restart_browser(self) -> None:
        """Reinicia el navegador para evitar acumulación de estado o bloqueos."""
        self.log("Reiniciando navegador...", "warn")
        await self.close()
        await asyncio.sleep(2)
        await self.start()
