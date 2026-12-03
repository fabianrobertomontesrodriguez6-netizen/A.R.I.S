"""Hacer videos cortos con el programa SHORTS, sin internet.

«haz un video sobre las tuplas» → guion con frases de tus libros (literales, con la fuente);
«haz el video» → lo graba con tu voz clonada y lo monta; «hazlo con tu voz» → con la de ARIS (rápido).
"""
import json
import logging
import os
import re

from .. import videos as motor
from ..biblioteca import es_ingles
from ..texto import clave, plano
from . import AMARILLO, ErrorHabilidad, Respuesta, habilidad, seguir_en_fondo
from .libros import _CONTEXTO, _calidad, _del_mapa, bib, pulir
from .proyectos import abrir_en_editor

log = logging.getLogger("aris")

_trabajo = None          # el video en marcha (uno a la vez)
_CODIGO = re.compile(r"^\s*(?:>>>|\$ |\.\.\. |def |class |import |from |for |if |while |print\(|return |git |"
                     r"[\w.\[\]]+\s*=\s*\S|[\w.]+\(.*\)\s*$|[{}]\s*$|#)")
_LENGUAJES = ["python", "git", "javascript", "php", "java", "bash", "linux", "sql", "html", "css", "c++", "c#"]


def ocupado():
    return _trabajo is not None and not _trabajo.hecho


def _shorts(ctx):
    s = motor.carpeta_shorts(ctx.memoria)
    if not s:
        raise ErrorHabilidad("No encuentro el programa SHORTS. Dime dónde está: «mis shorts están en /ruta».")
    return s


def _carpeta_guiones(ctx):
    c = os.path.join(_shorts(ctx), "guiones-aris")
    os.makedirs(c, exist_ok=True)
    return c


def _pronunciacion(ctx):
    try:
        return json.loads(ctx.memoria.ajuste("pronunciacion", "{}"))
    except ValueError:
        return {}


def _guion(ctx, nombre=None):
    """Ruta del guion pedido o del último con el que trabajamos."""
    carpeta = _carpeta_guiones(ctx)
    if nombre:
        k = motor.slug(re.sub(r"(?i)^(?:de |del |sobre |llamado )", "", nombre))
        exacto = os.path.join(carpeta, f"{k}.md")
        if os.path.isfile(exacto):
            return exacto
        parecidos = sorted(f for f in os.listdir(carpeta) if f.endswith(".md") and k in f)
        if len(parecidos) == 1:
            return os.path.join(carpeta, parecidos[0])
        if parecidos:
            raise ErrorHabilidad("Hay varios guiones así: " + ", ".join(p[:-3] for p in parecidos) + ". ¿Cuál?")
        raise ErrorHabilidad(f"No tengo ningún guion llamado «{nombre}». Di «qué videos tengo».")
    ultimo = ctx.memoria.ajuste("video_actual")
    if ultimo and os.path.isfile(ultimo):
        return ultimo
    guiones = sorted((os.path.join(carpeta, f) for f in os.listdir(carpeta) if f.endswith(".md")),
                     key=os.path.getmtime)
    if not guiones:
        raise ErrorHabilidad("Todavía no hay guiones. Di «haz un video sobre…» o «nuevo guion».")
    return guiones[-1]


# --- guion automático con frases de tus libros ----------------------------------------------------------

def _corta(frase, maximo=32):
    """Una frase de libro con un tamaño que quepa en un short: si es larga, hasta el primer «;» o «:»."""
    f = pulir(frase)
    if not f or len(f.split()) <= maximo:
        return f
    for sep in (";", ":", " —", ", que", ", y "):
        if sep in f and len(f.split(sep)[0].split()) >= 8:
            corta = f.split(sep)[0].strip()
            return corta + "."
    return ""


