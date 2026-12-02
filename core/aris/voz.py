"""Voz de ARIS con Piper (local). Provisional en Python hasta que exista aris-audio en C++."""
import json
import logging
import os
import re
import subprocess
import threading

from . import config

log = logging.getLogger("aris")


def para_hablar(texto):
    """Quita lo que no se pronuncia bien: comillas, viñetas, rutas largas en varias líneas."""
    t = re.sub(r"[«»\"*_`]", "", texto)
    t = re.sub(r"(?m)^\s*(?:-|\d+\.)\s*", "", t)
    t = re.sub(r"\s*\n+\s*", ". ", t)
    return re.sub(r"\.\s*\.", ".", t).strip()


class Voz:
    def __init__(self, modelo=None, hablante=None):
        self.modelo = modelo or config.VOZ
        self.hablante = config.HABLANTE if hablante is None else hablante
        self._lock = threading.Lock()
        self._piper = self._aplay = None
        with open(self.modelo + ".json", encoding="utf-8") as f:
            self.frecuencia = json.load(f)["audio"]["sample_rate"]

    @staticmethod
    def disponible():
        return os.path.isfile(config.VENV_PYTHON) and os.path.isfile(config.VOZ)

    def _base(self):
        orden = [config.VENV_PYTHON, "-m", "piper", "-m", self.modelo]
        return orden + ["--speaker", str(self.hablante)] if self.hablante else orden

    def _arrancar(self):
        """Piper queda cargado en memoria y encadenado al reproductor: responde sin esperas."""
        self._piper = subprocess.Popen(self._base() + ["--output-raw"], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self._aplay = subprocess.Popen(
            ["aplay", "-q", "-r", str(self.frecuencia), "-f", "S16_LE", "-c", "1", "-t", "raw"],
            stdin=self._piper.stdout, stderr=subprocess.DEVNULL)
        self._piper.stdout.close()

    def decir(self, texto):
        frase = para_hablar(texto)
        if not frase:
            return
        with self._lock:
            for intento in (1, 2):
                try:
                    if not self._piper or self._piper.poll() is not None \
                            or self._aplay.poll() is not None:
                        self.cerrar()
                        self._arrancar()
                    self._piper.stdin.write((frase + "\n").encode("utf-8"))
                    self._piper.stdin.flush()
                    return
                except OSError as e:
                    log.warning("la voz falló (intento %d): %s", intento, e)
                    self.cerrar()

    def callar(self):
        """Corta lo que esté diciendo al instante y deja la voz cargada para la próxima frase."""
        with self._lock:
            self.cerrar()
        threading.Thread(target=self._precalentar, daemon=True).start()

    def _precalentar(self):
        with self._lock:
            if not self._piper:
                try:
                    self._arrancar()
                except OSError as e:
                    log.warning("no pude recargar la voz: %s", e)

    def sintetizar(self, texto, ruta_wav):
        """Guarda la frase en un WAV (para pruebas)."""
        subprocess.run(self._base() + ["--output_file", ruta_wav], check=True,
                       input=(para_hablar(texto) + "\n").encode("utf-8"),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def cerrar(self):
        for p in (self._piper, self._aplay):
            if p and p.poll() is None:
                p.terminate()
        self._piper = self._aplay = None
