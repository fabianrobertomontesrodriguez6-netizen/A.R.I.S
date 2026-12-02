"""Conversación mínima, tiempo, memoria, pendientes y habilidades enseñadas."""
import re
import time
from datetime import datetime

from ..intenciones import interpretar
from ..texto import a_numero, cuando_legible, fecha_larga, limpiar, parse_cuando, plano
from . import REGISTRO, ErrorHabilidad, Respuesta, habilidad


@habilidad("saludo", "saludar", "hola")
def saludo(ctx):
    from .saber import aviso_de_dudas
    h = datetime.now().hour
    return ("Buenos días." if 5 <= h < 12 else "Buenas tardes." if h < 20 else "Buenas noches.") \
        + " ¿Qué necesitas?" + aviso_de_dudas(ctx)


_CHARLA = {
    "estado": ["Todo en orden por aquí. ¿En qué te ayudo?", "Funcionando al cien. ¿Qué hacemos?",
               "Bien, con los libros abiertos. ¿Qué necesitas?"],
    "gracias": ["De nada.", "Para eso estoy.", "Cuando quieras."],
    "quien": ["Soy A.R.I.S, tu asistente residente en esta máquina. Funciono sin internet y sin LLM: "
              "entiendo órdenes, recuerdo lo que me cuentas, leo tus libros y te ayudo a programar. "
              "Di «ayuda» para ver lo que sé hacer."],
    "adios": ["Hasta luego. Aquí sigo si me necesitas.", "Nos vemos."],
    "elogio": ["Gracias. Seguimos.", "Me alegra servirte."],
    "presente": ["Aquí estoy.", "Te escucho.", "Sí, dime."],
    "frustracion": ["Perdona. Dímelo de otra forma y, cuando lo entienda, di «sí» para que lo aprenda. "
                    "También puedes enseñarme: «si te digo X es que Y».",
                    "Lo siento. Repítemelo con otras palabras o dime «eso significa…» con la orden "
                    "que querías."],
}


@habilidad("charla", "charlar un poco", "cómo estás")
def charla(ctx, tipo):
    import random
    return random.choice(_CHARLA[tipo])


@habilidad("hora", "decir la hora", "qué hora es")
def hora(ctx):
    a = datetime.now()
    return f"Son las {a.hour}:{a.minute:02d}."


@habilidad("fecha", "decir la fecha", "qué día es hoy")
def fecha(ctx):
    return f"Hoy es {fecha_larga(datetime.now())}."


_GRUPOS = {   # tema: (palabras que lo delatan, habilidades)
    "programación": (r"program|codig|code|python|php|java|c\+\+|c#|csharp|html|css|sql|git|proyecto|"
                     r"desarroll|script|funcion|clase|error|bug|depur",
                     ["revisar_codigo", "ir_al_error", "carpeta_trabajo", "crear_proyecto", "abrir_proyecto",
                      "proyectos", "editor_ajuste", "libros_buscar", "definir", "ejemplo", "examen"]),
    "libros y estudio": (r"libro|estudi|leer|lectura|repas|aprend|examen|resum|biblioteca",
                         ["libros", "libros_buscar", "definir", "libros_tema", "resumir", "leer_libro",
                          "examen", "progreso", "libro_anadir"]),
    "archivos y programas": (r"archivo|carpeta|programa|aplicacion|app|abrir|cerrar|papelera|document",
                             ["abrir", "cerrar", "buscar", "papelera", "papelera_vaciar"]),
    "el equipo": (r"equipo|\bpc\b|ordenador|computadora|maquina|sistema|volumen|sonido|bateria|ram|disco",
                  ["estado", "volumen", "hora", "fecha"]),
    "memoria y recordatorios": (r"recorda|memoria|nota|apunt|alarma|avis|olvid|agenda",
                                ["recordar", "consultar", "recordatorio", "recordatorios", "historial"]),
    "enseñarme cosas nuevas": (r"ensen|entren|ordenes|comando|habilidad|hablar|entender",
                               ["ensenar", "corregir", "habilidades", "olvidar"]),
}
_LENGUAJES = {"php": "PHP", "javascript": "JavaScript", "java": "Java", "html": "HTML", "css": "CSS",
              "sql": "SQL", "c++": "C++", "c#": "C#", "csharp": "C#", "rust": "Rust", "bash": "Bash",
              "go": "Go", "kotlin": "Kotlin", "typescript": "TypeScript", "python": "Python", "git": "Git"}


def _ejemplos(nombres):
    return "\n".join(f"- {REGISTRO[n].descripcion}: «{REGISTRO[n].ejemplo}»" for n in nombres if n in REGISTRO)


