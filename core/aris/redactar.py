"""Redactar: ARIS escribe sus propias frases a partir de los hechos de su mapa de conceptos, sin LLM.

Pedido de Fabián (2 dic 2026): que ARIS sea un cerebro computacional que redacta, no un LLM. Tres pasos:
1. **Saber**: la ficha de un concepto, con los hechos que el mapa sacó de tus libros (es un, propiedades,
   negaciones, capacidades, acciones, para qué sirve, causas) y cuántas fuentes dicen cada uno. Lo que dice una
   sola fuente pesa menos que lo que dicen varias, y dos hechos que se contradicen se callan.
2. **Razonar**: qué es algo (lo más respaldado), en qué se diferencian dos cosas (lo que comparten y lo que se
   opone: «mutable» frente a «inmutable», una acción frente a otra), por qué pasa algo (sus causas).
3. **Redactar**: con gramática española (artículos, género, número, concordancia) y plantillas; la red
   neuronal del redactor elige el conector entre frases cuando está segura.
Cada respuesta dice de qué libros salen los hechos: «léelo» abre la frase original.
"""
import logging
import re
from collections import defaultdict

from .conceptos import nodo
from .gramatica import (PALABRAS_CLAVE, ENVOLTORIOS, _adj_base, articulo, con_articulo, concordar, genero,
                        grupo, mayuscula, opuestos, singular)
from .texto import clave

log = logging.getLogger("aris")

# --- 1. saber: la ficha de un concepto -----------------------------------------------------------------

class Hecho:
    def __init__(self, rel, clave_obj, superficie):
        self.rel, self.clave, self.superficie, self.filas = rel, clave_obj, superficie, []

    @property
    def n(self):
        return len({f.get("fragmento") or f["id"] for f in self.filas})

    @property
    def plural_sujeto(self):
        """¿Lo decían los libros del concepto en plural? («las tuplas pueden…»)."""
        en_plural = sum(1 for f in self.filas if singular(f["sujeto"].split()[0]) != f["sujeto"].split()[0])
        return en_plural * 2 >= len(self.filas)


def claves_de(mapa, concepto):
    """Las claves del mapa que son ese concepto: «tupla», y «bucle for»/«sentencia for» para «for»."""
    g, _ = mapa._cargar()
    k = nodo(singular(concepto)).split() if len(concepto.split()) == 1 else nodo(concepto).split()
    envoltorio = {nodo(w) for w in ENVOLTORIOS}
    salida = []
    for ks in g:
        t = ks.split()
        if t == k or (len(t) == len(k) + 1 and set(k) <= set(t) and (set(t) - set(k)) <= envoltorio):
            salida.append(ks)
    return salida


def _limpiar_objeto(o):
    return re.sub(r"\s+", " ", o).strip(" .,;:")


def ficha(mapa, concepto):
    """{rel: [Hecho]} ordenados de más a menos fuentes."""
    g, _ = mapa._cargar()
    por = defaultdict(dict)
    vistas = set()
    for ks in claves_de(mapa, concepto):
        for rel, _, f in g.get(ks, []):
            if f["id"] in vistas or rel == "causa":
                continue
            if rel == "es_un" and re.search(r"\b(?:es|son) (?:como|parecid|similar)", f["frase"], re.I):
                continue                       # «un diccionario es como una lista» no dice qué es
            vistas.add(f["id"])
            o = _limpiar_objeto(f["objeto"])
            if not o:
                continue
            k = _adj_base(o) if rel in ("propiedad", "no_propiedad") else nodo(o)
            h = por[rel].get(k) or por[rel].setdefault(k, Hecho(rel, k, o))
            h.filas.append(f)
    salida = {rel: sorted(d.values(), key=lambda h: (-h.n - _definicion(h), len(h.superficie)))
              for rel, d in por.items()}
    # Contradicciones: si dicen «es mutable» y «es inmutable» con fuerza parecida, no digo ninguna.
    props = salida.get("propiedad", [])
    malas = set()
    for a in props:
        for b in props:
            if a is not b and opuestos(a.superficie, b.superficie) and min(a.n, b.n) * 2 > max(a.n, b.n):
                malas |= {a.clave, b.clave}
        for b in salida.get("no_propiedad", []):
            if a.clave == b.clave and b.n * 2 > a.n:
                malas.add(a.clave)
    if malas:
        salida["propiedad"] = [h for h in props if h.clave not in malas]
    return salida


def _definicion(h):
    """Medio punto si algún libro lo dice como definición («Una lista es una secuencia»), no de pasada."""
    if h.rel != "es_un":
        return 0
    return 0.5 if any(re.match(r"^\W*(?:\d+(?:\.\d+)*\.?\s*)?(?:un|una)\s", f["frase"], re.I) for f in h.filas) else 0