def _codigo_de(texto, raiz=None, max_lineas=10, ancho=36):
    """El bloque de código más largo de un pasaje que quepa en la pantalla del móvil."""
    import textwrap
    bloques, actual = [], []
    for linea in texto.splitlines():
        if linea.strip() and _CODIGO.match(linea) or (actual and linea.startswith(("    ", "\t", "..."))):
            actual.append(linea.rstrip())
        else:
            if actual:
                bloques.append(actual)
            actual = []
    if actual:
        bloques.append(actual)
    buenos = []
    for b in bloques:
        b = textwrap.dedent("\n".join(b[:max_lineas])).splitlines()
        if len(b) < 2 or any(len(l) > ancho for l in b) or any(re.match(r"^\s*-->", l) for l in b):
            continue
        buenos.append(b)
    return "\n".join(max(buenos, key=len)) if buenos else None


# En un video corto de «qué es X», lo avanzado (anotaciones de tipos, CPython por dentro…) confunde.
_AVANZADO = re.compile(r"\b(?:tipad\w*|anotacion\w*|argumentos? de tipo|type hints?|genericos?|metaclase\w*|bytecode"
                       r"|interprete por dentro|cpython|implementacion interna)\b")


def _sin_comentarios_en_ingles(codigo):
    """Quita los comentarios en inglés del ejemplo («# Tuples may be nested:»): el video es en español."""
    if not codigo:
        return codigo
    lineas = [l for l in codigo.splitlines()
              if not ((m := re.match(r"^\s*(?:>>>\s*)?(?:#|//)\s*(.+)$", l)) and es_ingles(m.group(1)))]
    lineas = [re.sub(r"\s+(?:#|//)\s*(.+)$", lambda m: "" if es_ingles(m.group(1)) else m.group(0), l) for l in lineas]
    return "\n".join(lineas) if len(lineas) >= 2 else None


def _raiz(termino):
    ws = plano(termino).lower().split()
    return ws[-1][:max(4, len(ws[-1]) - 2)] if ws else ""


def _puntos_definicion(frase, raiz):
    """Cuánto define la frase al término: «Una tupla es una secuencia…» mucho; «…la tupla…» poco."""
    p = plano(frase).lower()
    ws = p.split()
    puntos = 0.0
    if re.search(rf"\b{raiz}\w*(?: \w+){{0,3}} (?:es|son) (?:un|una|el|la|los|las|como|basicamente|simplemente)\b", p):
        puntos += 3
    if re.search(rf"(?:es|son) (?:\w+ ){{0,3}}(?:un|una) \w*", p) and any(w.startswith(raiz) for w in ws[:12]):
        puntos += 1
    if any(w.startswith(raiz) for w in ws[:8]):
        puntos += 1
    if re.search(r"[“”\"']|\bversion\b|\bdistinto en\b", p):
        puntos -= 1.5
    if len(ws) > 30:
        puntos -= 1
    return puntos


def _marcar(frase, termino):
    """Resalta el tema en el subtítulo: «Una *tupla* es…» (la primera vez que sale)."""
    ws = plano(termino).lower().split()
    if not ws:
        return frase
    raiz = ws[-1][:max(4, len(ws[-1]) - 2)]
    hecho = []

    def marcar(m):
        if not hecho and plano(m.group()).lower().startswith(raiz):
            hecho.append(1)
            return f"*{m.group()}*"
        return m.group()
    return re.sub(r"\w+", marcar, frase)


