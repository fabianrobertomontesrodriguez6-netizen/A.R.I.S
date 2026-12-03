"""Biblioteca de ARIS: lee libros, los indexa y responde citando pasajes literales.

Sin LLM: búsqueda BM25 (FTS5) sobre raíces de palabras, puntuación de frases por
términos de la pregunta, resúmenes con TextRank y repaso con cajas de Leitner.
"""
import functools
import logging
import html.parser
import math
import os
import random
import re
import sqlite3
import threading
import time
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter

from . import refinar
from .texto import clave, plano

log = logging.getLogger(__name__)

FORMATOS = {".pdf", ".epub", ".txt", ".md", ".rst", ".docx", ".html", ".htm", ".odt", ".doc", ".rtf", ".pptx",
            ".ppt", ".odp"}
PALABRAS_FRAGMENTO = 180

ESQUEMA = """
CREATE TABLE IF NOT EXISTS libros(
    id INTEGER PRIMARY KEY, titulo TEXT NOT NULL, ruta TEXT UNIQUE NOT NULL,
    formato TEXT NOT NULL, huella TEXT NOT NULL, fragmentos INTEGER NOT NULL DEFAULT 0,
    ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS fragmentos(
    id INTEGER PRIMARY KEY, libro INTEGER NOT NULL, orden INTEGER NOT NULL,
    capitulo TEXT, pagina INTEGER, linea INTEGER, texto TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS fragmentos_libro ON fragmentos(libro, orden);
CREATE VIRTUAL TABLE IF NOT EXISTS fragmentos_fts USING fts5(
    raices, tokenize = "unicode61 remove_diacritics 2");
CREATE TABLE IF NOT EXISTS definiciones(
    id INTEGER PRIMARY KEY, termino TEXT NOT NULL, clave TEXT NOT NULL,
    definicion TEXT NOT NULL, fragmento INTEGER NOT NULL, glosario INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS definiciones_clave ON definiciones(clave);
CREATE TABLE IF NOT EXISTS repaso(
    definicion INTEGER PRIMARY KEY, caja INTEGER NOT NULL, proximo REAL NOT NULL,
    aciertos INTEGER NOT NULL DEFAULT 0, fallos INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS meta(clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vectores(
    fragmento INTEGER NOT NULL, parte INTEGER NOT NULL, v BLOB NOT NULL, PRIMARY KEY(fragmento, parte));
"""
PALABRAS_PARTE = 95       # el modelo de sentido lee como mucho ~128 piezas: el pasaje va en trozos

VACIAS = set("""
a al algo algun alguna algunas alguno algunos ante antes aqui asi aun bajo bien cada como con
contra cual cuales cuando de del desde donde dos e el ella ellas ello ellos en entre era eran
es esa esas ese eso esos esta estan estas este esto estos fue fueron ha hace hacen hacer hasta
hay la las le les lo los mas me mi mis mucho muy nada ni no nos o otra otras otro otros para
pero poco por porque puede pueden que quien se sea ser si sin sobre son su sus tambien tan
te tiene tienen todo todos tu tus un una unas uno unos y ya yo
the of to on by be this that are an at
dime explica explicame quiero saber libros libro dicen dice favor sirve sirven puedo podemos
hago hacemos forma manera debo debe necesito utilizar utilizo uso usa usar usan funciona
existe significa quiere decir algun mejor
""".split())

# Equivalencias para que una pregunta encuentre pasajes escritos con otras palabras
# (los manuales mezclan español e inglés). Un sinónimo cuenta la mitad que la palabra pedida.
SINONIMOS = [
    {"funcion", "funciones", "def", "function"},
    {"lista", "listas", "list"},
    {"diccionario", "diccionarios", "dict"},
    {"tupla", "tuplas", "tuple"},
    {"cadena", "cadenas", "string", "str"},
    {"bucle", "bucles", "ciclo", "ciclos", "for", "while", "iterar"},
    {"error", "errores", "excepcion", "excepciones", "exception", "try", "except"},
    {"clase", "clases", "class"},
    {"modulo", "modulos", "module", "import", "importar", "paquete", "paquetes"},
    {"archivo", "archivos", "fichero", "ficheros", "file", "open"},
    {"leer", "leo", "lee", "read", "lectura"},
    {"escribir", "escribo", "escribe", "write", "escritura"},
    {"variable", "variables", "asignacion", "asignar"},
    {"condicional", "condicionales", "if", "else", "elif"},
    {"rama", "ramas", "branch"},
    {"confirmacion", "confirmaciones", "commit", "commits", "confirmar"},
    {"repositorio", "repositorios", "repo", "repository"},
    {"fusionar", "fusiono", "fusion", "merge"},
    {"deshacer", "deshago", "deshaz", "revertir", "revert", "reset", "amend"},
    {"ordenar", "ordeno", "ordena", "sort", "sorted"},
    {"instalar", "instalo", "instala", "install"},
    {"entero", "enteros", "int"},
    {"flotante", "float"},
    {"booleano", "bool"},
    {"conjunto", "conjuntos", "set"},
    {"argumento", "argumentos", "parametro", "parametros"},
    {"imprimir", "imprimo", "print"},
    {"teclado", "input"},
    {"longitud", "tamano", "len"},
]
_SINONIMO = {}
for _grupo in SINONIMOS:
    for _p in _grupo:
        _SINONIMO.setdefault(_p, set()).update(_grupo - {_p})

# --- raíces de palabras ------------------------------------------------------

try:
    import snowballstemmer
    RAIZADOR = "snowball-es"
    _por_hilo = threading.local()       # el raizador no es seguro entre hilos (el mapa se hace en segundo plano)

    def _raiz(p):
        r = getattr(_por_hilo, "raizador", None)
        if r is None:
            r = _por_hilo.raizador = snowballstemmer.stemmer("spanish")
        return r.stemWord(p)
except ImportError:      # sin el paquete: versión sencilla, peor pero funcional
    RAIZADOR = "simple-es"
    _SUFIJOS = sorted("""aciones acion amientos amiento imientos imiento amente mente idades
        idad ables able ibles ible istas ista ismos ismo adoras adores adora ador antes ante
        ancias ancia encias encia osos osas oso osa ivos ivas ivo iva iones ion ando iendo
        aron ieron aba aban ada adas ado ados ida idas ido idos ar er ir es s a o e""".split(),
                      key=len, reverse=True)

    def _raiz(p):
        p = plano(p)
        for s in _SUFIJOS:
            if p.endswith(s) and len(p) - len(s) >= 3:
                return p[:-len(s)]
        return p


def palabras(texto):
    return re.findall(r"\w+", texto.lower())


@functools.lru_cache(maxsize=200000)
def raiz(p):
    return plano(_raiz(p))


def texto_raices(texto):
    return " ".join(raiz(p) for p in palabras(texto))


_EN = set("the of is and to are a an in which or for that with returns return this be it by from as".split())
_ES = set("el la de que y en los las un una es por con para se del al lo como su son".split())


def es_ingles(texto):
    p = re.findall(r"[a-záéíóúñ]+", texto.lower())
    return sum(w in _EN for w in p) > sum(w in _ES for w in p)


def cobertura(terminos, pesos, total, presentes):
    """Fracción (ponderada por rareza) de los términos pedidos que aparecen; sinónimo = mitad."""
    c = 0.0
    for r, sin in terminos:
        if r in presentes:
            c += pesos[r]
        elif sin & presentes:
            c += pesos[r] * 0.5
    return c / total


def raices_consulta(texto):
    """Raíces significativas de una pregunta: [(raíz, {raíces de sinónimos})]."""
    vistas, salida = set(), []
    for p in palabras(texto):
        k = plano(p)
        if k in VACIAS or (len(k) < 2 and not k.isdigit()):
            continue
        r = raiz(p)
        if r in vistas:
            continue
        vistas.add(r)
        salida.append((r, {raiz(s) for s in _SINONIMO.get(k, ())} - {r}))
    return salida