def _minimo(f):
    """Lo que dice una sola fuente vale si el concepto tiene pocos hechos; si tiene muchos, pido dos."""
    return 2 if sum(len(v) for v in f.values()) >= 10 else 1


def capacidad_valida(vp):
    """«usarse como claves de diccionario» sí; «usar así», «llamar de cualquier manera» no."""
    ws = clave(vp).split()
    return (len(ws) >= 3 and re.fullmatch(r"(?:ser|\w+(?:ar|er|ir)(?:se|lo|la|los|las)?)", ws[0]) is not None
            and ws[-1] not in {"asi", "manera", "forma", "modo", "tambien", "esto", "eso"})


def _buenos(f, rel, minimo):
    return [h for h in f.get(rel, []) if h.n >= minimo]


# --- 2 y 3. razonar y redactar -----------------------------------------------------------------------------

def _unir(redactor, frases):
    """Junta las frases; la red del redactor pone el conector si está segura."""
    salida = []
    for fr in frases:
        if salida and redactor:
            try:
                c = redactor.conector(salida[-1], fr)
            except Exception:
                c = None
            if c:
                fr = c + fr[:1].lower() + fr[1:]
        salida.append(fr)
    return " ".join(salida)


def _causa_de(mapa, sujeto, puede, propiedad):
    """¿Algún libro dice que la propiedad es la causa de la capacidad? («inmutables y, por lo tanto, pueden…»)."""
    filas = mapa._q("SELECT * FROM relaciones WHERE rel = 'causa' AND ks LIKE ?", (f"%{nodo(sujeto).split()[0]}%",))
    vp, adj = nodo(puede).split()[:3], _adj_base(propiedad)
    for f in filas:
        if all(w in f["ks"] for w in vp) and adj in clave(f["objeto"]):
            return dict(f)
    return None


def que_es(mapa, concepto, redactor=None):
    """(texto, filas que lo respaldan) o None si no sé lo bastante para redactarlo."""
    f = ficha(mapa, concepto)
    minimo = _minimo(f)
    es_un = _buenos(f, "es_un", 1)
    if not es_un:
        return None
    usadas, frases = [], []
    g = genero(concepto)
    base = es_un[0]
    obj = grupo(base.superficie, False)
    frases.append(f"{mayuscula(con_articulo(concepto, definido=False))} es {articulo(obj, definido=False)} {obj}.")
    usadas += base.filas[:2]
    props = _buenos(f, "propiedad", minimo)[:2]
    if props:
        adjs = [concordar(h.superficie, g, False) for h in props]
        frases.append("Es " + " y ".join(adjs) + ".")
        usadas += [h.filas[0] for h in props]
    for h in f.get("no_propiedad", [])[:1]:
        if h.n >= minimo and not any(opuestos(h.superficie, p.superficie) for p in props):
            frases.append(f"No es {concordar(h.superficie, g, False)}.")
            usadas.append(h.filas[0])
    # Una capacidad: si la dicen dos fuentes, o si un libro dice que viene de una de sus propiedades.
    for h in [x for x in f.get("puede", []) if capacidad_valida(x.superficie)][:4]:
        causa = next((c for c in (_causa_de(mapa, concepto, h.superficie, p.superficie) for p in props) if c), None)
        if h.n < 2 and not causa:
            continue
        pl = h.plural_sujeto
        sujeto = mayuscula(con_articulo(concepto, pl))
        verbo = "pueden" if pl else "puede"
        if causa and props:
            frases.append(f"Por ser {concordar(props[0].superficie, g, True)}, {sujeto[:1].lower() + sujeto[1:]} "
                          f"{verbo} {h.superficie}.")
            usadas.append(causa)
        else:
            frases.append(f"{sujeto} {verbo} {h.superficie}.")
        usadas.append(h.filas[0])
        break
    sirve = _buenos(f, "sirve_para", minimo)[:1]
    for h in sirve:
        frases.append(f"Sirve para {h.superficie}.")
        usadas.append(h.filas[0])
    if len(frases) < 2:                       # solo «X es un Y»: eso ya lo dice la definición del libro
        return None
    return _unir(redactor, frases[:4]), usadas