def guion_desde_libros(ctx, tema):
    """Un guion de 30–45 s con frases literales de tus libros. Devuelve (texto .md, fuentes)."""
    b = bib(ctx)
    termino = _CONTEXTO.sub("", tema).strip()
    termino = re.sub(r"(?i)^(?:el|la|los|las|un|una|unos|unas|lo)\s+", "", termino)
    raiz = _raiz(termino)
    usadas, fuentes = set(), []

    def nueva(f):
        k = clave(f)
        return f and not es_ingles(f) and k not in usadas and len(f.split()) >= 6 and not any(
            len(set(k.split()) & set(u.split())) > 0.6 * len(k.split()) for u in usadas) \
            and not _calidad({"frase": f}) and not _AVANZADO.search(plano(f).lower())

    def usar(f, d):
        usadas.add(clave(f))
        if d.get("titulo") and d["titulo"] not in fuentes:
            fuentes.append(d["titulo"])

    candidatas = _del_mapa(ctx, b, termino) + list(b.definicion(termino)) \
        + b.responder(f"qué es {tema}", tema=termino) + b.responder(f"qué es {termino}", tema=termino)
    puntuadas = []
    for d in candidatas:
        f = _corta(d["frase"])
        if f and nueva(f):
            puntuadas.append((_puntos_definicion(f, raiz) + 0.3 * (d.get("prioridad", 1.0) > 1), f, d))
    puntuadas.sort(key=lambda x: -x[0])
    if not puntuadas or puntuadas[0][0] < 2:
        raise ErrorHabilidad(f"No encontré en tus libros una definición clara de «{tema}». Escríbelo tú: "
                             f"di «nuevo guion sobre {tema}».")
    _, definicion, d = puntuadas[0]
    usar(definicion, d)

    uso = []
    for d in b.responder(f"para qué sirve {tema}", tema=termino) + b.responder(f"cómo se usa {tema}", tema=termino):
        f = _corta(d["frase"], 26)
        if f and nueva(f) and raiz in plano(f).lower() and not re.search(r"(?i)\bversi[oó]n\b|distinto en", f):
            usar(f, d)
            uso.append(f)
        if len(uso) >= 2:
            break

    codigo = archivo = None
    for d in b.buscar(f"ejemplo de {termino} {tema}", limite=20):
        if raiz not in plano(d["texto"]).lower():
            continue
        codigo = _sin_comentarios_en_ingles(_codigo_de(d["texto"], raiz))
        if codigo:
            if d.get("titulo") and d["titulo"] not in fuentes:
                fuentes.append(d["titulo"])
            break
    lenguaje = next((l for l in _LENGUAJES if re.search(rf"(?<!\w){re.escape(l)}(?!\w)", plano(tema).lower())),
                    None) or next((l for l in _LENGUAJES for f in fuentes if l in plano(f).lower()), None)
    if codigo:
        archivo = {"python": "ejemplo.py", "git": "terminal", "javascript": "ejemplo.js", "php": "ejemplo.php",
                   "bash": "terminal", "sql": "consulta.sql"}.get(lenguaje, "ejemplo")
    plural = re.match(r"(?i)^(?:los|las|unos|unas)\s", tema) or plano(termino).lower().endswith("s")
    titulo = tema[:1].upper() + tema[1:]
    md = [f"# {titulo}" + (" en 30 segundos" if len(titulo) <= 18 else ""),
          f"> {(lenguaje or 'aprende').upper()}",
          f"¿Sabes qué {'son' if plural else 'es'} {tema}?", "Te lo explico en treinta segundos.", "",
          "## tarjeta ¿Qué es? | DEFINICIÓN" if not plural else "## tarjeta ¿Qué son? | DEFINICIÓN",
          _marcar(definicion, termino), ""]
    if codigo:
        md += [f"## código {archivo}", "```", codigo, "```", "Fíjate en este ejemplo."]
        if uso:
            md.append(_marcar(uso.pop(0), termino))
        md.append("")
    if uso:
        md += ["## tarjeta ¿Para qué sirve? | CLAVE", " ".join(_marcar(u, termino) for u in uso), ""]
    fuente = fuentes[0] if fuentes else "mis libros"
    md += [f"## final ¿Te sirvió? | Fuente: {fuente}"[:90], "Guárdalo para cuando lo necesites, y sígueme para más."]
    return "\n".join(md) + "\n", fuentes


