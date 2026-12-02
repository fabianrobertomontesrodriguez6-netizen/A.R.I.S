"""Tareas diarias: A.R.I.S/tareas-diarias.md, una orden por línea («- [ ] aprende de la ia»).

Al abrirse (y una vez al día si sigue abierta), ARIS lee el archivo, hace cada orden que aún no ha hecho hoy (como si
se la dijeras) y apunta en el mismo archivo el estado: «- [x] mídete — hecha 2026-12-02 17:40: …». Al día siguiente
las vuelve a hacer. Una orden que pide aprobación queda «esperando tu aprobación». Fabián escribe las órdenes; ARIS
solo cambia lo que va detrás de « — ».
"""
import logging
import os
import re
import threading
import time
from datetime import date, datetime

from . import config

log = logging.getLogger("aris")
RUTA = os.path.join(config.PROYECTO, "tareas-diarias.md")
LINEA = re.compile(r"^(\s*[-*] \[)([ xX!~])(\] )(.+?)(?:\s+—\s+(.*))?\s*$")
_trabajando = threading.Lock()

PLANTILLA = """# Tareas diarias de ARIS

Una orden por línea, escrita como se la dirías a ARIS. Cada vez que ARIS se abre (y una vez al día si sigue abierta)
hace las que aún no ha hecho hoy y apunta detrás de « — » cómo fueron. Para añadir una tarea, añade una línea
«- [ ] orden». Para quitarla, borra la línea.

- [ ] aprende de la ia
- [ ] mídete
"""


def leer(ruta=None):
    """[(número de línea, orden, estado o None)] de las tareas del archivo."""
    ruta = ruta or RUTA
    if not os.path.isfile(ruta):
        return []
    tareas = []
    with open(ruta, encoding="utf-8") as f:
        for i, linea in enumerate(f.read().split("\n")):
            m = LINEA.match(linea)
            if m:
                tareas.append((i, m.group(4).strip(), m.group(5)))
    return tareas


def hecha_hoy(estado, hoy=None):
    return bool(estado) and (hoy or date.today().isoformat()) in estado and not estado.startswith("en marcha")


def pendientes(ruta=None, hoy=None):
    return [(i, orden) for i, orden, estado in leer(ruta) if not hecha_hoy(estado, hoy)]


def apuntar(i, marca, estado, ruta=None):
    """Cambia el estado de la tarea de la línea i (relee el archivo: Fabián puede haberlo editado)."""
    ruta = ruta or RUTA
    with open(ruta, encoding="utf-8") as f:
        lineas = f.read().split("\n")
    m = LINEA.match(lineas[i]) if i < len(lineas) else None
    if not m:
        return
    estado = re.sub(r"\s+", " ", estado).strip()[:220]
    lineas[i] = f"{m.group(1)}{marca}{m.group(3)}{m.group(4).strip()} — {estado}"
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas))
    os.replace(tmp, ruta)


def _esperar_libre(nucleo, tope=3600):
    """Hasta que no esté aprendiendo ni haciendo otra orden (las tareas largas siguen en su hilo)."""
    from . import aprendizaje
    inicio = time.monotonic()
    while time.monotonic() - inicio < tope:
        if not aprendizaje._trabajando.locked() and getattr(nucleo, "tarea_actual", None) is None:
            return True
        time.sleep(10)
    return False


def hacer(nucleo, ruta=None, hoy=None):
    """Hace las tareas pendientes de hoy, una tras otra, y apunta cómo fueron. Devuelve cuántas hizo."""
    if not _trabajando.acquire(blocking=False):
        return 0
    try:
        ruta = ruta or RUTA
        hechas = 0
        for i, orden in pendientes(ruta, hoy):
            if not _esperar_libre(nucleo):
                apuntar(i, " ", f"pendiente {datetime.now():%Y-%m-%d %H:%M}: estuve ocupada todo el rato", ruta)
                continue
            ahora = datetime.now().strftime("%Y-%m-%d %H:%M")
            try:
                respuesta = str(nucleo.procesar(orden, origen="diarias") or "")
            except Exception as e:
                log.exception("tarea diaria «%s»", orden)
                apuntar(i, "!", f"falló {ahora}: {e}", ruta)
                continue
            primera = respuesta.strip().split("\n")[0]
            if "aprobación" in respuesta:
                apuntar(i, "~", f"esperando tu aprobación {ahora}: {primera}", ruta)
            elif re.match(r"^(?:No |Algo falló|Aún no|Ahora no)", primera):
                apuntar(i, "!", f"no pude {ahora}: {primera}", ruta)
            else:
                apuntar(i, "x", f"hecha {ahora}: {primera}", ruta)
                hechas += 1
            log.info("tarea diaria «%s»: %s", orden, primera[:120])
            _esperar_libre(nucleo)          # si la orden sigue en segundo plano (entrenar), que acabe antes
        return hechas
    finally:
        _trabajando.release()


def crear_si_falta(ruta=None):
    ruta = ruta or RUTA
    if not os.path.exists(ruta):
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(PLANTILLA)


def en_fondo(nucleo):
    threading.Thread(target=hacer, args=(nucleo,), daemon=True, name="tareas-diarias").start()