# --- frases ------------------------------------------------------------------

_FIN_FRASE = re.compile(r"(?<=[.!?])\s+(?=[\"«¿¡(]?[A-ZÁÉÍÓÚÑ0-9])")


def es_prosa(texto):
    t = texto.strip()
    if not t or t.startswith((">>>", "...", "$ ", "#", "//")):
        return False
    letras = re.findall(r"[A-Za-zÁÉÍÓÚáéíóúÑñü]{2,}", t)
    simbolos = sum(t.count(c) for c in "{}[]=<>;|\\")
    return len(letras) >= 5 and simbolos / max(len(t), 1) < 0.09


def frases(texto):
    """Frases de prosa de un texto (descarta bloques de código)."""
    salida = []
    for parrafo in re.split(r"\n\s*\n", texto):
        lineas = [l for l in parrafo.split("\n") if l.strip()]
        if not lineas:
            continue
        prosa = " ".join(l.strip() for l in lineas)
        if not es_prosa(prosa):
            continue
        for f in _FIN_FRASE.split(prosa):
            f = re.sub(r"\s+", " ", f).strip()
            f = f.split(" >>> ")[0].strip()        # código pegado a la frase en algunos PDF
            if len(f.split()) >= 4 and f.count("|") < 3 and "+--" not in f and not f.startswith(">>>"):
                salida.append(f)
    return salida


def solo_prosa(texto):
    """Para leer en voz alta: sin código."""
    partes = []
    for parrafo in re.split(r"\n\s*\n", texto):
        prosa = " ".join(l.strip() for l in parrafo.split("\n") if l.strip())
        if es_prosa(prosa):
            partes.append(prosa)
    return "\n".join(partes)


def textrank(lista, k=5):
    """Índices de las k frases más centrales, en su orden original."""
    n = len(lista)
    if n <= k:
        return list(range(n))
    conj = [{raiz(p) for p in palabras(f) if plano(p) not in VACIAS} for f in lista]
    vecinos = [[] for _ in range(n)]
    for i in range(n):
        if not conj[i]:
            continue
        for j in range(i + 1, n):
            c = len(conj[i] & conj[j])
            if c:
                w = c / (math.log(len(conj[i]) + 1) + math.log(len(conj[j]) + 1))
                vecinos[i].append((j, w))
                vecinos[j].append((i, w))
    totales = [sum(w for _, w in v) or 1.0 for v in vecinos]
    puntos = [1.0] * n
    for _ in range(25):
        puntos = [0.15 + 0.85 * sum(puntos[j] * w / totales[j] for j, w in vecinos[i])
                  for i in range(n)]
    # Penaliza frases muy largas o muy cortas: resúmenes más legibles.
    for i, f in enumerate(lista):
        largo = len(f.split())
        if largo > 45 or largo < 7:
            puntos[i] *= 0.6
    return sorted(sorted(range(n), key=lambda i: -puntos[i])[:k])


# --- lectura de formatos -----------------------------------------------------
# Cada lector genera párrafos: (capítulo, página, línea, texto).

_SUBRAYADO = re.compile(r"^([=*\-~#^\"+`])\1{2,}\s*$")


def _lineas_definicion(lineas):
    """Une 'término' + bloque sangrado (glosarios, firmas de funciones) en 'término: texto'.
    Genera (índice, línea, es_definición)."""
    i, n = 0, len(lineas)
    while i < n:
        l = lineas[i]
        j = i + 1
        if j < n and not lineas[j].strip():          # admite una línea en blanco en medio
            j += 1
        if (l.strip() and not l[0].isspace() and len(l) <= 90
                and not l.rstrip().endswith((".", ":", ",")) and j < n
                and lineas[j].startswith("   ") and not _SUBRAYADO.match(lineas[j].strip())
                and not (i + 1 < n and _SUBRAYADO.match(lineas[i + 1].strip()))):
            parrafo, k = [], j
            while k < n and lineas[k].startswith("   ") and lineas[k].strip():
                parrafo.append(lineas[k].strip())
                k += 1
            texto = " ".join(parrafo)
            if es_prosa(texto):
                yield i, f"{l.strip()}: {texto}", True
                i = k
                continue
        yield i, l, False
        i += 1


def _es_titulo(lineas, i):
    """¿La línea i es un título (subrayado reST o '#' de Markdown)? Devuelve su símbolo."""
    l = lineas[i]
    md = re.match(r"^(#{1,2})\s+\S", l)
    if md:
        return md.group(1)
    sig = lineas[i + 1].strip() if i + 1 < len(lineas) else ""
    m = _SUBRAYADO.match(sig)
    if m and l.strip() and not l[0].isspace() and abs(len(sig) - len(l.rstrip())) <= 3:
        return m.group(1)
    return None


def leer_txt(ruta):
    with open(ruta, encoding="utf-8-sig", errors="replace") as f:
        lineas = f.read().split("\n")
    subrayados = {i + 1 for i in range(len(lineas)) if _es_titulo(lineas, i) and
                  not lineas[i].startswith("#")}
    niveles, capitulo, parrafo, inicio = [], None, [], 0

    def soltar():
        if parrafo:
            yield capitulo, None, inicio + 1, "\n".join(parrafo)
        parrafo.clear()

    for i, l, es_def in _lineas_definicion(lineas):
        if i in subrayados:
            continue
        simbolo = None if es_def else _es_titulo(lineas, i)
        if simbolo:
            yield from soltar()
            if simbolo not in niveles:
                niveles.append(simbolo)
            if niveles.index(simbolo) <= 1:
                capitulo = l.lstrip("# ").strip()
            continue
        if es_def or not l.strip():
            yield from soltar()
            if es_def:
                yield capitulo, None, i + 1, l
            inicio = i + 1
            continue
        if not parrafo:
            inicio = i
        parrafo.append(l.rstrip())
    yield from soltar()


def _sin_numeros(linea):
    return re.sub(r"\d+", "#", linea.strip().lower())


def _lineas_pdf(pagina):
    """Líneas de una página con su tamaño de letra, si son código o negrita y su posición."""
    for bloque in pagina.get_text("dict", sort=True)["blocks"]:
        if bloque.get("type") != 0:
            continue
        for linea in bloque["lines"]:
            spans = [s for s in linea["spans"] if s["text"].strip()]
            if not spans:
                continue
            texto = "".join(s["text"] for s in linea["spans"]).rstrip()
            fuentes = [s["font"].lower() for s in spans]
            yield {"texto": texto.strip(), "tam": round(max(s["size"] for s in spans), 1),
                   "mono": all(any(m in f for m in ("mono", "courier", "code", "consol")) for f in fuentes),
                   "negrita": all(s["flags"] & 16 for s in spans),
                   "y0": linea["bbox"][1], "y1": linea["bbox"][3]}


def _parrafos_pdf(lineas):
    """Une líneas en párrafos: corta al cambiar de letra, de estilo o al haber un hueco."""
    actual, previa = [], None
    for l in lineas:
        alto = max(l["y1"] - l["y0"], 1)
        if previa and (abs(l["tam"] - previa["tam"]) > 0.4 or l["mono"] != previa["mono"]
                       or l["negrita"] != previa["negrita"] or l["y0"] - previa["y1"] > 0.45 * alto
                       or l["y0"] < previa["y0"] - 2):
            yield actual
            actual = []
        actual.append(l)
        previa = l
    if actual:
        yield actual


