"""Sentido: convierte frases en vectores que capturan su significado (embeddings).

No genera texto: solo mide cuánto se parecen dos frases aunque usen palabras distintas.
Modelo: paraphrase-multilingual-MiniLM-L12-v2 cuantizado (ONNX, ~120 MB, CPU sin AVX2).
Si el modelo o sus librerías faltan, ARIS funciona igual que antes, sin esta capa.
"""
import logging
import os
import sqlite3
import threading

from . import config

log = logging.getLogger("aris")
DIM = 384


class Sentido:
    def __init__(self, carpeta=None, cache=None, hilos=2):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.np = np
        carpeta = carpeta or config.SENTIDO
        opciones = ort.SessionOptions()
        opciones.intra_op_num_threads = hilos
        opciones.inter_op_num_threads = 1
        self._sesion = ort.InferenceSession(os.path.join(carpeta, "model_quantized.onnx"), opciones,
                                            providers=["CPUExecutionProvider"])
        self._entradas = {i.name for i in self._sesion.get_inputs()}
        self._tk = Tokenizer.from_file(os.path.join(carpeta, "tokenizer.json"))
        self._tk.enable_truncation(128)
        self._tk.enable_padding()
        self._lock = threading.Lock()
        # Caché de frases cortas (órdenes de ejemplo, habilidades): arranques rápidos.
        self._cache = sqlite3.connect(cache or config.SENTIDO_CACHE, check_same_thread=False)
        self._cache.execute("PRAGMA synchronous=NORMAL")
        self._cache.execute("CREATE TABLE IF NOT EXISTS frases(texto TEXT PRIMARY KEY, v BLOB NOT NULL)")

    @staticmethod
    def disponible(carpeta=None):
        carpeta = carpeta or config.SENTIDO
        if not os.path.isfile(os.path.join(carpeta, "model_quantized.onnx")):
            return False
        try:
            import numpy  # noqa: F401
            import onnxruntime  # noqa: F401
            import tokenizers  # noqa: F401
        except ImportError:
            return False
        return True

    def vectores(self, textos, lote=16):
        """Matriz (n, 384) de vectores normalizados: el producto de dos filas es su parecido (-1 a 1)."""
        np = self.np
        salida = []
        for i in range(0, len(textos), lote):
            cod = self._tk.encode_batch(list(textos[i:i + lote]))
            ids = np.array([c.ids for c in cod], dtype=np.int64)
            mascara = np.array([c.attention_mask for c in cod], dtype=np.int64)
            datos = {"input_ids": ids, "attention_mask": mascara}
            if "token_type_ids" in self._entradas:
                datos["token_type_ids"] = np.zeros_like(ids)
            with self._lock:
                capas = self._sesion.run(None, datos)[0]
            v = (capas * mascara[..., None]).sum(1) / np.maximum(mascara.sum(1, keepdims=True), 1)
            salida.append(v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9))
        return np.vstack(salida).astype(np.float32) if salida else np.zeros((0, DIM), np.float32)

    def vector(self, texto):
        return self.vectores([texto])[0]

    def frases(self, textos):
        """Como vectores(), pero recordando las frases ya vistas entre arranques."""
        np = self.np
        textos = list(textos)
        conocidos = {}
        with self._lock:
            for t in set(textos):
                f = self._cache.execute("SELECT v FROM frases WHERE texto = ?", (t,)).fetchone()
                if f:
                    conocidos[t] = np.frombuffer(f[0], dtype=np.float32)
        nuevos = [t for t in dict.fromkeys(textos) if t not in conocidos]
        if nuevos:
            for t, v in zip(nuevos, self.vectores(nuevos)):
                conocidos[t] = v
            with self._lock, self._cache:
                self._cache.executemany("INSERT OR REPLACE INTO frases VALUES(?, ?)",
                                        [(t, conocidos[t].tobytes()) for t in nuevos])
        return np.vstack([conocidos[t] for t in textos]) if textos else np.zeros((0, DIM), np.float32)


def cargar():
    """El sentido de ARIS, o None si no está instalado."""
    if not Sentido.disponible():
        return None
    try:
        return Sentido()
    except Exception:
        log.exception("no pude cargar el modelo de sentido")
        return None
