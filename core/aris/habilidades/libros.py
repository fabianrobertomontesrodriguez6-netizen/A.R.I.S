"""Biblioteca: preguntar a los libros, leerlos, resumirlos y repasar con fichas."""
import logging
import os
import re
import threading

from ..biblioteca import es_ingles, raiz, raices_consulta, solo_prosa
from ..texto import clave, plano
from .archivos import resolver_ruta
from . import AMARILLO, ErrorHabilidad, Respuesta, habilidad, seguir_en_fondo

log = logging.getLogger("aris")

_LENGUAJES_CTX = (r"git|github|python|c\+\+|c#|c sharp|c|linux|bash|la terminal|programacion|java ?script|java|php"
                  r"|html|css|sql|mysql|rust|go|kotlin|typescript|ruby|perl")
_CONTEXTO = re.compile(rf"\s+(?:en|de|del|para|con) (?P<ctx>{_LENGUAJES_CTX})$", re.I)
_NOMBRE_CTX = {"javascript": "JavaScript", "java script": "JavaScript", "php": "PHP", "c": "C", "c++": "C++",
               "c#": "C#", "c sharp": "C#", "sql": "SQL", "mysql": "MySQL", "html": "HTML", "css": "CSS"}


def bib(ctx, con_libros=True):
    if not ctx.biblioteca:
        raise ErrorHabilidad("No tengo biblioteca configurada.")
    if con_libros and not ctx.biblioteca.libros():
        raise ErrorHabilidad(f"Todavía no tengo libros. Copia PDF, EPUB, TXT o DOCX en "
                             f"{ctx.biblioteca.carpeta} y di «actualiza la biblioteca».")
    return ctx.biblioteca


def cita(d):
    partes = [f"«{d['titulo']}»"]
    if d.get("capitulo"):
        partes.append(d["capitulo"])
    if d.get("pagina"):
        partes.append(f"página {d['pagina']}")
    return ", ".join(partes)


def _completa(c):
    return c["frase"] + (" " + c["extra"] if c.get("extra") else "")


def presentar(ctx, resultados, intro=None, vacio="No encontré nada sobre eso en tus libros."):
    if not resultados:
        return Respuesta(vacio)
    ctx.lectura = {"resultados": resultados, "i": 0}
    ctx.modo = "libros"
    return mostrar(ctx, 0, intro)


def mostrar(ctx, i, intro=None):
    rs = ctx.lectura["resultados"]
    c = rs[i]
    ctx.lectura["i"] = i
    ctx.pasaje = c
    lineas = ([intro] if intro else []) + [_completa(c), f"— {cita(c)}"]
    if i + 1 < len(rs):
        otro = rs[i + 1]
        lineas += ["", f"También: {otro['frase']}", f"— {cita(otro)}"]
    quedan = len(rs) - i - 1
    lineas += ["", ("Di «otro» para más pasajes, " if quedan else "Di ")
               + "«léelo» para leerlo entero o «ábrelo» para ir al libro."]
    return Respuesta("\n".join(lineas), voz=f"{intro + ' ' if intro else ''}Según {c['titulo']}: {_completa(c)}")


# --- componer una respuesta ---------------------------------------------------------

_SOBRA = [
    (re.compile(r"\s*\((?:ver|véase|vea|vease|see|cf\.|consulte?)\b[^)]*\)", re.I), ""),
    (re.compile(r"\s*\[\d+(?:[,\-–]\s*\d+)*\]"), ""),                         # notas [1]
    (re.compile(r"^\s*(?:\d+(?:\.\d+)+\.?|\d+(?=[A-ZÁÉÍÓÚÑ])|[-•*·▪]|(?:Nota|Note|Consejo|Tip|Importante)\s*:)\s*",
                re.I), ""),
    (re.compile(r"\s*(?:Figura|Figure|Tabla|Table|Ejemplo|Listado)\s+\d+(?:[.\-]\d+)*\.?\s.*$"), ""),
    (re.compile(r"\s+"), " "),
]
_DESCARTE = re.compile(r"^(?:Figura|Figure|Tabla|Table|Listado|Capítulo|Chapter|Sección)\s+\d", re.I)
_CONECTORES = ["Además, ", "También ", "Por otra parte, "]


def pulir(frase):
    """Una frase de libro lista para decirla: sin notas, pies de figura ni viñetas."""
    f = frase
    for patron, cambio in _SOBRA:
        f = patron.sub(cambio, f)
    f = f.strip(" ,;")
    if not f or _DESCARTE.match(f):
        return ""
    if f.endswith(":"):
        f = f[:-1] + "."
    elif f[-1] not in ".!?»\")":
        f += "."
    return f[0].upper() + f[1:]


_PROPIOS = set("""python git github gitlab linux windows mac macos unix java javascript php sql html css
debian ubuntu bash vim emacs django flask numpy tkinter""".split())
_YA_CONECTA = re.compile(r"^(?:además|también|tambien|por (?:lo )?tanto|por otra parte|por otro lado|sin embargo|"
                         r"aunque|así|asi|en cambio|por ejemplo|es decir|o sea|luego|entonces|de hecho)\b", re.I)


def _minuscula(f):
    """Para unir frases con un conector: «Una rama…» -> «una rama…», pero no «Git» ni «HTTP»."""
    w = re.sub(r"\W", "", f.split(" ", 1)[0])
    if len(w) > 1 and w[1:].islower() and clave(w) not in _PROPIOS:
        return f[0].lower() + f[1:]
    return f


def _ancla(consulta):
    """Palabras con contenido de la pregunta: una frase que no nombra ninguna no entra en la respuesta."""
    from ..biblioteca import VACIAS
    return {raiz(w) for w in clave(consulta).split() if len(w) >= 3 and w not in VACIAS}


