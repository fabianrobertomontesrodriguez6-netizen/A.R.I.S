"""Conversación mínima, tiempo, memoria, pendientes y habilidades enseñadas."""
import json
import re
import time
from datetime import datetime, timedelta

from ..intenciones import interpretar
from ..texto import a_numero, cuando_legible, fecha_larga, limpiar, parse_cuando, plano
from . import REGISTRO, ErrorHabilidad, Respuesta, habilidad, seguir_en_fondo, variar


@habilidad("saludo", "saludar", "hola")
def saludo(ctx):
    from .persona import con_trato
    from .saber import aviso_de_dudas
    h = datetime.now().hour
    hola = "Buenos días." if 5 <= h < 12 else "Buenas tardes." if h < 20 else "Buenas noches."
    pregunta = variar(ctx, ["¿Qué necesitas?", "¿En qué te ayudo?", "¿Qué hacemos hoy?", "Dime."])
    from .correo import resumen_corto
    from .tareas import aviso_saludo
    return (con_trato(ctx, hola, siempre=True) + resumen_corto(ctx) + aviso_saludo(ctx) + " " + pregunta
            + aviso_de_dudas(ctx))


_CHARLA = {
    "estado": ["Todo en orden por aquí. ¿En qué te ayudo?", "Funcionando al cien. ¿Qué hacemos?",
               "Bien, con los libros abiertos. ¿Qué necesitas?",
               "Tranquila: sin errores en el registro y con memoria de sobra. ¿Y tú qué tal?"],
    "gracias": ["De nada.", "Para eso estoy.", "Cuando quieras.", "A ti.", "Un placer."],
    "quien": ["Soy A.R.I.S, tu asistente residente en esta máquina. Funciono sin internet y sin LLM: "
              "entiendo órdenes, recuerdo lo que me cuentas, leo tus libros y te ayudo a programar. "
              "Di «ayuda» para ver lo que sé hacer."],
    "adios": ["Hasta luego. Aquí sigo si me necesitas.", "Nos vemos.", "Hasta luego. Descansa.",
              "Chao. Aquí te espero."],
    "elogio": ["Gracias. Seguimos.", "Me alegra servirte.", "Gracias. Lo apunto como buena señal."],
    "presente": ["Aquí estoy.", "Te escucho.", "Sí, dime."],
    "risa": ["Me alegra que te haga gracia.", "Ja. ¿Seguimos?", "Bien, buen humor. ¿Qué hacemos?"],
    "animo": ["Ánimo. Si quieres, lo miramos juntos paso a paso: dime qué falla.",
              "Vaya. Cuéntame qué pasa y vemos qué puedo hacer.",
              "Lo siento. Si es el código, dime «revisa mi código» y busco el error."],
    "frustracion": ["Perdona. Dímelo de otra forma y, cuando lo entienda, di «sí» para que lo aprenda. "
                    "También puedes enseñarme: «si te digo X es que Y».",
                    "Lo siento. Repítemelo con otras palabras o dime «eso significa…» con la orden "
                    "que querías."],
}
_CON_TRATO = {"gracias", "adios", "elogio", "presente"}


@habilidad("charla", "charlar un poco", "cómo estás")
def charla(ctx, tipo):
    import random
    from .persona import con_trato
    frase = random.choice(_CHARLA[tipo]) if getattr(ctx, "variar", False) else _CHARLA[tipo][0]
    return con_trato(ctx, frase) if tipo in _CON_TRATO else frase


@habilidad("hora", "decir la hora", "qué hora es")
def hora(ctx):
    a = datetime.now()
    if ctx.memoria.ajuste("formato_hora") == "12":
        h = a.hour % 12 or 12
        parte = ("de la madrugada" if a.hour < 6 else "de la mañana" if a.hour < 12 else
                 "del mediodía" if a.hour < 13 else "de la tarde" if a.hour < 20 else "de la noche")
        return f"{'Es la' if h == 1 else 'Son las'} {h}:{a.minute:02d} {parte}."
    return f"Son las {a.hour}:{a.minute:02d}."


@habilidad("hora_formato", "decir la hora en formato de 12 o 24 horas", "en formato 12 horas", accion=True)
def hora_formato(ctx, f):
    doce = plano(f).lower() in ("12", "doce", "am", "pm", "am pm")
    ctx.memoria.ajustar("formato_hora", "12" if doce else "24")
    return ("Hecho, a partir de ahora te digo la hora en formato de 12 horas. " if doce else
            "Hecho, vuelvo al formato de 24 horas. ") + hora(ctx)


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


# Preguntas SOBRE una orden: digo cómo pedirla, sin hacerla.
_META = {"como_pedir", "ayuda", "charla", "saludo", "negar", "confirmar", "corregir", "ensenar", "mas", "repetir"}
_INFINITIVO = re.compile(r"^(?:que )?(?:me |te )?(?:ponerte|ponga[ns]?|pongas) a ")


