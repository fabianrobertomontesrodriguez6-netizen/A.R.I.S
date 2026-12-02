"""Mapa de conceptos: relaciones sacadas de tus libros y de lo que le cuentas a ARIS.

Lee frases como «Una lista es una secuencia mutable», «Un diccionario contiene pares clave-valor»
o «Las ramas sirven para trabajar en paralelo» y guarda (sujeto, relación, objeto, frase de origen).
Con eso encadena ideas sencillas: «¿es una lista una secuencia?», «¿qué tipos de secuencia hay?»,
«¿qué relación hay entre rama y confirmación?». Cada paso se justifica con la frase literal.
"""
import re
import threading
from collections import defaultdict, deque

from .biblioteca import es_ingles, frases, raiz
from .texto import clave

VERSION = "4"          # 4: acciones; 3: propiedades, capacidades, negaciones y causas (para redactar)
ESQUEMA = """
CREATE TABLE IF NOT EXISTS relaciones(
    id INTEGER PRIMARY KEY, sujeto TEXT NOT NULL, rel TEXT NOT NULL, objeto TEXT NOT NULL,
    ks TEXT NOT NULL, ko TEXT NOT NULL, kh TEXT NOT NULL, fragmento INTEGER, frase TEXT NOT NULL,
    origen TEXT NOT NULL DEFAULT 'libro');
CREATE INDEX IF NOT EXISTS relaciones_ks ON relaciones(ks);
CREATE INDEX IF NOT EXISTS relaciones_ko ON relaciones(ko);
CREATE INDEX IF NOT EXISTS relaciones_kh ON relaciones(kh);
"""

_ART = r"(?:(?:el|la|los|las|un|una|unos|unas)\s+)"
_PAL = r"[\w+#][\w+#.\-]*"
_SUJETO = rf"^{_ART}?(?P<s>{_PAL}(?:\s+{_PAL}){{0,2}}?)"
_CORTE = (r"(?:que|de|del|con|para|en|y|o|el|la|los|las|cuyo|cuya|como|donde|cuando|pero|sin|a|al|se|por|lo|u|"
          r"es|son|esta|está|están|estan|puede|pueden|tiene|tienen|hay|sea|sean|fue|era)")
_OBJETO = rf"(?P<o>{_PAL}(?:\s+(?!{_CORTE}\b){_PAL})?)"
_PATRONES = [
    ("es_un", re.compile(rf"{_SUJETO},?\s+(?:es|son)\s+(?:simplemente\s+|básicamente\s+|basicamente\s+|solo\s+|"
                         rf"sólo\s+|en realidad\s+|como\s+)?(?:un|una|unos|unas|el|la|los|las)\s+"
                         rf"(?:tipo de\s+|clase de\s+|especie de\s+|forma de\s+)?{_OBJETO}", re.I)),
    # plural sin artículo: «Las listas son secuencias mutables»
    ("es_un_pl", re.compile(rf"^(?:los|las)\s+(?P<s>{_PAL}(?:\s+{_PAL})?)\s+son\s+(?:simplemente\s+|también\s+)?"
                         rf"(?P<o>\w+s(?:\s+(?!{_CORTE}\b)\w+)?)\b", re.I)),
    ("tiene", re.compile(rf"{_SUJETO}\s+(?:contiene|contienen|tiene|tienen|incluye|incluyen|almacena|almacenan|"
                         rf"guarda|guardan)\s+(?:un|una|unos|unas|el|la|los|las|varios|varias|muchos|muchas|"
                         rf"uno o más|cero o más)?\s*{_OBJETO}", re.I)),
    ("sirve_para", re.compile(rf"{_SUJETO}\s+(?:sirve|sirven|se usa|se usan|se utiliza|se utilizan|permite|"
                              rf"permiten|nos permite|te permite)\s+(?:para\s+)?(?P<o>[^,.;:()]{{4,70}})", re.I)),
]
# Sujetos que no son conceptos: pronombres, conectores, verbos.
_NO_SUJETO = set("""
siguientes anteriores primeros primeras últimos ultimos estos estas esos esas tal porque cada aunque cuando mientras como donde algunos algunas muchos muchas varios
varias ambos ambas dicho dicha dichos dichas nuevo nueva class exception function método metodo atributo
a en de del con para por sin al ya incluso solo sólo aún aun luego después despues antes también tambien
esto eso este esta ese esa aquello ello que cual quien lo le se y o pero si no también tambien además ademas
así asi entonces ahora aquí aqui allí alli hay tu su sus mi mis nuestro nuestra uno otro otra cada todo toda
todos todas esto ellos ellas él el ella nosotros usted ustedes resultado ejemplo caso parte primero segundo
siguiente anterior mismo misma problema idea objetivo razón razon motivo diferencia ventaja desventaja
""".split())
_NO_SUJETO = {clave(w) for w in _NO_SUJETO}
_HECHO = re.compile(r"^(?P<s>.+?)\s+(?:es|son|está|esta|están|estan)\s+(?P<o>.+)$", re.I)


