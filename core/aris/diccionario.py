"""Diccionario español ⇄ inglés, sin internet (FreeDict, sacado de Wiktionary; CC BY-SA 4.0).

Los diccionarios vienen en TEI (XML) en datos/diccionarios/. ARIS los «aprende» una vez (orden «aprende inglés con el
diccionario»): los convierte en una base SQLite (datos/diccionarios/diccionario.db) con cada pareja
palabra-traducción, su tipo (sustantivo, verbo…), el sentido en inglés y la pronunciación. El inglés→español
(68.702 palabras) se usa también al revés para español→inglés, junto al español→inglés (4.502).
Sin LLM: traduce palabras y expresiones; una frase entera la traduce palabra a palabra y lo avisa.
"""
import glob
import os
import re
import sqlite3
import threading
import xml.etree.ElementTree as ET

from . import config
from .texto import clave

CARPETA = os.path.join(config.DATOS_PROYECTO, "diccionarios")
BASE = os.path.join(CARPETA, "diccionario.db")
VERSION = "2"      # 2: la pronunciación más común (americana o británica)
TIPOS = {"n": "sustantivo", "v": "verbo", "adj": "adjetivo", "adv": "adverbio", "pron": "pronombre",
         "prep": "preposición", "conj": "conjunción", "int": "interjección", "num": "número", "art": "artículo",
         "pn": "nombre propio", "phr": "expresión", "prov": "refrán", "abbr": "abreviatura", "suffix": "sufijo",
         "prefix": "prefijo", "det": "determinante", "particle": "partícula"}
_TEI = "{http://www.tei-c.org/ns/1.0}"
_ESQUEMA = """
CREATE TABLE IF NOT EXISTS pares(es TEXT NOT NULL, es_clave TEXT NOT NULL, en TEXT NOT NULL, en_clave TEXT NOT NULL,
    tipo TEXT, sentido TEXT, pron TEXT, orden INTEGER NOT NULL, origen TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta(clave TEXT PRIMARY KEY, valor TEXT);
"""


def _texto(e):
    return re.sub(r"\s+", " ", "".join(e.itertext())).strip() if e is not None else ""


def _entradas(ruta):
    """Recorre un TEI sin cargarlo entero: (palabra, [pron], tipo, [(traducciones, sentido)])."""
    for _, e in ET.iterparse(ruta, events=("end",)):
        if e.tag != _TEI + "entry":
            continue
        palabra = _texto(e.find(f"{_TEI}form/{_TEI}orth"))
        prons = [_texto(p) for p in e.findall(f"{_TEI}form/{_TEI}pron")]
        tipo = _texto(e.find(f"{_TEI}gramGrp/{_TEI}pos")) or None
        sentidos = []
        for s in e.findall(f"{_TEI}sense"):
            trads = [_texto(q) for c in s.findall(f"{_TEI}cit") if c.get("type") == "trans"
                     for q in c.findall(f"{_TEI}quote")]
            definicion = "; ".join(_texto(d) for d in s.findall(f".//{_TEI}def"))[:200]
            if trads:
                sentidos.append((trads, definicion))
        e.clear()
        if palabra and sentidos:
            yield palabra.replace("\\", ""), prons, tipo, sentidos


def _pron_comun(prons):
    """De todas las pronunciaciones de Wiktionary, la americana o británica (no las de acentos poco comunes)."""
    if not prons:
        return None
    raras = re.compile(r"[ɐʉɘɵɜ̃ʎʏ]|ɒʊ|æɪ|ɑe|ɐɪ")
    comunes = [p for p in prons if not raras.search(p)]
    return next((p for p in comunes if re.search(r"oʊ|ɹ|ɑ|eɪ", p)), (comunes or prons)[0])


def _tei(nombre):
    r = glob.glob(os.path.join(CARPETA, nombre, "**", f"{nombre}.tei"), recursive=True)
    return r[0] if r else None


def construir(ruta=BASE, al_avanzar=None):
    """Aprende los diccionarios (unos 30–60 s). Devuelve cuántas parejas guardó."""
    en_es, es_en = _tei("eng-spa"), _tei("spa-eng")
    if not en_es and not es_en:
        raise FileNotFoundError(f"No encuentro los diccionarios (TEI) en {CARPETA}")
    temporal = ruta + ".nuevo"
    if os.path.exists(temporal):
        os.remove(temporal)
    db = sqlite3.connect(temporal)
    db.executescript(_ESQUEMA)
    filas, n = [], 0

    def volcar():
        db.executemany("INSERT INTO pares VALUES(?,?,?,?,?,?,?,?,?)", filas)
        filas.clear()

    for origen, ruta_tei in (("en", en_es), ("es", es_en)):
        if not ruta_tei:
            continue
        for palabra, prons, tipo, sentidos in _entradas(ruta_tei):
            orden = 0
            for trads, definicion in sentidos:
                for t in trads:
                    if origen == "en":
                        en, es, pron = palabra, t, _pron_comun(prons)
                    else:
                        es, en, pron = palabra, t, None
                    filas.append((es, clave(es), en, clave(en), tipo, definicion or None, pron, orden, origen))
                    orden += 1
                    n += 1
            if len(filas) > 5000:
                volcar()
                if al_avanzar:
                    al_avanzar(n)
    volcar()
    db.execute("CREATE INDEX es_i ON pares(es_clave)")
    db.execute("CREATE INDEX en_i ON pares(en_clave)")
    db.execute("INSERT INTO meta VALUES('version', ?)", (VERSION,))
    db.execute("INSERT INTO meta VALUES('parejas', ?)", (str(n),))
    db.commit()
    db.close()
    os.replace(temporal, ruta)          # se cambia de golpe: si se va la luz a mitad, queda el anterior
    return n


