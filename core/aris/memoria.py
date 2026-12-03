"""Memoria permanente de ARIS en SQLite."""
import json
import os
import sqlite3
import threading
import time

from .texto import clave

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
CREATE TABLE IF NOT EXISTS correcciones(
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, frase TEXT NOT NULL, etiqueta TEXT NOT NULL,
    origen TEXT NOT NULL, usada INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS tareas(
    id INTEGER PRIMARY KEY, inicio REAL NOT NULL, fin REAL, habilidad TEXT NOT NULL, params TEXT NOT NULL,
    descripcion TEXT NOT NULL, estado TEXT NOT NULL, detalle TEXT, falta TEXT, pid INTEGER);
CREATE TABLE IF NOT EXISTS recordatorios(
    id INTEGER PRIMARY KEY, cuando REAL NOT NULL, texto TEXT NOT NULL,
    hecho INTEGER NOT NULL DEFAULT 0);
-- Lo que me cuentas de ti sin decir «recuerda»: «mi color favorito es el azul», «vivo en Madrid».
-- Una fila por sujeto (lo nuevo sustituye a lo viejo: si cambias de color favorito, me quedo con el último).
CREATE TABLE IF NOT EXISTS perfil(
    sujeto TEXT PRIMARY KEY, dicho TEXT NOT NULL, frase TEXT NOT NULL, ts REAL NOT NULL);
-- Índice de texto de la conversación, para recordar lo que hablamos aunque haya pasado mucho.
CREATE VIRTUAL TABLE IF NOT EXISTS episodios_fts USING fts5(
    texto, content='episodios', content_rowid='id', tokenize = "unicode61 remove_diacritics 2");
CREATE TRIGGER IF NOT EXISTS episodios_ai AFTER INSERT ON episodios BEGIN
    INSERT INTO episodios_fts(rowid, texto) VALUES (new.id, new.texto);
END;
CREATE TRIGGER IF NOT EXISTS episodios_ad AFTER DELETE ON episodios BEGIN
    INSERT INTO episodios_fts(episodios_fts, rowid, texto) VALUES ('delete', old.id, old.texto);
END;
"""

_VACIAS = {"que", "del", "las", "los", "una", "uno", "por", "para", "con", "mis", "sus",
           "the", "como", "cual", "esta", "este", "eso", "esa", "son", "hay"}


# Palabras de pregunta que no dicen de qué hablas («cómo se llamaba mi perro» → perro).
_PREGUNTONAS = {"como", "cual", "cuales", "donde", "quien", "quienes", "cuando", "llama", "llamaba", "llaman", "era",
                "eran", "sabes", "dime", "dije", "dijiste", "acuerdas", "recuerdas", "tengo", "tenia", "favorito",
                "favorita", "mio", "mia", "tus", "esta", "estaba", "verdad"}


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
            self._db.execute("PRAGMA synchronous=NORMAL")    # en el disco USB, cada fsync cuesta ~0,1 s
            self._db.executescript(ESQUEMA)
            # La conversación de antes de existir el índice (o si se desincronizó): se indexa una vez.
            n_ep = self._db.execute("SELECT count(*) FROM episodios").fetchone()[0]
            n_fts = self._db.execute("SELECT count(*) FROM episodios_fts_docsize").fetchone()[0]
            if n_ep != n_fts:
                self._db.execute("INSERT INTO episodios_fts(episodios_fts) VALUES('rebuild')")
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
        return self._x("INSERT INTO episodios(ts, rol, texto) VALUES(?,?,?)", (time.time(), rol, texto)).lastrowid

    def episodios_recientes(self, n=10, rol=None, antes_de=None):
        """Los últimos `n` turnos (del más antiguo al más nuevo). antes_de: id de episodio (excluido)."""
        sql, args = "SELECT id, ts, rol, texto FROM episodios WHERE 1=1", []
        if rol:
            sql, args = sql + " AND rol = ?", args + [rol]
        if antes_de:
            sql, args = sql + " AND id < ?", args + [antes_de]
        filas = self._q(sql + " ORDER BY id DESC LIMIT ?", tuple(args + [n]))
        return [dict(f) for f in reversed(filas)]

    def episodios_entre(self, desde, hasta, rol=None, limite=200):
        sql, args = "SELECT id, ts, rol, texto FROM episodios WHERE ts >= ? AND ts < ?", [desde, hasta]
        if rol:
            sql, args = sql + " AND rol = ?", args + [rol]
        return [dict(f) for f in self._q(sql + " ORDER BY id LIMIT ?", tuple(args + [limite]))]

    def buscar_episodios(self, consulta, rol="usuario", limite=5, antes_de=None):
        """Lo que dijimos sobre algo, aunque fuera hace semanas (FTS5, lo más parecido primero)."""
        q = consulta_fts(consulta)
        if not q:
            return []
        sql = ("SELECT e.id, e.ts, e.rol, e.texto FROM episodios_fts f JOIN episodios e ON e.id = f.rowid "
               "WHERE episodios_fts MATCH ?")
        args = [q]
        if rol:
            sql, args = sql + " AND e.rol = ?", args + [rol]
        if antes_de:
            sql, args = sql + " AND e.id < ?", args + [antes_de]
        return [dict(f) for f in self._q(sql + " ORDER BY bm25(episodios_fts) LIMIT ?", tuple(args + [limite]))]

    # --- perfil: lo que me cuentas de ti ----------------------------------
    def perfil_guardar(self, sujeto, dicho, frase):
        self._x("INSERT OR REPLACE INTO perfil(sujeto, dicho, frase, ts) VALUES(?,?,?,?)",
                (clave(sujeto), dicho, frase, time.time()))

    def perfil(self, sujeto=None):
        if sujeto is None:
            return [dict(f) for f in self._q("SELECT * FROM perfil ORDER BY ts")]
        f = self._q("SELECT * FROM perfil WHERE sujeto = ?", (clave(sujeto),))
        return dict(f[0]) if f else None

    def perfil_buscar(self, texto):
        """El dato del perfil cuyo sujeto más se parece a `texto` («mi color favorito» ↔ «color favorito»)."""
        palabras = {w for w in clave(texto).split() if len(w) > 2 and w not in _VACIAS | _PREGUNTONAS}
        mejor, puntos = None, 0
        for f in self.perfil():
            comunes = len(palabras & set(f["sujeto"].split()))
            if comunes > puntos:
                mejor, puntos = f, comunes
        return mejor

    # --- contexto de la conversación (sobrevive a reinicios y a la carga en caliente) ---------
    def contexto_guardar(self, datos):
        self.ajustar("contexto", json.dumps(dict(datos, ts=time.time()), ensure_ascii=False, default=str))

    def contexto_cargar(self, max_edad=3 * 3600):
        try:
            d = json.loads(self.ajuste("contexto") or "{}")
        except ValueError:
            return {}
        return d if d and time.time() - d.get("ts", 0) <= max_edad else {}

    # --- hechos ----------------------------------------------------------
    def guardar_hecho(self, texto):
        with self._lock:
            igual = self._q("SELECT id FROM hechos WHERE lower(texto) = lower(?)", (texto,))
            if igual:                                   # ya lo sabía: no lo apunto dos veces
                return igual[0]["id"]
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

    def acciones_entre(self, desde, hasta, limite=50):
        """Acciones con sus parámetros entre dos instantes, de la más antigua a la más reciente."""
        filas = self._q("SELECT id, ts, habilidad, params, nivel, resultado FROM acciones "
                        "WHERE ts >= ? AND ts < ? ORDER BY ts LIMIT ?", (desde, hasta, limite))
        return [dict(f, params=json.loads(f["params"])) for f in filas]

    def ultima_accion(self, habilidades):
        """La acción más reciente de alguna de esas habilidades (para «otra vez» tras reiniciar)."""
        marcas = ",".join("?" * len(habilidades))
        f = self._q(f"SELECT habilidad, params FROM acciones WHERE habilidad IN ({marcas}) "
                    "ORDER BY ts DESC LIMIT 1", tuple(habilidades))
        return (f[0]["habilidad"], json.loads(f[0]["params"])) if f else None

    def ultima_reversa(self, habilidad):
        """La reversa guardada de la última acción de esa habilidad («borra el proyecto que creaste»)."""
        f = self._q("SELECT reversa FROM acciones WHERE habilidad = ? AND reversa IS NOT NULL "
                    "ORDER BY ts DESC LIMIT 1", (habilidad,))
        return json.loads(f[0]["reversa"]) if f else None

    # --- correcciones: lo que el usuario me enseñó que significaba una frase --------
    def correccion(self, frase, etiqueta, origen):
        """Anota que `frase` significa la orden `etiqueta`. origen: «corregir», «confirmar» o «implicita»
        (la entendí por parecido y no me dijiste que estuviera mal)."""
        k = clave(frase)
        if not k:
            return
        with self._lock:
            self._x("DELETE FROM correcciones WHERE frase = ? AND etiqueta = ?", (k, etiqueta))
            self._x("INSERT INTO correcciones(ts, frase, etiqueta, origen) VALUES(?,?,?,?)",
                    (time.time(), k, etiqueta, origen))

    def correcciones(self):
        return [dict(f) for f in self._q("SELECT * FROM correcciones ORDER BY id")]

    def correcciones_nuevas(self):
        return self._q("SELECT count(*) AS n FROM correcciones WHERE usada = 0")[0]["n"]

    def correcciones_usadas(self):
        self._x("UPDATE correcciones SET usada = 1 WHERE usada = 0")

    def correcciones_descartar_implicitas(self):
        """Las confirmaciones implícitas nuevas empeoraron la red: no vuelven a entrenarla."""
        self._x("UPDATE correcciones SET usada = 2 WHERE usada = 0 AND origen = 'implicita'")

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

    # --- tareas: lo que empecé y si lo terminé -----------------------------
    # Estados: en_curso (trabajando), hecha, fallida, interrumpida (se cerró ARIS o se fue la luz),
    # a_medias (te pregunté un dato y no llegó), descartada (no quieres retomarla), retomada.
    SIN_TERMINAR = ("en_curso", "fallida", "interrumpida", "a_medias")

    def tarea_crear(self, habilidad, params, descripcion, estado="en_curso", falta=None):
        return self._x(
            "INSERT INTO tareas(inicio, habilidad, params, descripcion, estado, falta, pid) VALUES(?,?,?,?,?,?,?)",
            (time.time(), habilidad, json.dumps(params, ensure_ascii=False, default=str), descripcion, estado,
             falta, os.getpid())).lastrowid

    def tarea_cerrar(self, tid, estado, detalle=None):
        self._x("UPDATE tareas SET estado = ?, detalle = coalesce(?, detalle), fin = ? WHERE id = ?",
                (estado, detalle, time.time(), tid))

    def tarea_borrar(self, tid):
        self._x("DELETE FROM tareas WHERE id = ?", (tid,))

    def tarea(self, tid):
        f = self._q("SELECT * FROM tareas WHERE id = ?", (tid,))
        return self._pend(f[0]) if f else None

    def tareas_sin_terminar(self, dias=14):
        """Lo que quedó sin terminar en los últimos `dias`, de lo más antiguo a lo más nuevo."""
        marcas = ",".join("?" * len(self.SIN_TERMINAR))
        return [self._pend(f) for f in self._q(
            f"SELECT * FROM tareas WHERE estado IN ({marcas}) AND inicio >= ? ORDER BY id",
            self.SIN_TERMINAR + (time.time() - dias * 86400,))]

    def tareas_interrumpidas(self):
        """Al arrancar: lo que estaba en marcha en una ARIS que ya no existe (se cerró o se fue la luz)
        queda como interrumpido. Lo de otra ARIS viva (la consola midiendo, por ejemplo) no se toca."""
        vivos = set()
        for f in self._q("SELECT DISTINCT pid FROM tareas WHERE estado = 'en_curso'"):
            if f["pid"] == os.getpid():
                vivos.add(f["pid"])                  # esta misma ARIS: sigue trabajando
                continue
            try:
                if f["pid"]:
                    with open(f"/proc/{f['pid']}/cmdline", "rb") as c:     # vivo y es ARIS (no un pid reusado)
                        if b"aris" in c.read().lower():
                            vivos.add(f["pid"])
            except OSError:
                pass
        filas = self._q("SELECT id, pid FROM tareas WHERE estado = 'en_curso'")
        for f in filas:
            if f["pid"] not in vivos:
                self.tarea_cerrar(f["id"], "interrumpida", "ARIS se cerró antes de terminar")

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

    def recordatorio_borrar(self, rid):
        self._x("DELETE FROM recordatorios WHERE id = ?", (rid,))

    def recordatorios_vencidos(self, ahora=None):
        """Devuelve los recordatorios cuya hora ya llegó y los marca como hechos."""
        with self._lock:
            filas = self._q("SELECT id, texto FROM recordatorios WHERE hecho = 0 AND cuando <= ?",
                            (ahora or time.time(),))
            for f in filas:
                self._x("UPDATE recordatorios SET hecho = 1 WHERE id = ?", (f["id"],))
            return [f["texto"] for f in filas]
