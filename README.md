# 🎯 Caza-Citas MX

> Monitor automático de disponibilidad de citas en el SAT (Servicio de Administración Tributaria de México) con alertas en tiempo real vía Telegram.

---

## Características

- **TUI en tiempo real** — Panel de logs, estado y configuración actualizado en vivo.
- **Motor Playwright** — Maneja el JavaScript del portal del SAT con perfil anti-detección.
- **Alertas Telegram** — Notificación instantánea con **captura de pantalla como evidencia** al detectar una cita.
- **Polling configurable** — Intervalo de revisión ajustable (mínimo recomendado: 5 minutos).
- **Reinicio preventivo** — El navegador se reinicia automáticamente cada 10 intentos para evitar bloqueos de sesión.
- **Config persistente** — Tus datos se guardan en `config.json` (nunca en el código).

---

## Estructura del proyecto

```
caza-citas-mx/
├── main.py           # Entry point + TUI (Rich Live)
├── scraper.py        # Lógica de Playwright (navegación SAT)
├── notifier.py       # Bot API de Telegram (texto + foto)
├── config.py         # Lectura/escritura de config.json
├── requirements.txt  # Dependencias Python
├── config.json       # ← Se crea al ejecutar --setup (NO subir a Git)
└── screenshots/      # ← Capturas de evidencia (auto-generado)
```

---

## Instalación

### 1. Requisitos previos

- Python 3.11+
- pip

### 2. Crear entorno virtual e instalar dependencias

```bash
# Crear entorno virtual
python -m venv .venv

# Activar (Linux/macOS)
source .venv/bin/activate

# Activar (Windows)
.venv\Scripts\activate

# Instalar dependencias
pip install -r requirements.txt

# Instalar navegador Chromium de Playwright
playwright install chromium
```

---

## Configuración del Bot de Telegram

### Paso 1 — Crear el bot

1. Abre Telegram y busca **@BotFather**.
2. Envía el comando `/newbot`.
3. Sigue las instrucciones; al final recibirás un **token** con formato:
   `123456789:ABCDefGhIJKlmNoPQRsTUVwxyZ`
4. Copia ese token.

### Paso 2 — Obtener tu Chat ID

1. Busca el bot **@userinfobot** en Telegram.
2. Envíale `/start`.
3. Te responderá con tu **Chat ID** (número entero, ej: `987654321`).

> **Nota:** Si quieres recibir alertas en un grupo, añade el bot al grupo y usa el Chat ID del grupo (número negativo, ej: `-100123456789`).

### Paso 3 — Configurar la aplicación

```bash
python main.py --setup
```

El asistente interactivo te pedirá:
- RFC del contribuyente
- Estado (ej: `Ciudad de México`)
- Módulo/Sede SAT (ej: `Módulo Centro CDMX`)
- Token del Bot de Telegram
- Chat ID de Telegram
- Intervalo de revisión en minutos (recomendado: `5`)
- Modo headless (sin ventana del navegador): `s` para producción, `n` para debug

---

## Uso

### Monitoreo continuo (modo normal)

```bash
python main.py
```

### Reconfigurar credenciales

```bash
python main.py --setup
```

### Probar la conexión con Telegram

```bash
python main.py --test
```

---

## Cómo funciona internamente

```
main.py (TUI + orquestador)
   │
   ├── SATScraper.check_availability()
   │      ├─ Navega a citas.sat.gob.mx
   │      ├─ Click "Registrar Cita"
   │      ├─ Ingresa RFC → Continuar
   │      ├─ Selecciona Estado → Módulo
   │      ├─ Analiza el calendario de fechas
   │      └─ Si encuentra disponible → screenshot()
   │
   └── TelegramNotifier.notify_found()
          ├─ sendPhoto(screenshot, caption)  ← si hay screenshot
          └─ sendMessage(texto)              ← fallback
```

### Heurística de detección de disponibilidad

El scraper usa **tres capas de detección**:

1. **Selector CSS de fechas disponibles** — Busca elementos con clases como `td.disponible`, `.fc-day` (FullCalendar), `button[class*='disponible']`.
2. **Selector de mensajes negativos** — Si encuentra texto como "no hay citas" o "sin disponibilidad", descarta el intento.
3. **Análisis de contenido de página** — Busca palabras clave como "disponible", "selecciona una fecha" como segunda heurística.

> Los selectores están en `scraper.py` como constantes (`SEL_*`) y pueden actualizarse fácilmente si el SAT modifica su portal.

---

## Capturas de pantalla de evidencia

Cuando se detecta disponibilidad, se guarda automáticamente en:

```
screenshots/DISPONIBLE_20240601_143022.png
```

Esta imagen se **envía por Telegram como foto** junto con la alerta.

---

## ⚠️ Advertencia de uso responsable

Este proyecto es para uso **personal y legítimo** para consultar el portal público del SAT.

**Reglas de Rate Limiting:**

| Parámetro | Valor recomendado |
|-----------|------------------|
| Intervalo mínimo | 5 minutos |
| Intervalo recomendado | 10-15 minutos |
| Máximo intentos/hora | 12 |

**No hagas esto:**
- ❌ Fijar intervalos menores a 2 minutos.
- ❌ Ejecutar múltiples instancias simultáneas.
- ❌ Usar para reservar citas de terceros sin su consentimiento.
- ❌ Vender o distribuir acceso automatizado a citas.

**El SAT puede implementar bloqueos por IP o CAPTCHA.** Si esto ocurre, el scraper lo registrará en el log y continuará reintentando en el siguiente intervalo.

---

## Solución de problemas

| Problema | Solución |
|----------|----------|
| `playwright install` falla | Verifica que tienes Python 3.11+ y pip actualizado |
| Bot de Telegram no responde | Ejecuta `python main.py --test` para diagnosticar |
| Selector no encontrado | El SAT actualizó su portal; revisa las constantes `SEL_*` en `scraper.py` |
| CAPTCHA detectado | Cambia `headless` a `false` (modo `n`) en `--setup` para resolverlo manualmente |
| Error de timeout | Aumenta el intervalo o verifica tu conexión a internet |

---

## Licencia

MIT — Úsalo con responsabilidad.

---

*Desarrollado como herramienta de automatización personal para navegar el portal público del SAT.*