_COMUNES = set("""el la los las un una unos unas este esta estos estas ese esa eso esto en con para por
cuando si se lo al del como cada todo toda todos todas otro otra algunos algunas no hay es son puede
pueden también además así aunque mientras desde hasta sin sobre entre tras según ya dicho dicha""".split())


def unir(ctx, anterior, texto, n=1):
    """`texto` como continuación de `anterior`: si el redactor (red neuronal entrenada con tus libros)
    está seguro, elige el conector; si no, se alternan los de siempre."""
    redactor = getattr(ctx, "redactor", None)
    if redactor:
        try:
            conector = redactor.conector(anterior, texto)
            if conector is not None:
                return conector + _minuscula(texto)
        except Exception:
            log.exception("fallo en el redactor")
    return _CONECTORES[(n - 1) % len(_CONECTORES)] + _minuscula(texto)


_REMITE = re.compile(r"^(?:esto|esta|este|estos|estas|eso|esa|ese|esos|esas|ello|así|asi|aquí|aqui|ahí|ahi"
                     r"|ahora bien|por eso|por lo tanto|sin embargo|además|ademas|también|tambien|en este caso)\b", re.I)


_CODIGO_SUELTO = re.compile(r'"""|\bclass \w+\s*:|\bdef \w+\(|>>>|[{}]|;\s*$|\w+\s*=\s*\d+\.?$')


def _calidad(c):
    """0: frase que se entiende sola; 1: remite a lo anterior; 2: trozo cortado de otra frase."""
    f = c["frase"].lstrip(" \"'“”«»(¿¡-")
    if re.match(r"^[^:.]{1,40}:\s", f):
        return 0                     # entrada de glosario: «repositorio: El almacén…»
    if f[:1].islower() and not re.match(r"^(?:[a-z_]+\(|git\b|pip\b|python\b|[a-z_]+\.[a-z_])", f):
        return 2
    if re.match(r"^(?:en|con|para|por|desde)\b[^,]{0,40}, (?:es|son|está|están|era|fue)\b", f, re.I):
        return 2                     # «En Git, es simplemente…»: le falta el sujeto, quedó en otra frase
    return 1 if _REMITE.match(f) else 0


def componer(ctx, consulta, resultados, intro=None, vacio="No encontré nada sobre eso en tus libros.",
             maximo=3, minimo_sentido=0.45, admite=None):
    """Respuesta redactada con las mejores frases de varios pasajes: sin repetir ideas, limpias y
    unidas con conectores. Cada idea sale literal de tus libros; al final, de dónde."""
    if not resultados:
        return Respuesta(vacio)
    cands = []
    for c in resultados[:8]:
        texto = pulir(_completa(c))
        if texto:
            cands.append((c, texto))
    if not cands:
        return presentar(ctx, resultados, intro, vacio)
    # Un trozo cortado («commit harás que…») no entra si hay frases enteras; y la primera frase no puede
    # remitir a algo que no se ha dicho («Esto básicamente pide…»).
    enteras = [x for x in cands if _calidad(x[0]) < 2]
    cands = enteras or cands
    if _calidad(cands[0][0]) and any(not _calidad(c) for c, _ in cands):
        i = next(i for i, (c, _) in enumerate(cands) if not _calidad(c))
        cands.insert(0, cands.pop(i))
    sentido = ctx.biblioteca.sentido if ctx.biblioteca else None
    # Relevancia de cada frase y parecido entre ellas (para no decir dos veces lo mismo).
    if sentido:
        vs = sentido.vectores([consulta] + [t for _, t in cands])
        rel = [float(x) for x in vs[1:] @ vs[0]]
        entre = vs[1:] @ vs[1:].T
    else:
        rel = [1.0 / (1 + 0.25 * i) for i in range(len(cands))]
        bolsas = [set(clave(t).split()) for _, t in cands]
        entre = [[len(a & b) / (len(a | b) or 1) for b in bolsas] for a in bolsas]
    espanol = [not es_ingles(t) for _, t in cands]
    ancla = _ancla(consulta)
    nombra = [bool(ancla & {raiz(w) for w in clave(t).split()}) for _, t in cands]
    elegidas = [0]
    tope = rel[0]
    while len(elegidas) < maximo:
        mejor, puntos = None, -9.0
        for i in range(1, len(cands)):
            if i in elegidas or (any(espanol) and not espanol[i]) or (ancla and not nombra[i]) \
                    or (admite and not admite(cands[i][1])) or _CODIGO_SUELTO.search(cands[i][1]):
                continue
            repetida = max(float(entre[i][j]) for j in elegidas)
            if repetida > (0.82 if sentido else 0.6) or rel[i] < tope - 0.15 \
                    or rel[i] < (minimo_sentido if sentido else 0.3):
                continue
            p = 0.7 * rel[i] - 0.3 * repetida
            if p > puntos:
                mejor, puntos = i, p
        if mejor is None:
            break
        elegidas.append(mejor)
    partes, fuentes = [], []
    for n, i in enumerate(elegidas):
        c, texto = cands[i]
        if n == 0:
            partes.append(texto)
        elif _YA_CONECTA.match(texto):
            partes.append(texto)
        else:                                    # sin «Según «libro»…»: las fuentes no se dicen (pedido de Fabián)
            partes.append(unir(ctx, cands[elegidas[n - 1]][1], texto, n))
        if cita(c) not in fuentes:
            fuentes.append(cita(c))
    # «otro» sigue por los pasajes que no he usado; «léelo» y «ábrelo», por el primero.
    usados = [cands[i][0] for i in elegidas]
    resto = [c for c in resultados if c not in usados]
    ctx.lectura = {"resultados": usados + resto, "i": len(usados) - 1}
    ctx.modo = "libros"
    ctx.pasaje = usados[0]
    cuerpo = " ".join(partes)
    ctx.ultimas_fuentes = fuentes
    pantalla = ([intro] if intro else []) + [cuerpo, "",
               "Di «léelo» para el pasaje completo" + (", «otro» para más" if resto else "")
               + ", «dame un ejemplo» o pregúntame «¿y en…?»."]
    return Respuesta("\n".join(pantalla), voz=(intro + " " if intro else "") + cuerpo)