def leer_pdf(ruta):
    import pymupdf
    doc = pymupdf.open(ruta)
    paginas = [list(_parrafos_pdf(_lineas_pdf(p))) for p in doc]
    indice = sorted((pag, nivel, titulo.strip()) for nivel, titulo, pag in doc.get_toc() if nivel <= 2)
    doc.close()
    tamanos = Counter(l["tam"] for pag in paginas for par in pag for l in par if not l["mono"])
    cuerpo = tamanos.most_common(1)[0][0] if tamanos else 10

    def texto_de(par):
        if par[0]["mono"]:
            return "\n".join("   " + l["texto"] for l in par)
        t = ""
        for l in par:
            if t.endswith("-") and l["texto"][:1].islower():
                t = t[:-1] + l["texto"]
            else:
                t = (t + " " + l["texto"]).strip()
        return t

    paginas = [[texto_de(par) for par in pag] for pag in paginas]
    # Cabeceras y pies: párrafos de los bordes de la página que se repiten en muchas páginas.
    bordes = Counter()
    for pag in paginas:
        for t in set(pag[:2] + pag[-2:]):
            bordes[_sin_numeros(t)] += 1
    repetidos = {t for t, c in bordes.items() if c >= max(3, len(paginas) // 20)}
    capitulo, k = None, 0
    for n, pag in enumerate(paginas, 1):
        while k < len(indice) and indice[k][0] <= n:
            capitulo = indice[k][2]
            k += 1
        for i, t in enumerate(pag):
            if (i < 2 or i >= len(pag) - 2) and (_sin_numeros(t) in repetidos or re.fullmatch(r"\d+", t)):
                continue
            if len(t) < 3 or re.search(r"(?:\. ?){6,}", t):        # índices con puntos suspensivos
                continue
            t = re.sub(r"^(?:NOTA|NOTE|TIP|SUGERENCIA|ADVERTENCIA)\s+", "", t)
            yield capitulo, n, None, t


class _Html(html.parser.HTMLParser):
    BLOQUES = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "pre",
               "blockquote", "section", "article", "dt", "dd", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes, self.titulos, self._en_titulo, self._ignorar, self._pre = [], [], None, 0, 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self._ignorar += 1
        if tag == "pre":
            self._pre += 1
        if tag in self.BLOQUES:
            self.partes.append("\n\n")
        if tag in ("h1", "h2"):
            self._en_titulo = []

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self._ignorar = max(0, self._ignorar - 1)
        if tag == "pre":
            self._pre = max(0, self._pre - 1)
        if tag in ("h1", "h2") and self._en_titulo is not None:
            t = re.sub(r"\s+", " ", "".join(self._en_titulo)).strip()
            if t:
                self.titulos.append((len(self.partes), t))
            self._en_titulo = None
        if tag in self.BLOQUES:
            self.partes.append("\n\n")

    def handle_data(self, data):
        if self._ignorar:
            return
        if self._en_titulo is not None:
            self._en_titulo.append(data)
        if self._pre:
            self.partes.append("\n".join("   " + l for l in data.split("\n")))
        else:
            self.partes.append(re.sub(r"\s+", " ", data))


def _parrafos_html(contenido, capitulo, pagina):
    p = _Html()
    p.feed(contenido)
    titulos = dict(p.titulos)
    actual = capitulo
    trozos = []
    for i, parte in enumerate(p.partes):
        if i in titulos:
            yield from _cerrar_html(trozos, actual, pagina)
            actual = titulos[i]
        trozos.append(parte)
    yield from _cerrar_html(trozos, actual, pagina)


def _cerrar_html(trozos, capitulo, pagina):
    texto = "".join(trozos)
    trozos.clear()
    for bloque in re.split(r"\n\s*\n", texto):
        if bloque.strip():
            yield capitulo, pagina, None, bloque.strip("\n") if bloque.startswith("   ") else bloque.strip()


def leer_html(ruta):
    with open(ruta, encoding="utf-8", errors="replace") as f:
        yield from _parrafos_html(f.read(), None, None)


def leer_epub(ruta):
    with zipfile.ZipFile(ruta) as z:
        contenedor = ET.fromstring(z.read("META-INF/container.xml"))
        opf_ruta = next(e.get("full-path") for e in contenedor.iter() if e.tag.endswith("rootfile"))
        opf = ET.fromstring(z.read(opf_ruta))
        base = os.path.dirname(opf_ruta)
        manifiesto = {e.get("id"): e.get("href") for e in opf.iter() if e.tag.endswith("}item")}
        orden = [e.get("idref") for e in opf.iter() if e.tag.endswith("}itemref")]
        capitulo = None
        for n, idref in enumerate(orden, 1):
            href = manifiesto.get(idref)
            if not href:
                continue
            try:
                contenido = z.read(os.path.normpath(os.path.join(base, href))).decode("utf-8", "replace")
            except KeyError:
                continue
            for cap, pag, lin, texto in _parrafos_html(contenido, capitulo, n):
                capitulo = cap
                yield cap, pag, lin, texto


def leer_docx(ruta):
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(ruta) as z:
        raiz_xml = ET.fromstring(z.read("word/document.xml"))
    capitulo = None
    for p in raiz_xml.iter(w + "p"):
        texto = "".join(t.text or "" for t in p.iter(w + "t")).strip()
        if not texto:
            continue
        estilo = p.find(f"{w}pPr/{w}pStyle")
        nombre = (estilo.get(w + "val") or "").lower() if estilo is not None else ""
        if nombre.startswith(("heading", "ttulo", "titulo", "title")):
            capitulo = texto
        yield capitulo, None, None, texto


def leer_odt(ruta):
    """LibreOffice Writer (.odt): títulos y párrafos de content.xml, en orden."""
    t = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
    with zipfile.ZipFile(ruta) as z:
        raiz_xml = ET.fromstring(z.read("content.xml"))
    capitulo = None

    def texto_de(e):
        partes = []
        for x in e.iter():
            if x.tag == t + "tab":
                partes.append("\t")
            elif x.tag == t + "line-break":
                partes.append("\n")
            elif x.tag == t + "s":
                partes.append(" " * int(x.get(t + "c", "1")))
            if x.text and x.tag not in (t + "note-citation",):
                partes.append(x.text)
            if x is not e and x.tail:
                partes.append(x.tail)
        return "".join(partes).strip()
    for e in raiz_xml.iter():
        if e.tag not in (t + "h", t + "p"):
            continue
        texto = texto_de(e)
        if not texto:
            continue
        if e.tag == t + "h" and int(e.get(t + "outline-level", "1")) <= 2:
            capitulo = texto
        yield capitulo, None, None, texto


def leer_con_libreoffice(ruta):
    """.doc, .rtf, .pptx, .odp…: LibreOffice (si está instalado en el PC) lo pasa a texto y lo leo como .txt."""
    import shutil
    import subprocess
    import tempfile
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise ValueError("para leer este formato hace falta LibreOffice, y no está instalado")
    with tempfile.TemporaryDirectory() as tmp:
        perfil = "file://" + os.path.join(tmp, "perfil")      # perfil aparte: no choca con un LibreOffice abierto
        filtro = "txt:Text (encoded):UTF8" if not ruta.lower().endswith((".pptx", ".ppt", ".odp")) else "txt"
        if ruta.lower().endswith((".pptx", ".ppt", ".odp")):
            subprocess.run([soffice, f"-env:UserInstallation={perfil}", "--headless", "--convert-to", "pdf",
                            "--outdir", tmp, ruta], capture_output=True, timeout=120)
            salida = os.path.join(tmp, os.path.splitext(os.path.basename(ruta))[0] + ".pdf")
            if not os.path.exists(salida):
                raise ValueError("LibreOffice no pudo convertir el archivo")
            yield from leer_pdf(salida)
            return
        subprocess.run([soffice, f"-env:UserInstallation={perfil}", "--headless", "--convert-to", filtro,
                        "--outdir", tmp, ruta], capture_output=True, timeout=120)
        salida = os.path.join(tmp, os.path.splitext(os.path.basename(ruta))[0] + ".txt")
        if not os.path.exists(salida):
            raise ValueError("LibreOffice no pudo convertir el archivo")
        yield from leer_txt(salida)


LECTORES = {".pdf": leer_pdf, ".epub": leer_epub, ".txt": leer_txt, ".md": leer_txt,
            ".rst": leer_txt, ".docx": leer_docx, ".html": leer_html, ".htm": leer_html, ".odt": leer_odt,
            ".doc": leer_con_libreoffice, ".rtf": leer_con_libreoffice, ".pptx": leer_con_libreoffice,
            ".odp": leer_con_libreoffice, ".ppt": leer_con_libreoffice}
FORMATOS_TEXTO = "PDF, Word (.docx y .doc), LibreOffice (.odt), EPUB, RTF, presentaciones, TXT, Markdown y HTML"


def tipo_real(ruta):
    """Lo que el archivo es por dentro (no por su nombre): «.pdf», «.docx», «.odt», «.epub», «.html», «.txt» o None.
    Hay archivos con la extensión cambiada: los «.pdf» que guarda DeepSeek son texto (comandos de git)."""
    try:
        with open(ruta, "rb") as f:
            cabeza = f.read(4096)
    except OSError:
        return None
    if cabeza.startswith(b"%PDF") or b"%PDF-" in cabeza[:1024]:
        return ".pdf"
    if cabeza.startswith(b"PK"):
        try:
            with zipfile.ZipFile(ruta) as z:
                nombres = set(z.namelist())
                if "word/document.xml" in nombres:
                    return ".docx"
                if "META-INF/container.xml" in nombres and "mimetype" in nombres and \
                        z.read("mimetype").startswith(b"application/epub"):
                    return ".epub"
                if "content.xml" in nombres:
                    tipo = z.read("mimetype") if "mimetype" in nombres else b""
                    return ".odt" if b"opendocument.text" in tipo else ".odp" if b"presentation" in tipo else None
                if "ppt/presentation.xml" in nombres:
                    return ".pptx"
        except (zipfile.BadZipFile, KeyError, OSError):
            return None
        return None
    if cabeza.startswith(b"{\\rtf"):
        return ".rtf"
    if cabeza.startswith(b"\xd0\xcf\x11\xe0"):
        return ".doc"                            # Office 97-2003 (también .ppt/.xls; LibreOffice lo distingue)
    try:
        texto = cabeza.decode("utf-8")
    except UnicodeDecodeError:
        try:
            texto = cabeza.decode("latin-1")
        except UnicodeDecodeError:
            return None
    raros = sum(1 for c in texto if ord(c) < 32 and c not in "\n\r\t\f")
    if raros > len(texto) * 0.02:
        return None                              # binario de otro tipo (imagen, programa…)
    return ".html" if re.search(r"(?i)<html|<!doctype html", texto[:1000]) else ".txt"


def lector_para(ruta):
    """(lector, extensión con la que se lee) para `ruta`, o (None, motivo). Manda lo que el archivo es por dentro."""
    ext = os.path.splitext(ruta)[1].lower()
    real = tipo_real(ruta)
    if real and real != ext and not (real == ".txt" and ext in (".md", ".rst")) and \
            not (real == ".doc" and ext in (".ppt", ".doc")):
        log.info("biblioteca: %s parece %s por dentro; lo leo así", os.path.basename(ruta), real)
        ext = real
    if ext in LECTORES:
        return LECTORES[ext], ext
    if real is None and os.path.splitext(ruta)[1]:
        return None, f"no sé leer archivos {os.path.splitext(ruta)[1]} (sé leer {FORMATOS_TEXTO})"
    return None, f"no sé leer este archivo (sé leer {FORMATOS_TEXTO})"


def titulo_de(ruta):
    """Título del libro: metadatos si los hay, si no el nombre del archivo."""
    ext = os.path.splitext(ruta)[1].lower()
    try:
        if ext == ".pdf":
            import pymupdf
            with pymupdf.open(ruta) as d:
                t = (d.metadata or {}).get("title", "").strip()
                if t and len(t) > 3 and not t.lower().endswith((".pdf", ".doc", ".docx")):
                    return t
        elif ext == ".epub":
            with zipfile.ZipFile(ruta) as z:
                cont = ET.fromstring(z.read("META-INF/container.xml"))
                opf = next(e.get("full-path") for e in cont.iter() if e.tag.endswith("rootfile"))
                for e in ET.fromstring(z.read(opf)).iter():
                    if e.tag.endswith("}title") and (e.text or "").strip():
                        return e.text.strip()
    except Exception:
        pass
    nombre = os.path.splitext(os.path.basename(ruta))[0]
    return re.sub(r"\s+", " ", nombre.replace("_", " ")).strip()


def trocear(parrafos):
    """Agrupa párrafos consecutivos del mismo capítulo y página en fragmentos de ~180 palabras."""
    actual, palabras_actual, clave_actual = [], 0, None
    for cap, pag, lin, texto in parrafos:
        k = (cap, pag)
        n = len(texto.split())
        if actual and (k != clave_actual or palabras_actual + n > PALABRAS_FRAGMENTO):
            yield clave_actual[0], clave_actual[1], actual[0][0], "\n\n".join(t for _, t in actual)
            actual, palabras_actual = [], 0
        if n > PALABRAS_FRAGMENTO * 2 and es_prosa(texto):        # párrafo enorme: por frases
            for f in _FIN_FRASE.split(texto):
                fn = len(f.split())
                if actual and palabras_actual + fn > PALABRAS_FRAGMENTO:
                    yield cap, pag, actual[0][0], " ".join(t for _, t in actual)
                    actual, palabras_actual = [], 0
                actual.append((lin, f))
                palabras_actual += fn
            yield cap, pag, actual[0][0], " ".join(t for _, t in actual)
            actual, palabras_actual, clave_actual = [], 0, k
            continue
        clave_actual = k
        actual.append((lin, texto))
        palabras_actual += n
    if actual:
        yield clave_actual[0], clave_actual[1], actual[0][0], "\n\n".join(t for _, t in actual)


_DEF_FRASE = re.compile(
    r"^(?:(?:el|la|los|las|un|una) )?(?P<t>[^\W\d_][\wÁÉÍÓÚáéíóúñÑ.\-]{1,29}(?: [\wÁÉÍÓÚáéíóúñÑ.\-]{2,30}){0,2})"
    r",? (?:es|son)(?: \w+mente)? (?:un|una|el|la|los|las|lo|unos|unas|cualquier|aquel|aquella) ", re.I)
_NO_TERMINO = VACIAS | {"esto", "eso", "este", "esta", "ese", "esa", "aqui", "ahora", "ello",
                        "resultado", "ejemplo", "siguiente", "primero", "objetivo", "idea",
                        "problema", "razon", "diferencia", "respuesta", "pregunta", "solucion",
                        "nota", "notas", "advertencia", "consejo", "vease", "ver", "importante",
                        "salida", "entrada", "uso", "sintaxis", "por", "en", "con", "para", "figura",
                        "figure", "tabla", "table", "capitulo", "chapter", "aprenderemos", "soporte",
                        "ejercicio", "ejercicios", "solo", "pero", "entonces", "luego",
                        "primer", "primera", "primero", "segundo", "segunda", "tercer", "tercera",
                        "ultimo", "ultima", "mismo", "misma", "nuevo", "nueva", "otro", "unico", "unica",
                        "mejor", "peor", "principal", "siguiente", "anterior", "referencia", "valor",
                        "caso", "paso", "parte", "forma", "manera", "tipo", "uno", "cada"}


def definiciones_de(texto, glosarios=True):
    """[(término, definición, de_glosario)] encontradas en un fragmento.
    glosarios=False ignora el formato 'término: definición' (en PDF da falsos positivos)."""
    salida = []
    for parrafo in re.split(r"\n\s*\n", texto):
        m = glosarios and re.match(r"^([^\s:][^:]{0,60}?): (.{20,})$", parrafo.strip(), re.S)
        if m and "\n" not in m.group(1):
            termino = m.group(1).strip()
            if "(" in termino:                   # firma: str.split(sep=None) -> str.split
                termino = termino.split("(")[0].strip()
            termino = termino.replace("*", "").strip()
            if (1 <= len(termino.split()) <= 4 and re.fullmatch(r"[^\W\d][\w .\-]{0,59}", termino)
                    and plano(termino.split()[0].lower()) not in _NO_TERMINO):
                definicion = _FIN_FRASE.split(re.sub(r"\s+", " ", m.group(2)))[0]
                if len(definicion.split()) >= 5 and "?" not in definicion and ">>>" not in definicion:
                    salida.append((termino, definicion, True))
                continue
        for f in frases(parrafo)[:3]:
            m = _DEF_FRASE.match(f)
            if m and plano(m.group("t").split()[0].lower()) not in _NO_TERMINO \
                    and len(f.split()) <= 60:
                salida.append((m.group("t"), f, False))
    return salida


# --- la biblioteca -----------------------------------------------------------

class Biblioteca:
    def __init__(self, ruta_db, carpeta=None, al_avisar=None):
        self.carpeta = carpeta
        self.al_avisar = al_avisar or (lambda texto: None)
        self._db = sqlite3.connect(ruta_db, check_same_thread=False, timeout=30)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._indexando = threading.Lock()
        self._vectorizando = threading.Lock()
        self._df = {}
        self.sentido = None           # modelo de sentido (opcional): búsqueda por significado
        self._mat = self._mat_ids = None
        self._mat_n, self._mat_ts = -1, 0.0
        self._cerrado = False
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=NORMAL")
            self._db.executescript(ESQUEMA)
            columnas = {f[1] for f in self._db.execute("PRAGMA table_info(libros)")}
            if "prioridad" not in columnas:
                self._db.execute("ALTER TABLE libros ADD COLUMN prioridad REAL NOT NULL DEFAULT 1.0")
                self._db.commit()
            self._comprobar_raizador()
            self._reubicar_libros()

    def _reubicar_libros(self):
        """Si el disco cambió de nombre o de sitio (o los libros vinieron de otra carpeta), apunto cada libro a
        donde está ahora, para no volver a leerlo entero ni perder sus vectores."""
        from . import config
        bases = [b for b in (self.carpeta, config.UNIDAD, config.PROYECTO) if b]
        mia = os.path.abspath(self.carpeta) + os.sep if self.carpeta else None
        with self._db:
            for libro_id, ruta in self._db.execute("SELECT id, ruta FROM libros ORDER BY id").fetchall():
                if mia and ruta.startswith(mia):
                    continue
                # Si el libro está ya dentro de mi carpeta (aunque quede la copia de fuera), uso esa.
                nueva = config.reubicar(ruta, [self.carpeta], forzar=True) if mia else ruta
                if nueva == ruta or not os.path.exists(nueva):
                    nueva = config.reubicar(ruta, bases)
                if nueva == ruta:
                    continue
                nueva = os.path.abspath(nueva)
                for (otro,) in self._db.execute("SELECT id FROM libros WHERE ruta = ? AND id != ?",
                                                (nueva, libro_id)).fetchall():
                    self._borrar(otro)                # el que leí otra vez por error: me quedo con el de antes
                self._db.execute("UPDATE libros SET ruta = ? WHERE id = ?", (nueva, libro_id))

    def _q(self, sql, args=()):
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def _comprobar_raizador(self):
        f = self._db.execute("SELECT valor FROM meta WHERE clave = 'raizador'").fetchone()
        if f and f[0] == RAIZADOR:
            return
        filas = self._db.execute("SELECT id, texto FROM fragmentos").fetchall()
        with self._db:
            self._db.execute("DELETE FROM fragmentos_fts")
            self._db.executemany("INSERT INTO fragmentos_fts(rowid, raices) VALUES(?,?)",
                                 [(i, texto_raices(t)) for i, t in filas])
            self._db.execute("INSERT OR REPLACE INTO meta VALUES('raizador', ?)", (RAIZADOR,))

    def cerrar(self):
        self._cerrado = True
        with self._lock:
            self._db.close()

    # --- catálogo ----------------------------------------------------------
    def libros(self):
        return [dict(f) for f in self._q(
            "SELECT id, titulo, ruta, formato, fragmentos, prioridad FROM libros ORDER BY titulo")]

    def priorizar(self, libro_id, prioridad):
        with self._lock, self._db:
            self._db.execute("UPDATE libros SET prioridad = ? WHERE id = ?", (prioridad, libro_id))

    def libro(self, libro_id):
        f = self._q("SELECT id, titulo, ruta, formato FROM libros WHERE id = ?", (libro_id,))
        return dict(f[0]) if f else None

    def buscar_libro(self, nombre):
        """Libros cuyo título se parece a `nombre`."""
        k = clave(nombre)
        if not k:
            return []
        libros = self.libros()
        exactos = [l for l in libros if clave(l["titulo"]) == k]
        if exactos:
            return exactos
        pal = [p for p in k.split() if p not in VACIAS] or k.split()
        return [l for l in libros if all(p in clave(l["titulo"]) for p in pal)]

    @staticmethod
    def _huella(ruta):
        s = os.stat(ruta)
        return f"{s.st_size}:{int(s.st_mtime)}"

    def anadir(self, ruta, titulo=None):
        """Indexa un archivo. Devuelve (título, fragmentos, nuevo)."""
        ruta = os.path.abspath(ruta)
        with self._lock, self._db:
            self._db.execute("DELETE FROM meta WHERE clave = ?", ("ignorar:" + ruta,))
        lector, ext = lector_para(ruta)
        if not lector:
            raise ValueError(ext)
        huella = self._huella(ruta)
        previo = self._q("SELECT id, titulo, huella, fragmentos FROM libros WHERE ruta = ?", (ruta,))
        if previo and previo[0]["huella"] == huella:
            return previo[0]["titulo"], previo[0]["fragmentos"], False
        titulo = titulo or (previo[0]["titulo"] if previo else titulo_de(ruta))
        trozos = list(trocear(lector(ruta)))                 # lectura fuera del bloqueo
        filas = [(cap, pag, lin, texto, texto_raices(texto), definiciones_de(texto, ext != ".pdf"))
                 for cap, pag, lin, texto in trozos if texto.strip()]
        with self._lock, self._db:
            if previo:
                self._borrar(previo[0]["id"])
            libro_id = self._db.execute(
                "INSERT INTO libros(titulo, ruta, formato, huella, fragmentos, ts) VALUES(?,?,?,?,?,?)",
                (titulo, ruta, ext[1:], huella, len(filas), time.time())).lastrowid
            for orden, (cap, pag, lin, texto, raices, defs) in enumerate(filas):
                fid = self._db.execute(
                    "INSERT INTO fragmentos(libro, orden, capitulo, pagina, linea, texto) "
                    "VALUES(?,?,?,?,?,?)", (libro_id, orden, cap, pag, lin, texto)).lastrowid
                self._db.execute("INSERT INTO fragmentos_fts(rowid, raices) VALUES(?,?)", (fid, raices))
                self._db.executemany(
                    "INSERT INTO definiciones(termino, clave, definicion, fragmento, glosario) "
                    "VALUES(?,?,?,?,?)", [(t, clave(t), d, fid, int(g)) for t, d, g in defs])
        self._df.clear()
        return titulo, len(filas), True

    def _borrar(self, libro_id):
        self._db.execute("DELETE FROM repaso WHERE definicion IN (SELECT d.id FROM definiciones d "
                         "JOIN fragmentos f ON f.id = d.fragmento WHERE f.libro = ?)", (libro_id,))
        self._db.execute("DELETE FROM definiciones WHERE fragmento IN "
                         "(SELECT id FROM fragmentos WHERE libro = ?)", (libro_id,))
        self._db.execute("DELETE FROM fragmentos_fts WHERE rowid IN "
                         "(SELECT id FROM fragmentos WHERE libro = ?)", (libro_id,))
        self._db.execute("DELETE FROM vectores WHERE fragmento IN "
                         "(SELECT id FROM fragmentos WHERE libro = ?)", (libro_id,))
        self._mat_n = -1
        self._db.execute("DELETE FROM fragmentos WHERE libro = ?", (libro_id,))
        self._db.execute("DELETE FROM libros WHERE id = ?", (libro_id,))

    def quitar(self, libro_id, ignorar=False):
        """Olvida un libro. Con ignorar=True no se vuelve a leer aunque siga en la carpeta."""
        with self._lock, self._db:
            if ignorar:
                f = self._db.execute("SELECT ruta FROM libros WHERE id = ?", (libro_id,)).fetchone()
                if f:
                    self._db.execute("INSERT OR REPLACE INTO meta VALUES(?, '1')", ("ignorar:" + f[0],))
            self._borrar(libro_id)
        self._df.clear()

    def _ignorado(self, ruta):
        return bool(self._q("SELECT 1 FROM meta WHERE clave = ?", ("ignorar:" + ruta,)))

    def sincronizar(self):
        """Indexa lo nuevo o cambiado en la carpeta de la biblioteca y olvida lo que se quitó."""
        if not self.carpeta:
            return []
        os.makedirs(self.carpeta, exist_ok=True)
        hechos = []
        with self._indexando:
            presentes = set()
            for carpeta, subcarpetas, archivos in os.walk(self.carpeta):
                subcarpetas[:] = sorted(d for d in subcarpetas if not d.startswith("."))
                for a in sorted(archivos):
                    ruta = os.path.join(carpeta, a)
                    if a.startswith(".") or os.path.splitext(a)[1].lower() not in LECTORES:
                        continue
                    presentes.add(os.path.abspath(ruta))
                    if self._ignorado(os.path.abspath(ruta)):
                        continue
                    try:
                        titulo, n, nuevo = self.anadir(ruta)
                    except Exception as e:
                        self.al_avisar(f"No pude leer {a}: {e}")
                        continue
                    if nuevo:
                        hechos.append((titulo, n))
                        self.al_avisar(f"He leído «{titulo}» ({n} pasajes).")
            raiz = os.path.abspath(self.carpeta) + os.sep
            for l in self.libros():
                if l["ruta"].startswith(raiz) and l["ruta"] not in presentes:
                    self.quitar(l["id"])
        return hechos

    def sincronizar_en_fondo(self):
        if self._indexando.locked():
            return
        threading.Thread(target=self._sincronizar_seguro, daemon=True).start()

    def _sincronizar_seguro(self):
        try:
            self.sincronizar()
        except Exception as e:
            self.al_avisar(f"Fallo al revisar la biblioteca: {e}")

    # --- búsqueda ----------------------------------------------------------
    def _total(self):
        return self._q("SELECT count(*) FROM fragmentos")[0][0] or 1

    def _idf(self, r):
        if r not in self._df:
            self._df[r] = self._q("SELECT count(*) FROM fragmentos_fts WHERE fragmentos_fts MATCH ?",
                                  (f'"{r}"',))[0][0]
        return math.log(1 + self._total() / (1 + self._df[r]))

    def _fragmentos(self, ids):
        if not ids:
            return {}
        marcas = ",".join("?" * len(ids))
        filas = self._q(
            f"SELECT f.id, f.libro, f.orden, f.capitulo, f.pagina, f.linea, f.texto, l.titulo, "
            f"l.ruta, l.formato, l.prioridad, x.raices FROM fragmentos f JOIN libros l ON l.id = f.libro "
            f"JOIN fragmentos_fts x ON x.rowid = f.id WHERE f.id IN ({marcas})", ids)
        return {f["id"]: dict(f) for f in filas}

    # --- sentido: vectores de los pasajes ------------------------------------
    def _partes(self, d):
        """Trozos de un pasaje que caben en el modelo, cada uno con su capítulo delante."""
        palabras_ = (solo_prosa(d["texto"]) or d["texto"]).split()
        cabeza = f"{d['capitulo']}. " if d.get("capitulo") else ""
        paso = PALABRAS_PARTE - 10
        return [cabeza + " ".join(palabras_[i:i + PALABRAS_PARTE])
                for i in range(0, max(len(palabras_) - 10, 1), paso)] or [cabeza or "-"]

    def pendientes_sentido(self):
        return self._q("SELECT count(*) FROM fragmentos f WHERE NOT EXISTS "
                       "(SELECT 1 FROM vectores v WHERE v.fragmento = f.id)")[0][0]

    def vectorizar(self, lote=24):
        """Calcula los vectores de los pasajes que no los tienen. Lento la primera vez (~0,2 s por
        trozo en una CPU antigua); se puede cortar y retomar cuando sea."""
        if not self.sentido:
            return 0
        hechos = 0
        with self._vectorizando:
            try:     # este hilo, con prioridad baja: que no se note mientras trabajas
                os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 15)
            except (AttributeError, OSError):
                pass
            while not self._cerrado:
                filas = self._q("SELECT id, capitulo, texto FROM fragmentos f WHERE NOT EXISTS "
                                "(SELECT 1 FROM vectores v WHERE v.fragmento = f.id) LIMIT ?", (lote,))
                if not filas:
                    break
                trozos = [(f["id"], i, t) for f in filas for i, t in enumerate(self._partes(dict(f)))]
                vs = self.sentido.vectores([t for _, _, t in trozos])
                with self._lock, self._db:
                    self._db.executemany("INSERT OR REPLACE INTO vectores VALUES(?,?,?)",
                                         [(fid, i, v.astype("float16").tobytes())
                                          for (fid, i, _), v in zip(trozos, vs)])
                hechos += len(filas)
        return hechos

    def vectorizar_en_fondo(self, al_terminar=None):
        if not self.sentido or self._vectorizando.locked():
            return

        def trabajar():
            try:
                n = self.vectorizar()
                if n and al_terminar:
                    al_terminar(n)
            except Exception as e:
                if not self._cerrado:
                    self.al_avisar(f"Fallo al preparar la búsqueda por significado: {e}")

        threading.Thread(target=trabajar, daemon=True).start()

    def _matriz(self):
        """Todos los vectores en memoria (unos 30 MB para 10 000 pasajes)."""
        import numpy as np
        ahora = time.time()
        if self._mat is not None and (self._mat_n >= 0 and ahora - self._mat_ts < 30):
            return self._mat, self._mat_ids
        n = self._q("SELECT count(*) FROM vectores")[0][0]
        if n != self._mat_n:
            filas = self._q("SELECT fragmento, v FROM vectores ORDER BY fragmento, parte")
            if filas:
                self._mat = np.frombuffer(b"".join(f["v"] for f in filas), dtype=np.float16) \
                    .reshape(len(filas), -1).astype(np.float32)
                self._mat_ids = np.array([f["fragmento"] for f in filas], dtype=np.int64)
            else:
                self._mat = self._mat_ids = None
            self._mat_n = n
        self._mat_ts = ahora
        return self._mat, self._mat_ids

    def parecidos(self, consulta, k=40, libro=None):
        """{fragmento: parecido 0-1} de los pasajes que más se parecen en significado."""
        if not self.sentido:
            return {}, None
        mat, ids = self._matriz()
        if mat is None:
            return {}, None
        import numpy as np
        qv = self.sentido.vector(consulta)
        sims = mat @ qv
        orden = np.argsort(-sims)
        todos = {}
        permitidos = None
        if libro:
            permitidos = {f["id"] for f in self._q("SELECT id FROM fragmentos WHERE libro = ?", (libro,))}
        for i in orden:
            fid = int(ids[i])
            if fid in todos or (permitidos is not None and fid not in permitidos):
                continue
            todos[fid] = float(sims[i])
            if len(todos) >= k:
                break
        return todos, (sims, ids)

    def buscar(self, consulta, limite=10, libro=None):
        """Fragmentos más relevantes, con 'puntos' y 'cobertura' (0-1) de los términos pedidos.
        Mezcla palabras (BM25) y, si hay modelo de sentido, significado."""
        terminos = raices_consulta(consulta)
        sem, crudo = self.parecidos(consulta, libro=libro)
        if not terminos and not sem:
            return []
        filas = []
        if terminos:
            todas = sorted({r for r, sin in terminos for r in {r} | sin})
            q = " OR ".join(f'"{r}"' for r in todas)
            sql = "SELECT rowid, bm25(fragmentos_fts) AS r FROM fragmentos_fts WHERE fragmentos_fts MATCH ?"
            args = [q]
            if libro:
                sql += " AND rowid IN (SELECT id FROM fragmentos WHERE libro = ?)"
                args.append(libro)
            filas = [dict(f) for f in self._q(sql + " ORDER BY r LIMIT 80", args)]
        if sem:
            vistos = {f["rowid"] for f in filas}
            filas += [{"rowid": fid, "r": 0.0} for fid in sem if fid not in vistos]
            if crudo is not None:      # parecido también para lo que solo encontró BM25
                import numpy as np
                sims, ids = crudo
                faltan = [f["rowid"] for f in filas if f["rowid"] not in sem]
                if faltan:
                    marca = np.isin(ids, faltan)
                    for fid, s_ in zip(ids[marca], sims[marca]):
                        sem[int(fid)] = max(sem.get(int(fid), -1.0), float(s_))
        datos = self._fragmentos([f["rowid"] for f in filas])
        pesos = {r: self._idf(r) for r, _ in terminos}
        total = sum(pesos.values()) or 1.0
        pedidas = {r for r, _ in terminos}
        resultados = []
        for f in filas:
            d = datos.get(f["rowid"])
            if not d:
                continue
            presentes = set(d["raices"].split())
            d["cobertura"] = cobertura(terminos, pesos, total, presentes) if terminos else 0.0
            d["puntos"] = -f["r"] * (0.2 + d["cobertura"] ** 2) * d["prioridad"]
            en_titulo = pedidas & set(texto_raices(d["titulo"]).split())
            if en_titulo:
                d["puntos"] *= 1.6
            en_capitulo = pedidas & set(texto_raices(d["capitulo"] or "").split())
            if en_capitulo:
                d["puntos"] *= 1 + 0.6 * len(en_capitulo) / len(pedidas)
            resultados.append(d)
        if sem:
            tope = max((d["puntos"] for d in resultados), default=0) or 1.0
            for d in resultados:
                s_ = sem.get(d["id"], 0.0)
                d["sentido"] = s_
                d["puntos"] = 0.7 * max(d["puntos"], 0) / tope \
                    + 0.3 * max(0.0, (s_ - 0.15) / 0.6) * d["prioridad"]
        resultados.sort(key=lambda d: -d["puntos"])
        return resultados[:limite]

    def responder(self, pregunta, tema=None, limite=8):
        """Mejores frases literales que responden a la pregunta, una por fragmento.
        Si `tema` se da, se premian las frases que lo definen ("X es ...", "X: ...")."""
        terminos = raices_consulta(pregunta)
        if not terminos and not self.sentido:
            return []
        pesos = {r: self._idf(r) for r, _ in terminos}
        total = sum(pesos.values()) or 1.0
        tema_k = clave(tema) if tema else None
        tema_raices = {raiz(p) for p in palabras(tema)} if tema else set()
        candidatas = []
        pasajes = self.buscar(pregunta, limite=25)
        con_sentido = any("sentido" in d for d in pasajes)
        # Parecido de cada frase con la pregunta (solo en los mejores pasajes: cuesta ~5 ms por frase).
        sim_frase = {}
        if con_sentido:
            lote = [(d["id"], i, f) for d in pasajes[:8] for i, f in enumerate(frases(d["texto"]))
                    if 5 <= len(f.split()) <= 50]
            if terminos and len(lote) > 16:      # en una CPU antigua cada frase cuesta: solo las prometedoras
                def _cob(f):
                    return cobertura(terminos, pesos, total, {raiz(p) for p in palabras(f)})
                lote = sorted(lote, key=lambda x: -_cob(x[2]))[:16]
            lote = lote[:16]
            if lote:
                lote.sort(key=lambda x: len(x[2]))          # lotes de largo parecido: menos relleno
                qv = self.sentido.vector(pregunta)
                vs = self.sentido.vectores([f for _, _, f in lote], lote=16)
                for (fid, i, _), s_ in zip(lote, vs @ qv):
                    sim_frase[(fid, i)] = float(s_)
        for d in pasajes:
            # Lo que aprendí de internet antes de refinar puede ser de otro tema: solo vale si su título trata
            # de lo que preguntas («Día Internacional del Aire Limpio…» no responde «por qué el cielo es azul»).
            m = re.match(r"^(.*) \((?:Wikipedia|DuckDuckGo)\)$", d.get("titulo") or "")
            if m and not refinar.titulo_pertinente(pregunta, m.group(1)):
                continue
            mejor = None
            lista = frases(d["texto"])
            for i, f in enumerate(lista):
                if refinar.frase_basura(f):          # preguntas retóricas, «como veremos…»: no responden nada
                    continue
                pres = {raiz(p) for p in palabras(f)}
                cob = cobertura(terminos, pesos, total, pres) if terminos else 0.0
                largo = len(f.split())
                puntos = cob * 10 - (max(0, largo - 40) * 0.08) - (3 if largo < 6 else 0)
                s_ = sim_frase.get((d["id"], i))
                if s_ is not None:
                    # el sentido ayuda a desempatar y a encontrar sinónimos; no manda sobre las palabras
                    puntos += 4 * max(0.0, (s_ - 0.3) / 0.5)
                    if not terminos:
                        cob = max(cob, min(1.0, max(0.0, (s_ - 0.35) / 0.35)))
                if tema_k:
                    k = clave(f)
                    t = re.escape(tema_k)
                    if re.match(rf"^(?:(?:el|la|los|las|un|una) )?{t}(?: (?!de\b|del\b)\w+){{0,3}},? "
                                rf"(?:es|son|significa|consiste en|se refiere a|representa|permite|sirve) ", k):
                        puntos += 7
                    elif re.search(rf"\b(?:un|una|el|la|los|las) {t} (?:es|son) (?:un|una|el|la|los|las) ", k):
                        puntos += 5
                    elif re.match(rf"^(?:(?:el|la|los|las|un|una) )?{t}\b", k):
                        puntos += 2
                    elif tema_raices & pres and re.search(
                            r"\b(?:es|son) (?:un|una|el|la|los|las) ", k[:80]):
                        puntos += 1.5
                if es_ingles(f):
                    puntos -= 3                      # preferir lo que está en español
                puntos += refinar.puntos(f, pregunta)    # otro lenguaje de programación, o encaja con «por qué»…
                if mejor is None or puntos > mejor[0]:
                    extra = lista[i + 1] if largo < 18 and i + 1 < len(lista) else None
                    if extra and refinar.frase_basura(extra):
                        extra = None
                    mejor = (puntos, f, extra, cob)
            if mejor:
                puntos, f, extra, cob = mejor
                candidatas.append(dict(d, frase=f, extra=extra, cobertura_frase=cob,
                                       puntos_frase=puntos + d["puntos"] * (2 if con_sentido else 0.15)))
        candidatas.sort(key=lambda c: -c["puntos_frase"])
        return candidatas[:limite]

    def definicion(self, termino):
        """Definiciones exactas del término (glosarios primero)."""
        k = clave(termino)
        variantes = {k, re.sub(r"(es|s)$", "", k)}
        filas = []
        for v in variantes:
            if v:
                filas += self._q("SELECT id, termino, definicion, fragmento, glosario FROM definiciones "
                                 "WHERE clave = ? ORDER BY glosario DESC, id LIMIT 6", (v,))
        exacta = bool(filas)
        if not filas and k:          # "rama" también encuentra "rama git"
            filas = self._q("SELECT id, termino, definicion, fragmento, glosario FROM definiciones "
                            "WHERE clave LIKE ? AND clave NOT LIKE ? AND clave NOT LIKE ? "
                            "ORDER BY length(clave), id LIMIT 4", (k + " %", k + " de %", k + " del %"))
        vistas, salida = set(), []
        datos = self._fragmentos([f["fragmento"] for f in filas])
        for f in sorted(filas, key=lambda f: -f["glosario"]):
            if f["definicion"] in vistas or f["fragmento"] not in datos:
                continue
            vistas.add(f["definicion"])
            salida.append(dict(datos[f["fragmento"]], frase=f"{f['termino']}: {f['definicion']}"
                               if f["glosario"] else f["definicion"], extra=None, exacta=exacta))
        return salida

    def fragmento(self, fid):
        return self._fragmentos([fid]).get(fid)

    def vecino(self, d, salto=1):
        f = self._q("SELECT id FROM fragmentos WHERE libro = ? AND orden = ?", (d["libro"], d["orden"] + salto))
        return self.fragmento(f[0]["id"]) if f else None

    def temas(self, consulta, limite=6):
        """Qué libros tratan un tema: [(título, pasajes)]."""
        cuenta = Counter()
        for d in self.buscar(consulta, limite=60):
            if d["cobertura"] >= 0.5:
                cuenta[d["titulo"]] += 1
        return cuenta.most_common(limite)

    # --- resúmenes ---------------------------------------------------------
    def capitulos(self, libro_id):
        filas = self._q("SELECT capitulo, min(orden) AS o FROM fragmentos WHERE libro = ? "
                        "AND capitulo IS NOT NULL GROUP BY capitulo ORDER BY o", (libro_id,))
        return [f["capitulo"] for f in filas]

    def capitulo(self, libro_id, que):
        """Busca un capítulo por número ('3') o por nombre."""
        caps = self.capitulos(libro_id)
        if not caps:
            return None
        k = clave(que)
        if k.isdigit():
            n = int(k)
            for c in caps:
                if re.match(rf"^(?:cap[ií]tulo\s+)?{n}\b", plano(c), re.I):
                    return c
            return caps[n - 1] if 1 <= n <= len(caps) else None
        coinciden = [c for c in caps if k and k in clave(c)]
        return coinciden[0] if coinciden else None

    def resumir_capitulo(self, libro_id, capitulo, k=5):
        textos = [f["texto"] for f in self._q(
            "SELECT texto FROM fragmentos WHERE libro = ? AND capitulo = ? ORDER BY orden",
            (libro_id, capitulo))]
        return self._resumir(textos, k)

    def resumir_libro(self, libro_id, k=5):
        textos = [f["texto"] for f in self._q(
            "SELECT texto FROM fragmentos WHERE libro = ? ORDER BY orden", (libro_id,))]
        return self._resumir(textos, k)

    def resumir_tema(self, consulta, k=5):
        return self._resumir([d["texto"] for d in self.buscar(consulta, limite=12)
                              if d["cobertura"] >= 0.5], k)

    @staticmethod
    def _resumir(textos, k):
        todas = [f for t in textos for f in frases(t)]
        if len(todas) > 400:                       # muestreo uniforme para no tardar en el i5
            paso = len(todas) / 400
            todas = [todas[int(i * paso)] for i in range(400)]
        return [todas[i] for i in textrank(todas, k)]

    # --- repaso ------------------------------------------------------------
    def tarjeta(self, tema=None):
        """Una definición para preguntar: primero las que tocan repasar, luego nuevas."""
        filtro, args = "", []
        if tema:
            terminos = raices_consulta(tema)
            if terminos:
                q = " OR ".join(f'"{r}"' for r, _ in terminos)
                filtro = " AND d.fragmento IN (SELECT rowid FROM fragmentos_fts WHERE fragmentos_fts MATCH ?)"
                args = [q]
        # Con libros preferidos, las fichas salen de ellos (son los didácticos).
        preferidos = self._q("SELECT id FROM libros WHERE prioridad > 1")
        if preferidos:
            filtro += " AND d.fragmento IN (SELECT id FROM fragmentos WHERE libro IN (%s))" % \
                ",".join(str(f["id"]) for f in preferidos)
        base = ("SELECT d.id, d.termino, d.definicion, d.fragmento FROM definiciones d "
                "LEFT JOIN repaso r ON r.definicion = d.id WHERE length(d.termino) <= 40 "
                "AND d.termino NOT LIKE '%(%'")
        filas = self._q(base + " AND r.proximo <= ?" + filtro + " ORDER BY r.proximo LIMIT 20",
                        [time.time()] + args)
        if not filas:
            filas = self._q(base + " AND r.definicion IS NULL AND d.glosario = 1" + filtro
                            + " ORDER BY random() LIMIT 80", args)
        if not filas:
            filas = self._q(base + " AND r.definicion IS NULL" + filtro + " ORDER BY random() LIMIT 80", args)
        # Fichas en español y con definición suficiente.
        filas = [f for f in filas if len(f["definicion"].split()) >= 7
                 and re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+){0,3}", f["termino"])       # conceptos, no APIs
                 and not f["termino"].isupper()
                 and plano(f["termino"].split()[0].lower()) not in _NO_TERMINO
                 and not es_ingles(f["definicion"])]
        if not filas:
            return None
        f = dict(random.choice(filas))
        patron = re.compile(re.escape(f["termino"]), re.I)
        f["pista"] = patron.sub("____", f["definicion"])
        f["fuente"] = self.fragmento(f["fragmento"])
        return f

    def calificar(self, definicion_id, acierto):
        """Cajas de Leitner: acierto sube de caja (repasa más tarde), fallo vuelve a la 1."""
        f = self._q("SELECT caja, aciertos, fallos FROM repaso WHERE definicion = ?", (definicion_id,))
        caja = f[0]["caja"] if f else 0
        caja = min(caja + 1, 6) if acierto else 1
        proximo = time.time() + (2 ** (caja - 1)) * 86400 if acierto else time.time() + 600
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO repaso(definicion, caja, proximo, aciertos, fallos) VALUES(?,?,?,?,?) "
                "ON CONFLICT(definicion) DO UPDATE SET caja = excluded.caja, proximo = excluded.proximo, "
                "aciertos = aciertos + ?, fallos = fallos + ?",
                (definicion_id, caja, proximo, int(acierto), int(not acierto), int(acierto), int(not acierto)))
        return caja

    def progreso(self):
        f = self._q("SELECT count(*) AS n, sum(aciertos) AS a, sum(fallos) AS e, "
                    "sum(caja >= 3) AS dominadas FROM repaso")[0]
        return {k: f[k] or 0 for k in ("n", "a", "e", "dominadas")}