_IRREGULARES = {"pongas": "pon", "digas": "di", "hagas": "haz", "vayas": "ve", "tengas": "ten", "salgas": "sal",
                "vengas": "ven", "seas": "se", "des": "da", "estes": "esta", "veas": "mira", "oigas": "oye"}


def _imperativo(o):
    """«me leas el correo» → «leeme el correo»: el subjuntivo con que se pregunta, en la orden que entiendo."""
    m = re.match(r"(?:que )?(?:(me|te|nos) )?(\w+)(.*)", o)
    if not m:
        return []
    pron, verbo, resto = m.groups()
    if verbo in _IRREGULARES:
        imp = _IRREGULARES[verbo]
    elif verbo.endswith(("ques", "gues", "ces")) and len(verbo) > 5:     # busques→busca, pagues→paga, empieces→empieza
        imp = {"ques": verbo[:-4] + "ca", "gues": verbo[:-4] + "ga", "ces": verbo[:-3] + "za"}[
            next(t for t in ("ques", "gues", "ces") if verbo.endswith(t))]
    elif verbo.endswith("es") and len(verbo) > 3:      # cierres→cierra, avises→avisa
        imp = verbo[:-2] + "a"
    elif verbo.endswith("as") and len(verbo) > 3:      # leas→lee, abras→abre, escribas→escribe
        imp = verbo[:-2] + "e"
    else:
        return []
    pruebas = [imp + resto]
    if pron:
        pruebas.insert(0, imp + pron + resto)
    return pruebas


def que_orden(ctx, orden):
    """Qué habilidad pide `orden` («ponerte a entrenar», «me leas el correo»), o None si no lo veo claro."""
    o = _INFINITIVO.sub("", limpiar(orden or "")).strip()
    if not o:
        return None
    infinitivo = ["ponte a " + o] if re.match(r"\w+(?:ar|er|ir)\b", plano(o).lower()) else []
    for prueba in (o, re.sub(r"^(?:me |te )", "", o), *_imperativo(plano(o).lower()), *infinitivo):
        i = interpretar(prueba)
        if i and i[0] in REGISTRO and i[0] not in _META:
            return i[0]
    clasificador = getattr(ctx, "clasificador", None)
    if clasificador is None:
        return None
    etq, sim = clasificador.clasificar(o)
    base = (etq or "").partition("/")[0]
    return base if base in REGISTRO and base not in _META and sim >= 0.5 else None


@habilidad("como_pedir", "explicarte cómo pedirme algo", "cómo te pongo a entrenar")
def como_pedir(ctx, orden=None):
    nombre = que_orden(ctx, orden)
    if not nombre:
        return ("No sé qué orden buscas. Di «ayuda con todo» y te enseño todas las órdenes que entiendo, "
                "con un ejemplo de cada una.")
    h = REGISTRO[nombre]
    return Respuesta(f"Para {h.descripcion}, dímelo así: «{h.ejemplo}». Ahora no lo hago: solo me preguntabas "
                     f"cómo pedírmelo.", voz=f"Para {h.descripcion}, dime: {h.ejemplo}.")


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
    _anotar_correccion(ctx, p["frase"], p["comando"], "confirmar")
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
    equivocada = getattr(ctx, "equivocada", None)
    if equivocada:
        ctx.equivocada = None
        return (f"Perdona, entendí mal «{equivocada}». ¿Qué querías? Dímelo con «eso significa …» y lo "
                "aprendo; si no, lo repasamos luego entre mis dudas.")
    return "De acuerdo."


# --- memoria -----------------------------------------------------------------

@habilidad("recordar", "recordar un dato", "recuerda que el router está en el salón",
           requiere=True, accion=True)
def recordar(ctx, hecho):
    ctx.memoria.guardar_hecho(hecho)
    if getattr(ctx, "mapa", None):
        ctx.mapa.anadir_hechos(ctx.memoria.todos_los_hechos())
    return variar(ctx, ["Anotado.", "Apuntado.", "Guardado en mi memoria.", "Hecho, lo recordaré."])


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


_DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
_VERBO = {"abri": "abrir", "abriste": "abrir", "cerre": "cerrar", "cerraste": "cerrar"}
# Lo que se puede repetir de otro día. Lo que abre cosas se repite todo junto («abre lo de ayer»).
REPETIBLES = ("abrir", "abrir_proyecto", "carpeta_trabajo", "cerrar", "volumen", "revisar_codigo")
_ABREN = ("abrir", "abrir_proyecto", "carpeta_trabajo")