# --- preguntar ----------------------------------------------------------------

def _tema(ctx, intencion, tema):
    """Lo que estamos hablando, para entender «¿y en PHP?», «dame un ejemplo», «¿por qué?»."""
    ctx.ultima_intencion, ctx.tema_actual = intencion, tema


@habilidad("libros_buscar", "preguntar a tus libros", "cómo creo una rama en git", requiere=True)
def libros_buscar(ctx, pregunta):
    b = bib(ctx)
    _tema(ctx, "libros_buscar", pregunta)
    from ..redactar import responder as redactar
    r = redactar(ctx, pregunta)                 # «diferencia entre X e Y», «por qué…»: lo redacto yo con los hechos
    if r:
        return r
    rs = b.responder(pregunta)
    if not rs or rs[0].get("cobertura_frase", 1.0) < 0.6:      # mis libros no lo tienen claro: a internet
        from .saber import documentarse_auto
        r = documentarse_auto(ctx, pregunta, intro="En tus libros no lo encontré claro; lo busqué en internet:")
        if r:
            return r
    return componer(ctx, pregunta, rs)


def _a_wikipedia(ctx, tema, intro=None):
    from .saber import responder_wiki
    try:
        return responder_wiki(ctx, tema, intro)
    except Exception:            # sin Wikipedia, o falla: me quedo con lo de los libros
        return None


def _flojo(tema, c):
    """¿La mejor frase de los libros ni siquiera nombra el tema?"""
    palabras = [w for w in clave(_CONTEXTO.sub("", tema)).split() if len(w) >= 4] or clave(tema).split()
    texto = clave(c["frase"] + " " + (c.get("extra") or ""))
    return c.get("cobertura_frase", 1.0) < 0.6 or not any(raiz(w) in texto or w in texto for w in palabras)


def singular(termino):
    """«las listas enlazadas» → «lista enlazada»: reglas del plural en español, palabra por palabra.
    Deja igual las que no suelen ser plurales (análisis, virus, atlas) y las palabras cortas."""
    salida = []
    for w in termino.split():
        p = plano(w).lower()
        if len(p) <= 3 or not p.endswith("s") or p.endswith(("is", "us")):
            salida.append(w)
        elif p.endswith("ces"):
            salida.append(w[:-3] + "z")                     # luces → luz
        elif p.endswith("iones"):
            salida.append(w[:-5] + "ión")                   # funciones → función
        elif p.endswith("es") and p[-3] in "rlndjy":
            salida.append(w[:-2])                           # colores → color, redes → red
        else:
            salida.append(w[:-1])                           # tuplas → tupla, clases → clase
    return " ".join(salida)


def _buscar_definicion(ctx, b, termino, tema):
    """Definición exacta; luego las mejores frases si definen el término; si no, términos parecidos
    ("rama git" para «rama»), que suelen ser mejores que una frase cualquiera."""
    defs = b.definicion(termino)
    respuestas = b.responder(f"qué es {tema}", tema=termino)
    exactas = [d for d in defs if d["exacta"]] + _del_mapa(ctx, b, termino)
    parecidas = [d for d in defs if not d["exacta"]]
    t = re.escape(clave(termino))
    define = bool(respuestas) and bool(re.search(rf"\b{t}(?: \w+){{0,2}} (?:es|son) ", clave(respuestas[0]["frase"])))
    return defs, respuestas, exactas, parecidas, define