# Siglas que la gente usa al hablar: «un video sobre POO», «PO en python».
_SIGLAS = {"po": "programación orientada a objetos", "poo": "programación orientada a objetos",
           "oop": "programación orientada a objetos", "ia": "inteligencia artificial", "ml": "machine learning",
           "bd": "bases de datos", "bbdd": "bases de datos", "so": "sistemas operativos", "js": "javascript",
           "ts": "typescript", "css": "css", "mvc": "modelo vista controlador", "orm": "orm (mapeo objeto-relacional)",
           "tdd": "desarrollo guiado por pruebas", "ci/cd": "integración y despliegue continuos",
           "dom": "dom (modelo de objetos del documento)", "cli": "línea de comandos"}


def sin_siglas(tema):
    return re.sub(r"(?i)(?<![\w/])(?:ci/cd|[a-z]{2,4})(?![\w/])",
                  lambda m: _SIGLAS.get(m.group(0).lower(), m.group(0)) if m.group(0).isupper() or
                  m.group(0).lower() in ("po", "poo", "oop", "bbdd", "tdd", "mvc") else m.group(0), tema)


def guion_investigando(ctx, tema):
    """Los libros no lo tienen: lo busco en internet, me lo guardo en la biblioteca (para la próxima vez) y hago el
    guion. Si aun así los libros no dan una definición clara, lo armo con lo que leí."""
    from ..internet import SinInternet, aprender
    w = getattr(ctx, "internet", None)
    if not w:
        raise ErrorHabilidad(f"No tengo «{tema}» en mis libros y esta ARIS no tiene internet para investigarlo.")
    termino = _CONTEXTO.sub("", tema).strip() or tema
    try:
        docs = w.documentar(termino) or (w.documentar(tema) if termino != tema else [])
    except SinInternet:
        raise ErrorHabilidad(f"No tengo «{tema}» en mis libros y ahora no tengo internet para investigarlo.") from None
    docs = [d for d in docs if not d.get("desambiguacion")]
    if not docs:
        raise ErrorHabilidad(f"Busqué «{tema}» en mis libros y en internet y no encontré nada claro. "
                             "¿Me lo dices de otra forma?")
    d = docs[0]
    if ctx.biblioteca:
        try:
            aprender(ctx.biblioteca, d)
            return guion_desde_libros(ctx, tema)
        except ErrorHabilidad:
            pass
        except Exception:
            log.exception("no pude aprenderme lo de internet")
    return guion_desde_documento(tema, termino, d)


def guion_desde_documento(tema, termino, d):
    from .. import refinar
    definicion, _ = refinar.mejores_frases(d["parrafos"], f"qué es {termino}", cuantas=1)
    uso, _ = refinar.mejores_frases(d["parrafos"], f"para qué sirve {termino}", cuantas=2)
    if not definicion:
        raise ErrorHabilidad(f"Leí sobre «{tema}» en internet pero no saqué una explicación clara.")
    if uso and clave(uso) == clave(definicion):
        uso = ""
    plural = plano(termino).lower().endswith("s")
    titulo = tema[:1].upper() + tema[1:]
    md = [f"# {titulo}", "> APRENDE", f"¿Sabes qué {'son' if plural else 'es'} {tema}?",
          "Te lo explico en treinta segundos.", "",
          "## tarjeta ¿Qué es? | DEFINICIÓN", _marcar(definicion, termino), ""]
    if uso:
        md += ["## tarjeta ¿Para qué sirve? | CLAVE", _marcar(uso, termino), ""]
    md += [f"## final ¿Te sirvió? | Fuente: {d['titulo']}"[:90], "Guárdalo para cuando lo necesites, y sígueme para más."]
    return "\n".join(md) + "\n", [d["titulo"]]


# --- habilidades ----------------------------------------------------------------------------------------

@habilidad("video_guion", "preparar el guion de un video con tus libros", "haz un video sobre las tuplas",
           requiere=True, accion=True)