def rango_de(cuando, ahora=None):
    """(desde, hasta, cómo decirlo) de «ayer», «esta mañana», «el lunes», «hace 3 días»…"""
    ahora = ahora or datetime.now()
    hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    k = plano(cuando or "hoy").lower().strip()
    dia = timedelta(days=1)
    if k == "hoy":
        return hoy, ahora + timedelta(seconds=1), "hoy"
    if k == "ayer":
        return hoy - dia, hoy, "ayer"
    if k in ("anteayer", "antes de ayer"):
        return hoy - 2 * dia, hoy - dia, "anteayer"
    if k == "anoche":
        return hoy - dia + timedelta(hours=20), hoy + timedelta(hours=5), "anoche"
    franjas = {"esta manana": (5, 12, "esta mañana"), "esta tarde": (12, 20, "esta tarde"),
               "esta noche": (20, 29, "esta noche")}
    if k in franjas:
        a, b, dicho = franjas[k]
        return hoy + timedelta(hours=a), hoy + timedelta(hours=b), dicho
    lunes = hoy - timedelta(days=hoy.weekday())
    if k == "esta semana":
        return lunes, ahora + timedelta(seconds=1), "esta semana"
    if k == "la semana pasada":
        return lunes - 7 * dia, lunes, "la semana pasada"
    m = re.match(r"(?:el )?(\w+)(?: pasado)?$", k)
    if m and m.group(1) in _DIAS:
        atras = (hoy.weekday() - _DIAS.index(m.group(1))) % 7 or 7
        d = hoy - atras * dia
        return d, d + dia, "el " + {"miercoles": "miércoles", "sabado": "sábado"}.get(m.group(1), m.group(1))
    m = re.match(r"hace (.+?) dias?$", k)
    if m:
        try:
            n = a_numero(m.group(1))
        except ValueError:
            n = None
        if n:
            return hoy - n * dia, hoy - (n - 1) * dia, f"hace {n} {'día' if n == 1 else 'días'}"
    raise ErrorHabilidad(f"No sé qué día es «{cuando}». Prueba con «ayer», «el lunes» o «hace 3 días».")


@habilidad("historial", "contar lo que he hecho un día", "qué hice ayer")
def historial(ctx, cuando=None, verbo=None):
    desde, hasta, dicho = rango_de(cuando)
    acciones = ctx.memoria.acciones_entre(desde.timestamp(), hasta.timestamp(), limite=200)
    filtro = _VERBO.get(plano(verbo or "").lower())
    if filtro:
        acciones = [a for a in acciones if a["habilidad"] == filtro]
    hoy = dicho == "hoy"
    if not acciones:
        if hoy:
            que = {"abrir": "no he abierto nada", "cerrar": "no he cerrado nada"}.get(filtro, "no he hecho nada")
            return f"Hoy todavía {que}."
        que = {"abrir": "no abrí nada", "cerrar": "no cerré nada"}.get(filtro, "no hice nada")
        return f"{dicho[:1].upper() + dicho[1:]} {que}."
    acciones = acciones[-20:]
    formato = "%H:%M" if hoy or dicho in ("ayer", "anteayer", "anoche") or dicho.startswith("esta ") \
        else "%d/%m %H:%M"
    cabecera = f"{(dicho[:1].upper() + dicho[1:])} he hecho esto" if hoy else f"{(dicho[:1].upper() + dicho[1:])} hice esto"
    texto = cabecera + ":\n" + "\n".join(
        f"- {datetime.fromtimestamp(a['ts']):{formato}} {a['resultado']}" for a in acciones)
    if not hoy and any(a["habilidad"] in REPETIBLES for a in acciones):
        texto += f"\nDi «haz lo mismo que {dicho}» para repetirlo."
    return Respuesta(texto, voz=f"{cabecera}: {len(acciones)} cosas. Te las dejo en pantalla.")


def _repetibles(ctx, cuando, verbo=None):
    desde, hasta, dicho = rango_de(cuando)
    filtro = _ABREN if verbo else REPETIBLES
    vistas, salida = set(), []
    for a in ctx.memoria.acciones_entre(desde.timestamp(), hasta.timestamp(), limite=500):
        firma = (a["habilidad"], json.dumps(a["params"], sort_keys=True, ensure_ascii=False))
        if a["habilidad"] in filtro and firma not in vistas:
            vistas.add(firma)
            salida.append(a)
    return salida, dicho


def _numero_de(n, maximo):
    t = plano(str(n)).lower()
    if re.search(r"\b(?:todo|todas|todos)\b", t):
        return "todo"
    from ..intenciones import ORDINALES
    for w in reversed(t.split()):
        try:
            i = ORDINALES.get(w) or a_numero(w)
        except ValueError:
            continue
        if 1 <= i <= maximo:
            return i
    raise ErrorHabilidad(f"Dime un número del 1 al {maximo}, o «todo».")