@habilidad("definir", "explicar un concepto con tus libros", "qué es una tupla", requiere=True)
def definir(ctx, tema):
    tema = tema.strip(" .,")
    try:
        b = bib(ctx)
    except ErrorHabilidad:
        r = _a_wikipedia(ctx, tema) if getattr(ctx, "wikipedia", None) else None
        if r:
            return r
        raise
    if clave(tema) in ("eso", "esto") and ctx.pasaje:
        return leer(ctx)
    termino = _CONTEXTO.sub("", tema).strip()
    m = _CONTEXTO.search(tema)
    lenguaje = m.group("ctx") if m else None
    if not lenguaje:                            # lo redacto yo con los hechos de mis libros, si sé lo bastante
        from ..redactar import responder_que_es
        r = responder_que_es(ctx, singular(re.sub(r"^(?:el|la|los|las|un|una|unos|unas)\s+", "", termino, flags=re.I)))
        if r:
            _tema(ctx, "definir", tema)
            return r
    defs, respuestas, exactas, parecidas, define = _buscar_definicion(ctx, b, termino, tema)
    # En plural («las tuplas») los libros casi nunca lo definen: un título de glosario («Tuplas: Los
    # elementos…») o «las tuplas además son…» no son definiciones. Si el singular tiene una frase que lo
    # define («una tupla es…»), se usa el singular.
    uno = singular(termino)
    if uno != termino:
        otro = _buscar_definicion(ctx, b, uno, tema.replace(termino, uno))
        if otro[4]:
            termino, tema = uno, tema.replace(termino, uno)
            defs, respuestas, exactas, parecidas, define = otro
    vistas, todas = set(), []
    orden = exactas + (respuestas + parecidas if define else parecidas + respuestas)
    for c in orden:
        if c["frase"] not in vistas:
            vistas.add(c["frase"])
            todas.append(c)
    todas.sort(key=lambda c: es_ingles(c["frase"]))     # lo que está en inglés, al final
    if not exactas and (not todas or _flojo(tema, todas[0])):
        r = _a_wikipedia(ctx, tema, intro=None if not todas else "En tus libros no hay nada claro; según la Wikipedia:") \
            if getattr(ctx, "wikipedia", None) else None
        if not r:
            from .saber import documentarse_auto
            r = documentarse_auto(ctx, tema, intro="No lo sabía; lo busqué en internet:")
        if r:
            return r
    _tema(ctx, "definir", tema)
    # Para completar la definición, solo frases que hablen del término como tal
    # («la lista…», no «la lista de correo…»).
    k = re.escape(clave(termino).split()[0]) if clave(termino) else None

    def admite(t):
        rotulo = re.match(r"^([^:.]{1,40}):\s", t)          # glosario: «tupla nombrada: La denominación…»
        if rotulo and clave(rotulo.group(1)) != clave(termino):
            return False
        return not k or bool(re.search(rf"\b{k}\w{{0,2}}\b(?! de\b| del\b)", clave(t)))
    intro = None
    if lenguaje and clave(lenguaje) not in ("programacion",):
        kl = clave(lenguaje)
        kt = raiz(clave(termino).split()[-1]) if clave(termino) else ""

        def junto(c):                      # el pasaje habla del término Y del lenguaje
            texto = plano(c["frase"] + " " + (c.get("extra") or "") + " " + c.get("titulo", "")).lower()
            return bool(re.search(rf"(?<![\w+#./]){re.escape(kl)}(?![\w+#])", texto)) and kt in clave(texto)
        nombra = any(junto(c) for c in todas[:8])
        if not nombra:
            bonito = _NOMBRE_CTX.get(kl, lenguaje[:1].upper() + lenguaje[1:])
            if not todas:
                return Respuesta(f"Tus libros no dicen nada de «{termino}» en {bonito}. Si tienes un libro de "
                                 f"{bonito}, cópialo en {b.carpeta} y lo leo.")
            intro = f"En tus libros no hay nada de «{termino}» en {bonito}; esto es lo que dicen en general:"
            todas = [c for c in todas if not re.search(r"\.php\b|https?://", c["frase"])]
    return componer(ctx, f"qué es {tema}", todas, intro=intro,
                    vacio=f"No encontré nada sobre «{tema}» en tus libros.",
                    maximo=2, minimo_sentido=0.5, admite=admite)


def _del_mapa(ctx, b, termino):
    """Frases «X es un Y» del mapa de conceptos: suelen ser la mejor definición que hay en los libros,
    primero las de los libros que prefieres."""
    mapa = getattr(ctx, "mapa", None)
    if not mapa:
        return []
    try:
        filas = [f for f in mapa.que_es(termino) if f.get("fragmento")]
    except Exception:
        return []
    from ..conceptos import nodo
    filas = [f for f in filas if f["ks"] == nodo(termino)]        # «lista», no «lista de correo»
    salida, vistas = [], set()
    for f in filas:
        d = b.fragmento(f["fragmento"])
        if d and f["frase"] not in vistas:
            vistas.add(f["frase"])
            salida.append(dict(d, frase=f["frase"], extra=None, cobertura_frase=1.0, exacta=True))
    salida.sort(key=lambda d: (-d.get("prioridad", 1.0), es_ingles(d["frase"])))
    return salida[:3]


@habilidad("libros_tema", "decir qué libros tratan un tema", "qué libros hablan de expresiones regulares",
           requiere=True)
def libros_tema(ctx, tema):
    temas = bib(ctx).temas(tema)
    _tema(ctx, "libros_tema", tema)
    if not temas:
        return f"Ningún libro trata «{tema}»."
    return f"Hablan de {tema}:\n" + "\n".join(
        f"- «{t}» ({n} {'pasaje' if n == 1 else 'pasajes'})" for t, n in temas)


def responder_dudosa(ctx, t):
    """Último recurso cuando no entiendo una pregunta: buscarla en los libros."""
    if not ctx.biblioteca or not ctx.biblioteca.libros():
        return None
    if len(raices_consulta(t)) < 1:
        return None
    from ..redactar import responder as redactar
    r = redactar(ctx, t)
    if r:
        _tema(ctx, "libros_buscar", t)
        return r
    rs = ctx.biblioteca.responder(t)
    if not rs or rs[0]["cobertura_frase"] < 0.6:
        return None
    _tema(ctx, "libros_buscar", t)
    return componer(ctx, t, rs, intro="No es una orden que conozca, pero en tus libros encontré esto:")


# --- navegar --------------------------------------------------------------------

@habilidad("mas", "mostrar otro resultado", "otro")
def mas(ctx):
    if ctx.modo == "examen":
        return examen(ctx, ctx.examen_tema)
    if ctx.modo == "dudas":
        from .saber import siguiente_duda
        return siguiente_duda(ctx, "Vale, la dejo para otro día.", "saltada")
    if not ctx.lectura:
        raise ErrorHabilidad("No hay nada más que mostrar.")
    i = ctx.lectura["i"] + 1
    if i >= len(ctx.lectura["resultados"]):
        raise ErrorHabilidad("No hay más pasajes. Prueba a preguntarlo de otra forma.")
    return mostrar(ctx, i)


def _leer_fragmento(ctx, d, intro=""):
    ctx.pasaje = d
    texto = d["texto"]
    voz = solo_prosa(texto) or "Este pasaje es código; está en pantalla."
    return Respuesta(f"{intro}{cita(d)}\n\n{texto}\n\nDi «sigue leyendo» para continuar.",
                     voz=voz)


