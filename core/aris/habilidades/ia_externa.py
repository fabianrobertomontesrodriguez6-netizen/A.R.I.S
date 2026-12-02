"""Aprender con una IA externa (Groq): entrenarse con sus frases y preguntarle lo que no sé. Ver aris/ia.py."""
import re
import threading

from . import ErrorHabilidad, Respuesta, habilidad, seguir_en_fondo


def _lista(ctx):
    from .. import ia
    if not ia.configurada():
        raise ErrorHabilidad("Aún no tengo clave de Groq. Créala gratis en console.groq.com y guárdala con "
                             "«./aris-consola groq» en mi carpeta.")
    return ia


@habilidad("entrenarse_ia", "entrenarme con frases nuevas que me escribe una IA (y quedármelas solo si mejoro)",
           "aprende de la ia")
def entrenarse_ia(ctx):
    ia = _lista(ctx)
    from .. import aprendizaje
    if aprendizaje._trabajando.locked():
        return "Ya estoy aprendiendo; espera a que termine y te aviso."
    cerrar = seguir_en_fondo(ctx)

    def avisar(r):
        if r.get("motivo"):
            texto = f"No pude aprender de la IA: {r['motivo']}"
        else:
            f, n = r["fijo"], r["nuevas"]
            texto = (f"Aprendí con {r['frases']} frases nuevas de la IA. " +
                     ("Me las quedo: " if r["aceptada"] else "No me las quedo, porque empeoraba: ") +
                     f"examen fijo {f[0]} → {f[1]} de {f[2]}, frases nuevas {n[0]} → {n[1]} de {n[2]}.")
        ctx.emitir("aviso", {"habilidad": "entrenarse_ia", "texto": texto})

    def trabajar():
        r = ia.probar(ctx, avisar)
        cerrar("hecha" if r and not r.get("motivo") else "fallida", (r or {}).get("motivo"))

    threading.Thread(target=trabajar, daemon=True, name="aprender-ia").start()
    return Respuesta("Le pido a la IA otras formas de decir cada orden y me examino antes y después. Tardo unos "
                     "minutos; te aviso con el resultado.")


@habilidad("preguntar_ia", "preguntarle a una IA lo que no sé y aprendérmelo", "pregúntale a la ia qué es docker compose",
           requiere=True)
def preguntar_ia(ctx, pregunta):
    ia = _lista(ctx)
    pregunta = pregunta.strip(" .,")
    try:
        d = ia.responder(pregunta)
    except ia.SinIA as e:
        raise ErrorHabilidad(str(e)) from None
    ctx.pasaje = {"wiki": True, "titulo": d["titulo"], "texto": d["texto"], "fuente": d["fuente"]}
    ctx.tema_actual, ctx.sin_saber = d["titulo"], None
    if ctx.biblioteca:
        from ..internet import aprender
        threading.Thread(target=aprender, args=(ctx.biblioteca, d), daemon=True, name="aprender-ia-respuesta").start()
    voz = re.sub(r"```.*?```", " (te dejo el código en pantalla) ", d["texto"], flags=re.S)
    return Respuesta(f"Según la IA ({d['licencia'].split(' (')[0].replace('respuesta generada por ', '')}):\n\n"
                     f"{d['texto']}\n\nMe lo guardo en mi biblioteca.", voz=voz[:600])