def video_guion(ctx, tema):
    _shorts(ctx)
    tema = sin_siglas(tema)
    try:
        md, fuentes = guion_desde_libros(ctx, tema)
    except ErrorHabilidad:
        md, fuentes = guion_investigando(ctx, tema)     # no está en los libros: lo investigo en internet
    nombre = motor.slug(tema)
    ruta = os.path.join(_carpeta_guiones(ctx), f"{nombre}.md")
    n = 2
    while os.path.exists(ruta):         # nunca piso un guion que ya existe: guardo otra versión
        ruta = os.path.join(_carpeta_guiones(ctx), f"{nombre}-{n}.md")
        n += 1
    with open(ruta, "x", encoding="utf-8") as f:
        f.write(md)
    ctx.memoria.ajustar("video_actual", ruta)
    g = motor.leer_guion(md, _pronunciacion(ctx))
    palabras = sum(len(c["tts"].split()) for s in g["segments"] for c in s["chunks"])
    segundos = palabras / 2.6 + 0.35 * len(g["segments"]) + 1.2
    aviso = "" if 28 <= segundos <= 47 else f"\nOjo: calculo unos {segundos:.0f} s; edítalo para que quede entre 30 y 45."
    nota = ""
    if any(re.search(r"(?i)pro git|para todos", f) for f in fuentes):
        nota = ("\nCuidado: usa frases de un libro con licencia CC BY-NC-SA (no comercial). Si vas a monetizar "
                "el video, cambia esas frases por las tuyas.")
    texto = (f"Guion listo en {ruta} (unos {segundos:.0f} s):\n\n{md}\nDi «haz el video» para grabarlo con tu voz "
             f"(«hazlo con tu voz» usa la mía y es mucho más rápido), o «edita el guion» para cambiarlo.{aviso}{nota}")
    return Respuesta(texto, voz=f"Tengo el guion del video sobre {tema}, de unos {segundos:.0f} segundos. "
                                "Te lo dejo en pantalla. Di haz el video para grabarlo.")


_PLANTILLA = """# {titulo}
> TEMA
¿Una pregunta que enganche en los primeros segundos?

## código ejemplo.py | ANTES
```
print("hola")
```
Lo que dices mientras se ve el código. Una idea por frase.

## consola localhost:3000 | Resultado
$ python ejemplo.py
✓ hola
Lo que se ve al ejecutarlo.

## final Lo que debe recordar | Sígueme para más
Guárdalo, y sígueme para más.

<!-- Escenas: «## código archivo | ETIQUETA», «## consola url | título», «## tarjeta Título | ETIQUETA»,
     «## final Título | subtítulo». *palabra* = resaltada. «dicho || subtítulo» = pronunciar distinto.
     Arriba del título puedes poner: color: #38bdf8 / color2: #818cf8 / musica: short5 / etiqueta: DEV TIPS · 07
     y para la descripción que acompaña al video: hashtags: #git #dev / descripcion: … / fuente: … -->
"""


@habilidad("video_nuevo", "empezar un guion de video escrito por ti", "nuevo guion de video sobre docker")
def video_nuevo(ctx, nombre=None):
    nombre = (nombre or "mi video").strip()
    ruta = os.path.join(_carpeta_guiones(ctx), f"{motor.slug(nombre)}.md")
    if not os.path.isfile(ruta):
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(_PLANTILLA.format(titulo=nombre[:1].upper() + nombre[1:]))
    ctx.memoria.ajustar("video_actual", ruta)
    editor = abrir_en_editor(ctx, ruta)
    return f"Te abrí el guion en {editor}: {ruta}. Cuando lo tengas, di «haz el video»."


@habilidad("video_editar", "abrir el guion de un video", "edita el guion")
def video_editar(ctx, nombre=None):
    ruta = _guion(ctx, nombre)
    ctx.memoria.ajustar("video_actual", ruta)
    editor = abrir_en_editor(ctx, ruta)
    return f"Abrí {os.path.basename(ruta)} en {editor}."