@habilidad("leer", "leer el pasaje completo", "léelo")
def leer(ctx):
    if not ctx.pasaje:
        raise ErrorHabilidad("No tengo ningún pasaje abierto. Pregúntame algo antes.")
    if ctx.pasaje.get("wiki"):
        from .saber import leer_wiki
        return leer_wiki(ctx)
    return _leer_fragmento(ctx, ctx.biblioteca.fragmento(ctx.pasaje["id"]))


@habilidad("seguir_leyendo", "seguir leyendo el libro", "sigue leyendo")
def seguir_leyendo(ctx):
    if getattr(ctx, "lectura_doc", None):          # un documento que te estoy leyendo en voz alta
        from .trabajo import siguiente_trozo
        return siguiente_trozo(ctx)
    if not ctx.pasaje:
        raise ErrorHabilidad("No estoy leyendo nada. Di «lee el libro …» o pregúntame algo.")
    if ctx.pasaje.get("wiki"):
        raise ErrorHabilidad("De la Wikipedia solo tengo la introducción, y ya te la he leído.")
    siguiente = ctx.biblioteca.vecino(ctx.pasaje)
    if not siguiente:
        raise ErrorHabilidad("Se acabó el libro.")
    return _leer_fragmento(ctx, siguiente)


def _un_libro(ctx, titulo):
    libros = bib(ctx).buscar_libro(titulo)
    if not libros:
        raise ErrorHabilidad(f"No tengo ningún libro llamado «{titulo}». Di «qué libros tienes».")
    if len(libros) > 1:
        raise ErrorHabilidad("¿Cuál de estos?\n" + "\n".join(f"- {l['titulo']}" for l in libros))
    return libros[0]


@habilidad("leer_libro", "leerte un libro desde el principio", "lee el libro python para todos",
           requiere=True)
def leer_libro(ctx, titulo):
    libro = _un_libro(ctx, titulo)
    b = ctx.biblioteca
    # Salta portada e índice: primer pasaje con bastante prosa.
    for orden in range(0, 60):
        f = b._q("SELECT id FROM fragmentos WHERE libro = ? AND orden = ?", (libro["id"], orden))
        if not f:
            break
        d = b.fragmento(f[0]["id"])
        if len(solo_prosa(d["texto"]).split()) >= 60:
            return _leer_fragmento(ctx, d, intro="Empiezo a leer. ")
    raise ErrorHabilidad("No encontré texto para leer en ese libro.")


@habilidad("abrir_libro", "abrir el libro en la página del pasaje", "ábrelo", accion=True)
def abrir_libro(ctx, titulo=None):
    if titulo:
        libro, pagina, linea = _un_libro(ctx, titulo), None, None
    elif ctx.pasaje and ctx.pasaje.get("wiki"):
        raise ErrorHabilidad("Eso es de la Wikipedia sin conexión: di «léelo» y te lo muestro aquí.")
    elif ctx.pasaje:
        libro = ctx.pasaje
        pagina, linea = ctx.pasaje.get("pagina"), ctx.pasaje.get("linea")
    else:
        raise ErrorHabilidad("¿Qué libro abro? Di «abre el libro …».")
    ruta, formato = libro["ruta"], libro["formato"]
    if not os.path.exists(ruta):
        raise ErrorHabilidad(f"El archivo ya no está en {ruta}.")
    if formato == "pdf" and pagina and ctx.sistema.existe("okular"):
        ctx.sistema.lanzar(["okular", "-p", str(pagina), ruta])
        return f"Abriendo «{libro['titulo']}» en la página {pagina}."
    if linea and ctx.sistema.existe("kate"):
        ctx.sistema.lanzar(["kate", "-l", str(linea), ruta])
        return f"Abriendo «{libro['titulo']}» en la línea {linea}."
    ctx.sistema.lanzar(["xdg-open", ruta])
    return f"Abriendo «{libro['titulo']}»."


# --- resumir ----------------------------------------------------------------------

def _lista_resumen(titulo, frases):
    if not frases:
        raise ErrorHabilidad("No encontré texto suficiente para resumir.")
    return Respuesta(titulo + "\n" + "\n".join(f"- {f}" for f in frases), voz=" ".join(frases))


# «el día 19», «el tema 3», «la lección 2»: secciones que el documento marca en su texto aunque no tenga capítulos
_SECCION = (r"dia|capitulo|tema|leccion|unidad|jornada|semana|seccion|parte|modulo|clase|sesion|bloque|apartado|"
            r"ejercicio|practica")
# «en un párrafo de 10 líneas», «en 5 frases», «en 3 puntos»
_FORMATO = re.compile(r"[\s,]*(?:en|con) (?:un )?(?P<parrafo>parrafo)?(?: (?:de|con) )?(?:(?P<n>\d+) "
                      r"(?P<unidad>lineas|frases|oraciones|puntos|renglones))?\s*$")


def _formato(k):
    """(texto sin la petición de formato, en_parrafo, cuántas frases)."""
    m = _FORMATO.search(k)
    if not m or not (m["parrafo"] or m["n"]):
        return k, False, 5
    n = int(m["n"]) if m["n"] else 0
    cuantas = 5 if not n else (max(3, round(n * 0.6)) if m["unidad"] in ("lineas", "renglones") else n)
    return k[:m.start()].strip(), bool(m["parrafo"]), min(cuantas, 15)


