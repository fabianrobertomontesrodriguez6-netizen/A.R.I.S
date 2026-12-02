"""Memoria permanente de ARIS en SQLite."""
import json
import os
import sqlite3
import threading
import time

from .texto import clave, plano

ESQUEMA = """
CREATE TABLE IF NOT EXISTS episodios(
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, rol TEXT NOT NULL, texto TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS hechos(
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, texto TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS hechos_fts USING fts5(
    texto, tokenize = "unicode61 remove_diacritics 2");
CREATE TABLE IF NOT EXISTS habilidades(
    clave TEXT PRIMARY KEY, frase TEXT NOT NULL, pasos TEXT NOT NULL, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS acciones(
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, habilidad TEXT NOT NULL, params TEXT NOT NULL,
    nivel TEXT NOT NULL, resultado TEXT NOT NULL, reversa TEXT);
CREATE TABLE IF NOT EXISTS pendientes(
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, habilidad TEXT NOT NULL, params TEXT NOT NULL,
    descripcion TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'pendiente');
CREATE TABLE IF NOT EXISTS ajustes(clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dudas(
    id INTEGER PRIMARY KEY, frase TEXT NOT NULL, clave TEXT UNIQUE NOT NULL, veces INTEGER NOT NULL DEFAULT 1,
    primera REAL NOT NULL, ultima REAL NOT NULL, sugerencia TEXT, estado TEXT NOT NULL DEFAULT 'nueva');
CREATE TABLE IF NOT EXISTS recordatorios(
    id INTEGER PRIMARY KEY, cuando REAL NOT NULL, texto TEXT NOT NULL,
    hecho INTEGER NOT NULL DEFAULT 0);
"""

_VACIAS = {"que", "del", "las", "los", "una", "uno", "por", "para", "con", "mis", "sus",
           "the", "como", "cual", "esta", "este", "eso", "esa", "son", "hay"}


def consulta_fts(texto):
    """Convierte una frase en una consulta FTS5: palabras clave por prefijo, unidas con OR."""
    terminos = []
    for t in clave(texto).split():
        if len(t) < 3 or t in _VACIAS:
            continue
        raiz = t[:max(4, len(t) - 2)]      # raíz burda: "libros" y "libro" coinciden
        terminos.append(f'"{raiz}"*')
    return " OR ".join(terminos)


