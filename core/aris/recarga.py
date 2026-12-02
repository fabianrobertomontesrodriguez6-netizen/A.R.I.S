"""Carga en caliente: si cambia el código de ARIS, el núcleo se reinicia solo, sin cerrar la ventana.

El núcleo vigila sus .py. Cuando cambian, espera a que el código lleve un rato quieto y a que ARIS esté libre
(sin tarea en marcha, sin entrenar, sin video, sin que le hayas hablado en los últimos segundos). Comprueba en
otro proceso que el código nuevo importa bien (si tiene un error, no se reinicia y lo apunta en el registro) y
entonces se sustituye a sí mismo con os.execv: mismo proceso (mismo PID, mismo registro), código nuevo.
La ventana nota que el socket se cierra y se reconecta sola en unos segundos.

Desactivar: ARIS_RECARGA=0.
"""
import logging
import os
import subprocess
import sys
import threading
import time

log = logging.getLogger("aris")
CARPETA = os.path.dirname(os.path.abspath(__file__))
QUIETO = 6          # segundos sin cambios en el código antes de recargar (por si se guardan varios archivos)
SIN_HABLAR = 20     # segundos desde lo último que dijiste


def activa():
    return os.environ.get("ARIS_RECARGA", "1") != "0"


def huella():
    """Fecha de cambio de cada .py del núcleo (incluidas las habilidades)."""
    h = {}
    for raiz, dirs, archivos in os.walk(CARPETA):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for a in archivos:
            if a.endswith(".py"):
                ruta = os.path.join(raiz, a)
                try:
                    h[ruta] = os.stat(ruta).st_mtime_ns
                except OSError:
                    pass
    return h


def ocupada(nucleo):
    """¿Hay algo a medias que una recarga cortaría?"""
    from . import aprendizaje, cerebro, noche
    from .habilidades.videos import ocupado as video_en_marcha
    if getattr(nucleo, "tarea_actual", None) is not None:
        return "una orden en marcha"
    if time.monotonic() - getattr(nucleo, "ultimo_uso", 0) < SIN_HABLAR:
        return "me acabas de hablar"
    if aprendizaje._trabajando.locked() or noche._trabajando.locked():
        return "estoy aprendiendo"
    if cerebro._entrenando.locked() or any(t.name.startswith("cerebro-") for t in threading.enumerate()):
        return "estoy entrenando una red"
    hilos = {t.name for t in threading.enumerate()}
    if hilos & {"tareas-diarias", "aprender-ia", "libro-descargar"}:
        return "estoy con una tarea larga (" + ", ".join(sorted(hilos & {"tareas-diarias", "aprender-ia",
                                                                         "libro-descargar"})) + ")"
    if video_en_marcha():
        return "estoy haciendo un video"
    try:
        filas = nucleo.memoria._q("SELECT 1 FROM tareas WHERE estado = 'en_curso' AND pid = ? LIMIT 1",
                                  (os.getpid(),))
        if filas:
            return "una tarea en segundo plano"
    except Exception:
        pass
    return None


def codigo_sano():
    """Importa el código nuevo en otro proceso: si falla, mejor seguir con el viejo que caerse."""
    core = os.path.dirname(CARPETA)
    entorno = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", ARIS_RECARGA="0",
                   PYTHONPATH=os.pathsep.join(filter(None, [core, os.environ.get("PYTHONPATH")])))
    entorno.pop("ARIS_PADRE", None)
    prueba = ("import aris.config, aris.nucleo, aris.servidor, aris.cerebro, aris.aprendizaje, aris.recarga, "
              "aris.habilidades, aris.__main__")
    try:
        r = subprocess.run([sys.executable, "-c", prueba], env=entorno, capture_output=True, text=True,
                           timeout=120, cwd=core)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    return r.returncode == 0, (r.stderr or r.stdout).strip()[-1500:]


class Vigia:
    """Lo llama el reloj del servidor cada pocos segundos. Devuelve True cuando toca recargar."""

    def __init__(self):
        self.base = huella()
        self.visto = self.base
        self.desde = None           # cuándo dejó de cambiar el código
        self.rota = None            # huella del código que no importaba (no reintentar hasta otro cambio)
        self.motivo_avisado = None

    def toca(self, nucleo):
        actual = huella()
        if actual == self.base:
            self.desde = None
            return False
        if actual != self.visto:            # sigue cambiando: esperar a que se quede quieto
            self.visto, self.desde = actual, time.monotonic()
            return False
        if actual == self.rota or time.monotonic() - (self.desde or 0) < QUIETO:
            return False
        motivo = ocupada(nucleo)
        if motivo:
            if motivo != self.motivo_avisado:
                log.info("recarga: hay código nuevo; espero porque %s", motivo)
                self.motivo_avisado = motivo
            return False
        ok, salida = codigo_sano()
        if not ok:
            self.rota = actual
            log.error("recarga: el código nuevo no arranca; sigo con el anterior.\n%s", salida)
            return False
        cambiados = sorted(os.path.relpath(r, CARPETA) for r in actual if actual.get(r) != self.base.get(r))
        log.info("recarga: código nuevo (%s); me reinicio en caliente", ", ".join(cambiados[:8]))
        return True


def reiniciar():
    """Sustituye este proceso por uno nuevo con el código nuevo (mismo PID: la ventana no lo pierde)."""
    logging.shutdown()
    sys.stdout.flush()
    sys.stderr.flush()
    argv = [sys.executable, "-u", "-m", "aris", *sys.argv[1:]]
    os.execv(sys.executable, argv)