@habilidad("video_hacer", "grabar y montar un video", "haz el video", nivel=AMARILLO)
def video_hacer(ctx, nombre=None, voz=None):
    global _trabajo
    if ocupado():
        raise ErrorHabilidad(f"Ya estoy con el video «{_trabajo.nombre}»: {_trabajo.estado()}. "
                             "Di «cancela el video» si quieres otro.")
    shorts = _shorts(ctx)
    falta = motor.herramientas_listas(shorts)
    if falta:
        raise ErrorHabilidad("Para hacer videos me falta: " + ", ".join(falta) + ".")
    m = re.fullmatch(r"(?:short ?)?(\d+)", plano(nombre or "").strip().lower())
    if m and not os.path.isfile(os.path.join(_carpeta_guiones(ctx), f"{m.group(1)}.md")):
        return _renderizar_existente(ctx, shorts, int(m.group(1)))
    ruta = _guion(ctx, nombre)
    with open(ruta, encoding="utf-8") as f:
        try:
            g = motor.leer_guion(f.read(), _pronunciacion(ctx))
        except motor.ErrorGuion as e:
            raise ErrorHabilidad(f"El guion tiene un problema: {e}") from None
    modo = "aris" if voz and re.search(r"(?i)tu voz|la tuya|rapid|aris", plano(voz)) else "tuya"
    nombre = os.path.basename(ruta)[:-3]
    ctx.memoria.ajustar("video_actual", ruta)
    _trabajo = motor.Trabajo(shorts, nombre, ruta, modo, al_avisar=lambda t: _avisar(ctx, t),
                             extra_pronunciacion=_pronunciacion(ctx))
    _trabajo.al_terminar = _al_terminar(ctx)
    _trabajo.empezar()
    n = len(g["segments"])
    tiempo = f"unos {3 + 4 * n} minutos" if modo == "tuya" else "unos 5 minutos"
    return (f"Empiezo el video «{nombre}» ({n} escenas) con {'tu voz clonada' if modo == 'tuya' else 'mi voz'}. "
            f"Tardo {tiempo}; puedes seguir usándome y te aviso al terminar.")


def _renderizar_existente(ctx, shorts, n):
    global _trabajo
    comp = f"Short{n}"
    if not os.path.isfile(os.path.join(shorts, "src", "shorts", f"short{n}.ts")):
        raise ErrorHabilidad(f"No existe el short {n} en SHORTS.")

    class Existente(motor.Trabajo):
        def _hacer(self):
            self.paso = "montando el video"
            salida = self._r("out", f"short{n}.mp4")
            self._ejecutar(["npx", "remotion", "render", "src/index.ts", comp, salida, "--log=error"], "render")
            self.salida = salida
            g = motor.guion_existente(shorts, n)
            titulo = motor.titulo_de(g)
            self.entregado = motor.entregar(salida, titulo, motor.descripcion(titulo, g))
            self.al_avisar(f"Listo el short {n}, «{titulo}»: {self.entregado[0]}, con su descripción en "
                           f"{os.path.basename(self.entregado[1])}. Di «abre el video» para verlo.")

    _trabajo = Existente(shorts, f"short{n}", None, al_avisar=lambda t: _avisar(ctx, t))
    _trabajo.al_terminar = _al_terminar(ctx)
    _trabajo.empezar()
    return f"Monto el short {n} con la voz que ya tenía grabada. Te aviso al terminar."


def _al_terminar(ctx):
    cerrar = seguir_en_fondo(ctx)
    return lambda t: cerrar("cancelada" if t._cancelado else "fallida" if t.error else "hecha", t.error)


def _avisar(ctx, texto):
    if _trabajo and _trabajo.salida:
        ctx.ultimos_resultados = [_trabajo.salida]
    ctx.emitir("aviso", {"texto": texto, "habilidad": "video_hacer"})


@habilidad("video_estado", "decir cómo va el video", "cómo va el video")
def video_estado(ctx):
    if not _trabajo:
        return "No estoy haciendo ningún video."
    if not _trabajo.hecho:
        return f"Video «{_trabajo.nombre}»: {_trabajo.estado()}."
    if _trabajo.error:
        return f"El último video («{_trabajo.nombre}») falló: {_trabajo.error}."
    return f"El último video ya está listo: {_trabajo.salida}."


