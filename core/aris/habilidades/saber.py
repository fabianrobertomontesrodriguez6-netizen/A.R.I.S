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
    try:
        return responder_wiki(ctx, tema)
    except ErrorHabilidad as e:
        r = documentarse_auto(ctx, tema, intro="No lo tenía; lo busqué en internet:")
        if r:
            return r
        ctx.sin_saber = tema
        raise ErrorHabilidad(str(e) + _ofrecer(ctx)) from None


def _ofrecer(ctx):
    pend = [t for t in ctx.memoria.tareas_sin_terminar() if t["habilidad"] == "documentarse"]
    if pend and getattr(ctx, "internet", None):
        return " Ahora no tengo internet: lo apunté y me documento en cuanto vuelva."
    return ""


def leer_wiki(ctx):
    p = ctx.pasaje
    texto = p["texto"]
    corto = texto if len(texto) < 4000 else texto[:4000].rsplit(" ", 1)[0] + "…"
    return Respuesta(f"«{p['titulo']}» ({p.get('fuente', 'Wikipedia')})\n\n{corto}", voz=corto[:1500])


# --- documentarse en internet -------------------------------------------------------------

def _resumen(parrafos, maximo=70):
    frases, palabras = [], 0
    for p in parrafos[:2]:
        for f in _FIN_FRASE.split(p):
            if palabras > maximo or len(frases) >= 3:
                break
            frases.append(f)
            palabras += len(f.split())
    return " ".join(frases)


def documentarse_auto(ctx, tema, intro=None):
    """Para «qué es…» / «quién fue…» cuando no lo sé: lo busco en internet. None si no hay internet, no hay
    nada claro o esta ARIS no usa internet (las pruebas). Sin conexión, lo apunto para más tarde."""
    if not getattr(ctx, "internet", None):
        return None
    try:
        return documentarse(ctx, tema, intro=intro)
    except ErrorHabilidad:
        return None


@habilidad("documentarse", "buscar en internet lo que no sé y aprendérmelo", "documéntate sobre los agujeros negros")
def documentarse(ctx, tema=None, intro=None):
    from ..internet import SinInternet, aprender, es_codigo
    w = getattr(ctx, "internet", None)
    if not w:
        raise ErrorHabilidad("Esta ARIS no tiene acceso a internet.")
    tema = (tema or getattr(ctx, "sin_saber", None) or ctx.tema_actual or "").strip()
    tema = _ART.sub("", _QUITAR.sub("", tema.strip(" ?¿.,")))
    if not tema:
        raise ErrorHabilidad("¿Sobre qué me documento?")
    from ..internet import ErrorWeb
    try:
        docs = w.documentar(tema)
    except ErrorWeb as e:
        raise ErrorHabilidad(f"Tengo internet, pero las fuentes no me respondieron bien ({e}). Prueba en un rato.") from None
    except SinInternet:
        tid = ctx.memoria.tarea_crear("documentarse", {"tema": tema}, f"documentarme sobre «{tema}»")
        ctx.memoria.tarea_cerrar(tid, "fallida", "sin internet: lo busco cuando vuelva la conexión")
        raise ErrorHabilidad(f"Ahora no tengo internet. Lo apunto y me documento sobre «{tema}» en cuanto "
                             "vuelva la conexión; te aviso.") from None
    if not docs:
        ctx.sin_saber = tema
        raise ErrorHabilidad(f"Busqué «{tema}» en internet (documentación, Stack Overflow, Wikipedia) y no encontré "
                             "nada que hable de eso.")
    d = docs[0]
    if d["desambiguacion"]:
        opciones = d["opciones"] or []
        return Respuesta(f"«{d['titulo']}» puede ser varias cosas" + (":\n" + "\n".join(f"- {o}" for o in opciones)
                         if opciones else ".") + "\nDímelo más concreto.",
                         voz=f"{d['titulo']} puede ser varias cosas. Dímelo más concreto.")
    from .. import refinar
    resumen, _ = refinar.mejores_frases(d["parrafos"], tema)
    resumen = resumen or _resumen(d["parrafos"]) or d["texto"][:400]
    ctx.pasaje = {"wiki": True, "titulo": d["titulo"], "texto": d["texto"], "fuente": d["fuente"]}
    ctx.lectura, ctx.modo, ctx.sin_saber = None, None, None
    ctx.ultima_intencion, ctx.tema_actual = "wikipedia", d["titulo"]
    # Después de responder: guardarlo en la biblioteca y leerlo, para saberlo sin internet la próxima vez.
    guardo = ""
    if ctx.biblioteca:
        import threading
        tid = ctx.memoria.tarea_crear("documentarse", {"tema": tema}, f"aprenderme «{d['titulo']}» de internet")

        def trabajar():
            try:
                hechos = []
                for x in docs:
                    if x["desambiguacion"]:
                        continue
                    # Antes de guardarlo, que la IA lo repase: si dice que no responde, no se guarda.
                    # Lo que repasa es lo que respondería con ese documento: las frases elegidas para la pregunta.
                    elegidas = resumen if x is d else refinar.mejores_frases(x["parrafos"], tema)[0]
                    vale, motivo = refinar.repasar_con_ia(tema, elegidas or "\n\n".join(x["parrafos"][:4]) or x["texto"])
                    if vale is False:
                        refinar.anotar(tema, f"{x['fuente']} «{x['titulo']}»", "la IA al repasarlo: " + (motivo or "no responde"))
                        continue
                    hechos.append(aprender(ctx.biblioteca, x))
                if not hechos:
                    ctx.memoria.tarea_cerrar(tid, "fallida", "no lo guardé: al repasarlo no respondía a la pregunta")
                    return
                ctx.memoria.tarea_cerrar(tid, "hecha", "aprendido: " + ", ".join(f"{t} ({n} pasajes)" for t, n in hechos))
            except Exception as e:
                ctx.memoria.tarea_cerrar(tid, "fallida", str(e)[:300])
        threading.Thread(target=trabajar, daemon=True).start()
        guardo = "Me lo guardo en mi biblioteca: la próxima vez lo sabré sin internet."
    pantalla = ([intro] if intro else []) + [resumen]
    if d["codigo"] and es_codigo(tema):
        lineas = d["codigo"].splitlines()
        pantalla += ["", "```", *lineas[:15], *(["…"] if len(lineas) > 15 else []), "```"]
    pantalla += ["", f"Fuente: {d['fuente']}, «{d['titulo']}»" + (f" ({d['url']})" if d["url"] else "") + "."]
    if len(docs) > 1:
        pantalla.append(f"También miré: {docs[1]['fuente']}, «{docs[1]['titulo']}».")
    pantalla += [guardo, "Di «léelo» para leer más."]
    return Respuesta("\n".join(p for p in pantalla if p is not None),
                     voz=(intro + " " if intro else "") + resumen)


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
