"""Documentarse en internet: lo que ARIS no sabe, lo busca, te lo dice y DESPUÉS (en segundo plano) lo guarda en
su biblioteca (Biblioteca/Internet/<fuente>/) y lo lee como un libro más: fragmentos, definiciones y vectores de
sentido. La próxima vez lo sabe sin internet. Si no hay conexión, lo apunta y lo hace cuando vuelva.

Sin LLM: solo fuentes que dan texto limpio y fiable, que ARIS sabe trocear y citar.
- Código: la documentación oficial primero (Python en español por su índice objects.inv; MDN para JavaScript,
  HTML y CSS; Microsoft Learn para C#, .NET y PowerShell) y luego Stack Overflow en español (respuestas aceptadas).
- Lo demás: Wikipedia en español y la respuesta rápida de DuckDuckGo.
Los buscadores generales (Google, Bing, DuckDuckGo web) bloquean a los programas, así que no se usan.
Solo se manda a internet lo que se busca; nada tuyo (el nombre del programa es genérico).
"""
import html
import html.parser
import json
import logging
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import date

from . import config, refinar
from .texto import clave

log = logging.getLogger("aris")
AGENTE = "ARIS-asistente-personal/1.0"
CARPETA = "Internet"            # dentro de la biblioteca
_VACIAS = {"que", "quien", "quienes", "cual", "como", "donde", "cuando", "una", "uno", "unos", "unas", "los", "las",
           "del", "por", "para", "con", "sin", "sobre", "acerca", "es", "son", "fue", "era", "significa", "the", "hago",
           "hace", "hacer", "puedo", "se", "en", "de", "el", "la", "lo", "mi", "un", "funciona", "sirve", "usa", "uso",
           "usar", "utilizar", "creo", "crear", "explicame", "dime", "codigo"}

# Lenguajes y sus palabras (sobre el texto en minúsculas, sin tildes).
LENGUAJES = {
    "python": r"python|pip|django|flask|pandas|numpy",
    "javascript": r"javascript|js|node|nodejs|typescript|react",
    "html": r"html",
    "css": r"css",
    "csharp": r"c#|c sharp|csharp|\.net|dotnet|net core|asp\.net|unity",
    "powershell": r"powershell",
}
_ES_CODIGO = re.compile(r"\b(?:funcion\w*|metodo\w*|clases?|objetos?|variables?|bucles?|listas?|arrays?|arreglos?"
                        r"|diccionarios?|tuplas?|excepcion\w*|errores?|librerias?|bibliotecas? de|modulos?|paquetes?"
                        r"|comandos?|sintaxis|compil\w*|program\w*|codigo|api|import\w*|cadenas?|strings?|recursi\w*"
                        r"|algoritmos?|script|terminal|consola|git|sql|json)\b")
_TRADUCIR = {   # para buscar en el índice de Python, que usa los nombres en inglés
    "tupla": "tuple", "tuplas": "tuple", "lista": "list", "listas": "list", "diccionario": "dict",
    "diccionarios": "dict", "cadena": "str", "cadenas": "str", "conjunto": "set", "conjuntos": "set",
    "entero": "int", "enteros": "int", 
    "excepcion": "exception", "excepciones": "exceptions", "clase": "class", "clases": "classes",
    "funcion": "function", "funciones": "functions", "modulo": "module", "modulos": "modules", "ordenar": "sort",
    "ordena": "sort", "invertir": "reverse", "longitud": "len", "imprimir": "print", "dividir": "split",
    "separar": "split", "unir": "join", "reemplazar": "replace", "fecha": "datetime", "fechas": "datetime",
    "aleatorio": "random", "aleatorios": "random", "hilo": "threading", "hilos": "threading", "comprension": "comprehensions",
    "generador": "generator", "generadores": "generators", "decorador": "decorator", "decoradores": "decorators",
    "rango": "range", "redondear": "round", "mayusculas": "upper", "minusculas": "lower", "buscar": "find",
    "leer": ("read", "reading"), "escribir": ("write", "writing"), "bucle": ("for", "loop", "loops"),
    "condicional": "if", "variable": "variables", "archivo": ("file", "files", "open"),
    "archivos": ("file", "files", "open"), "fichero": ("file", "files", "open"),
}


