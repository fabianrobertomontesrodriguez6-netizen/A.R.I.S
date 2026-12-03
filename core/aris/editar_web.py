"""Editar HTML y CSS de verdad, en el archivo abierto en el editor, sin estropear el formato de quien lo escribió.

- `Documento`: el HTML como texto + el árbol de elementos con su posición exacta (inicio y fin en el texto). Las
  operaciones cortan y pegan texto, así que el resto del archivo queda tal cual (sangría, comentarios…).
- `Hoja`: las reglas del CSS con su posición, para cambiar o añadir una propiedad.
- `buscar`: «la cabecera», «el título», «las tarjetas», «el botón de enviar», «la sección de precios», «esto» (lo
  que Fabián tiene seleccionado en el editor: la selección primaria de X11).
- `observar`: el modo aprendizaje. Mira una carpeta mientras Fabián (o Claude) escribe; cada vez que cambia un .html
  saca sus bloques (header, section, footer, form…) con el CSS que los viste y se los guarda como piezas.
"""
import difflib
import html.parser
import logging
import os
import re
import subprocess
import threading
import time

from . import frontend

log = logging.getLogger("aris")
_VACIOS = frontend._VACIOS
PREFERENCIAS = os.path.join(frontend.CARPETA, "preferencias_edicion.json")
_BLOQUES = ("header", "nav", "main", "section", "article", "aside", "footer", "form", "table", "ul", "ol", "figure",
            "div", "details", "blockquote")


class Elemento:
    def __init__(self, tag, attrs, inicio, padre):
        self.tag, self.attrs, self.inicio, self.fin = tag, dict(attrs), inicio, None
        self.fin_apertura = None
        self.padre, self.hijos = padre, []

    @property
    def clases(self):
        return (self.attrs.get("class") or "").split()

    def texto(self, fuente):
        dentro = fuente[self.fin_apertura:self.fin] if self.fin_apertura else ""
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", dentro)).strip()

    def nombre(self, fuente):
        """Cómo lo llamaría Fabián: la sección «precios», el h1 «Mi café»…"""
        quien = self.attrs.get("id") or (self.clases[0] if self.clases else "")
        h = re.search(r"<h[1-3][^>]*>(.*?)</h[1-3]>", fuente[self.inicio:self.fin or self.inicio], re.S)
        titulo = re.sub(r"<[^>]+>|\s+", " ", h.group(1)).strip() if h else ""
        return " ".join(x for x in (self.tag, quien and f"«{quien}»", titulo and f"({titulo[:40]})") if x)


class _Arbol(html.parser.HTMLParser):
    def __init__(self, fuente):
        super().__init__(convert_charrefs=False)
        self.fuente = fuente
        self.raiz = Elemento("#doc", {}, 0, None)
        self.raiz.fin_apertura = 0
        self.actual = self.raiz
        self.todos = []
        self._lineas = [0]
        for m in re.finditer("\n", fuente):
            self._lineas.append(m.end())

    def _pos(self):
        linea, col = self.getpos()
        return self._lineas[linea - 1] + col

    def handle_starttag(self, tag, attrs):
        inicio = self._pos()
        e = Elemento(tag, attrs, inicio, self.actual)
        e.fin_apertura = inicio + len(self.get_starttag_text() or "")
        self.actual.hijos.append(e)
        self.todos.append(e)
        if tag in _VACIOS:
            e.fin = e.fin_apertura
        else:
            self.actual = e

    def handle_startendtag(self, tag, attrs):
        inicio = self._pos()
        e = Elemento(tag, attrs, inicio, self.actual)
        e.fin_apertura = e.fin = inicio + len(self.get_starttag_text() or "")
        self.actual.hijos.append(e)
        self.todos.append(e)

    def handle_endtag(self, tag):
        pos = self._pos()
        fin = self.fuente.find(">", pos) + 1
        e = self.actual
        while e is not self.raiz and e.tag != tag:
            e = e.padre
        if e is self.raiz:
            return
        x = self.actual
        while x is not e:                  # los que quedaron sin cerrar (<p>, <li>…) acaban aquí
            x.fin = pos
            x = x.padre
        e.fin = fin
        self.actual = e.padre


class Documento:
    def __init__(self, fuente):
        self.fuente = fuente
        a = _Arbol(fuente)
        a.feed(fuente)
        a.close()
        for e in a.todos:
            if e.fin is None:
                e.fin = len(fuente)
        self.todos = a.todos

    def bloques(self):
        return [e for e in self.todos if e.tag in _BLOQUES[:12] or (e.tag == "div" and e.clases)]

    def linea(self, pos):
        return self.fuente.count("\n", 0, pos) + 1

    def sangria(self, e):
        ini = self.fuente.rfind("\n", 0, e.inicio) + 1
        return re.match(r"[ \t]*", self.fuente[ini:]).group(0)


