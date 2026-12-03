"""Mis tareas sin terminar: lo que se cortó (se cerró ARIS, se fue la luz), lo que falló y lo que se quedó a
medias porque te pregunté un dato y no llegó. Las apunto en mi memoria (tabla `tareas`) para que decidas:
«qué quedó pendiente», «retoma la tarea 2», «descarta la 1», «olvida todas las tareas»."""
import os
import re

from ..correo import hace
from ..intenciones import ORDINALES
from ..texto import a_numero, plano
from . import REGISTRO, ErrorHabilidad, Respuesta, habilidad

_COMO = {"en_curso": "en marcha ahora", "fallida": "falló", "interrumpida": "se cortó (ARIS se cerró)",
         "a_medias": "a medias: te pregunté «{pregunta}» y no me respondiste"}


def sin_terminar(ctx):
    """Las tareas que puedes retomar o descartar. Lo «en curso» de otra ARIS que ya no existe no sale aquí:
    se marca como interrumpido al arrancar."""
    actual = getattr(ctx, "tarea_actual", None)          # la que estoy haciendo ahora mismo no cuenta
    return [t for t in ctx.memoria.tareas_sin_terminar() if t["id"] != actual]


def _linea(i, t):
    from ..nucleo import _PREGUNTAS
    como = _COMO.get(t["estado"], t["estado"]).format(pregunta=_PREGUNTAS.get(t["habilidad"], "un dato"))
    # El detalle es un diagnóstico, no una orden: sin «órdenes citadas» (el filtro de sugerencias borraba la línea
    # entera y salía «1.» vacío) y corto (los errores de la API traían párrafos y datos de la cuenta).
    d = re.sub(r"\s*«[^»]*»", "", str(t.get("detalle") or "")).split("\n")[0].strip()
    d = re.sub(r"[:,]?\s+(?:con|usa|di|prueba|dime)\s*([.]?)$", r"\1", d)     # «revísala con.» → «revísala.»
    d = re.sub(r"\s*\((?:Request|Error|HTTP)[^)]*\)?.*$", "", d)
    d = d if len(d) <= 110 else d[:109] + "…"
    detalle = f" — {d}" if d and t["estado"] == "fallida" else ""
    return f"{i}. {t['descripcion']} ({hace(t['inicio'])}): {como}{detalle}"


def resumen(ctx):
    """Para «qué quedó pendiente»: aprobaciones que esperan y tareas sin terminar."""
    ps, ts = ctx.memoria.pendientes(), sin_terminar(ctx)
    if not ps and not ts:
        return "No hay nada pendiente: ni aprobaciones ni tareas sin terminar."
    partes, voz = [], []
    if ts:
        partes.append("Tareas sin terminar:\n" + "\n".join(_linea(i, t) for i, t in enumerate(ts, 1)))
        partes.append("Di «retoma la tarea 1» para seguir con una, o «descarta la tarea 1» (o «descarta todas las "
                      "tareas») si ya no te interesa.")
        voz.append(f"Tienes {len(ts)} tarea{'s' if len(ts) > 1 else ''} sin terminar; la "
                   f"{'primera' if len(ts) > 1 else 'única'} es {ts[0]['descripcion']}")
    if ps:
        partes.insert(0, "Esperando tu aprobación:\n" + "\n".join(
            f"- {p['id']}: {p['descripcion'].splitlines()[0].rstrip(' :')}" for p in ps))
        voz.insert(0, f"{len(ps)} cosa{'s' if len(ps) > 1 else ''} espera{'n' if len(ps) > 1 else ''} tu aprobación")
    return Respuesta("\n\n".join(partes), voz=". ".join(voz) + ". Te lo dejo en pantalla.")


def aviso_saludo(ctx):
    """« Quedaron 2 tareas sin terminar…» (no cuenta lo que está en marcha ahora mismo)."""
    n = sum(1 for t in sin_terminar(ctx) if t["estado"] != "en_curso")
    if not n:
        return ""
    return (f" Quedó 1 tarea sin terminar" if n == 1 else f" Quedaron {n} tareas sin terminar") + \
        " (di «qué quedó pendiente»)."


def _elegir(ctx, n):
    ts = sin_terminar(ctx)
    if not ts:
        raise ErrorHabilidad("No tengo ninguna tarea sin terminar.")
    k = plano(n or "").lower().strip()
    k = re.sub(r"^(?:(?:la|el|de la|numero|tarea|opcion)\s+)+", "", k).strip()     # «la 11», «la tarea número 3»
    if not k or k in ("esa", "eso", "la", "lo"):
        if len(ts) == 1:
            return ts[0]
        # Te las enseño y me quedo esperando el número: «1» en tu siguiente frase es la respuesta (antes se perdía
        # y acababa buscando «1» en los libros).
        ctx.reintento = {"nombre": "tarea_retomar", "params": {}, "hueco": "n"}
        raise ErrorHabilidad("Tengo estas tareas sin terminar:\n" + "\n".join(_linea(i, t) for i, t in enumerate(ts, 1))
                             + "\n\n¿Cuál retomo? Dime el número (o «descarta todas las tareas» si ya no te sirven).")
    if k in ("ultima", "la ultima"):
        return ts[-1]
    try:
        i = ORDINALES.get(k) or a_numero(k)
    except ValueError:
        i = None
    if not i or not 1 <= i <= len(ts):
        ctx.reintento = {"nombre": "tarea_retomar", "params": {}, "hueco": "n"}    # tu siguiente número es la respuesta
        raise ErrorHabilidad(f"Elige una tarea del 1 al {len(ts)}.")
    return ts[i - 1]


@habilidad("tarea_retomar", "retomar una tarea que quedó sin terminar", "retoma la tarea 1")
def tarea_retomar(ctx, n=None):
    t = _elegir(ctx, n)
    if t["estado"] == "en_curso" and t.get("pid") == os.getpid():
        raise ErrorHabilidad(f"Esa sigue en marcha: {t['descripcion']}.")
    if t["habilidad"] not in REGISTRO:
        ctx.memoria.tarea_cerrar(t["id"], "descartada", "ya no sé hacer eso")
        raise ErrorHabilidad("Ya no sé hacer esa tarea, así que la descarto.")
    ctx.memoria.tarea_cerrar(t["id"], "retomada")
    if t["estado"] == "a_medias" and t.get("falta"):
        return ctx.preguntar_dato(t["habilidad"], t["falta"], t["params"])
    respuesta = ctx.ejecutar(t["habilidad"], t["params"])
    voz = getattr(respuesta, "voz", None)
    return Respuesta(f"Retomo: {t['descripcion']}.\n{respuesta}",
                     voz=f"Retomo {t['descripcion']}. {voz or respuesta}")


@habilidad("tarea_descartar", "descartar una tarea sin terminar", "descarta la tarea 1", accion=True)
def tarea_descartar(ctx, n=None):
    if plano(n or "").lower().strip() in ("todas", "todo"):
        ts = sin_terminar(ctx)
        if not ts:
            return "No tenía ninguna tarea sin terminar."
        for t in ts:
            ctx.memoria.tarea_cerrar(t["id"], "descartada")
        return f"Descartadas {len(ts)} tarea{'s' if len(ts) > 1 else ''}. No volveré a sacarlas."
    t = _elegir(ctx, n)
    ctx.memoria.tarea_cerrar(t["id"], "descartada")
    return f"Descartada: {t['descripcion']}."