def nodo(texto):
    """Clave de un concepto: sin artículos, en raíces («las listas» y «lista» son lo mismo)."""
    t = re.sub(rf"^{_ART}", "", clave(texto))
    return " ".join(raiz(w) for w in t.split())


def nucleo(texto):
    """La palabra principal: «secuencia mutable» -> «secuencia»."""
    k = nodo(texto).split()
    return k[0] if k else ""


_ADJETIVOS = set("""
más menos muy mutables inmutables iguales equivalentes diferentes distintos distintas similares útiles utiles
necesarios necesarias opcionales importantes comunes válidos validos válidas validas nuevos nuevas mismos mismas
ciertos ciertas propios propias simples complejos complejas idénticos idénticas siguientes anteriores mismo misma
""".split())
_ADJETIVOS = {clave(w) for w in _ADJETIVOS}
_PALABRAS_VERBO = {"se", "lo", "le", "les", "nos", "no", "es", "son", "esto", "eso", "puede", "pueden", "hay"}


def _limpio(t):
    t = re.sub(r"(?<=[^\W\d])\d+\b", "", t)          # notas pegadas: «tupla1» -> «tupla»
    return re.sub(r"\s+", " ", t).strip(" ,")


def extraer(frase):
    """[(rel, sujeto, objeto)] de una frase."""
    salida = []
    frase = re.sub(r"^\s*(?:\d+(?:\.\d+)*\.?\s*)+", "", frase.strip())      # «8.1 Una lista…», «1Una tupla…»
    frase = re.sub(r"^(?:class|exception)\s+", "", frase)
    for rel, patron in _PATRONES:
        m = patron.match(frase)
        if not m:
            continue
        s, o = _limpio(m["s"]), _limpio(m["o"])
        if rel == "es_un_pl":
            rel = "es_un"
            if re.search(r"(?:bles|ntes|ales)$", clave(o).split()[0] if o else ""):
                continue
        s = re.sub(r"^(?:class|exception)\s+", "", s)
        if valida(s, o):
            salida.append((rel, s, o))
    return salida


# --- hechos para redactar: propiedades, capacidades y causas -----------------------------------------------
# «Las tuplas son inmutables», «los números, las cadenas y las tuplas son inmutables, mientras que los
# diccionarios son mutables», «las tuplas pueden usarse como claves», «las listas no pueden…», «X porque Y».

_DET = r"(?:el|la|los|las|un|una|unos|unas)"
_NP = r"(?P<s>[\w#+]+(?:\s+de\s+[\w#+]+)?)"
_ADJ = (r"(?P<o>[a-záéíóúñü]{3,}(?:bles?|ados?|adas?|idos?|idas?|ales?|ivos?|ivas?|ntes?|osos?|osas?|icos?|icas?"
        r"|entos?|entas?|ijos?|ijas?|eros?|eras?)|fijos?|fijas?|rápid[oa]s?|rapid[oa]s?|lent[oa]s?|únic[oa]s?"
        r"|nuev[oa]s?|vací[oa]s?|vaci[oa]s?)")
_ABRE = r"(?:^|,\s*|;\s*|\by\s+|\bmientras que\s+|\bpero\s+|\ben cambio,?\s+|\bque\s+|\bya que\s+|\bporque\s+)"
_PROPIEDAD = re.compile(rf"{_ABRE}{_DET}\s+{_NP}\s+(?P<neg>no\s+)?(?:es|son)\s+(?:muy\s+|totalmente\s+|siempre\s+|"
                        rf"completamente\s+)?{_ADJ}(?=\s*(?:[,.;:)]|$|\s(?:y|o|pero|porque|ya|mientras|lo|en|cuando|"
                        rf"si|desde|una vez)\b))", re.I)