# --- encontrar «la sección de precios», «el título», «el botón»… ---------------------------------------------------
_SINONIMOS = {
    "titulo": ["h1"], "titular": ["h1"], "encabezado": ["h1", "h2"], "subtitulo": ["h2"], "cabecera": ["header"],
    "menu": ["nav", "menu"], "navegacion": ["nav"], "pie": ["footer"], "footer": ["footer"], "header": ["header"],
    "formulario": ["form"], "tabla": ["table"], "lista": ["ul", "ol"], "boton": ["button", "boton", "btn"],
    "botones": ["button", "boton", "btn"], "enlace": ["a"], "enlaces": ["a"], "imagen": ["img"], "imagenes": ["img"],
    "foto": ["img", "figure"], "fotos": ["img", "figure"], "parrafo": ["p"], "texto": ["p"], "seccion": ["section"],
    "tarjeta": ["article", "tarjeta", "card"], "tarjetas": ["article", "tarjeta", "card"], "principal": ["main"],
    "contenido": ["main"], "logo": ["logo"], "portada": ["portada", "hero"], "galeria": ["galeria", "gallery"],
    "precios": ["precios", "pricing"], "contacto": ["contacto", "form"], "pagina": ["body"], "fondo": ["body"],
    "campo": ["input", "textarea"], "campos": ["input", "textarea"], "cita": ["blockquote"],
}


def seleccion():
    """Lo que Fabián tiene seleccionado ahora mismo en cualquier ventana (selección primaria de X11)."""
    for cmd in (["xclip", "-o", "-selection", "primary"], ["wl-paste", "--primary", "--no-newline"]):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=2)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout
        except (OSError, subprocess.SubprocessError):
            continue
    return ""


def _envuelve(doc, ini, fin):
    """El elemento más pequeño que contiene [ini, fin)."""
    mejor = None
    for e in doc.todos:
        if e.inicio <= ini and e.fin >= fin and (mejor is None or e.fin - e.inicio < mejor.fin - mejor.inicio):
            mejor = e
    return mejor


def buscar(doc, que, todos=False, alternativa=0):
    """Elementos que encajan con la descripción. `que` en palabras («la sección de precios», «esto», «h2»)."""
    q = frontend.plano(que).strip()
    q = re.sub(r"^(?:el|la|los|las|un|una|este|esta|ese|esa|aquel|aquella)\s+", "", q)
    if q in ("esto", "eso", "lo seleccionado", "la seleccion", "aqui", "alli", "ahi", "lo que tengo seleccionado",
             "lo marcado"):
        sel = seleccion().strip()
        if not sel:
            raise ValueError("no veo nada seleccionado: selecciona el trozo en el editor y vuelve a decírmelo")
        i = doc.fuente.find(sel)
        if i < 0:
            i = doc.fuente.find(sel.splitlines()[0].strip()) if sel.splitlines() else -1
            if i < 0:
                raise ValueError("lo que tienes seleccionado no está en este archivo (¿lo guardaste?)")
            sel = sel.splitlines()[0].strip()
        e = _envuelve(doc, i, i + len(sel))
        return [e] if e else []
    m = re.match(r"(?:el |la )?(\d+|primer[oa]?|segund[oa]|tercer[oa]?|cuart[oa]|ultim[oa]) (.+)", q)
    indice = None
    if m:
        indice = {"primer": 0, "primero": 0, "primera": 0, "segundo": 1, "segunda": 1, "tercer": 2, "tercero": 2,
                  "tercera": 2, "cuarto": 3, "cuarta": 3, "ultimo": -1, "ultima": -1}.get(m.group(1))
        if indice is None and m.group(1).isdigit():
            indice = int(m.group(1)) - 1
        q = m.group(2)
    ws = [w for w in re.findall(r"[a-z0-9_-]+", q) if w not in ("de", "del", "la", "el", "con", "que", "los", "las")]
    if not ws:
        return []
    cabeza, resto = ws[0], ws[1:]
    candidatos = []
    for e in doc.todos:
        nombres = {e.tag, *e.clases, e.attrs.get("id", ""), e.attrs.get("type", "")}
        objetivo = _SINONIMOS.get(cabeza, [cabeza]) + ([cabeza.rstrip("s")] if cabeza.endswith("s") else [])
        if not (nombres & set(objetivo) or any(c.startswith(cabeza[:5]) for c in nombres if len(cabeza) > 4 and c)):
            continue
        puntos = 1
        texto = frontend.plano(e.texto(doc.fuente))
        for w in resto:                     # «la sección de precios», «el botón de enviar»
            if w in nombres or any(w[:5] in n for n in nombres if n) or w in texto:
                puntos += 2
        candidatos.append((puntos, e))
    if not candidatos:
        return []
    prefs = frontend._leer(PREFERENCIAS, {}).get(cabeza, {})
    candidatos = [(p + prefs.get(e.tag, 0) + max([prefs.get("." + c, 0) for c in e.clases] or [0]), e)
                  for p, e in candidatos]
    mejor = max(p for p, _ in candidatos)
    elegidos = [e for p, e in candidatos if p == mejor] if resto else [e for _, e in candidatos]
    elegidos = [e for e in elegidos if not any(o is not e and o.inicio <= e.inicio and o.fin >= e.fin and o in elegidos
                                               and o.tag == e.tag for o in elegidos)] or elegidos
    if indice is not None:
        try:
            return [elegidos[indice]]
        except IndexError:
            raise ValueError(f"solo hay {len(elegidos)}") from None
    if alternativa:                         # otro intento: el siguiente candidato (por puntos, luego en orden)
        orden = [e for _, e in sorted(candidatos, key=lambda x: -x[0])]
        orden = list(dict.fromkeys(orden))
        if alternativa >= len(orden):
            raise ValueError("no tengo más candidatos")
        return [orden[alternativa]]
    return elegidos if todos else elegidos[:1]