def _al_ingles(palabra):
    from .diccionario import compartido
    d = compartido()
    try:
        return d.al_ingles(palabra, 2) if d else []
    except Exception:
        return []


class SinInternet(Exception):
    """No hay conexión (o ninguna fuente responde)."""


class ErrorWeb(SinInternet):
    """Hay conexión, pero el servidor respondió con un error (429, 5xx, 403…). No es culpa de tu internet."""


_ES = {"el", "la", "los", "las", "de", "del", "que", "y", "en", "para", "con", "una", "un", "es", "como", "por",
       "se", "su", "sus", "al", "lo", "mas", "este", "esta", "puede", "pueden", "guia", "instalar", "cual"}


def _en_espanol(texto):
    ws = clave(texto).split()
    return bool(ws) and sum(w in _ES for w in ws) / len(ws) >= 0.12


def _palabras(texto):
    return [w for w in clave(texto).split() if len(w) >= 3 and w not in _VACIAS]


def lenguaje_de(texto):
    t = " " + re.sub(r"[¿?¡!,;]", " ", (texto or "").lower()) + " "
    for nombre, patron in LENGUAJES.items():
        if re.search(rf"(?<![\w#.])(?:{patron})(?![\w#])", t):
            return nombre
    return None


def es_codigo(texto):
    return bool(lenguaje_de(texto) or _ES_CODIGO.search(clave(texto)))


def _habla_de(pedidas, texto, minimo=0.5):
    """¿El texto nombra al menos la mitad de lo que preguntaste?"""
    if not pedidas:
        return True
    t = clave(texto)
    return sum(1 for w in pedidas if w in t or (len(w) > 4 and w[:-1] in t)) >= max(1, len(pedidas) * minimo)


# --- leer páginas web -------------------------------------------------------------------------------

class _Bloques(html.parser.HTMLParser):
    """Títulos, párrafos, listas y código de una página, sin menús, cabeceras, pies ni scripts. Si la página tiene
    <main> o <article>, solo lo de dentro. Con `ancla`, apunta dónde empieza esa sección."""
    _SALTAR = {"script", "style", "nav", "header", "footer", "aside", "form", "button", "noscript", "svg", "template",
               "iframe", "figure", "select", "sup"}
    _BLOQUE = {"h1", "h2", "h3", "h4", "p", "li", "pre", "dt", "dd", "blockquote"}

    def __init__(self, ancla=None, solo_principal=False):
        super().__init__(convert_charrefs=True)
        self.bloques, self.inicio, self.ancla = [], None, ancla
        self._tipo, self._buf, self._saltar, self._pre = None, [], 0, 0
        self._saltar_tag = None             # la etiqueta que estoy saltando (y cuántas anidadas: _saltar)
        self._principal = 0 if solo_principal else 1

    def _cerrar(self):
        if self._tipo:
            t = "".join(self._buf)
            t = t.strip("\n") if self._tipo == "pre" else re.sub(r"\s+", " ", t).strip()
            if t and t != "¶":
                self.bloques.append((self._tipo, t.rstrip("¶ ")))
        self._tipo, self._buf = None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("main", "article") or a.get("role") == "main":
            self._principal += 1
        if self._saltar:
            if tag == self._saltar_tag:
                self._saltar += 1
            return
        if tag in self._SALTAR or "headerlink" in (a.get("class") or ""):
            self._saltar, self._saltar_tag = 1, tag
            return
        if self.ancla and a.get("id") == self.ancla and self.inicio is None:
            self._cerrar()
            self.inicio = len(self.bloques)
        if tag == "pre":
            self._cerrar()
            self._tipo, self._pre = "pre", self._pre + 1
        elif tag in self._BLOQUE and not self._pre:
            self._cerrar()
            self._tipo = tag
        elif tag == "br" and self._tipo:
            self._buf.append("\n")

    def handle_endtag(self, tag):
        if tag in ("main", "article") and self._principal > 0:
            self._principal -= 1
        if self._saltar:
            if tag == self._saltar_tag:
                self._saltar -= 1
            return
        if tag == "pre":
            self._pre = max(0, self._pre - 1)
            if not self._pre:
                self._cerrar()
        elif tag == self._tipo and not self._pre:
            self._cerrar()

    def handle_data(self, data):
        if self._tipo and not self._saltar and self._principal > 0:
            self._buf.append(data)