def _libro_a_mano(ctx):
    """El documento del que hablamos: el último que resumimos, el que te leo o el que abrí."""
    b = bib(ctx)
    if getattr(ctx, "ultimo_libro", None):
        return ctx.ultimo_libro
    if ctx.pasaje and ctx.pasaje.get("libro"):
        return {"id": ctx.pasaje["libro"], "titulo": ctx.pasaje["titulo"]}
    rutas = [r for r in ((getattr(ctx, "lectura_doc", None) or {}).get("ruta"),
                         (getattr(ctx, "objeto", None) or {}).get("ruta")) if r]
    for r in rutas:
        for l in b.libros():
            if os.path.basename(l["ruta"] or "") == os.path.basename(r):
                return {"id": l["id"], "titulo": l["titulo"]}
    return None


def texto_seccion(b, libro_id, tipo, n):
    """El texto de «día 19» de un documento: desde su título hasta la siguiente sección («día 20»). Si el nombre sale
    varias veces (el índice del principio también dice «Día 19: …»), se queda con el tramo más largo."""
    texto = "\n".join(f["texto"] for f in b._q("SELECT texto FROM fragmentos WHERE libro = ? ORDER BY orden",
                                                (libro_id,)))
    from ..planificador import _sin_tildes
    plano_t = _sin_tildes(texto)          # misma longitud que el original: las posiciones valen para los dos
    pat = rf"\b{tipo}[ \t]*0*{n}\b(?!\.\d)"            # en la misma línea: «Objetivos del día⏎1.» no es el día 1
    # termina donde empieza otra sección del mismo tipo con otro número («día 20», o «día 19» si era el índice)
    # solo títulos a principio de línea: «(día 15)» dentro de una explicación no corta la sección
    otra = re.compile(rf"(?m)^[ \t]*{tipo}[ \t]*0*(?!{n}\b)\d+\b(?!\.\d)")
    mejor = ""
    for m in re.finditer(pat, plano_t):
        fin = otra.search(plano_t, m.end())
        tramo = texto[m.start():fin.start() if fin else len(texto)]
        if len(tramo) > len(mejor):
            mejor = tramo
    return mejor


_CON_TILDE = {"dia": "día", "capitulo": "capítulo", "leccion": "lección", "modulo": "módulo", "seccion": "sección",
              "sesion": "sesión", "practica": "práctica"}


def _enumerar(cosas, prefijo=""):
    """«a, b y c.»"""
    return prefijo + (", ".join(cosas[:-1]) + " y " + cosas[-1] if len(cosas) > 1 else cosas[0]) + "."


def _frases_resumibles(texto):
    """Frases de prosa completas: fuera código (SELECT … WHERE …;), tablas, frases cortadas por el salto de página."""
    from ..biblioteca import frases
    texto = re.sub(r"(?<=[a-záéíóúñ,])\s*\n\s*(?=[a-záéíóúñ])", " ", texto)     # une líneas partidas del PDF
    buenas = []
    for f in frases(texto):
        f = re.sub(r"\s+", " ", f).strip()
        palabras = f.split()
        mayus = sum(1 for w in palabras if len(w) >= 3 and w.isupper())
        if (len(palabras) >= 8 and re.match(r"[«¿¡\"(]?[A-ZÁÉÍÓÚÑ]", f) and re.search(r"[.!?»)]$", f)
                and mayus / len(palabras) <= 0.12 and not re.search(r"[=;|{}<>]|-{2,}|\+-|\b\w+\(\)", f)
                and sum(c.isalpha() for c in f) / len(f) > 0.75):
            buenas.append(f)
    return buenas


_PRACTICA = re.compile(r"\b(?:PR[AÁ]CTICA|PRUEBA|EJERCICIOS)\b|\bEjercicio 1\b|\bTiempo orientativo\b|\bQu[eé] entregar\b")
_INSTRUCCION = re.compile(r"^(?:Qu[eé] entregar|Entrega|Ejercicio|Copia|Escribe|Crea|No entregues|Trabaja|Duraci[oó]n|"
                          r"Tiempo|Pista|Lanza|Arranca|Comprueba|Ejecuta)\b")


def _objetivos(tramo):
    """Los «Objetivos del día» numerados, si el documento los tiene (cada uno puede venir partido en varias líneas)."""
    m = re.search(r"Objetivos(?: del (?:d[ií]a|tema|cap[ií]tulo|bloque))?\s*:?\s*\n", tramo)
    if not m:
        return []
    items = []
    for bloque in re.split(r"\n\s*\n", tramo[m.end():m.end() + 2500]):
        b = re.sub(r"\s+", " ", bloque).strip()
        if not b:
            continue
        num = re.match(r"(\d+)\.\s", b)
        if num:
            if items and int(num.group(1)) <= len(items):
                break                                # la numeración vuelve a empezar: ya es la teoría
            items.append(re.sub(r"^\d+\.\s+", "", b))
        elif items and b[:1].islower():
            items[-1] += " " + b                     # el objetivo seguía en la línea siguiente
        elif items:
            break
    return [i.rstrip(".") + "." for i in items if 3 <= len(i.split()) <= 40][:6]


def resumen_seccion(tramo, cuantas):
    """(objetivos, ideas clave) de una sección: la teoría antes que los ejercicios y las instrucciones de entrega."""
    teoria = tramo
    corte = _PRACTICA.search(tramo, 200)
    if corte and len(_frases_resumibles(tramo[:corte.start()])) >= cuantas:
        teoria = tramo[:corte.start()]
    objetivos = _objetivos(teoria)
    vistos = {clave(o) for o in objetivos}
    todas = [f for f in _frases_resumibles(teoria) if not _INSTRUCCION.match(f) and not re.match(r"\d+\.", f)
             and clave(f) not in vistos and not any(clave(o)[:40] in clave(f) for o in objetivos)]
    from ..biblioteca import textrank
    n = max(2, cuantas - min(len(objetivos), 3)) if objetivos else cuantas
    ideas = [todas[i] for i in textrank(todas, n)] if len(todas) > n else todas
    return objetivos, ideas