@habilidad("rehacer_dia", "repetir lo que hice otro día", "haz lo mismo que ayer", requiere=True)
def rehacer_dia(ctx, cuando="ayer", verbo=None, n=None):
    acciones, dicho = _repetibles(ctx, cuando or "ayer", verbo)
    if not acciones:
        return f"{(dicho[:1].upper() + dicho[1:])} no hice nada que pueda repetir."
    abren = [a for a in acciones if a["habilidad"] in _ABREN]
    if n is not None:
        i = _numero_de(n, len(acciones))
        elegidas = abren if i == "todo" else [acciones[i - 1]]
    elif len(acciones) == 1:
        elegidas = acciones
    elif abren and len(abren) <= 6 and (verbo or len(abren) == len(acciones)):
        elegidas = abren                         # «abre lo de ayer»: todo lo que abrí
    else:
        ctx.esperando = {"intencion": "rehacer_dia", "param": "n", "params": {"cuando": cuando, "verbo": verbo}}
        lista = "\n".join(f"{i}. {a['resultado']}" for i, a in enumerate(acciones, 1))
        return Respuesta(f"{(dicho[:1].upper() + dicho[1:])} hice esto:\n{lista}\n¿Cuál repito? Dime el número, o «todo» "
                         "para volver a abrir lo que abrí.",
                         voz=f"{(dicho[:1].upper() + dicho[1:])} hice {len(acciones)} cosas. ¿Cuál repito? Dime el número.")
    if not elegidas:
        return "No hay nada que abrir de ese día."
    partes = [str(ctx.ejecutar(a["habilidad"], a["params"])) for a in elegidas]
    return " ".join(partes)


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

@habilidad("pendientes", "decirte lo que quedó pendiente: aprobaciones y tareas sin terminar", "qué quedó pendiente")
def pendientes(ctx):
    from .tareas import resumen
    return resumen(ctx)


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


def _anotar_correccion(ctx, frase, comando, origen):
    """Lo que me enseñas entra en el entrenamiento de la red, no solo como habilidad exacta."""
    from ..aprendizaje import etiqueta_de
    etiqueta = etiqueta_de(comando, ctx)
    if etiqueta:
        ctx.memoria.correccion(frase, etiqueta, origen)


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
    if len(lista) == 1:
        _anotar_correccion(ctx, frase, lista[0], "ensenar")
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
    _anotar_correccion(ctx, frase, comando, "corregir")
    ctx.no_entendida = None
    ctx.equivocada = None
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


# --- entrenarse ----------------------------------------------------------------------------------------

@habilidad("entrenarse", "entrenarme ahora con lo que me has corregido", "entrénate")
def entrenarse(ctx):
    from .. import aprendizaje
    if aprendizaje._trabajando.locked():          # no es una tarea nueva: la que hay sigue en marcha
        raise ErrorHabilidad("Ya me estoy entrenando. Te aviso al terminar.")
    import threading
    cerrar = seguir_en_fondo(ctx)

    def trabajar():
        try:
            aprendizaje.ciclo(ctx)
            cerrar("hecha")
        except Exception as e:
            cerrar("fallida", e)
    threading.Thread(target=trabajar, daemon=True).start()
    return "Me pongo a entrenar con lo que me has corregido y lo que no entendí. Tardo un minuto o dos."


@habilidad("entrenarse_github", "entrenarme con los ejemplos de GitHub (y quedármelos solo si mejoro)",
           "aprende de los datos de github")
def entrenarse_github(ctx):
    import threading
    from .. import aprendizaje
    if aprendizaje._trabajando.locked():          # no es una tarea nueva: la que hay sigue en marcha
        raise ErrorHabilidad("Ya me estoy entrenando. Te aviso al terminar.")

    def avisar(r):
        f, n = r["fijo"], r["nuevas"]
        texto = (f"Terminé de entrenarme con {r['ejemplos']} ejemplos de GitHub. Examen fijo: {f[0]} → {f[1]} de {f[2]}; "
                 f"frases nuevas: {n[0]} → {n[1]} de {n[2]}. "
                 + ("Me quedo con lo aprendido." if r["aceptada"] else "No mejoré, así que lo descarto."))
        ctx.emitir("aviso", {"texto": texto, "habilidad": "entrenarse_github"})
    cerrar = seguir_en_fondo(ctx)

    def trabajar():
        try:
            aprendizaje.probar_externos(ctx, avisar)
            cerrar("hecha")
        except Exception as e:
            cerrar("fallida", e)
    threading.Thread(target=trabajar, daemon=True).start()
    return ("Me entreno con los ejemplos de GitHub (MASSIVE y OpenVoiceOS). Antes y después me examino con mis dos "
            "exámenes, y solo me quedo con lo aprendido si no empeoro. Tardo unos minutos; te aviso.")