def diferencia(mapa, a, b, redactor=None):
    """(texto, filas) con lo que comparten y lo que los distingue; None si no encuentro nada que se oponga."""
    fa, fb = ficha(mapa, a), ficha(mapa, b)
    if not fa or not fb:
        return None
    ga, gb = genero(a), genero(b)
    A, B = con_articulo(a, True), con_articulo(b, True)
    a1, b1 = con_articulo(a), con_articulo(b)
    usadas, frases = [], []
    # Lo que comparten: «las listas y las tuplas son secuencias»
    comun = None
    for h in fa.get("es_un", []):
        otra = next((x for x in fb.get("es_un", []) if x.clave == h.clave), None)
        if otra:
            comun = (h, otra)
            break
    # Lo que se opone
    opuesto = None
    for ha in fa.get("propiedad", []):
        for hb in fb.get("propiedad", []):
            if opuestos(ha.superficie, hb.superficie):
                opuesto = (ha, hb)
                break
        if not opuesto:
            hb = next((x for x in fb.get("no_propiedad", []) if x.clave == ha.clave), None)
            if hb:
                opuesto = (ha, hb)
        if opuesto:
            break
    if not opuesto:                            # al revés: B tiene algo que A niega
        for hb in fb.get("propiedad", []):
            ha = next((x for x in fa.get("no_propiedad", []) if x.clave == hb.clave), None)
            if ha:
                opuesto = (ha, hb)
                break
    acciones = (fa.get("accion", [])[:1], fb.get("accion", [])[:1])
    if not opuesto and not all(acciones):
        return None
    if opuesto:
        ha, hb = opuesto
        pa = ("no son " if ha.rel == "no_propiedad" else "son ") + concordar(ha.superficie, ga, True)
        pb = ("no " if hb.rel == "no_propiedad" else "") + concordar(hb.superficie, gb, True)
        if comun:
            obj = grupo(singular(comun[0].superficie), True)
            frases.append(f"{mayuscula(A)} y {B} son {obj}, pero no son iguales: {A} {pa} y {B}, {pb}.")
            usadas += [comun[0].filas[0], comun[1].filas[0]]
        else:
            frases.append(f"La diferencia principal: {A} {pa}, mientras que {B} son {pb}.")
        usadas += [ha.filas[0], hb.filas[0]]
        # Qué consecuencia tiene: lo que puede uno por esa propiedad
        for h_prop, f_con, X, g_x in ((hb, fb, B, gb), (ha, fa, A, ga)):
            if h_prop.rel != "propiedad":
                continue
            for hp in [x for x in f_con.get("puede", []) if capacidad_valida(x.superficie)][:3]:
                causa = _causa_de(mapa, b if f_con is fb else a, hp.superficie, h_prop.superficie)
                if causa:
                    frases.append(f"Por ser {concordar(h_prop.superficie, g_x, True)}, {X} pueden {hp.superficie}.")
                    usadas += [causa]
                    break
            else:
                continue
            break
    if all(acciones):
        xa, xb = acciones[0][0], acciones[1][0]
        frases.append(f"{mayuscula(a1)} {xa.superficie}; {b1}, en cambio, {xb.superficie}.")
        usadas += [xa.filas[0], xb.filas[0]]
    return _unir(redactor, frases[:3]), usadas


_VACIAS_PQ = {"por", "que", "porque", "es", "son", "el", "la", "los", "las", "un", "una", "de", "del", "se", "lo", "en",
              "tan", "muy", "siempre", "hay", "y"}


def por_que(mapa, pregunta):
    """(texto, filas) con la causa que dan tus libros; None si no la dan."""
    from .biblioteca import raiz
    pedidas = {raiz(w) for w in clave(pregunta).split() if w not in _VACIAS_PQ and len(w) > 2}
    if not pedidas:
        return None
    mejor, puntos = None, 0.0
    for f in mapa._q("SELECT r.*, l.titulo, fr.pagina FROM relaciones r LEFT JOIN fragmentos fr ON fr.id = "
                     "r.fragmento LEFT JOIN libros l ON l.id = fr.libro WHERE r.rel = 'causa'"):
        efecto = {raiz(w) for w in clave(f["sujeto"]).split()}
        causa = {raiz(w) for w in clave(f["objeto"]).split()}
        p = len(pedidas & efecto) + 0.3 * len(pedidas & causa)
        if p > puntos:
            mejor, puntos = dict(f), p
    import math
    necesarias = len(pedidas) if len(pedidas) <= 2 else math.ceil(len(pedidas) * 0.7)
    if not mejor or len(pedidas & {raiz(w) for w in clave(mejor["sujeto"]).split()}) < necesarias \
            or not re.match(r"^[A-ZÁÉÍÓÚÑa-záéíóúñ]", mejor["sujeto"].strip()):
        return None
    efecto = re.sub(r"^(?:a diferencia de [^,]+|además|tambien|también|en general|por ejemplo),\s*", "",
                    mejor["sujeto"].strip(), flags=re.I)
    causa = mejor["objeto"].strip().rstrip(".")
    sujeto = re.match(r"^((?:el|la|los|las)\s+\w+)\s", efecto, re.I)
    if sujeto and clave(causa).startswith(clave(sujeto.group(1)) + " "):
        causa = causa[len(sujeto.group(1)):].strip()          # «…porque las tuplas son…» → «…porque son…»
    texto = f"{mayuscula(efecto)} porque {causa}."
    return texto, [mejor]