def _titulo_seccion(tramo):
    """«Día 19 — SQL: tablas, consultas y modificación de datos» (la primera línea, hasta «Bloque» u «Objetivos»)."""
    t = re.sub(r"\s+", " ", tramo.strip())
    t = re.split(r"\bBloque\b|\bObjetivos\b|(?<=[.!?])\s", t, maxsplit=1)[0].strip(" :—-")
    return t if 3 <= len(t.split()) <= 16 else ""


@habilidad("resumir", "resumir un capítulo, un libro o un tema", "resume el capítulo 5 del tutorial")
def resumir(ctx, que=""):
    b = bib(ctx)
    k = clave(que)
    k = re.sub(r"^(?:de|del|sobre) ", "", k)
    k = re.sub(r"^(?:el|la|lo|los|las) ", "", k)
    k, en_parrafo, cuantas = _formato(k)
    m = re.match(rf"^(?P<tipo>{_SECCION}) (?P<n>\d+)(?: (?:del|de) (?:libro |documento |pdf |archivo )?(?P<libro>.+))?$", k)
    if m and not (m["tipo"] == "capitulo" and (m["libro"] or ctx.pasaje)):
        libro = _un_libro(ctx, m["libro"]) if m["libro"] else _libro_a_mano(ctx)
        if not libro:
            raise ErrorHabilidad(f"¿De qué documento resumo el {_CON_TILDE.get(m['tipo'], m['tipo'])} {m['n']}?")
        tramo = texto_seccion(b, libro["id"], m["tipo"], int(m["n"]))
        if not tramo:
            raise ErrorHabilidad(f"No encontré «{_CON_TILDE.get(m['tipo'], m['tipo'])} {m['n']}» en «{libro['titulo']}».")
        ctx.ultimo_libro = libro
        objetivos, ideas = resumen_seccion(tramo, cuantas)
        if not objetivos and not ideas:
            raise ErrorHabilidad("No encontré texto suficiente para resumir.")
        cabeza = _titulo_seccion(tramo)
        nombre = _CON_TILDE.get(m["tipo"], m["tipo"])
        titulo = (f"Resumen de «{libro['titulo']}», {nombre} {m['n']}" + (f":\n{cabeza}" if cabeza else ":"))
        if en_parrafo:
            parrafo = " ".join(([f"Se trata de {cabeza.split('—', 1)[-1].strip().rstrip('.')}."] if '—' in cabeza else [])
                               + ([_enumerar([o[:1].lower() + o[1:].rstrip(".") for o in objetivos[:3]], "Objetivos: ")]
                                  if objetivos else []) + ideas)
            return Respuesta(f"{titulo}\n\n{parrafo}", voz=parrafo)
        texto = titulo
        if objetivos:
            texto += "\n\nObjetivos:\n" + "\n".join(f"- {o}" for o in objetivos)
        if ideas:
            texto += "\n\nIdeas clave:\n" + "\n".join(f"- {i}" for i in ideas)
        return Respuesta(texto, voz=" ".join(objetivos[:3] + ideas))
    if k in ("", "eso", "esto", "lo", "capitulo", "este capitulo", "ese capitulo", "lo anterior"):
        if not ctx.pasaje or not ctx.pasaje.get("capitulo"):
            raise ErrorHabilidad("¿Qué resumo: un libro, una parte de él o un tema?")
        d = ctx.pasaje
        return _lista_resumen(f"Resumen de {d['capitulo']} («{d['titulo']}»):",
                              b.resumir_capitulo(d["libro"], d["capitulo"]))
    m = re.match(r"^capitulo (?P<cap>.+?)(?: (?:del|de) (?:libro )?(?P<libro>.+))?$", k)
    if m:
        if m["libro"]:
            libro = _un_libro(ctx, m["libro"])
        elif ctx.pasaje:
            libro = {"id": ctx.pasaje["libro"], "titulo": ctx.pasaje["titulo"]}
        else:
            raise ErrorHabilidad("¿De qué libro? Di «resume el capítulo 3 del tutorial».")
        cap = b.capitulo(libro["id"], m["cap"])
        if not cap:
            raise ErrorHabilidad(f"No encontré el capítulo «{m['cap']}» en «{libro['titulo']}».")
        return _lista_resumen(f"Resumen de {cap} («{libro['titulo']}»):",
                              b.resumir_capitulo(libro["id"], cap))
    m = re.match(r"^libro (?P<libro>.+)$", k)
    libros = b.buscar_libro(m["libro"] if m else k)
    if len(libros) == 1:
        libro = libros[0]
        ctx.ultimo_libro = {"id": libro["id"], "titulo": libro["titulo"]}
        caps = b.capitulos(libro["id"])
        indice = ""
        if caps:
            indice = f"\n\nTiene {len(caps)} secciones; las primeras:\n" + "\n".join(
                f"- {c}" for c in caps[:10])
        r = _lista_resumen(f"De qué trata «{libro['titulo']}»:", b.resumir_libro(libro["id"]))
        return Respuesta(r + indice, voz=r.voz)
    return _lista_resumen(f"Lo que dicen tus libros sobre {que}:", b.resumir_tema(que))


# --- catálogo ------------------------------------------------------------------------