# --- operaciones sobre el HTML -----------------------------------------------------------------------------------------
def _reindentar(trozo, sangria_origen, sangria_destino):
    lineas = trozo.split("\n")
    salida = [lineas[0]]
    for l in lineas[1:]:
        salida.append(sangria_destino + l[len(sangria_origen):] if l.startswith(sangria_origen) else l)
    return "\n".join(salida)


def insertar(fuente, trozo, donde, sangria_trozo="", doc=None):
    """Mete `trozo` antes/después/dentro del elemento «donde» = (posicion, descripcion). Devuelve (nuevo, pos, b, texto)."""
    doc = doc or Documento(fuente)
    pos, destino_que = donde
    b = buscar(doc, destino_que)
    if not b:
        raise ValueError(f"no encuentro {destino_que}")
    b = b[0]
    if pos == "dentro":
        cierre = b.fin - len(f"</{b.tag}>")
        sangria = doc.sangria(b) + "  "
        ini_linea = fuente.rfind("\n", 0, cierre) + 1
        cuerpo = sangria + _reindentar(trozo, sangria_trozo, sangria)
        if fuente[ini_linea:cierre].strip() == "":
            insertar_en, texto = ini_linea, cuerpo + "\n"
        else:
            insertar_en, texto = cierre, "\n" + cuerpo + "\n" + doc.sangria(b)
    elif pos == "antes":
        sangria = doc.sangria(b)
        insertar_en, texto = b.inicio, _reindentar(trozo, sangria_trozo, sangria) + "\n" + sangria
    else:
        sangria = doc.sangria(b)
        insertar_en, texto = b.fin, "\n" + sangria + _reindentar(trozo, sangria_trozo, sangria)
    return fuente[:insertar_en] + texto + fuente[insertar_en:], insertar_en, b, texto


def copiar(fuente, que, donde, mover=False, alt=0):
    """Copia (o mueve) el bloque «que» antes/después/dentro de «donde». donde = (posicion, descripcion)."""
    doc = Documento(fuente)
    a = buscar(doc, que, alternativa=alt)
    if not a:
        raise ValueError(f"no encuentro {que}")
    a = a[0]
    trozo = fuente[a.inicio:a.fin]
    nuevo, insertar_en, b, texto = insertar(fuente, trozo, donde, doc.sangria(a), doc)
    if mover and a.inicio <= b.inicio < a.fin:
        raise ValueError("no puedo moverlo dentro de sí mismo")
    if mover:
        ini, fin = a.inicio, a.fin
        if insertar_en <= a.inicio:
            ini, fin = ini + len(texto), fin + len(texto)
        ini_linea = nuevo.rfind("\n", 0, ini) + 1
        if nuevo[ini_linea:ini].strip() == "" and nuevo[fin:fin + 1] == "\n":
            ini, fin = ini_linea, fin + 1
        nuevo = nuevo[:ini] + nuevo[fin:]
    return nuevo, f"{'moví' if mover else 'copié'} {a.nombre(fuente)} {donde[0]} de {b.nombre(fuente)}"


def borrar(fuente, que, alt=0):
    doc = Documento(fuente)
    a = buscar(doc, que, alternativa=alt)
    if not a:
        raise ValueError(f"no encuentro {que}")
    a = a[0]
    ini, fin = a.inicio, a.fin
    ini_linea = fuente.rfind("\n", 0, ini) + 1
    if fuente[ini_linea:ini].strip() == "" and fuente[fin:fin + 1] == "\n":
        ini, fin = ini_linea, fin + 1
    return fuente[:ini] + fuente[fin:], f"borré {a.nombre(fuente)}"