_PUEDE = re.compile(rf"{_ABRE}{_DET}\s+{_NP}\s+(?P<neg>no\s+)?(?:se\s+)?(?:pueden?)\s+(?P<o>(?:ser\s+)?[a-záéíóúñ]+"
                    rf"(?:se|rse)?(?:\s+[^,.;:()]{{0,60}})?)", re.I)
# «…son inmutables y, por lo tanto, pueden usarse como claves»: la capacidad, sin repetir el sujeto
_Y_PUEDE = re.compile(r"^\s*(?:,\s*)?y,?\s*(?P<porque>(?:por lo tanto|por eso|por ello|por consiguiente|así que|asi que),?\s*)?"
                      r"(?P<neg>no\s+)?(?:se\s+)?pueden?\s+(?P<o>(?:ser\s+)?[a-záéíóúñ]+(?:se|rse)?(?:\s+[^,.;:()]{0,60})?)",
                      re.I)
_LISTA = re.compile(rf"((?:{_DET}\s+[\w#+]+(?:\s+de\s+[\w#+]+)?\s*,\s*)*{_DET}\s+[\w#+]+(?:\s+de\s+[\w#+]+)?)\s+y\s+$",
                    re.I)
_VERBOS_ACCION = (r"recorre|repite|ejecuta|devuelve|itera|evalúa|evalua|crea|termina|comprueba|recibe|modifica|"
                  r"convierte|ordena|añade|anade|elimina|guarda|lee|escribe|muestra|imprime|calcula|compara|"
                  r"se ejecuta|se repite|se usa|se utiliza|se detiene")
_ACCION = re.compile(rf"^{_DET}\s+(?P<s>[\w#+]+(?:\s+[\w#+]+)?)\s+(?P<v>(?:{_VERBOS_ACCION})n?)\s+(?P<o>[^.;:]{{4,90}})",
                     re.I)
_CAUSAS = [
    re.compile(r"^(?P<e>.{12,}?)\s*,?\s+(?:porque|ya que|puesto que|debido a que|dado que)\s+(?P<c>.{8,})$", re.I),
    re.compile(r"^(?:debido a que|dado que|puesto que|como)\s+(?P<c>.{8,}?),\s+(?P<e>.{8,})$", re.I),
    re.compile(r"^(?P<c>.{12,}?),?\s+(?:y,?\s+)?(?:por lo tanto|por eso|por ello|por consiguiente|así que),?\s+"
               r"(?P<e>.{8,})$", re.I),
    re.compile(r"^(?P<e>.{8,}?)\s+se debe(?:n)? a\s+(?P<c>.{6,})$", re.I),
]


def _sujetos(frase, m):
    """El sujeto de la cláusula y, si cierra una enumeración («los números, las cadenas y las tuplas»), todos."""
    sujetos = [m["s"]]
    antes = re.sub(rf"{_DET}\s+$", "", frase[:m.start("s")], flags=re.I)
    lista = _LISTA.search(antes) if re.search(r"\by\s+$", antes) else None
    if lista:
        for parte in reversed(lista.group(1).split(",")):
            n = re.sub(rf"^\s*{_DET}\s+", "", parte.strip(), flags=re.I)
            if n and n not in sujetos:
                sujetos.insert(0, n)
    return sujetos


def extraer_hechos(frase):
    """[(rel, sujeto, objeto)]: propiedad / no_propiedad / puede / no_puede / causa."""
    salida = []
    f = re.sub(r"\s+", " ", frase.strip())
    for m in _PROPIEDAD.finditer(f):
        rel = "no_propiedad" if m["neg"] else "propiedad"
        for s in _sujetos(f, m):
            if valida_sujeto(s):
                salida.append((rel, _limpio(s), m["o"].lower()))
                resto = _Y_PUEDE.match(f[m.end():])
                if resto:
                    vp = _limpio(resto["o"])
                    salida.append(("no_puede" if resto["neg"] else "puede", _limpio(s), vp))
                    if resto["porque"]:     # la propiedad es la causa de la capacidad
                        from .gramatica import con_articulo, mayuscula
                        quien = con_articulo(_limpio(s), pl=True)
                        salida.append(("causa", mayuscula(f"{quien} {'no ' if resto['neg'] else ''}pueden {vp}"),
                                       f"{quien} {'no ' if m['neg'] else ''}son {m['o'].lower()}"))
    for m in _PUEDE.finditer(f):
        s = m["s"]
        if valida_sujeto(s):
            salida.append(("no_puede" if m["neg"] else "puede", _limpio(s), _limpio(m["o"])))
    m = _ACCION.match(f)
    if m and valida_sujeto(m["s"]) and not re.search(r"\b(?:es|son|no)$", m["s"], re.I):
        salida.append(("accion", _limpio(m["s"]), f"{m['v'].lower()} {_limpio(m['o'])}"))
    if len(f) <= 260 and not any(r[0] == "causa" for r in salida):
        for patron in _CAUSAS:
            m = patron.match(f.rstrip("."))
            if m and len(m["c"]) <= 180:
                salida.append(("causa", m["e"].strip(" ,"), m["c"].strip(" ,")))
                break
    return salida