@habilidad("ayuda", "explicar lo que sé hacer", "qué puedes hacer")
def ayuda(ctx, tema=None):
    t = plano(tema or "").lower()
    if re.search(r"\btodo\b|completo|lista", t):
        ocultas = ("saludo", "ayuda", "abrir_resultado", "rechazar", "corregir", "charla", "callar",
                   "confirmar", "negar", "examen_rendirse", "seguir_leyendo", "mas", "leer", "libro_prioridad")
        return "Esto es todo lo que sé hacer:\n" + _ejemplos(n for n in REGISTRO if n not in ocultas)
    grupo = next((g for g, (pista, _) in _GRUPOS.items() if t and re.search(pista, t)), None)
    if not grupo:
        return Respuesta(
            "Te ayudo con: " + ", ".join(_GRUPOS) + ". Pídeme «ayuda con programación» (o con el tema "
            "que sea) para ver ejemplos, o «ayuda con todo» para la lista completa.",
            voz="Te ayudo con " + ", ".join(_GRUPOS) + ". Pídeme ayuda con un tema para ver ejemplos.")
    texto = f"Con {grupo} puedo:\n" + _ejemplos(_GRUPOS[grupo][1])
    if grupo == "programación":
        lenguaje = next((v for k, v in _LENGUAJES.items() if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", t)), None)
        if lenguaje and ctx.biblioteca:
            tiene = any(lenguaje.lower() in plano(l["titulo"]).lower() for l in ctx.biblioteca.libros())
            if tiene:
                texto += f"\nTengo libros de {lenguaje}: pregúntame lo que necesites de él."
            else:
                texto += (f"\nOjo: aún no tengo libros de {lenguaje}. Copia un PDF o EPUB de {lenguaje} en "
                          f"{ctx.biblioteca.carpeta} y lo leo yo sola.")
        texto += ("\nReviso tu código con los analizadores de verdad (php -l, Python, gcc, node, dotnet) y te "
                  "explico los errores; la lógica del programa no la entiendo.")
    return texto


@habilidad("callar", "callarme", "cállate")
def callar(ctx):
    ctx.emitir("callar", {})
    return Respuesta("(me callo)", voz="")


@habilidad("confirmar", "confirmar lo que te propongo", "sí")
def confirmar(ctx):
    p = ctx.propuesta
    if not p:
        return "Vale."
    ctx.propuesta = None
    ctx.memoria.habilidad_guardar(p["frase"], [p["comando"]])
    ctx.memoria.duda_resuelta(p["frase"])
    ctx.reentrenar()
    texto = f"Aprendido: cuando digas «{p['frase']}» entenderé «{p['comando']}»."
    if p.get("duda"):
        from .saber import siguiente_duda
        return siguiente_duda(ctx, texto, "aprendida")
    return texto


@habilidad("negar", "decir que no a lo que te propongo", "no")
def negar(ctx):
    if getattr(ctx, "modo", None) == "dudas" and getattr(ctx, "duda_actual", None):
        ctx.propuesta = None
        from .saber import siguiente_duda
        return siguiente_duda(ctx, "Vale, la descarto.", "descartada")
    if ctx.propuesta:
        ctx.propuesta = None
        return "Vale, no lo aprendo."
    return "De acuerdo."


# --- memoria -----------------------------------------------------------------

@habilidad("recordar", "recordar un dato", "recuerda que el router está en el salón",
           requiere=True, accion=True)
def recordar(ctx, hecho):
    ctx.memoria.guardar_hecho(hecho)
    if getattr(ctx, "mapa", None):
        ctx.mapa.anadir_hechos(ctx.memoria.todos_los_hechos())
    return "Anotado."


@habilidad("consultar", "buscar en lo que me has contado", "qué sabes sobre el router",
           requiere=True)
def consultar(ctx, tema):
    hechos = ctx.memoria.buscar_hechos(tema)
    if not hechos:
        if ctx.biblioteca and ctx.biblioteca.libros():
            from .libros import definir
            return definir(ctx, tema)
        return f"No tengo nada anotado sobre {tema}."
    if len(hechos) == 1:
        return f"Me dijiste que {hechos[0]}."
    return "Esto es lo que tengo:\n" + "\n".join(f"- {h}" for h in hechos)


@habilidad("historial", "contar lo que he hecho hoy", "qué hiciste hoy")
def historial(ctx):
    inicio = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    acciones = ctx.memoria.acciones_desde(inicio)
    if not acciones:
        return "Hoy todavía no he hecho nada."
    return "Hoy he hecho esto:\n" + "\n".join(
        f"- {datetime.fromtimestamp(a['ts']):%H:%M} {a['resultado']}" for a in reversed(acciones))


# --- recordatorios -----------------------------------------------------------

@habilidad("recordatorio", "avisarte de algo a una hora", "recuérdame llamar a Ana en 10 minutos",
           requiere=True, accion=True)
def recordatorio(ctx, resto):
    r = parse_cuando(resto)
    if not r:
        raise ErrorHabilidad("¿Cuándo? Dime «en 10 minutos» o «a las 5 de la tarde».")
    cuando, que = r
    que = que or "lo que me pediste"
    ctx.memoria.recordatorio_crear(cuando.timestamp(), que)
    return f"Te aviso {cuando_legible(cuando)}: {que}."


@habilidad("recordatorios", "listar tus recordatorios", "qué recordatorios tengo")
def recordatorios(ctx):
    rs = ctx.memoria.recordatorios()
    if not rs:
        return "No tienes recordatorios."
    return "Tus recordatorios:\n" + "\n".join(
        f"- {cuando_legible(datetime.fromtimestamp(r['cuando']))}: {r['texto']}" for r in rs)


# --- pendientes --------------------------------------------------------------

@habilidad("pendientes", "listar lo que espera tu aprobación", "qué hay pendiente")
def pendientes(ctx):
    ps = ctx.memoria.pendientes()
    if not ps:
        return "No hay nada pendiente."
    return "Esperando tu aprobación:\n" + "\n".join(f"- {p['id']}: {p['descripcion']}" for p in ps)


def _numero(n):
    if n is None:
        return None
    try:
        return a_numero(n)
    except ValueError:
        raise ErrorHabilidad("No entendí el número del pendiente.") from None


@habilidad("aprobar", "aprobar un pendiente", "aprueba 3")
def aprobar(ctx, n=None):
    return ctx.resolver_pendiente(_numero(n), True)


@habilidad("rechazar", "rechazar un pendiente", "rechaza 3")
def rechazar(ctx, n=None):
    return ctx.resolver_pendiente(_numero(n), False)


# --- aprender ----------------------------------------------------------------

_SEPARADOR = re.compile(r"\s*(?:;|,? y luego |,? y despu[eé]s |,? luego |,? despu[eé]s )\s*", re.I)


def _validar_pasos(ctx, pasos):
    for p in pasos:
        if not (interpretar(p) or ctx.memoria.habilidad(p)):
            raise ErrorHabilidad(f"No sé hacer «{p}», así que no puedo aprender eso.")


@habilidad("ensenar", "aprender una orden nueva",
           "cuando diga modo trabajo haz abre firefox y luego abre la terminal",
           requiere=True, accion=True)
def ensenar(ctx, frase, pasos):
    lista = [p for p in (limpiar(x) for x in _SEPARADOR.split(pasos)) if p]
    if not lista:
        raise ErrorHabilidad("Dime qué pasos debo hacer.")
    _validar_pasos(ctx, lista)
    ctx.memoria.habilidad_guardar(frase, lista)
    ctx.reentrenar()
    return f"Aprendido: cuando digas «{frase}» haré {len(lista)} " \
           f"{'paso' if len(lista) == 1 else 'pasos'}."


@habilidad("corregir", "corregirme cuando no te entiendo", "eso significa qué hora es",
           requiere=True)
def corregir(ctx, comando):
    frase = ctx.no_entendida
    if not frase:
        raise ErrorHabilidad("No tengo ninguna frase sin entender que corregir.")
    comando = limpiar(comando)
    _validar_pasos(ctx, [comando])
    ctx.memoria.habilidad_guardar(frase, [comando])
    ctx.memoria.duda_resuelta(frase)
    ctx.no_entendida = None
    ctx.reentrenar()
    if getattr(ctx, "modo", None) == "dudas" and getattr(ctx, "duda_actual", None):
        from .saber import siguiente_duda
        ctx.propuesta = None
        return siguiente_duda(ctx, f"Entendido, «{frase}» significa «{comando}».", "aprendida")
    return f"Entendido, «{frase}» significa «{comando}». " + ctx.resolver(comando, 1)


@habilidad("habilidades", "listar lo que me has enseñado", "qué te he enseñado")
def habilidades(ctx):
    hs = ctx.memoria.habilidades()
    if not hs:
        return "Todavía no me has enseñado nada."
    return "Me has enseñado:\n" + "\n".join(
        f"- «{h['frase']}»: {' → '.join(h['pasos'])}" for h in hs)


@habilidad("olvidar", "olvidar una orden enseñada", "olvida modo trabajo", requiere=True,
           accion=True)
def olvidar(ctx, frase):
    if not ctx.memoria.habilidad_borrar(frase):
        raise ErrorHabilidad(f"No tenía ninguna habilidad llamada «{frase}».")
    ctx.reentrenar()
    return f"Olvidado: «{frase}»."