def cambiar_texto(fuente, que, nuevo_texto, alt=0):
    """Reescribe el texto de un elemento (sin tocar sus etiquetas de fuera)."""
    import html as h
    doc = Documento(fuente)
    a = buscar(doc, que, alternativa=alt)
    if not a:
        raise ValueError(f"no encuentro {que}")
    a = a[0]
    if a.tag in _VACIOS:
        if a.tag == "img":
            return _poner_atributo(fuente, a, "alt", nuevo_texto), f"cambié el texto alternativo de {a.nombre(fuente)}"
        if a.tag == "input":
            return _poner_atributo(fuente, a, "placeholder", nuevo_texto), f"cambié el texto de {a.nombre(fuente)}"
        raise ValueError(f"{a.tag} no tiene texto")
    cierre = a.fin - len(f"</{a.tag}>")
    dentro = fuente[a.fin_apertura:cierre]
    if re.search(r"<(?!/?(?:strong|em|b|i|span|br|small|a)\b)[a-z]", dentro):
        hijos = [e for e in a.hijos if e.tag in ("h1", "h2", "h3", "p", "summary", "figcaption", "label", "cite")]
        if hijos:                       # «cambia el texto de la portada» → su título o su primer párrafo
            return cambiar_texto(fuente[:], f"{hijos[0].tag}", nuevo_texto) if False else \
                (fuente[:hijos[0].fin_apertura] + h.escape(nuevo_texto, quote=False) +
                 fuente[hijos[0].fin - len(f"</{hijos[0].tag}>"):], f"reescribí el texto de {hijos[0].nombre(fuente)}")
        raise ValueError(f"{a.nombre(fuente)} tiene otros elementos dentro; dime cuál de ellos")
    antes = re.match(r"\s*", dentro).group(0)
    despues = re.search(r"\s*$", dentro).group(0)
    return (fuente[:a.fin_apertura] + antes + h.escape(nuevo_texto, quote=False) + despues + fuente[cierre:],
            f"reescribí el texto de {a.nombre(fuente)}")


def _poner_atributo(fuente, e, nombre, valor):
    import html as h
    apertura = fuente[e.inicio:e.fin_apertura]
    v = h.escape(valor)
    if re.search(rf'\s{nombre}="[^"]*"', apertura):
        nueva = re.sub(rf'(\s{nombre}=")[^"]*(")', lambda m: m.group(1) + v + m.group(2), apertura, count=1)
    else:
        nueva = re.sub(r"\s*/?>$", lambda m: f' {nombre}="{v}"' + m.group(0).lstrip(), apertura, count=1)
    return fuente[:e.inicio] + nueva + fuente[e.fin_apertura:]


def trozo_de_pieza(pieza, pagina=None):
    """El HTML de una pieza de su repertorio, ya rellenado (sin sangría)."""
    todas = frontend.piezas()
    if pieza not in todas:
        raise ValueError(f"no tengo la pieza «{pieza}»")
    pagina = dict(pagina or {"titulo": "Mi página", "tema": "mi página", "pedido": "", "colores": {}},
                  secciones=[{"pieza": pieza, "n": todas[pieza].get("n"), "texto": None}])
    doc_html, _ = frontend.escribir(pagina)
    cuerpo = doc_html.split("<body>\n", 1)[1].rsplit("</body>", 1)[0]
    cuerpo = cuerpo.replace("<main>\n", "").replace("\n</main>\n", "\n").strip()
    return cuerpo, todas[pieza].get("css") or ""


def insertar_pieza(fuente, pieza, donde, pagina=None):
    """Mete una pieza de su repertorio (base o aprendida) antes/después/dentro de un elemento."""
    trozo, css = trozo_de_pieza(pieza, pagina)
    nuevo, _, b, _ = insertar(fuente, trozo, donde)
    return nuevo, f"añadí la pieza «{pieza}» {donde[0]} de {b.nombre(fuente)}", css


# --- CSS ----------------------------------------------------------------------------------------------------------------
class Hoja:
    def __init__(self, fuente):
        self.fuente = fuente
        self.reglas = []                    # (selectores, inicio_cuerpo, fin_cuerpo)
        limpia = re.sub(r"/\*.*?\*/", lambda m: " " * len(m.group(0)), fuente, flags=re.S)
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", limpia):
            sel = m.group(1).strip()
            if sel.startswith("@"):
                continue
            self.reglas.append(([s.strip() for s in sel.split(",")], m.start(2), m.end(2), m.start(1)))

    def reglas_de(self, objetivos):
        """Reglas cuyo selector apunta (por su última parte) a alguno de los objetivos (tag, .clase, #id)."""
        salida = []
        for sels, ini, fin, ini_sel in self.reglas:
            for s in sels:
                ultimo = re.split(r"[\s>+~]+", s.strip())[-1]
                base = re.split(r"[:\[]", ultimo)[0]
                if base and (base in objetivos or any(o and o in base.split(".") for o in objetivos if o)):
                    salida.append((sels, ini, fin, ini_sel))
                    break
        return salida


