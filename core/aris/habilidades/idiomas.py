"""Idiomas: español ⇄ inglés con el diccionario (sin internet). «Aprende inglés con el diccionario» (una vez),
«¿cómo se dice ventana en inglés?», «traduce though», «¿qué significa "stuff" en inglés?»."""
import re

from .. import diccionario
from ..texto import clave
from . import ErrorHabilidad, Respuesta, habilidad, seguir_en_fondo

_IDIOMA = {"ingles": "en", "espanol": "es", "castellano": "es"}
_NOMBRE = {"en": "inglés", "es": "español"}


def _dic():
    d = diccionario.compartido()
    if not d:
        raise ErrorHabilidad("Aún no me he aprendido el diccionario. Dime «aprende inglés con el diccionario» "
                             "(tardo un minuto, y luego traduzco sin internet).")
    return d


@habilidad("diccionario_aprender", "aprenderme el diccionario español-inglés", "aprende inglés con el diccionario")
def diccionario_aprender(ctx):
    d = diccionario.compartido()
    if d and d.al_dia():
        return f"Ya me sé el diccionario español-inglés: {d.parejas():,} parejas de palabras.".replace(",", ".")
    import threading
    cerrar = seguir_en_fondo(ctx)

    def trabajar():
        try:
            if diccionario._compartido:
                diccionario._compartido.cerrar()
            n = diccionario.construir()
            diccionario._compartido = None
            cerrar("hecha", f"{n} parejas")
            ctx.emitir("aviso", {"habilidad": "diccionario_aprender", "texto":
                                 f"Ya me sé el diccionario: {n:,} parejas de palabras entre español e inglés. "
                                 "Pregúntame «¿cómo se dice … en inglés?».".replace(",", ".")})
        except Exception as e:
            cerrar("fallida", e)
            ctx.emitir("aviso", {"habilidad": "diccionario_aprender", "texto": f"No pude aprender el diccionario: {e}"})
    threading.Thread(target=trabajar, daemon=True).start()
    return ("Me pongo a estudiar el diccionario español-inglés (FreeDict, de Wiktionary: unas 69.000 palabras en "
            "inglés). Tardo un minuto o dos; te aviso al terminar.")


def _linea(r, con_sentido=True):
    # El sentido (en inglés) explica qué acepción de la palabra INGLESA es; al traducir desde el español puede
    # confundir («perro → dog (morally reprehensible person)»), así que ahí solo va el tipo.
    extra = [x for x in (r["tipo"], r["sentido"] if con_sentido else None) if x]
    return f"{r['traduccion']}" + (f" ({'; '.join(extra)})" if extra else "")


@habilidad("traducir", "traducir palabras entre español e inglés", "cómo se dice ventana en inglés", requiere=True)
def traducir(ctx, texto, a=None):
    d = _dic()
    texto = re.sub(r"^[«\"'“]+|[»\"'”?¿.!]+$", "", texto.strip()).strip()
    texto = re.sub(r"(?i)^(?:la palabra|el verbo|la frase|la expresion|la expresión)\s+", "", texto)
    if not texto:
        raise ErrorHabilidad("¿Qué traduzco?")
    a = _IDIOMA.get(clave(a or ""))
    de = ("es" if a == "en" else "en") if a else (d.idioma_de(texto) or ("en" if re.search(r"[wkyh]|th|sh", clave(texto))
                                                                          and not re.search(r"[ñ]", texto) else "es"))
    hacia = "en" if de == "es" else "es"
    rs = d.buscar(texto, de)
    if not rs and a is None:                                   # quizá era del otro idioma
        de, hacia = hacia, de
        rs = d.buscar(texto, de)
    if rs:
        mejor = rs[0]
        sentido = de == "en"
        lineas = [f"«{texto}» en {_NOMBRE[hacia]}: {_linea(mejor, sentido)}"]
        if len(rs) > 1:
            lineas.append("También: " + "; ".join(_linea(r, sentido) for r in rs[1:6]))
        if de == "en" and mejor["forma"] == clave(texto):
            for base in d.formas_base(texto)[:1]:              # «running»: también del verbo «run»
                rb = d.buscar(base, "en")
                if rb:
                    lineas.append(f"Si viene de «{base}»: " + "; ".join(r["traduccion"] for r in rb[:4]))
        pron = mejor["pron"] if hacia == "en" else next((r["pron"] for r in rs if r["pron"]), None)
        if pron:
            lineas.append(f"Pronunciación (del inglés): {pron}")
        if mejor["forma"] != clave(texto):
            lineas.append(f"(Lo busqué como «{mejor['forma']}».)")
        lineas.append("Fuente: FreeDict / Wiktionary (CC BY-SA 4.0).")
        ctx.tema_actual = texto
        return Respuesta("\n".join(lineas), voz=f"{texto}, en {_NOMBRE[hacia]}, se dice {mejor['traduccion']}.")
    palabras = texto.split()
    if len(palabras) == 1:
        raise ErrorHabilidad(f"No tengo «{texto}» en el diccionario.")
    trozos, faltan = [], []
    for w in palabras:
        r = d.buscar(w, de)
        trozos.append(r[0]["traduccion"] if r else w)
        if not r:
            faltan.append(w)
    traduccion = " ".join(trozos)
    aviso = f" No encontré: {', '.join(faltan)}." if faltan else ""
    return Respuesta(f"Palabra a palabra al {_NOMBRE[hacia]} (puede no sonar natural; para frases enteras no "
                     f"tengo traductor): {traduccion}.{aviso}",
                     voz=f"Palabra a palabra: {traduccion}.")
