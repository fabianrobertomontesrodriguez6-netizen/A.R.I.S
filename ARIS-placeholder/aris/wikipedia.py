"""Wikipedia en español sin conexión (archivo ZIM de Kiwix, versión «mini»: la introducción de
cada artículo). Para lo que no está en tus libros: personas, lugares, historia, ciencia…"""
import glob
import html
import html.parser
import logging
import os
import re
import threading

from . import config
from .texto import clave

log = logging.getLogger("aris")


class _Texto(html.parser.HTMLParser):
    """Párrafos y elementos de lista del HTML de un artículo, sin tablas, notas ni coordenadas."""
    _SALTAR = {"table", "style", "script", "sup", "figure", "figcaption", "math", "nav", "aside"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parrafos, self.items, self._buf, self._en = [], [], [], None
        self._saltar_tag, self._saltar_n = None, 0

    def handle_starttag(self, tag, attrs):
        if self._saltar_tag:
            if tag == self._saltar_tag:
                self._saltar_n += 1
            return
        clases = dict(attrs).get("class") or ""
        if tag in self._SALTAR or re.search(r"\b(?:geo|noprint|mw-ref|reference|infobox)\b", clases):
            self._saltar_tag, self._saltar_n = tag, 1
        elif tag in ("p", "li"):
            self._en, self._buf = tag, []

    def handle_endtag(self, tag):
        if self._saltar_tag:
            if tag == self._saltar_tag:
                self._saltar_n -= 1
                if self._saltar_n == 0:
                    self._saltar_tag = None
            return
        if tag == self._en:
            t = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if t:
                (self.parrafos if tag == "p" else self.items).append(t)
            self._en = None

    def handle_data(self, data):
        if self._en and not self._saltar_tag:
            self._buf.append(data)


def _limpiar(t):
    t = re.sub(r"\[\s*(?:\d+|nota \d+|cita requerida|[a-z])\s*\]", "", t)
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\(\s*[;,]\s*", "(", t)
    return re.sub(r"\s+", " ", t).strip()


def _resultados(busqueda, n):
    """libzim cambió de nombre el método entre versiones."""
    f = getattr(busqueda, "getResults", None) or getattr(busqueda, "get_results")
    return f(0, n)


class Wikipedia:
    def __init__(self, ruta):
        from libzim.reader import Archive
        self.ruta = ruta
        self._arch = Archive(ruta)
        self._lock = threading.Lock()
        m = re.search(r"_(\d{4})-(\d{2})\.zim$", ruta)
        meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
                 "octubre", "noviembre", "diciembre"]
        self.version = f"{meses[int(m.group(2)) - 1]} de {m.group(1)}" if m else ""

    @staticmethod
    def encontrar():
        archivos = sorted(glob.glob(os.path.join(config.WIKIPEDIA, "*.zim")))
        return archivos[-1] if archivos else None

    @classmethod
    def cargar(cls):
        ruta = cls.encontrar()
        if not ruta:
            return None
        try:
            import libzim  # noqa: F401
            return cls(ruta)
        except Exception:
            log.exception("no pude abrir la Wikipedia en %s", ruta)
            return None

    def _sugerencias(self, consulta, n=8):
        from libzim.suggestion import SuggestionSearcher
        with self._lock:
            r = SuggestionSearcher(self._arch).suggest(consulta)
            return list(_resultados(r, n))

    def _texto_completo(self, consulta, n=5):
        from libzim.search import Query, Searcher
        with self._lock:
            if not self._arch.has_fulltext_index:
                return []
            r = Searcher(self._arch).search(Query().set_query(consulta))
            return list(_resultados(r, n))

    def _leer(self, ruta):
        with self._lock:
            e = self._arch.get_entry_by_path(ruta)
            for _ in range(5):
                if not e.is_redirect:
                    break
                e = e.get_redirect_entry()
            titulo = e.title
            contenido = bytes(e.get_item().content).decode("utf-8", "replace")
        p = _Texto()
        p.feed(contenido)
        parrafos = [_limpiar(x) for x in p.parrafos]
        parrafos = [x for x in parrafos if len(x.split()) >= 6]
        return {"titulo": titulo, "parrafos": parrafos, "items": [_limpiar(x) for x in p.items], "ruta": ruta}

    def articulo(self, tema):
        """El artículo que mejor encaja con el tema, o None."""
        tema = tema.strip(" ?¿.,")
        if not tema:
            return None
        k = clave(tema)
        # primero el artículo con ese título exacto («Cuba», no «CUBA (club)»)
        for v in dict.fromkeys([tema, tema[:1].upper() + tema[1:], tema.title()]):
            ruta = v.replace(" ", "_")
            with self._lock:
                existe = self._arch.has_entry_by_path(ruta)
            if existe:
                art = self._leer(ruta)
                if art["parrafos"]:
                    art["desambiguacion"] = bool(re.search(r"(?:puede referirse a|puede hacer referencia a)",
                                                           " ".join(art["parrafos"][:2])))
                    return art
        candidatos = self._sugerencias(tema)
        if not candidatos:
            candidatos = self._texto_completo(tema)
        if not candidatos:
            return None
        # el título exacto primero («Python» y no «Python (película)»)
        def puntos(ruta):
            t = clave(ruta.replace("_", " "))
            return (t == k) * 3 + t.startswith(k) + (-1 if "(" in ruta else 0)
        mejor = max(candidatos, key=puntos)
        art = self._leer(mejor)
        if not art["parrafos"] and not art["items"]:
            return None
        art["desambiguacion"] = bool(re.search(r"(?:puede referirse a|puede hacer referencia a|"
                                               r"se puede referir a)", " ".join(art["parrafos"][:2])))
        return art


def cargar():
    return Wikipedia.cargar()