class Diccionario:
    def __init__(self, ruta=BASE):
        self.ruta = ruta
        self._db = None
        self._lock = threading.Lock()

    def listo(self):
        return os.path.isfile(self.ruta)

    def al_dia(self):
        try:
            return self._q("SELECT valor FROM meta WHERE clave = 'version'")[0]["valor"] == VERSION
        except Exception:
            return False

    def _q(self, sql, args=()):
        with self._lock:
            if self._db is None:
                self._db = sqlite3.connect(f"file:{self.ruta}?mode=ro", uri=True, check_same_thread=False)
                self._db.row_factory = sqlite3.Row
            return [dict(r) for r in self._db.execute(sql, args)]

    def cerrar(self):
        with self._lock:
            if self._db:
                self._db.close()
                self._db = None

    def parejas(self):
        r = self._q("SELECT valor FROM meta WHERE clave = 'parejas'")
        return int(r[0]["valor"]) if r else 0

    @staticmethod
    def _formas(k, idioma):
        """La palabra y sus formas base probables: «ventanas» → «ventana», «running» → «run»."""
        formas = [k]
        if " " in k:
            return formas
        if idioma == "es":
            for fin, por in (("ces", "z"), ("es", ""), ("s", ""), ("a", "o"), ("as", "o")):
                if k.endswith(fin) and len(k) > len(fin) + 2:
                    formas.append(k[: -len(fin)] + por)
        else:
            for fin, por in (("ies", "y"), ("es", ""), ("s", ""), ("ing", ""), ("ing", "e"), ("ed", ""), ("ed", "e")):
                if k.endswith(fin) and len(k) > len(fin) + 2:
                    base = k[: -len(fin)] + por
                    formas.append(base)
                    if not por and len(base) > 2 and base[-1] == base[-2] and base[-1] not in "aeiouls":
                        formas.append(base[:-1])                     # running → runn → run
        return formas

    def buscar(self, palabra, de="es"):
        """Traducciones de `palabra` (del idioma `de`), las más comunes primero:
        [{"palabra", "traduccion", "tipo", "sentido", "pron", "forma"}]."""
        k = clave(palabra)
        col, otra = ("es", "en") if de == "es" else ("en", "es")
        for forma in self._formas(k, de):
            filas = self._q(f"SELECT * FROM pares WHERE {col}_clave = ? LIMIT 400", (forma,))
            if not filas:
                continue
            # Más común primero: lo que más se repite como traducción, luego su orden en la entrada.
            cuenta = {}
            for f in filas:
                cuenta[f[otra]] = cuenta.get(f[otra], 0) + (3 if f["orden"] == 0 else 1)
            vistas, salida = set(), []
            for f in sorted(filas, key=lambda f: (-cuenta[f[otra]], f["orden"])):
                t = f[otra]
                if clave(t) in vistas or clave(t) == forma:
                    continue
                vistas.add(clave(t))
                salida.append({"palabra": f[col], "traduccion": t, "tipo": TIPOS.get(f["tipo"] or "", f["tipo"]),
                               "sentido": f["sentido"], "pron": f["pron"], "forma": forma})
            if salida:
                return salida
        return []

    def formas_base(self, palabra):
        """«running» → ["run"]: las formas base que también están en el diccionario (si la palabra es otra)."""
        k = clave(palabra)
        return [f for f in self._formas(k, "en")[1:]
                if self._q("SELECT 1 FROM pares WHERE en_clave = ? LIMIT 1", (f,))]

    def idioma_de(self, palabra):
        """«es», «en» o None, según dónde aparece (si está en los dos, el que tenga más traducciones)."""
        k = clave(palabra)
        es = self._q("SELECT count(*) AS n FROM pares WHERE es_clave = ?", (k,))[0]["n"]
        en = self._q("SELECT count(*) AS n FROM pares WHERE en_clave = ?", (k,))[0]["n"]
        return None if not es and not en else ("es" if es >= en else "en")

    def al_ingles(self, palabra, maximo=3):
        return [r["traduccion"] for r in self.buscar(palabra, "es")[:maximo]]


_compartido = None


def compartido():
    """El diccionario de ARIS (o None si aún no lo ha aprendido)."""
    global _compartido
    if _compartido is None or not _compartido.listo():
        d = Diccionario()
        _compartido = d if d.listo() else None
    return _compartido