def poner_estilo(css, objetivos, selector_nuevo, propiedad, valor):
    """Cambia la propiedad en las reglas que ya visten a ese elemento; si no hay, crea una regla al final."""
    hoja = Hoja(css)
    reglas = [r for r in hoja.reglas_de(objetivos) if not any(":" in s for s in r[0])] or hoja.reglas_de(objetivos)
    if reglas:
        sels, ini, fin, _ = reglas[0]
        cuerpo = css[ini:fin]
        if re.search(rf"(^|[;\s]){re.escape(propiedad)}\s*:", cuerpo):
            nuevo_cuerpo = re.sub(rf"((?:^|[;\s]){re.escape(propiedad)}\s*:\s*)[^;}}]*", lambda m: m.group(1) + valor,
                                  cuerpo, count=1)
        else:
            sang = re.search(r"\n([ \t]+)\S", cuerpo)
            if sang:
                nuevo_cuerpo = cuerpo.rstrip() + f"\n{sang.group(1)}{propiedad}: {valor};\n"
                if not cuerpo.rstrip().endswith(";") and cuerpo.strip():
                    nuevo_cuerpo = cuerpo.rstrip() + f";\n{sang.group(1)}{propiedad}: {valor};\n"
            else:
                c = cuerpo.rstrip()
                nuevo_cuerpo = (c + (";" if c.strip() and not c.endswith(";") else "") + f" {propiedad}: {valor}; ")
        return css[:ini] + nuevo_cuerpo + css[fin:], f"{', '.join(sels)} {{ {propiedad}: {valor} }}"
    return css.rstrip() + f"\n\n{selector_nuevo} {{\n  {propiedad}: {valor};\n}}\n", \
        f"{selector_nuevo} {{ {propiedad}: {valor} }} (regla nueva)"


_PROPIEDADES = {
    "color de fondo": "background", "fondo": "background", "color de letra": "color", "color del texto": "color",
    "color de las letras": "color", "letras": "color", "color": "color", "tamano de letra": "font-size",
    "tamano": "font-size", "letra": "font-family", "fuente": "font-family", "borde": "border",
    "bordes redondeados": "border-radius", "redondeado": "border-radius", "esquinas": "border-radius",
    "margen": "margin", "relleno": "padding", "espacio": "padding", "ancho": "width", "alto": "height",
    "alineacion": "text-align", "sombra": "box-shadow", "negrita": "font-weight", "mayusculas": "text-transform",
    "separacion": "gap", "columnas": "grid-template-columns",
}


def estilo_de_frase(frase):
    """«pon el fondo de la cabecera en rojo» → (propiedad, valor) o None. El «de qué» lo busca quien llama."""
    p = frontend.plano(frase)
    valor = None
    m = re.search(r"\b(" + "|".join(frontend.COLORES) + r"|#[0-9a-f]{3,8})\b", p)
    if m:
        valor = frontend.COLORES.get(m.group(1), m.group(1))
    if re.search(r"\b(centrad[oa]s?|al centro|centra)\b", p):
        return "text-align", "center"
    if re.search(r"\bnegrita\b", p):
        return "font-weight", "700"
    if re.search(r"\bmayusculas\b", p):
        return "text-transform", "uppercase"
    if re.search(r"\b(redondead[oa]s?|esquinas redondas)\b", p):
        return "border-radius", "12px"
    if re.search(r"\bsombra\b", p):
        return "box-shadow", "0 4px 14px rgba(0,0,0,.15)"
    m2 = re.search(r"(\d+(?:[.,]\d+)?) ?(px|rem|em|%|pixeles|pixels)?", p)
    if re.search(r"\b(mas grande|mas grandes|agranda|aumenta)\b", p) and re.search(r"\b(letra|texto|titulo)\b", p):
        return "font-size", "1.25em"
    if re.search(r"\b(mas pequen[oa]s?|reduce|achica)\b", p) and re.search(r"\b(letra|texto|titulo)\b", p):
        return "font-size", "0.85em"
    for frase_prop, prop in _PROPIEDADES.items():
        if re.search(rf"\b{frase_prop}\b", p):
            if prop in ("background", "color") and valor:
                return prop, valor
            if m2 and prop in ("font-size", "margin", "padding", "width", "height", "border-radius", "gap"):
                unidad = {"pixeles": "px", "pixels": "px"}.get(m2.group(2) or "", m2.group(2) or "px")
                return prop, m2.group(1).replace(",", ".") + unidad
            if prop == "font-family":
                v = "Georgia, serif" if re.search(r"serif|elegante|clasica", p) else \
                    "'DejaVu Sans Mono', monospace" if "mono" in p else "system-ui, sans-serif" if re.search(
                        r"moderna|sans|normal", p) else None
                if v:
                    return prop, v
            if prop == "grid-template-columns":
                n = re.search(r"\b(\d|dos|tres|cuatro|cinco|seis)\b", p)
                if n:
                    k = frontend._numero(n.group(1))
                    return prop, f"repeat({k}, 1fr)"
    if valor:
        return ("background" if re.search(r"\bfondo\b", p) else "color"), valor
    return None


def objetivos_css(doc, elementos):
    """Cómo se llama al elemento en el CSS: sus clases, su id y su etiqueta."""
    salida = []
    for e in elementos:
        salida += [f".{c}" for c in e.clases] + ([f"#{e.attrs['id']}"] if e.attrs.get("id") else []) + [e.tag]
    return salida


