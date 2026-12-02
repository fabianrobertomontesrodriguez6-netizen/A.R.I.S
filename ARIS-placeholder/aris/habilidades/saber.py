"""Saber general (Wikipedia sin conexión) y repaso de dudas."""
import re
import time
from datetime import date

from ..biblioteca import _FIN_FRASE
from . import ErrorHabilidad, Respuesta, habilidad

_QUITAR = re.compile(r"^(?:que es|que son|quien (?:es|fue|era)|quienes (?:son|fueron|eran)|que significa|"
                     r"definicion de|hablame (?:de|sobre)|explicame|busca|informacion (?:de|sobre))\s+", re.I)
_ART = re.compile(r"^(?:(?:el|la|los|las|un|una|unos|unas)\s+)", re.I)


def responder_wiki(ctx, tema, intro=None):
    w = getattr(ctx, "wikipedia", None)
    if not w:
        raise ErrorHabilidad("No tengo la Wikipedia instalada.")
    tema = _ART.sub("", _QUITAR.sub("", tema.strip(" ?¿.,")))
    art = w.articulo(tema)
    if not art:
        raise ErrorHabilidad(f"No encontré «{tema}» en la Wikipedia.")
    art["items"] = [i for i in art["items"] if not i.startswith("Wikipedia:")]
    if art["desambiguacion"] and art["items"]:
        opciones = [re.split(r"[,:(]", i)[0].strip() for i in art["items"][:8]]
        return Respuesta(f"«{art['titulo']}» puede ser varias cosas:\n" +
                         "\n".join(f"- {i}" for i in art["items"][:8]) + "\nDímelo más concreto.",
                         voz=f"{art['titulo']} puede ser varias cosas, por ejemplo: {', '.join(opciones[:3])}.")
    frases, palabras = [], 0
    for p in art["parrafos"][:2]:
        for f in _FIN_FRASE.split(p):
            if palabras > 70 or len(frases) >= 3:
                break
            frases.append(f)
            palabras += len(f.split())
    resumen = " ".join(frases)
    ctx.pasaje = {"wiki": True, "titulo": art["titulo"], "texto": "\n\n".join(art["parrafos"])}
    ctx.lectura, ctx.modo = None, None
    ctx.ultima_intencion, ctx.tema_actual = "wikipedia", art["titulo"]
    version = f" (copia sin conexión de {w.version})" if w.version else ""
    pantalla = ([intro] if intro else []) + [resumen, "", f"Fuente: Wikipedia, «{art['titulo']}»{version}.",
                                              "Di «léelo» para leer todo lo que tengo del artículo."]
    return Respuesta("\n".join(pantalla), voz=(intro + " " if intro else "") + resumen)


@habilidad("wikipedia", "buscar en la Wikipedia sin conexión", "quién fue Cervantes")
def wikipedia(ctx, tema):
    return responder_wiki(ctx, tema)


def leer_wiki(ctx):
    p = ctx.pasaje
    texto = p["texto"]
    corto = texto if len(texto) < 4000 else texto[:4000].rsplit(" ", 1)[0] + "…"
    return Respuesta(f"«{p['titulo']}» (Wikipedia)\n\n{corto}", voz=corto[:1500])


# --- dudas -------------------------------------------------------------------------------

@habilidad("dudas", "repasar las frases que no te entendí", "repasemos tus dudas")
def dudas(ctx):
    m = ctx.memoria
    lista = m.dudas("lista")
    if not lista and m.dudas("nueva"):
        from ..noche import preparar_dudas
        preparar_dudas(ctx)
        lista = m.dudas("lista")
    if not lista:
        ctx.modo, ctx.duda_actual = None, None
        return "No tengo dudas pendientes: últimamente te he entendido todo."
    d = lista[0]
    ctx.modo, ctx.duda_actual = "dudas", d
    ctx.no_entendida, ctx.no_entendida_ts = d["frase"], time.monotonic()
    veces = f" ({d['veces']} veces)" if d["veces"] > 1 else ""
    quedan = f" Quedan {len(lista) - 1} más." if len(lista) > 1 else ""
    if d["sugerencia"]:
        ctx.propuesta = {"frase": d["frase"], "comando": d["sugerencia"]["comando"], "duda": d["id"]}
        return (f"Me dijiste «{d['frase']}»{veces} y no lo entendí. ¿Significa «{d['sugerencia']['comando']}»? "
                f"Di «sí», «no», o «eso significa …» con lo que querías.{quedan}")
    ctx.propuesta = None
    return (f"Me dijiste «{d['frase']}»{veces} y no lo entendí. ¿Qué querías? Dímelo con «eso significa …», "
            f"o di «no» para descartarla.{quedan}")


def siguiente_duda(ctx, previo, estado=None):
    """Cierra la duda actual y pasa a la siguiente."""
    d = getattr(ctx, "duda_actual", None)
    if d and estado:
        ctx.memoria.duda_cambiar(d["id"], estado)
    ctx.duda_actual = None
    resto = dudas(ctx)
    if resto.startswith("No tengo dudas"):
        ctx.modo = None
        return f"{previo} Ya no me quedan dudas. ¡Gracias!"
    return f"{previo}\n\n{resto}"


def aviso_de_dudas(ctx):
    """Para el saludo: una vez al día, si anoche preparé dudas."""
    hoy = date.today().isoformat()
    n = len(ctx.memoria.dudas("lista"))
    if not n or ctx.memoria.ajuste("dudas_avisadas") == hoy:
        return ""
    ctx.memoria.ajustar("dudas_avisadas", hoy)
    return (f" Por cierto: repasé {n} {'frase tuya' if n == 1 else 'frases tuyas'} que no entendí. "
            "Di «repasemos tus dudas» cuando quieras.")