class Memoria:
    def __init__(self, ruta):
        self.ruta = ruta
        if ruta != ":memory:":
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
        self._db = sqlite3.connect(ruta, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.executescript(ESQUEMA)
            self._db.commit()

    def _x(self, sql, args=()):
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def _q(self, sql, args=()):
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def cerrar(self):
        with self._lock:
            self._db.close()

    # --- episodios -------------------------------------------------------
    def episodio(self, rol, texto):
        self._x("INSERT INTO episodios(ts, rol, texto) VALUES(?,?,?)", (time.time(), rol, texto))

    # --- hechos ----------------------------------------------------------
    def guardar_hecho(self, texto):
        with self._lock:
            cur = self._x("INSERT INTO hechos(ts, texto) VALUES(?,?)", (time.time(), texto))
            self._x("INSERT INTO hechos_fts(rowid, texto) VALUES(?,?)", (cur.lastrowid, texto))
            return cur.lastrowid

    def buscar_hechos(self, consulta, limite=5):
        q = consulta_fts(consulta)
        if not q:
            return []
        filas = self._q(
            "SELECT h.texto FROM hechos_fts f JOIN hechos h ON h.id = f.rowid "
            "WHERE hechos_fts MATCH ? ORDER BY bm25(hechos_fts) LIMIT ?", (q, limite))
        return [f["texto"] for f in filas]

    def todos_los_hechos(self):
        return [f["texto"] for f in self._q("SELECT texto FROM hechos ORDER BY id")]

    # --- dudas: lo que no entendí, para repasarlo de noche -----------------
    def duda_anotar(self, frase):
        ahora = time.time()
        k = clave(frase)
        if not k:
            return
        with self._lock:
            f = self._q("SELECT id, estado FROM dudas WHERE clave = ?", (k,))
            if f:
                estado = "nueva" if f[0]["estado"] in ("descartada",) else f[0]["estado"]
                self._x("UPDATE dudas SET veces = veces + 1, ultima = ?, estado = ? WHERE id = ?",
                        (ahora, estado if estado != "aprendida" else "nueva", f[0]["id"]))
            else:
                self._x("INSERT INTO dudas(frase, clave, primera, ultima) VALUES(?,?,?,?)", (frase, k, ahora, ahora))

    def dudas(self, estado):
        filas = self._q("SELECT * FROM dudas WHERE estado = ? ORDER BY veces DESC, ultima DESC", (estado,))
        return [dict(f, sugerencia=json.loads(f["sugerencia"]) if f["sugerencia"] else None) for f in filas]

    def duda_cambiar(self, did, estado=None, sugerencia=..., veces=None):
        if estado is not None:
            self._x("UPDATE dudas SET estado = ? WHERE id = ?", (estado, did))
        if sugerencia is not ...:
            self._x("UPDATE dudas SET sugerencia = ? WHERE id = ?",
                    (json.dumps(sugerencia, ensure_ascii=False) if sugerencia else None, did))
        if veces is not None:
            self._x("UPDATE dudas SET veces = ? WHERE id = ?", (veces, did))

    def duda_resuelta(self, frase):
        self._x("UPDATE dudas SET estado = 'aprendida' WHERE clave = ?", (clave(frase),))

    # --- habilidades enseñadas -------------------------------------------
    def habilidad_guardar(self, frase, pasos):
        self._x("INSERT OR REPLACE INTO habilidades(clave, frase, pasos, ts) VALUES(?,?,?,?)",
                (clave(frase), frase, json.dumps(pasos, ensure_ascii=False), time.time()))

    def habilidad(self, frase):
        f = self._q("SELECT frase, pasos FROM habilidades WHERE clave = ?", (clave(frase),))
        return {"frase": f[0]["frase"], "pasos": json.loads(f[0]["pasos"])} if f else None

    def habilidades(self):
        return [{"frase": f["frase"], "pasos": json.loads(f["pasos"])}
                for f in self._q("SELECT frase, pasos FROM habilidades ORDER BY ts")]

    def habilidad_borrar(self, frase):
        return self._x("DELETE FROM habilidades WHERE clave = ?", (clave(frase),)).rowcount > 0

    # --- registro de acciones --------------------------------------------
    def accion(self, habilidad, params, nivel, resultado, reversa=None):
        self._x("INSERT INTO acciones(ts, habilidad, params, nivel, resultado, reversa) "
                "VALUES(?,?,?,?,?,?)",
                (time.time(), habilidad, json.dumps(params, ensure_ascii=False), nivel, resultado,
                 json.dumps(reversa, ensure_ascii=False) if reversa else None))

    def acciones_desde(self, ts, limite=20):
        return [dict(f) for f in self._q(
            "SELECT ts, habilidad, nivel, resultado FROM acciones WHERE ts >= ? "
            "ORDER BY ts DESC LIMIT ?", (ts, limite))]

    # --- pendientes de aprobación ----------------------------------------
    def pendiente_crear(self, habilidad, params, descripcion):
        return self._x(
            "INSERT INTO pendientes(ts, habilidad, params, descripcion) VALUES(?,?,?,?)",
            (time.time(), habilidad, json.dumps(params, ensure_ascii=False), descripcion)).lastrowid

    def pendientes(self):
        return [self._pend(f) for f in self._q(
            "SELECT * FROM pendientes WHERE estado = 'pendiente' ORDER BY id")]

    def pendiente(self, pid):
        f = self._q("SELECT * FROM pendientes WHERE id = ? AND estado = 'pendiente'", (pid,))
        return self._pend(f[0]) if f else None

    def pendiente_cerrar(self, pid, estado):
        self._x("UPDATE pendientes SET estado = ? WHERE id = ?", (estado, pid))

    @staticmethod
    def _pend(f):
        d = dict(f)
        d["params"] = json.loads(d["params"])
        return d

    # --- ajustes ----------------------------------------------------------
    def ajuste(self, k, defecto=None):
        f = self._q("SELECT valor FROM ajustes WHERE clave = ?", (k,))
        return f[0]["valor"] if f else defecto

    def ajustar(self, k, valor):
        self._x("INSERT OR REPLACE INTO ajustes(clave, valor) VALUES(?,?)", (k, valor))

    # --- recordatorios ---------------------------------------------------
    def recordatorio_crear(self, cuando, texto):
        return self._x("INSERT INTO recordatorios(cuando, texto) VALUES(?,?)",
                       (cuando, texto)).lastrowid

    def recordatorios(self):
        return [dict(f) for f in self._q(
            "SELECT id, cuando, texto FROM recordatorios WHERE hecho = 0 ORDER BY cuando")]

    def recordatorios_vencidos(self, ahora=None):
        """Devuelve los recordatorios cuya hora ya llegó y los marca como hechos."""
        with self._lock:
            filas = self._q("SELECT id, texto FROM recordatorios WHERE hecho = 0 AND cuando <= ?",
                            (ahora or time.time(),))
            for f in filas:
                self._x("UPDATE recordatorios SET hecho = 1 WHERE id = ?", (f["id"],))
            return [f["texto"] for f in filas]