def bloques_de(pagina, ancla=None):
    """[(tipo, texto)] de la sección `ancla` (o de la página entera)."""
    principal = bool(re.search(r"<(?:main|article)\b|role=\"main\"", pagina[:300000]))
    p = _Bloques(ancla, solo_principal=principal)
    p.feed(pagina)
    p._cerrar()
    bloques = p.bloques
    if ancla and p.inicio is not None:
        bloques = bloques[p.inicio:]
        nivel = next((int(t[1]) for t, _ in bloques if t[0] == "h"), None)
        salida = []
        for i, (t, x) in enumerate(bloques):
            if i and nivel and t[0] == "h" and int(t[1]) <= nivel and salida:
                break                                   # empieza otra sección del mismo nivel
            salida.append((t, x))
        bloques = salida
    return bloques[:80]


def documento(titulo, url, fuente, licencia, bloques, extra=""):
    """El documento que guardo y del que respondo."""
    md = []
    for t, x in bloques:
        if t[0] == "h":
            md.append("#" * min(int(t[1]) + 1, 4) + " " + x)
        elif t == "pre":
            md.append("```\n" + x + "\n```")
        elif t == "li":
            md.append("- " + x)
        elif t == "dt":
            md.append(f"**{x}**")
        else:
            md.append(x)
    parrafos = [x for t, x in bloques if t in ("p", "dd", "li", "blockquote") and len(x) > 40]
    codigo = next((x for t, x in bloques if t == "pre"), None)
    return {"titulo": titulo, "url": url, "fuente": fuente, "licencia": licencia, "texto": "\n\n".join(md) + extra,
            "parrafos": parrafos, "codigo": codigo, "desambiguacion": False, "opciones": []}


# --- las fuentes --------------------------------------------------------------------------------------