# --- entender qué se pregunta ------------------------------------------------------------------------------

_ART = r"(?:(?:el|la|los|las|un|una|unos|unas)\s+)"
_CONTEXTO = re.compile(r"\s+(?:en|de|para|con)\s+(?:python|java ?script|java|php|c#|c\+\+|c|git|html|css|sql|bash"
                       r"|programacion)$")
_DIFERENCIA = [
    re.compile(rf"diferencias? (?:hay |existe |existen )?entre {_ART}?(?P<a>.+?) y {_ART}?(?P<b>.+)$"),
    re.compile(rf"en que se diferencian? {_ART}?(?P<a>.+?) (?:de|y) {_ART}?(?P<b>.+)$"),
    re.compile(rf"diferencias? (?:de|del) {_ART}?(?P<a>.+?) (?:con|y) {_ART}?(?P<b>.+)$"),
    re.compile(rf"^{_ART}?(?P<a>.+?) (?:vs|versus) {_ART}?(?P<b>.+)$"),
]


def temas_diferencia(pregunta):
    k = clave(pregunta)
    k = _CONTEXTO.sub("", k)
    for patron in _DIFERENCIA:
        m = patron.search(k)
        if m:
            a = re.sub(rf"^{_ART}", "", m["a"]).strip()
            b = re.sub(rf"^{_ART}", "", _CONTEXTO.sub("", m["b"])).strip(" ?")
            if a and b and a != b and len(a.split()) <= 3 and len(b.split()) <= 3:
                return a, b
    return None


# --- para las habilidades ----------------------------------------------------------------------------------

def _respuesta(ctx, texto, filas, intro=None):
    from .habilidades import Respuesta
    b = ctx.biblioteca
    resultados, fuentes, vistas = [], [], set()
    for f in filas:
        if not f or f.get("fragmento") is None or f["fragmento"] in vistas:
            continue
        vistas.add(f["fragmento"])
        d = b.fragmento(f["fragmento"])
        if d:
            resultados.append(dict(d, frase=f["frase"], extra=None, cobertura_frase=1.0))
            c = f"«{d['titulo']}»" + (f", página {d['pagina']}" if d.get("pagina") else "")
            if c not in fuentes:
                fuentes.append(c)
    if not resultados:
        return None
    ctx.lectura = {"resultados": resultados, "i": 0}
    ctx.modo = "libros"
    ctx.pasaje = resultados[0]
    pantalla = ([intro] if intro else []) + [texto, "", "Lo he redactado yo con lo que dicen: " + "; ".join(fuentes[:4])
                                               + ".", "", "Di «léelo» para ver la frase original del libro."]
    return Respuesta("\n".join(pantalla), voz=texto)


def responder(ctx, pregunta, intro=None):
    """Una respuesta redactada por ARIS para «diferencia entre X e Y» o «por qué…», o None (entonces se responde
    como siempre, con las frases de los libros)."""
    mapa = getattr(ctx, "mapa", None)
    if not mapa or not ctx.biblioteca:
        return None
    try:
        from .refinar import tipo_pregunta
        tipo = tipo_pregunta(pregunta)
        r = None
        if tipo == "diferencia" or re.search(r"\b(?:vs|versus)\b", clave(pregunta)):
            temas = temas_diferencia(pregunta)
            r = diferencia(mapa, *temas, redactor=getattr(ctx, "redactor", None)) if temas else None
        elif tipo == "por_que":
            r = por_que(mapa, pregunta)
        if not r:
            return None
        log.info("redactar: %s → «%s»", tipo, r[0][:120])
        return _respuesta(ctx, r[0], r[1], intro)
    except Exception:
        log.exception("fallo al redactar")
        return None


def responder_que_es(ctx, termino):
    mapa = getattr(ctx, "mapa", None)
    if not mapa or not ctx.biblioteca:
        return None
    try:
        r = que_es(mapa, termino, getattr(ctx, "redactor", None))
        if not r:
            return None
        log.info("redactar: que_es → «%s»", r[0][:120])
        return _respuesta(ctx, r[0], r[1])
    except Exception:
        log.exception("fallo al redactar")
        return None