@habilidad("libros", "listar tus libros", "qué libros tienes")
def libros(ctx):
    b = bib(ctx, con_libros=False)
    ls = b.libros()
    if not ls:
        return (f"Todavía no tengo libros. Copia PDF, EPUB, TXT o DOCX en {b.carpeta} "
                "y di «actualiza la biblioteca».")
    return Respuesta(f"Tengo {len(ls)} libros:\n" + "\n".join(
        f"- {l['titulo']} ({l['fragmentos']} pasajes)" for l in ls)
        + f"\n\nPara darme más, cópialos en {b.carpeta}.",
        voz=f"Tengo {len(ls)} libros: " + ", ".join(l["titulo"] for l in ls) + ".")


@habilidad("libros_actualizar", "leer los libros nuevos de la biblioteca", "actualiza la biblioteca")
def libros_actualizar(ctx):
    b = bib(ctx, con_libros=False)
    b.sincronizar_en_fondo()
    return f"Reviso {b.carpeta}; te aviso de cada libro nuevo que lea."


def _preparar_ruta(ctx, ruta):
    return resolver_ruta(ctx, ruta)


@habilidad("libro_anadir", "aprenderme un libro o documento", "añade el libro /ruta/al/libro.pdf",
           requiere=True)
def libro_anadir(ctx, ruta):
    b = bib(ctx, con_libros=False)
    real = resolver_ruta(ctx, ruta)
    if os.path.isdir(real) or os.path.splitext(real)[1].lower() not in (".pdf", ".epub", ".txt", ".md",
                                                                      ".rst", ".docx", ".html", ".htm"):
        raise ErrorHabilidad("Solo sé leer PDF, EPUB, TXT, Markdown, DOCX y HTML.")

    cerrar = seguir_en_fondo(ctx)

    def trabajar():
        try:
            titulo, n, _ = b.anadir(real)
            b.al_avisar(f"He leído «{titulo}» ({n} pasajes). Ya puedes preguntarme por él.")
            cerrar("hecha")
        except Exception as e:
            b.al_avisar(f"No pude leer {os.path.basename(real)}: {e}")
            cerrar("fallida", e)

    threading.Thread(target=trabajar, daemon=True).start()
    return f"Leyendo {os.path.basename(real)}; te aviso cuando termine."


@habilidad("libro_prioridad", "dar prioridad a un libro en las respuestas", "prefiere el libro pro git",
           requiere=True, accion=True)
def libro_prioridad(ctx, titulo, prioridad):
    libro = _un_libro(ctx, titulo)
    ctx.biblioteca.priorizar(libro["id"], prioridad)
    if prioridad > 1:
        return f"Daré prioridad a «{libro['titulo']}» cuando busque respuestas."
    return f"«{libro['titulo']}» vuelve a tener prioridad normal."


@habilidad("libro_quitar", "olvidar un libro", "olvida el libro pro git", nivel=AMARILLO, requiere=True)
def libro_quitar(ctx, titulo):
    libro = _un_libro(ctx, titulo)
    ctx.biblioteca.quitar(libro["id"], ignorar=True)
    return f"He olvidado «{libro['titulo']}». El archivo sigue en su sitio."


# --- repaso -----------------------------------------------------------------------------

def _acierto(respuesta, termino):
    a = re.sub(r"^(?:creo que |pues |es |son |el |la |los |las |un |una )+", "", clave(respuesta))
    b = clave(termino)
    if not a:
        return False
    if a == b or (len(b) >= 3 and b in a) or (len(a) >= max(3, int(len(b) * 0.7)) and a in b):
        return True
    ra = {raiz(p) for p in a.split()}
    rb = {raiz(p) for p in b.split()}
    return bool(rb) and rb <= ra


@habilidad("examen", "hacerte preguntas para repasar", "pregúntame sobre git")
def examen(ctx, tema=None):
    b = bib(ctx)
    tarjeta = b.tarjeta(tema)
    if not tarjeta:
        raise ErrorHabilidad(f"No encontré conceptos para repasar{' sobre ' + tema if tema else ''}.")
    ctx.examen, ctx.examen_tema, ctx.modo = tarjeta, tema, "examen"
    if tema:
        _tema(ctx, "examen", tema)
    fuente = tarjeta["fuente"]
    return Respuesta(f"¿Qué es esto?\n«{tarjeta['pista']}»\n— {cita(fuente)}\n\n"
                     "Responde, o di «no sé».",
                     voz=f"¿Qué es esto? {tarjeta['pista'].replace('____', 'esto')}")


def calificar_respuesta(ctx, texto):
    t = ctx.examen
    ctx.examen = None
    ok = _acierto(texto, t["termino"])
    caja = ctx.biblioteca.calificar(t["id"], ok)
    if ok:
        dias = 2 ** (caja - 1)
        return f"¡Correcto! Es «{t['termino']}». Te lo vuelvo a preguntar en {dias} " \
               f"{'día' if dias == 1 else 'días'}. Di «otra» para seguir."
    return f"No. Era «{t['termino']}». Te lo repregunto pronto. Di «otra» para seguir."


@habilidad("examen_rendirse", "decirte la respuesta del repaso", "no sé")
def examen_rendirse(ctx):
    if not ctx.examen:
        raise ErrorHabilidad("No te he preguntado nada. Di «pregúntame» para repasar.")
    t = ctx.examen
    ctx.examen = None
    ctx.biblioteca.calificar(t["id"], False)
    return f"Era «{t['termino']}»: {t['definicion']}\nDi «otra» para seguir."


@habilidad("progreso", "contarte cómo vas con el repaso", "cómo voy")
def progreso(ctx):
    p = bib(ctx).progreso()
    if not p["n"]:
        return "Todavía no hemos repasado nada. Di «pregúntame» para empezar."
    return (f"Has repasado {p['n']} conceptos: {p['a']} aciertos y {p['e']} fallos. "
            f"{p['dominadas']} ya los dominas.")