class Internet:
    def __init__(self, abrir=None, tiempo=20):
        self.web_real = abrir is None        # en las pruebas (abrir falso) no se busca en la web de verdad
        self._abrir = abrir or self._bajar
        self.tiempo = tiempo
        self._inventario_python = None

    def _bajar(self, url):
        peticion = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(peticion, timeout=self.tiempo) as r:
            datos = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                datos = zlib.decompress(datos, 16 + zlib.MAX_WBITS)
            return datos

    def _leer(self, url):
        import time
        sitio = urllib.parse.urlsplit(url).netloc
        for intento in range(3):
            try:
                return self._abrir(url)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code in (429, 503) and intento < 2:      # el servidor pide calma: esperar y reintentar
                    espera = min(float(e.headers.get("Retry-After") or 0) or 5 * (intento + 1), 30)
                    log.info("internet: %s pide esperar (%d); reintento en %.0f s", sitio, e.code, espera)
                    time.sleep(espera)
                    continue
                log.warning("internet: %s respondió %d", sitio, e.code)
                raise ErrorWeb(f"{sitio} respondió con un error ({e.code})") from None
            except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
                log.warning("internet: sin conexión con %s (%s)", sitio, e)
                raise SinInternet(str(e)) from None

    def _json(self, url, **params):
        datos = self._leer(url + ("?" + urllib.parse.urlencode(params) if params else ""))
        return json.loads(datos) if datos else {}

    def _html(self, url):
        datos = self._leer(url)
        return datos.decode("utf-8", errors="replace") if datos else ""

    # Wikipedia en español
    def wikipedia(self, tema):
        api = "https://es.wikipedia.org/w/api.php"
        r = self._json(api, action="query", list="search", srsearch=tema, srlimit=5, format="json", utf8=1)
        pedidas = _palabras(tema)
        for res in r.get("query", {}).get("search", []):
            if not _habla_de(pedidas, res["title"] + " " + re.sub(r"<[^>]+>", "", res.get("snippet", ""))):
                continue
            if not refinar.titulo_pertinente(tema, res["title"]):
                refinar.anotar(tema, f"Wikipedia «{res['title']}»", "el título habla de otra cosa")
                continue
            a = self._json(api, action="query", prop="extracts|info|pageprops", inprop="url", explaintext=1,
                           exsectionformat="wiki", redirects=1, titles=res["title"], format="json", utf8=1)
            pagina = next(iter(a.get("query", {}).get("pages", {}).values()), {})
            texto = (pagina.get("extract") or "").strip()
            if not texto:
                continue
            bloques = []
            for linea in texto.split("\n"):
                m = re.match(r"^(=+)\s*(.+?)\s*=+$", linea.strip())
                if m:
                    bloques.append((f"h{min(len(m.group(1)), 4)}", m.group(2)))
                elif linea.strip():
                    bloques.append(("p", linea.strip()))
            d = documento(pagina.get("title") or res["title"], pagina.get("fullurl", ""), "Wikipedia", "CC BY-SA 4.0",
                          bloques)
            intro = texto.split("\n==", 1)[0]
            d["parrafos"] = [p.strip() for p in intro.split("\n") if len(p.strip()) > 40] or d["parrafos"]
            if "disambiguation" in (pagina.get("pageprops") or {}):
                d["desambiguacion"] = True
                d["opciones"] = re.findall(r"^\s*(?:\*\s*)?([^\n]{3,80}?),", texto, re.M)[:8]
            return d
        return None

    # Respuesta rápida de DuckDuckGo (un resumen y su fuente)
    def duckduckgo(self, tema):
        r = self._json("https://api.duckduckgo.com/", q=tema, format="json", no_html=1, kl="es-es", no_redirect=1)
        texto = (r.get("Abstract") or r.get("AbstractText") or "").strip()
        if not texto or not _habla_de(_palabras(tema), (r.get("Heading") or "") + " " + texto):
            return None
        fuente = r.get("AbstractSource") or "DuckDuckGo"
        return documento(r.get("Heading") or tema, r.get("AbstractURL") or "", f"{fuente} (vía DuckDuckGo)",
                         "la de la fuente original", [("p", texto)])

    # Documentación oficial de Python, en español
    def _python_indice(self):
        if self._inventario_python is None:
            datos = self._leer("https://docs.python.org/es/3/objects.inv") or b""
            entradas = []
            if datos:
                cuerpo = datos.split(b"\n", 4)[4]
                for linea in zlib.decompress(cuerpo).decode("utf-8", errors="replace").splitlines():
                    m = re.match(r"(.+?)\s+(\S+):(\S+)\s+(-?\d+)\s+(\S*)\s+(.*)", linea)
                    if m:
                        nombre, _, rol, prio, uri, mostrar = m.groups()
                        if rol in ("label", "class", "function", "method", "module", "exception", "keyword", "term"):
                            uri = uri.replace("$", nombre) if uri.endswith("$") else uri
                            entradas.append((nombre, rol, int(prio), uri, nombre if mostrar == "-" else mostrar))
            self._inventario_python = entradas
        return self._inventario_python

    def python(self, pregunta):
        pedidas = [w for w in _palabras(pregunta) if not re.fullmatch(LENGUAJES["python"], w)]
        if not pedidas:
            return None
        necesarias = (len(pedidas) + 1) // 2
        mejor, puntos_mejor = None, 0.0
        for nombre, rol, prio, uri, mostrar in self._python_indice():
            nombres = set(re.split(r"[._\-\s]+", nombre.lower()))
            visibles = clave(mostrar).split()
            cubiertas = 0
            for w in pedidas:                        # cuántas de tus palabras cubre: en español o su nombre en inglés
                ingles = _TRADUCIR.get(w, ())
                ingles = (ingles,) if isinstance(ingles, str) else ingles
                if not ingles:                       # lo que no tengo a mano, del diccionario español-inglés
                    ingles = tuple(clave(x) for x in _al_ingles(w))
                if any(x in nombres or x in visibles for x in ingles) or w in nombres \
                        or any(v.startswith(w[:5]) for v in visibles if len(w) >= 4):
                    cubiertas += 1
            if cubiertas < necesarias:
                continue
            puntos = 3 * cubiertas + {"class": 1.0, "label": 1.0, "function": 1.0, "method": 0.5}.get(rol, 0)
            puntos += 2.5 if uri.startswith("tutorial/") else 1.5 if re.match(r"(?:builtins/|library/(?:functions|stdtypes))", uri) \
                else 0.5 if uri.startswith(("faq/", "howto/")) else 0
            puntos -= 0.25 * max(0, len(visibles) - cubiertas) + len(nombre) / 100     # títulos largos: de rebote
            if puntos > puntos_mejor:
                mejor, puntos_mejor = (nombre, uri, mostrar), puntos
        if not mejor:
            return None
        nombre, uri, mostrar = mejor
        url = "https://docs.python.org/es/3/" + uri
        pagina, _, ancla = url.partition("#")
        bloques = bloques_de(self._html(pagina), ancla or None)
        if not bloques:
            return None
        return documento(mostrar, url, "Documentación oficial de Python", "PSF (Python Software Foundation)", bloques)

    # MDN: JavaScript, HTML y CSS
    def mdn(self, pregunta):
        q = " ".join(w for w in _palabras(pregunta) if not re.fullmatch(r"javascript|js|html|css", w)) or pregunta
        r = self._json("https://developer.mozilla.org/api/v1/search", q=q, locale="es")
        for d in r.get("documents", [])[:3]:
            j = self._json("https://developer.mozilla.org" + d["mdn_url"] + "/index.json")
            doc = j.get("doc") or {}
            bloques = []
            for s in doc.get("body", []):
                v = s.get("value") or {}
                if v.get("title"):
                    bloques.append(("h2", v["title"]))
                if v.get("content"):
                    bloques += bloques_de("<main>" + v["content"] + "</main>")
            if bloques:
                return documento(doc.get("title") or d["title"], "https://developer.mozilla.org" + d["mdn_url"],
                                 "MDN Web Docs", "CC BY-SA 2.5", bloques)
        return None

    # Microsoft Learn: C#, .NET y PowerShell
    def microsoft(self, pregunta, lenguaje):
        extra = "PowerShell" if lenguaje == "powershell" else "C# .NET"
        r = self._json("https://learn.microsoft.com/api/search", search=f"{pregunta} {extra}", locale="es-es",
                       **{"$top": 8})
        donde = ("/powershell/",) if lenguaje == "powershell" else ("/dotnet/",)
        pedidas = [w for w in _palabras(pregunta) if not lenguaje_de(w) and w not in ("net", "sharp")]
        for res in r.get("results", []):
            url = res.get("url", "")
            if not any(x in url for x in donde) or "/es-es/" not in url or re.search(r"/(?:dotnet|powershell)/?$", url):
                continue                                         # ni otras secciones ni portadas
            if not _habla_de(pedidas, res.get("title", "") + " " + res.get("description", "")):
                continue
            bloques = bloques_de(self._html(url))
            if bloques and not any("requiere autorización" in x or "requires authorization" in x for _, x in bloques[:3]):
                return documento(res.get("title", "").split(" - ")[0], url, "Microsoft Learn (documentación oficial)",
                                 "CC BY 4.0", bloques)
        return None

    # Stack Overflow en español: la respuesta aceptada de la pregunta que más se parece
    _ETIQUETAS = {"python": "python", "javascript": "javascript", "html": "html", "css": "css", "csharp": "c#",
                  "powershell": "powershell"}

    def stackoverflow(self, pregunta, lenguaje=None):
        api = "https://api.stackexchange.com/2.3"
        q = " ".join(w for w in _palabras(pregunta) if w not in self._ETIQUETAS and not lenguaje_de(w)) or pregunta
        params = dict(order="desc", sort="relevance", q=q, site="es.stackoverflow", pagesize=5, accepted="True")
        if lenguaje in self._ETIQUETAS:
            params["tagged"] = self._ETIQUETAS[lenguaje]
        r = self._json(api + "/search/advanced", **params)
        pedidas = _palabras(q)
        for item in r.get("items", []):
            titulo = html.unescape(item.get("title", ""))
            if not item.get("accepted_answer_id") or not _habla_de(pedidas, titulo):
                continue
            a = self._json(f"{api}/answers/{item['accepted_answer_id']}", site="es.stackoverflow", filter="withbody")
            cuerpo = next((x.get("body") for x in a.get("items", [])), None)
            if cuerpo:
                bloques = bloques_de("<main>" + cuerpo + "</main>")
                if bloques:
                    return documento(titulo, item.get("link", ""), "Stack Overflow en español", "CC BY-SA 4.0",
                                     [("h2", "Respuesta aceptada")] + bloques)
        return None

    # La web entera, con el navegador interno de ARIS (DuckDuckGo + leer las páginas): lo último, cuando las
    # fuentes buenas no tienen nada. Lo que traiga pasa por refinar igual que lo demás.
    def web(self, pregunta, paginas=4):
        from . import navegador as nav
        nv = nav.compartido()
        try:
            resultados = nav.buscar(pregunta, 8, nv)
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
            raise SinInternet(str(e)) from None
        pedidas, leidas = _palabras(pregunta), 0
        # Fabián lee en español: primero las páginas en español; las de otro idioma, si no hay otra cosa.
        resultados.sort(key=lambda r: not _en_espanol(r["titulo"] + " " + r["resumen"]))
        for r in resultados:
            if leidas >= paginas:
                break
            if not _habla_de(pedidas, r["titulo"] + " " + r["resumen"]):
                continue
            if not refinar.titulo_pertinente(pregunta, r["titulo"]):
                refinar.anotar(pregunta, f"web «{r['titulo']}»", "el título habla de otra cosa")
                continue
            leidas += 1
            try:
                pagina = nav.leer(r["url"], nv)
            except Exception as e:
                log.info("internet: no pude leer %s (%s)", r["url"], e)
                continue
            bloques = bloques_de(pagina)
            if sum(1 for t, x in bloques if t in ("p", "li", "dd") and len(x) > 40) < 2:
                continue
            sitio = urllib.parse.urlsplit(r["url"]).netloc.removeprefix("www.")
            return documento(r["titulo"], r["url"], f"{sitio} (web)", "la de la página (solo uso personal)", bloques)
        return None

    # --- el orden de búsqueda ---
    def fuentes_para(self, pregunta):
        """Dónde busco, en orden: código → documentación oficial y Stack Overflow; lo demás → enciclopedias."""
        lenguaje = lenguaje_de(pregunta)
        orden = []
        if lenguaje == "python":
            orden.append(("Python", lambda: self.python(pregunta)))
        elif lenguaje in ("javascript", "html", "css"):
            orden.append(("MDN", lambda: self.mdn(pregunta)))
        elif lenguaje in ("csharp", "powershell"):
            orden.append(("Microsoft Learn", lambda: self.microsoft(pregunta, lenguaje)))
        if es_codigo(pregunta):
            orden.append(("Stack Overflow", lambda: self.stackoverflow(pregunta, lenguaje)))
        web = [("Web", lambda: self.web(pregunta))] if self.web_real else []
        if es_codigo(pregunta):
            orden += web                         # para código, una guía de la web antes que la enciclopedia
            web = []
        orden += [("Wikipedia", lambda: self.wikipedia(pregunta)), ("DuckDuckGo", lambda: self.duckduckgo(pregunta))]
        return orden + web

    def documentar(self, pregunta, maximo=2):
        """Los mejores documentos (hasta `maximo`, el primero para responder). [] si nada habla de eso;
        SinInternet si ninguna fuente respondió."""
        hallados, respondio, fallo = [], False, None
        for nombre, buscar in self.fuentes_para(pregunta):
            try:
                d = buscar()
                respondio = True
            except SinInternet as e:
                fallo = e
                continue
            except Exception:
                log.exception("fallo buscando en %s", nombre)
                continue
            if d:
                sirve, motivo = refinar.documento_util(pregunta, d)
                if not sirve:
                    refinar.anotar(pregunta, f"{d['fuente']} «{d['titulo']}»", motivo)
                    continue
                hallados.append(d)
                if len(hallados) >= maximo or (len(hallados) == 1 and not es_codigo(pregunta)):
                    break
        if not respondio and fallo:
            raise fallo                 # ErrorWeb (el servidor falló) o SinInternet (no hay conexión), tal cual
        return hallados

    # Wikilibros: libros libres en español (CC BY-SA), enteros, capítulo a capítulo
    def wikilibros(self, tema, max_capitulos=60, pausa=1.0):
        """El libro de Wikilibros que mejor trata `tema`, con todos sus capítulos, como un documento; o None."""
        import time
        api = "https://es.wikibooks.org/w/api.php"
        r = self._json(api, action="query", list="search", srsearch=tema, srnamespace=0, srlimit=10, format="json")
        pedidas = _palabras(tema)
        libro = None
        for res in r.get("query", {}).get("search", []):
            raiz_libro = res["title"].split("/")[0]
            if _habla_de(pedidas, raiz_libro + " " + re.sub(r"<[^>]+>", "", res.get("snippet", ""))):
                libro = raiz_libro
                break
        if not libro:
            return None
        paginas = [libro] + [p["title"] for p in self._json(
            api, action="query", list="allpages", apprefix=libro + "/", aplimit=max_capitulos,
            format="json").get("query", {}).get("allpages", [])]
        bloques = []
        for titulo in paginas[:max_capitulos + 1]:
            try:
                p = self._json(api, action="parse", page=titulo, prop="text", formatversion=2, format="json")
            except ErrorWeb:
                if bloques:
                    continue                    # un capítulo que falla no tira el libro entero
                raise
            html_pagina = (p.get("parse") or {}).get("text") or ""
            capitulo = [(t, x) for t, x in bloques_de(html_pagina) if t != "li" or len(x) > 60]
            if sum(len(x) for _, x in capitulo) < 200:      # índices y páginas casi vacías: fuera
                continue
            bloques.append(("h2", titulo.split("/")[-1] if "/" in titulo else libro))
            bloques += capitulo
            time.sleep(pausa)
        if not bloques:
            return None
        url = "https://es.wikibooks.org/wiki/" + urllib.parse.quote(libro.replace(" ", "_"))
        return documento(libro, url, "Wikilibros", "CC BY-SA 4.0", bloques)

    def buscar(self, tema):
        """El mejor documento sobre `tema`, o None (compatibilidad)."""
        docs = self.documentar(tema, maximo=1)
        return docs[0] if docs else None