@habilidad("video_cancelar", "cancelar el video en marcha", "cancela el video")
def video_cancelar(ctx):
    if not ocupado():
        return "No hay ningún video en marcha."
    _trabajo.cancelar()
    return f"Cancelado el video «{_trabajo.nombre}». Lo que ya grabé de la voz se aprovecha la próxima vez."


@habilidad("video_lista", "listar tus videos y guiones", "qué videos tengo")
def video_lista(ctx):
    shorts = _shorts(ctx)
    guiones = sorted(f[:-3] for f in os.listdir(_carpeta_guiones(ctx)) if f.endswith(".md"))
    out = os.path.join(shorts, "out")
    mp4 = sorted(f for f in os.listdir(out) if f.endswith(".mp4")) if os.path.isdir(out) else []
    ctx.ultimos_resultados = [os.path.join(out, f) for f in mp4]
    partes = []
    if mp4:
        partes.append("Videos hechos:\n" + "\n".join(f"{i}. {f}" for i, f in enumerate(mp4, 1)))
    if guiones:
        partes.append("Guiones:\n" + "\n".join(f"- {g}" + (" (sin video)" if f"{g}.mp4" not in mp4 else "")
                                              for g in guiones))
    if not partes:
        return "Todavía no hay videos. Di «haz un video sobre…» o «nuevo guion»."
    return Respuesta("\n\n".join(partes) + ("\nDi «abre el 1» para ver uno." if mp4 else ""),
                     voz=f"Tienes {len(mp4)} videos y {len(guiones)} guiones. Te los dejo en pantalla.")


@habilidad("video_abrir", "abrir un video hecho", "abre el video", accion=True)
def video_abrir(ctx, nombre=None):
    out = os.path.join(_shorts(ctx), "out")
    if nombre:
        k = motor.slug(nombre)
        candidatos = sorted(f for f in os.listdir(out) if f.endswith(".mp4") and k in f) if os.path.isdir(out) else []
        if not candidatos:
            raise ErrorHabilidad(f"No tengo ningún video «{nombre}».")
        ruta = os.path.join(out, candidatos[0])
    elif _trabajo and getattr(_trabajo, "entregado", None) and os.path.isfile(_trabajo.entregado[0]):
        ruta = _trabajo.entregado[0]
    elif _trabajo and _trabajo.salida and os.path.isfile(_trabajo.salida):
        ruta = _trabajo.salida
    else:
        videos = sorted((os.path.join(out, f) for f in os.listdir(out) if f.endswith(".mp4")),
                        key=os.path.getmtime) if os.path.isdir(out) else []
        if not videos:
            raise ErrorHabilidad("Todavía no he hecho ningún video.")
        ruta = videos[-1]
    ctx.sistema.lanzar(["xdg-open", ruta])
    return f"Abriendo {os.path.basename(ruta)}."


@habilidad("pronunciar", "aprender cómo se pronuncia una palabra en los videos", "pronuncia docker como dóquer",
           requiere=True, accion=True)
def pronunciar(ctx, palabra, como):
    dic = _pronunciacion(ctx)
    dic[palabra.strip().lower()] = como.strip()
    ctx.memoria.ajustar("pronunciacion", json.dumps(dic, ensure_ascii=False))
    return f"Hecho: en los videos diré «{como.strip()}» cuando ponga «{palabra.strip()}»."


@habilidad("shorts_carpeta", "decirme dónde está el programa SHORTS", "mis shorts están en /home/yo/SHORTS",
           requiere=True, accion=True)
def shorts_carpeta(ctx, ruta):
    r = os.path.expanduser(ruta.strip())
    if not os.path.isfile(os.path.join(r, "remotion.config.ts")):
        raise ErrorHabilidad(f"En {r} no está el programa SHORTS (no veo remotion.config.ts).")
    ctx.memoria.ajustar("carpeta_shorts", r)
    return f"Entendido: hago los videos con {r}."