def valida_sujeto(s):
    ps = clave(s).split()
    return bool(ps) and ps[0] not in _NO_SUJETO and not (_PALABRAS_VERBO & set(ps)) and len(s) >= 3


def valida(s, o):
    s = re.sub(r"^(?:class|exception)\s+", "", s or "")
    ps, po = clave(s).split(), clave(re.sub(rf"^{_ART}", "", o or "", flags=re.I)).split()
    if not ps or not po or len(s) < 2 or len(o) < 2:
        return False
    if ps[0] in _NO_SUJETO or po[0] in _NO_SUJETO or po[0] in _ADJETIVOS or _PALABRAS_VERBO & set(ps):
        return False
    return nodo(s) != nodo(o) and nodo(s) != nucleo(o)


class Mapa:
    def __init__(self, biblioteca):
        self.b = biblioteca
        self._lock = threading.Lock()
        self._grafo = None
        self._primera = {}
        with self.b._lock:
            self.b._db.executescript(ESQUEMA)

    def _q(self, sql, args=()):
        return self.b._q(sql, args)

    # --- construir ---------------------------------------------------------
    def al_dia(self):
        f = self._q("SELECT valor FROM meta WHERE clave = 'conceptos'")
        return bool(f) and f[0]["valor"] == f"{VERSION}:{self.b._total()}"

    def construir(self, hechos=()):
        """Relee todos los pasajes y definiciones. Unos segundos para 10 000 pasajes."""
        filas = []
        for f in self._q("SELECT id, texto FROM fragmentos"):
            for fr in frases(f["texto"]):
                if len(fr) > 300 or es_ingles(fr):
                    continue
                for rel, s, o in extraer(fr):
                    filas.append((s, rel, o, nodo(s), nodo(o), nucleo(o), f["id"], fr, "libro"))
                for rel, s, o in extraer_hechos(fr):
                    ks = nodo(s) if rel != "causa" else " ".join(nodo(s).split()[:6])
                    filas.append((s, rel, o, ks, nodo(o) if rel != "causa" else "", "", f["id"], fr, "libro"))
        for d in self._q("SELECT termino, definicion, fragmento FROM definiciones"):
            m = re.match(rf"^{_ART}{_OBJETO}", d["definicion"].strip(), re.I)
            termino = re.sub(r"^(?:class|exception)\s+", "", d["termino"])
            if m and not es_ingles(d["definicion"]) and valida(termino, m["o"]):
                filas.append((termino, "es_un", m["o"], nodo(termino), nodo(m["o"]), nucleo(m["o"]),
                              d["fragmento"], f"{d['termino']}: {d['definicion']}", "libro"))
        with self.b._lock, self.b._db:
            self.b._db.execute("DELETE FROM relaciones WHERE origen = 'libro'")
            self.b._db.executemany("INSERT INTO relaciones(sujeto, rel, objeto, ks, ko, kh, fragmento, frase, origen) "
                                   "VALUES(?,?,?,?,?,?,?,?,?)", filas)
            self.b._db.execute("INSERT OR REPLACE INTO meta VALUES('conceptos', ?)",
                               (f"{VERSION}:{self.b._total()}",))
        self.anadir_hechos(hechos)
        self._grafo = None
        return len(filas)

    def anadir_hechos(self, hechos):
        """Lo que le cuentas («mi coche es rojo») también entra en el mapa."""
        filas = []
        for h in hechos:
            m = _HECHO.match(h.strip(" ."))
            if m:
                rel = "es_un" if re.match(rf"^{_ART}", m["o"], re.I) else "es"
                filas.append((m["s"], rel, m["o"], nodo(m["s"]), nodo(m["o"]), nucleo(m["o"]), None, h, "tu"))
        if filas:
            with self.b._lock, self.b._db:
                self.b._db.execute("DELETE FROM relaciones WHERE origen = 'tu'")
                self.b._db.executemany("INSERT INTO relaciones(sujeto, rel, objeto, ks, ko, kh, fragmento, frase, "
                                       "origen) VALUES(?,?,?,?,?,?,?,?,?)", filas)
            self._grafo = None

    # --- consultar ---------------------------------------------------------
    def _cargar(self):
        with self._lock:
            if self._grafo is None:
                g = defaultdict(list)      # ks -> [(rel, ko/kh, fila)]
                inv = defaultdict(list)    # ko/kh -> [(rel, ks, fila)]
                for f in self._q("SELECT r.*, l.titulo, fr.pagina FROM relaciones r "
                                 "LEFT JOIN fragmentos fr ON fr.id = r.fragmento LEFT JOIN libros l ON l.id = fr.libro"):
                    f = dict(f)
                    for destino in {f["ko"], f["kh"]}:
                        g[f["ks"]].append((f["rel"], destino, f))
                        inv[destino].append((f["rel"], f["ks"], f))
                self._primera = defaultdict(list)
                for ks in g:
                    partes = ks.split()
                    if len(partes) == 2:
                        self._primera[partes[0]].append(ks)
                self._grafo = (g, inv)
            return self._grafo

    def total(self):
        return self._q("SELECT count(*) FROM relaciones")[0][0]

    def que_es(self, concepto):
        g, _ = self._cargar()
        return [f for rel, _, f in g.get(nodo(concepto), []) if rel == "es_un"]

    def _inicios(self, a):
        """«rama» también es «rama git»: el concepto y sus variantes de dos palabras."""
        g, _ = self._cargar()
        k = nodo(a)
        return [k] + [ks for ks in self._primera.get(k, ()) if ks != k]

    def camino_es_un(self, a, b, maximo=4):
        """Cadena de «es un» de a hasta b: [filas] o None."""
        g, _ = self._cargar()
        meta = {nodo(b), nucleo(b)}
        inicios = self._inicios(a)
        if inicios[0] in meta:
            return []
        cola, visto = deque((i, []) for i in inicios), set(inicios)
        while cola:
            n, camino = cola.popleft()
            if len(camino) >= maximo:
                continue
            for rel, destino, f in g.get(n, []):
                if rel != "es_un" or destino in visto:
                    continue
                nuevo = camino + [f]
                if destino in meta:
                    return nuevo
                visto.add(destino)
                cola.append((destino, nuevo))
        return None

    def tipos_de(self, b, limite=12):
        _, inv = self._cargar()
        vistos, salida = set(), []
        for k in (nodo(b), nucleo(b)):
            for rel, ks, f in inv.get(k, []):
                if rel == "es_un" and ks not in vistos and ks != nodo(b):
                    vistos.add(ks)
                    salida.append(f)
        return salida[:limite]

    def relacion(self, a, b, maximo=4):
        """Camino más corto entre dos conceptos por cualquier relación, en cualquier sentido."""
        g, inv = self._cargar()
        meta = {nodo(b), nucleo(b)}
        inicios = self._inicios(a)
        cola, visto = deque((i, []) for i in inicios), set(inicios)
        while cola:
            n, camino = cola.popleft()
            if len(camino) >= maximo:
                continue
            vecinos = [(d, f) for _, d, f in g.get(n, [])] + [(s, f) for _, s, f in inv.get(n, [])]
            for destino, f in vecinos:
                if destino in visto:
                    continue
                nuevo = camino + [f]
                if destino in meta:
                    return nuevo
                visto.add(destino)
                cola.append((destino, nuevo))
        return None

    def vecinos(self, a, limite=12):
        g, inv = self._cargar()
        salida, vistas = [], set()
        for k in self._inicios(a):
            for sentido, lista in (("sale", g.get(k, [])), ("entra", inv.get(k, []))):
                for rel, _, f in lista:
                    if f["id"] not in vistas:
                        vistas.add(f["id"])
                        salida.append((sentido, rel, f))
        return salida[:limite * 2]