def selector_para(doc, e):
    if e.clases:
        return "." + e.clases[0]
    if e.attrs.get("id"):
        return "#" + e.attrs["id"]
    p = e.padre
    while p is not None and p.tag != "#doc":
        if p.clases:
            return f".{p.clases[0]} {e.tag}"
        p = p.padre
    return e.tag


def hoja_de(ruta_html):
    """El CSS que enlaza ese HTML (el primero local), o None."""
    with open(ruta_html, encoding="utf-8") as f:
        fuente = f.read()
    for m in re.finditer(r'<link[^>]+rel="?stylesheet"?[^>]*>', fuente):
        h = re.search(r'href="([^"]+)"', m.group(0))
        if h and not re.match(r"https?:|//", h.group(1)):
            ruta = os.path.normpath(os.path.join(os.path.dirname(ruta_html), h.group(1)))
            return ruta
    return None


def diferencias(antes, despues, nombre, n=40):
    """Las líneas cambiadas (para el panel de código de la ventana)."""
    d = list(difflib.unified_diff(antes.splitlines(), despues.splitlines(), lineterm="", n=1,
                                  fromfile=nombre, tofile=nombre))[2:]
    mas = sum(1 for l in d if l.startswith("+") and not l.startswith("+++"))
    menos = sum(1 for l in d if l.startswith("-") and not l.startswith("---"))
    return d[:n], mas, menos


# --- modo aprendizaje: mirar cómo escribe Fabián (o Claude) ------------------------------------------------------------
def piezas_de_archivo(ruta_html):
    """Saca los bloques de primer nivel de una página (header, section, footer…) con el CSS que los viste."""
    with open(ruta_html, encoding="utf-8") as f:
        fuente = f.read()
    css = ""
    ruta_css = hoja_de(ruta_html)
    if ruta_css and os.path.isfile(ruta_css):
        with open(ruta_css, encoding="utf-8") as f:
            css = f.read()
    css += "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", fuente, re.S))
    doc = Documento(fuente)
    hoja = Hoja(css)
    salida = []
    for e in doc.todos:
        if e.tag not in ("header", "section", "footer", "nav", "aside", "form", "article") or \
                any(p.tag in ("header", "section", "footer", "aside", "form", "article") for p in _padres(e)):
            continue
        trozo = fuente[e.inicio:e.fin]
        if len(trozo) < 30:
            continue
        sangria = doc.sangria(e)
        trozo = "\n".join(l[len(sangria):] if l.startswith(sangria) else l for l in trozo.split("\n"))
        nombres = set()
        for x in doc.todos:
            if e.inicio <= x.inicio < e.fin:
                nombres |= {f".{c}" for c in x.clases} | ({f"#{x.attrs['id']}"} if x.attrs.get("id") else set())
        reglas = []
        for sels, ini, fin, ini_sel in hoja.reglas:
            if any(any(n in re.findall(r"[.#][\w-]+", s) for n in nombres) for s in sels):
                reglas.append(css[ini_sel:fin + 1].strip())
        nombre = e.attrs.get("id") or (e.clases[0] if e.clases else e.tag)
        palabras = set(frontend.palabras(" ".join([nombre, *e.clases, e.attrs.get("id", "")])))
        h = re.search(r"<h[1-3][^>]*>(.*?)</h[1-3]>", trozo, re.S)
        if h:
            palabras |= set(frontend.palabras(re.sub(r"<[^>]+>", " ", h.group(1))))
        for m in re.finditer(r"<!--\s*aris:\s*(.*?)-->", trozo):        # notas del profesor para ella
            palabras |= set(frontend.palabras(m.group(1)))
        salida.append({"nombre": nombre, "html": trozo, "css": "\n".join(reglas), "palabras": sorted(palabras)})
    return salida


def _padres(e):
    p = e.padre
    while p is not None:
        yield p
        p = p.padre


