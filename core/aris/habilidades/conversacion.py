"""Seguir la conversación: «¿y en PHP?», «¿por qué?», «dame un ejemplo», «repite», «otra vez»."""
import re

from . import ErrorHabilidad, Respuesta, habilidad

_PARTIR = re.compile(r"^(?P<sujeto>.+?)\s+(?:en|con|para|usando|desde)\s+(?P<contexto>.+)$", re.I)
_ARTICULO = re.compile(r"^(?:(?:el|la|los|las|un|una|unos|unas|lo)\s+)", re.I)
_CODIGO = re.compile(r"(?m)(^\s*(?:>>>|\$ |\.\.\. |def |class |import |for |if |print\(|git |\w+\s*=\s*\S)|[{};]\s*$)")


def _partir(tema):
    m = _PARTIR.match(tema or "")
    return (m["sujeto"], m["contexto"]) if m else (tema or "", None)


@habilidad("seguimiento", "seguir con el tema anterior", "¿y en PHP?")
def seguimiento(ctx, x, modo):
    from ..intenciones import interpretar
    x = re.sub(r"(?i)^y\s+", "", x).strip(" ,.")
    if modo != "pregunta":
        orden = interpretar(x)                     # «y abre firefox», «y la hora»
        if orden and orden[0] != "seguimiento":
            return ctx.ejecutar(*orden)
    intencion, tema = getattr(ctx, "ultima_intencion", None), getattr(ctx, "tema_actual", None)
    if not tema:
        if modo == "pregunta":
            raise ErrorHabilidad("¿Sobre qué? Pregúntame algo primero, por ejemplo «qué es una lista».")
        return ctx.ejecutar("definir", {"tema": _ARTICULO.sub("", x)})
    x_limpio = _ARTICULO.sub("", x)
    if intencion == "plantilla_codigo":             # «hazme un bucle for en php» -> «¿y en python?», «¿y un while?»
        if modo == "contexto":
            return ctx.ejecutar("plantilla_codigo", {"que": tema, "lenguajes": x_limpio})
        from .plantillas import _lenguajes, _que
        if _lenguajes(x_limpio) and not _que(x_limpio):
            return ctx.ejecutar("plantilla_codigo", {"que": tema, "lenguajes": x_limpio})
        if _que(x_limpio):
            return ctx.ejecutar("plantilla_codigo", {"que": x_limpio})
    sujeto, contexto = _partir(tema)
    if modo == "contexto":                          # «qué es una lista en python» -> «¿y en PHP?»
        nuevo = f"{sujeto} en {x_limpio}"
    elif modo == "sujeto":                          # -> «¿y las tuplas?»
        nuevo = f"{x_limpio} en {contexto}" if contexto else x_limpio
    else:                                           # -> «¿por qué?», «¿para qué sirve?»
        return ctx.ejecutar("libros_buscar", {"pregunta": f"{x} {tema}"})
    if intencion in ("libros_tema", "examen"):
        return ctx.ejecutar(intencion, {"tema": x_limpio if modo == "sujeto" else nuevo})
    if intencion == "libros_buscar" and modo == "contexto":
        pregunta = re.sub(r"\s+(?:en|con|para|usando|desde)\s+\S+(?:\s+\S+)?$", "", tema)
        return ctx.ejecutar("libros_buscar", {"pregunta": f"{pregunta} en {x_limpio}"})
    return ctx.ejecutar("definir", {"tema": nuevo})


@habilidad("ejemplo", "darte un ejemplo de lo que hablamos", "dame un ejemplo")
def ejemplo(ctx, tema=None, tema2=None):
    from .libros import _leer_fragmento, bib
    explicito = tema or tema2
    if explicito and explicito.strip().lower() in ("eso", "esto", "lo mismo", "eso mismo", "lo anterior", "ello"):
        explicito = None                    # «dame un ejemplo de eso»: de lo que hablábamos
    tema = explicito or getattr(ctx, "tema_actual", None)
    if not tema:
        raise ErrorHabilidad("¿Ejemplo de qué? Dime, por ejemplo, «dame un ejemplo de listas en python».")
    b = bib(ctx)
    pasajes = b.buscar(f"ejemplo de {tema}", limite=15)
    con_codigo = [d for d in pasajes if len(_CODIGO.findall(d["texto"])) >= 2]
    if not (con_codigo or pasajes):
        raise ErrorHabilidad(f"No encontré ejemplos de «{tema}» en tus libros.")
    d = (con_codigo or pasajes)[0]
    if explicito:
        ctx.tema_actual, ctx.ultima_intencion = explicito, "definir"
    ctx.lectura = {"resultados": [dict(x, frase=x["texto"][:200], extra=None) for x in (con_codigo or pasajes)],
                   "i": 0}
    ctx.modo = "libros"
    r = _leer_fragmento(ctx, d, intro=f"Un ejemplo de «{tema}». ")
    return Respuesta(str(r), voz=f"Te dejo en pantalla un ejemplo de {tema}, de {d['titulo']}.")


@habilidad("repetir", "repetirte lo último que dije", "repite")
def repetir(ctx):
    r = getattr(ctx, "ultima_respuesta", None)
    if not r:
        raise ErrorHabilidad("Todavía no te he dicho nada.")
    return r


@habilidad("rehacer", "repetir la última orden", "otra vez")
def rehacer(ctx):
    orden = getattr(ctx, "ultima_orden", None)
    if not orden:                                   # tras reiniciar: la última que quedó registrada
        from .basicas import REPETIBLES
        orden = ctx.memoria.ultima_accion(REPETIBLES)
    if not orden:
        raise ErrorHabilidad("No hay ninguna orden que repetir.")
    return ctx.ejecutar(*orden)
