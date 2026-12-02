"""Cliente de texto: habla con aris-core por el socket."""
import socket
import threading

from . import config
from .protocolo import codificar, crear, decodificar


class Cliente:
    def __init__(self, origen="texto", ruta=None, al_recibir=None):
        self.origen = origen
        self.al_recibir = al_recibir
        self._s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._s.connect(ruta or config.SOCKET)
        self._f = self._s.makefile("rb")
        self._esperas = {}
        self.ultima_voz = ""
        self._lock = threading.Lock()
        threading.Thread(target=self._leer, daemon=True).start()

    def _leer(self):
        for linea in self._f:
            try:
                m = decodificar(linea)
            except ValueError:
                continue
            with self._lock:
                espera = self._esperas.get(m.get("re"))
            if espera and m["tipo"] in ("decir", "error"):
                espera["respuesta"] = m["datos"].get("texto", "")
                self.ultima_voz = m["datos"].get("voz") or espera["respuesta"]
                espera["evento"].set()
            elif self.al_recibir:
                self.al_recibir(m)

    def enviar(self, tipo, datos):
        m = crear(tipo, self.origen, datos)
        self._s.sendall(codificar(m))
        return m["id"]

    def preguntar(self, texto, timeout=30):
        """Envía una frase y espera la respuesta de ARIS."""
        m = crear("texto_oido", self.origen, {"texto": texto})
        espera = {"evento": threading.Event(), "respuesta": None}
        with self._lock:
            self._esperas[m["id"]] = espera
        self._s.sendall(codificar(m))
        espera["evento"].wait(timeout)
        with self._lock:
            del self._esperas[m["id"]]
        return espera["respuesta"]

    def cerrar(self):
        self._s.close()