class Observador:
    """Mira una carpeta cada 2 s; cuando cambia un .html o .css, aprende sus piezas y avisa de lo que vio."""

    def __init__(self, carpeta, al_ver, origen="Fabián"):
        self.carpeta, self.al_ver, self.origen = carpeta, al_ver, origen
        self.vistos = {}
        self.parar = threading.Event()
        self.aprendidas = []
        self.hilo = threading.Thread(target=self._mirar, daemon=True, name="observar-codigo")

    def _archivos(self):
        for d, subs, fs in os.walk(self.carpeta):
            subs[:] = [s for s in subs if not s.startswith(".") and s not in ("node_modules", "vendor")]
            for f in fs:
                if f.endswith((".html", ".htm", ".css")):
                    yield os.path.join(d, f)

    def empezar(self):
        for r in self._archivos():
            try:
                with open(r, encoding="utf-8") as f:
                    self.vistos[r] = (os.path.getmtime(r), f.read())
            except (OSError, UnicodeDecodeError):
                pass
        self.hilo.start()

    def _mirar(self):
        while not self.parar.wait(2):
            for r in list(self._archivos()):
                try:
                    t = os.path.getmtime(r)
                    if r in self.vistos and self.vistos[r][0] == t:
                        continue
                    with open(r, encoding="utf-8") as f:
                        nuevo = f.read()
                except (OSError, UnicodeDecodeError):
                    continue
                antes = self.vistos.get(r, (0, ""))[1]
                self.vistos[r] = (t, nuevo)
                try:
                    self._aprender(r, antes, nuevo)
                except Exception as e:          # noqa: BLE001 — un archivo a medio escribir no debe pararla
                    log.info("observar: %s: %s", r, e)

    def _aprender(self, ruta, antes, nuevo):
        lineas, mas, menos = diferencias(antes, nuevo, os.path.basename(ruta), 30)
        aprendidas = []
        html_ = ruta if ruta.endswith((".html", ".htm")) else None
        if not html_:                            # cambió el CSS: vuelvo a mirar las páginas que lo usan
            for r in self._archivos():
                if r.endswith((".html", ".htm")) and hoja_de(r) and os.path.samefile(hoja_de(r), ruta) \
                        if os.path.exists(hoja_de(r) or "") else False:
                    html_ = r
                    break
        if html_ and not frontend.revisar_html(open(html_, encoding="utf-8").read(), fragmento=True):
            for p in piezas_de_archivo(html_):
                nombre = p["nombre"]
                try:
                    nombre = frontend.aprender_pieza(nombre, p, origen=self.origen)
                    if nombre not in self.aprendidas:
                        self.aprendidas.append(nombre)
                    aprendidas.append(nombre)
                except ValueError:
                    continue
        self.al_ver(ruta, lineas, mas, menos, aprendidas)


# --- órdenes de edición en palabras ----------------------------------------------------------------------------------
_POS = [(r"debajo de|despues de|abajo de|bajo|tras|detras de|luego de", "despues"),
        (r"encima de|antes de|arriba de|delante de|sobre", "antes"), (r"dentro de|en", "dentro")]
_AQUI = r"aqui|aca|alli|ahi|alla|donde (?:te )?(?:lo )?(?:tengo|he) (?:seleccionado|marcado)"


def _donde(t):
    """«debajo de la portada» → ("despues", "la portada"); «aquí» → ("despues", "esto")."""
    if re.search(rf"\b(?:{_AQUI})\b", t):
        return ("despues", "esto")
    for patron, pos in _POS:
        m = re.search(rf"\b(?:{patron}) (?P<y>.+)$", t)
        if m:
            return (pos, m.group("y").strip())
    return None


def _quitar_articulo(x):
    return re.sub(r"^(?:el|la|los|las|un|una|este|esta|ese|esa)\s+", "", x.strip(" .,:;«»\"'"))