# --- aprender lo encontrado -------------------------------------------------------------------------

def a_markdown(d):
    """El documento para la biblioteca, con su fuente y su licencia."""
    return (f"# {d['titulo']}\n\nFuente: {d['fuente']}, «{d['titulo']}» ({d['url']}). Licencia: {d['licencia']}. "
            f"Consultado por ARIS el {date.today().isoformat()}.\n\n{d['texto']}\n")


def nombre_archivo(titulo):
    return re.sub(r'[\\/:*?"<>|#]+', " ", titulo).strip()[:100] or "articulo"


def aprender(biblioteca, d):
    """Guarda el documento en la biblioteca (Internet/<fuente>/) y lo lee. Devuelve (título, fragmentos)."""
    fuente = nombre_archivo(d["fuente"].split(" (")[0])
    carpeta = os.path.join(biblioteca.carpeta or config.BIBLIOTECA, CARPETA, fuente)
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, nombre_archivo(d["titulo"]) + ".md")
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(a_markdown(d))
    titulo, n, _ = biblioteca.anadir(ruta, titulo=f"{d['titulo']} ({fuente})")
    try:
        biblioteca.vectorizar_en_fondo()
    except Exception:
        log.exception("no pude vectorizar lo aprendido")
    return titulo, n


def reintentar(nucleo):
    """Lo que quise buscar sin conexión: si ya hay internet, me documento y aviso. Devuelve los títulos aprendidos."""
    w = getattr(nucleo, "internet", None)
    if not w or not nucleo.biblioteca:
        return []
    hechos = []
    for t in nucleo.memoria.tareas_sin_terminar(dias=30):
        if t["habilidad"] != "documentarse" or not (t.get("detalle") or "").startswith("sin internet"):
            continue
        tema = t["params"].get("tema")
        try:
            docs = w.documentar(tema)
        except SinInternet:
            return hechos                                    # sigue sin conexión: lo intento más tarde
        docs = [d for d in docs if not d["desambiguacion"]]
        if not docs:
            nucleo.memoria.tarea_cerrar(t["id"], "fallida", f"no encontré nada claro sobre «{tema}»")
            continue
        for d in docs:
            aprender(nucleo.biblioteca, d)
        nucleo.memoria.tarea_cerrar(t["id"], "hecha", "aprendido: " + ", ".join(d["titulo"] for d in docs))
        hechos.append(docs[0]["titulo"])
    if hechos:
        nucleo.emitir("aviso", {"habilidad": "documentarse", "texto":
                                "Volvió internet y me documenté sobre " + ", ".join(f"«{h}»" for h in hechos)
                                + ". Ya puedes preguntármelo, aunque se vaya la conexión."})
    return hechos


def cargar():
    return Internet()


Wikipedia = Internet        # nombre antiguo