def ejecutar(html_, css, orden, alt=0):
    """Una orden de edición sobre (html, css). Devuelve (html, css, qué hizo). ValueError si no la entiende o falla.
    `alt` = otro intento con el siguiente candidato (cuando el primero no era el bueno)."""
    original = orden.strip()
    t = frontend.plano(original).strip(" .")
    t = re.sub(r"^(?:aris,? |por favor,? |oye,? )", "", t)
    texto_nuevo = None
    m = re.search(r"[«\"“](.+?)[»\"”]", original)
    if m:
        texto_nuevo = m.group(1)
    # copiar / mover
    m = re.match(r"(?P<v>copia(?:me)?|duplica(?:me)?|clona|repite|mueve(?:me)?|pasa|lleva|cambia de sitio|sube|baja)"
                 r" (?P<x>.+?)(?: (?P<resto>(?:debajo|despues|abajo|bajo|tras|detras|luego|encima|antes|arriba|"
                 r"delante|sobre|dentro|en|aqui|aca|alli|ahi|alla)\b.*))?$", t)
    if m and (m.group("resto") or m.group("v") in ("duplica", "duplicame", "clona", "repite")):
        x = _quitar_articulo(m.group("x"))
        if re.fullmatch(_AQUI, x):
            x = "esto"
        donde = _donde(m.group("resto") or "") or ("despues", x)
        mover = m.group("v").startswith(("mueve", "pasa", "lleva", "cambia", "sube", "baja"))
        nuevo, que = copiar(html_, x, donde, mover=mover, alt=alt)
        return nuevo, css, que
    # borrar
    m = re.match(r"(?:borra(?:me)?|quita(?:me)?|elimina(?:me)?|suprime|saca) (?P<x>.+)$", t)
    if m and not re.search(r"\b(color|fondo|borde|sombra|negrita|subrayado|margen)\b", t):
        nuevo, que = borrar(html_, _quitar_articulo(m.group("x")), alt=alt)
        return nuevo, css, que
    # reescribir el texto
    m = re.match(r"(?:cambia(?:me)?|reescribe(?:me)?|pon|ponle|escribe|sustituye|reemplaza)(?: el texto de| el texto"
                 r" del| el contenido de| lo que dice)? (?P<x>.+?)(?: por| a| que diga| con el texto|:| como) "
                 r"(?P<y>.+)$", t)
    if m and (texto_nuevo or re.search(r"\b(texto|dice|diga|reescribe|titulo|nombre|subtitulo|parrafo|boton)\b", t)) \
            and not frontend.COLORES.get(m.group("y").split()[0] if m.group("y") else ""):
        x = re.sub(r"^(?:el texto de |el texto del |el contenido de )", "", _quitar_articulo(m.group("x")))
        y = texto_nuevo or original[len(original) - len(m.group("y")):].strip(" .«»\"")
        nuevo, que = cambiar_texto(html_, x, y, alt=alt)
        return nuevo, css, que
    # añadir una pieza de su repertorio (si no habla de estilo: «pon el fondo de la cabecera en rojo» es estilo)
    habla_de_estilo = bool(estilo_de_frase(t)) and re.search(
        r"\b(color|fondo|letras?|fuente|tamano|centr\w*|borde|sombra|negrita|mayusculas|redonde\w*|margen|relleno|"
        r"espacio|ancho|alto|columnas|grande|pequen\w*|" + "|".join(frontend.COLORES) + r")\b", t)
    m = None if habla_de_estilo else re.match(r"(?:anade(?:me|le)?|agrega(?:me|le)?|mete(?:me|le)?|pon(?:me|le)?|inserta|crea(?:me)?)"
                 r"(?: una?| otra?)?(?: seccion| pieza| bloque)?(?: de| con)? (?P<p>[a-z ]+?)"
                 r"(?: (?P<resto>(?:debajo|despues|abajo|bajo|tras|encima|antes|arriba|sobre|dentro|aqui|aca|alli|"
                 r"ahi|alla|al final|al principio)\b.*))?$", t)
    if m:
        pieza = frontend._pieza_en(m.group("p"), frontend.piezas())
        if pieza:
            resto = m.group("resto") or "al final"
            donde = ("despues", "main") if resto == "al final" else ("antes", "main") if resto == "al principio" \
                else (_donde(resto) or ("despues", "main"))
            if donde == ("despues", "main"):
                donde = ("dentro", "main")
            nuevo, que, css_pieza = insertar_pieza(html_, pieza, donde)
            css_nuevo = css
            if css_pieza and css_pieza.split("{")[0].strip() not in css:
                css_nuevo = css.rstrip() + "\n\n/* " + pieza + " (de mi repertorio) */\n" + css_pieza + "\n"
            return nuevo, css_nuevo, que
    # estilo: «pon el fondo de la cabecera en rojo», «centra el título», «letra más grande en las tarjetas»
    estilo = estilo_de_frase(t)
    if estilo:
        doc = Documento(html_)
        objetivo = None
        for cand in re.finditer(r"\b(?:de|del|a|al|en|para) (?:la |el |los |las )?(?P<x>[a-z0-9 ]+?)"
                                r"(?= (?:en|a|de|con|que|por|mas|menos)\b|$)", t):
            x = cand.group("x")
            if x in frontend.COLORES or re.match(r"\d", x) or x in ("color", "fondo", "letra", "texto", "centro"):
                continue
            try:
                hallado = buscar(doc, x, todos=True, alternativa=alt) if alt else buscar(doc, x, todos=True)
            except ValueError:
                hallado = []
            if hallado:
                objetivo = (x, hallado)
                break
        if not objetivo:
            m2 = re.match(r"(?:centra|alinea|agranda|achica|redondea|subraya)(?:me)? (?:el |la |los |las )?(?P<x>.+?)"
                          r"(?: .*)?$", t)
            if m2:
                hallado = buscar(doc, m2.group("x"), todos=True, alternativa=alt) if alt else \
                    buscar(doc, m2.group("x"), todos=True)
                if hallado:
                    objetivo = (m2.group("x"), hallado)
        if not objetivo:
            if re.search(r"\b(pagina|web|todo)\b", t) or not re.search(r"\b(de|del)\b", t):
                objetivo = ("página", [e for e in doc.todos if e.tag == "body"][:1])
            if not objetivo or not objetivo[1]:
                raise ValueError("no sé a qué elemento ponerle ese estilo")
        prop, valor = estilo
        elementos = objetivo[1]
        nuevo_css, que = poner_estilo(css, objetivos_css(doc, elementos), selector_para(doc, elementos[0]), prop,
                                      valor)
        return html_, nuevo_css, que
    raise ValueError("no entiendo esa orden de edición")


def premiar_eleccion(orden, acierto, elementos_tags):
    """El supervisor dijo si la edición era la buena: la palabra con la que se nombró al elemento prefiere (o no)
    esa etiqueta o clase la próxima vez."""
    ws = frontend.palabras(orden)
    with frontend._cerrojo:
        prefs = frontend._leer(PREFERENCIAS, {})
        for w in ws[:4]:
            fila = prefs.setdefault(w, {})
            for t in elementos_tags:
                fila[t] = round(max(-2.0, min(2.0, fila.get(t, 0) + (0.5 if acierto else -0.5))), 2)
        frontend._guardar(PREFERENCIAS, prefs)
