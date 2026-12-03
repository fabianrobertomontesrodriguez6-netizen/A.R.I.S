"""Correo y calendario: «¿tengo correos nuevos?», «léeme el último», «correos de Juan», «qué tengo mañana»,
«clasifica mis correos», «los correos del banco son importantes» y «borra el correo 2» (con tu aprobación)."""
import re
from datetime import date, datetime, timedelta

from ..correo import NOMBRE_NIVEL, ErrorCorreo, hace, hora_legible
from ..intenciones import ORDINALES
from ..texto import plano
from . import ROJO, ErrorHabilidad, Respuesta, habilidad

_DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
_DIAS_BONITOS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre"]


def _correo(ctx):
    c = getattr(ctx, "correo", None)
    if not c:
        raise ErrorHabilidad("El correo no está disponible en esta ARIS.")
    return c


def _calendario(ctx):
    c = getattr(ctx, "calendario", None)
    if not c:
        raise ErrorHabilidad("El calendario no está disponible en esta ARIS.")
    return c


def _intentar(fn, *a):
    try:
        return fn(*a)
    except ErrorCorreo as e:
        raise ErrorHabilidad(str(e)) from None


def _linea(i, c, motivo=False):
    marca = " ★" if c.get("importancia") == "importante" and not motivo else ""
    extra = f" · {c['motivo']}" if motivo and c.get("motivo") else ""
    return f"{i}. {c['de_nombre']} — «{c['asunto']}» ({hace(c['fecha'])}){marca}{extra}"


def _mostrar(ctx, correos, titulo):
    ctx.correos_mostrados = [c["uid"] for c in correos]
    texto = titulo + "\n" + "\n".join(_linea(i, c) for i, c in enumerate(correos, 1))
    texto += "\nDi «léeme el 1» (o el número que sea) para leer uno."
    primero = correos[0]
    voz = f"{titulo.rstrip(':')}. El más reciente es de {primero['de_nombre']}: {primero['asunto']}."
    return Respuesta(texto, voz=voz)


@habilidad("correo_nuevos", "mirar si tienes correos nuevos", "¿tengo correos nuevos?")
def correo_nuevos(ctx):
    c = _correo(ctx)
    _intentar(c.revisar)
    sin_leer = c.clasificar(c.lista(solo_sin_leer=True, limite=8))
    if not sin_leer:
        ultimos = c.lista(limite=3)
        if ultimos:
            ctx.correos_mostrados = [x["uid"] for x in ultimos]
            u = ultimos[0]
            return (f"No tienes correos sin leer. El último que te llegó es de {u['de_nombre']}: «{u['asunto']}» "
                    f"({hace(u['fecha'])}). Di «léeme el último correo» si quieres oírlo.")
        return "No tienes correos sin leer."
    n = c.total_sin_leer or len(sin_leer)
    titulo = f"Tienes {n} correo{'s' if n > 1 else ''} sin leer" + (
        f" (te enseño los {len(sin_leer)} más recientes)" if n > len(sin_leer) else "") + ":"
    respuesta = _mostrar(ctx, sin_leer, titulo)
    if any(x["importancia"] == "importante" for x in sin_leer):
        respuesta = Respuesta(str(respuesta) + "\n★ = importante. Di «clasifica mis correos» para verlos por importancia.",
                              voz=respuesta.voz)
    return respuesta


def _numero_mostrado(ctx, k):
    """«2», «segundo» → el uid del correo que te enseñé con ese número."""
    i = ORDINALES.get(k) or (int(k) if k.isdigit() else None)
    mostrados = getattr(ctx, "correos_mostrados", None) or []
    if not mostrados:
        raise ErrorHabilidad("Primero dime «¿tengo correos nuevos?» o «clasifica mis correos», y luego el número.")
    if not i or not 1 <= i <= len(mostrados):
        raise ErrorHabilidad(f"Elige un número del 1 al {len(mostrados)}.")
    if mostrados[i - 1] is None:
        raise ErrorHabilidad(f"El {i} ya lo mandé a la papelera.")
    return mostrados[i - 1]


def _elegir(ctx, n=None, de=None):
    c = _correo(ctx)
    if de:
        de = re.sub(r"(?i)^(?:el|la|los|las)\s+", "", de.strip(" ?.¿"))
        encontrados = c.lista(de=de, limite=1) or _intentar(c.buscar, de, 5)
        if not encontrados:
            raise ErrorHabilidad(f"No encuentro correos de «{de}».")
        return encontrados[0]["uid"]
    k = plano(n or "ultimo").lower()
    if k in ("ultimo", "el ultimo"):
        recientes = c.lista(limite=1)
        if not recientes:
            _intentar(c.revisar)
            recientes = c.lista(limite=1)
        if not recientes:
            raise ErrorHabilidad("No veo ningún correo en tu bandeja de entrada.")
        return recientes[0]["uid"]
    return _numero_mostrado(ctx, k)


@habilidad("correo_leer", "leerte un correo", "léeme el último correo")
def correo_leer(ctx, n=None, de=None):
    uid = _elegir(ctx, n, de)
    c = _intentar(_correo(ctx).leer, uid)
    cuerpo = c["cuerpo"] or "(el correo no tiene texto)"
    corto = cuerpo if len(cuerpo) <= 2500 else cuerpo[:2500].rsplit(" ", 1)[0] + " […]"
    when = hora_legible(datetime.fromtimestamp(c["fecha"]))
    texto = f"De: {c['de_nombre']} <{c['de']}>\nAsunto: {c['asunto']}\nRecibido: {when}\n\n{corto}"
    voz_cuerpo = re.sub(r"https?://\S+", "un enlace", cuerpo)
    voz_cuerpo = re.sub(r"\s+", " ", voz_cuerpo)
    if len(voz_cuerpo) > 600:
        voz_cuerpo = voz_cuerpo[:600].rsplit(" ", 1)[0] + ". El resto te lo dejo en pantalla."
    return Respuesta(texto, voz=f"Correo de {c['de_nombre']}, {when}. Asunto: {c['asunto']}. {voz_cuerpo}")


@habilidad("correo_buscar", "buscar correos de alguien o sobre algo", "busca correos de Juan", requiere=True)
def correo_buscar(ctx, de, remitente=None):
    de = re.sub(r"(?i)^(?:el|la|los|las)\s+", "", de.strip(" ?.¿"))
    encontrados = _intentar(_correo(ctx).buscar, de, 8, remitente)
    lugar = f" de {remitente[:1].upper() + remitente[1:]}" if remitente else ""
    if not encontrados:
        return f"No encuentro correos{lugar} que hablen de «{de}» en tu buzón."
    return _mostrar(ctx, encontrados, f"Correos{lugar} sobre «{de}»:")


# --- importancia ------------------------------------------------------------------------------------

_TITULOS = {"importante": "Importantes", "normal": "Normales", "poco": "Poco importantes"}


_CUANTOS = 40      # los que clasifico (y entre los que borro «los poco importantes»): siempre los mismos


def _bandeja(ctx, limite=_CUANTOS):
    """Lo que clasifico: tus correos sin leer o, si no hay, los más recientes."""
    c = _correo(ctx)
    _intentar(c.revisar)
    correos = c.lista(solo_sin_leer=True, limite=limite) or c.lista(limite=limite)
    return c.clasificar(correos)


@habilidad("correo_importancia", "clasificar tus correos según su importancia", "clasifica mis correos")
def correo_importancia(ctx, nivel=None):
    correos = _bandeja(ctx)
    if not correos:
        return "No veo correos en tu bandeja de entrada."
    sin_leer = any(x.get("sin_leer") for x in correos)
    total = _correo(ctx).total_sin_leer or 0
    que = ("sin leer" + (f" más recientes (de {total})" if total > len(correos) else "")) if sin_leer else "más recientes"
    grupos = {n: [x for x in correos if x["importancia"] == n] for n in _TITULOS}
    if nivel in grupos:
        elegidos = grupos[nivel]
        if not elegidos:
            return f"Entre tus {len(correos)} correos {que} no hay ninguno {NOMBRE_NIVEL[nivel]}."
        orden, lineas = elegidos, [f"Correos {NOMBRE_NIVEL[nivel]}s entre tus {len(correos)} {que}:"]
        lineas += [_linea(i, x, motivo=True) for i, x in enumerate(elegidos, 1)]
    else:
        orden, lineas, i = [], [f"Tus {len(correos)} correos {que}, por importancia:"], 0
        for n, titulo in _TITULOS.items():
            if not grupos[n]:
                continue
            lineas.append(f"\n{titulo} ({len(grupos[n])}):")
            for x in grupos[n]:
                i += 1
                orden.append(x)
                lineas.append(_linea(i, x, motivo=n != "normal"))
    ctx.correos_mostrados = [x["uid"] for x in orden]
    lineas.append("\nDi «léeme el 1», «borra el 3» o «borra los correos poco importantes». Si me equivoco con "
                  "alguien, dime «los correos de … son importantes» (o «no me importan») y lo aprendo.")
    imp, poco = len(grupos["importante"]), len(grupos["poco"])
    if nivel in grupos:
        voz = f"Tienes {len(orden)} {NOMBRE_NIVEL[nivel]}{'s' if len(orden) > 1 else ''}."
    else:
        voz = (f"De {len(correos)} correos, {imp} importante{'s' if imp != 1 else ''}, "
               f"{len(grupos['normal'])} normales y {poco} poco importante{'s' if poco != 1 else ''}.")
    if orden and orden[0]["importancia"] == "importante":
        voz += f" El primero es de {orden[0]['de_nombre']}: {orden[0]['asunto']}."
    return Respuesta("\n".join(lineas), voz=voz)


@habilidad("correo_regla", "aprender qué correos son importantes para ti", "los correos del banco son importantes",
           accion=True)
def correo_regla(ctx, nivel, quien=None, n=None):
    c = _correo(ctx)
    if n:
        uid = _numero_mostrado(ctx, plano(n).lower())
        fila = next(iter(c.lista_uids([uid])), None)
        if not fila:
            raise ErrorHabilidad("Ese correo ya no lo tengo a mano; dime de quién es.")
        quien = fila["de"]
    quien = re.sub(r"(?i)^(?:el|la|los|las|mi|mis)\s+", "", (quien or "").strip(" ?.¿"))
    if len(plano(quien)) < 3:
        raise ErrorHabilidad("Dime de quién: «los correos del banco son importantes».")
    c.regla(quien, nivel)
    if nivel == "normal":
        return f"Vale, los correos de «{quien}» vuelven a clasificarse solos."
    return (f"Entendido: a partir de ahora los correos de «{quien}» son {NOMBRE_NIVEL[nivel]}s"
            + (" y te los pongo primero." if nivel == "importante" else "."))


# --- mandar a la papelera ----------------------------------------------------------------------------

def _numeros(n):
    return [k for k in re.split(r"\s*(?:,|\by\b|\bel\b)\s*", plano(n).lower()) if k]


def _preparar_borrar(ctx, n=None, de=None, nivel=None, correos=None):
    c = _correo(ctx)
    if correos:
        elegidos = correos
    elif nivel:
        elegidos = [x for x in _bandeja(ctx) if x["importancia"] == nivel]
        if not elegidos:
            raise ErrorHabilidad(f"No veo correos {NOMBRE_NIVEL[nivel]}s entre los que tengo a mano.")
    elif de:
        de = re.sub(r"(?i)^(?:el|la|los|las)\s+", "", de.strip(" ?.¿"))
        elegidos = c.lista(de=de, limite=50)
        vistos = {x["uid"] for x in elegidos}
        elegidos += [x for x in _intentar(c.buscar, de, 50) if x["uid"] not in vistos]
        elegidos.sort(key=lambda x: -x["uid"])
        if plano(n or "").lower() in ("ultimo", "el ultimo"):
            elegidos = elegidos[:1]
        if not elegidos:
            raise ErrorHabilidad(f"No encuentro correos de «{de}».")
    elif n:
        k = plano(n).lower().strip()
        if k == "todos":
            uids = [u for u in (getattr(ctx, "correos_mostrados", None) or []) if u]
            if not uids:
                raise ErrorHabilidad("No te he enseñado ningún correo todavía.")
        elif k in ("ultimo", "el ultimo"):
            uids = [_elegir(ctx, "ultimo")]
        else:
            uids = [_numero_mostrado(ctx, x) for x in _numeros(k)]
        elegidos = c.lista_uids(uids)
    else:
        raise ErrorHabilidad("¿Qué correos borro? Por ejemplo: «borra el correo 2» o «borra los correos de Amazon».")
    elegidos = [{"uid": x["uid"], "de": x["de"], "de_nombre": x["de_nombre"], "asunto": x["asunto"],
                 "sin_leer": x.get("sin_leer", 0)} for x in elegidos[:100]]
    if not elegidos:
        raise ErrorHabilidad("Esos correos ya no están en tu bandeja de entrada.")
    lista = "\n".join(f"   - {x['de_nombre']} — «{x['asunto']}»" for x in elegidos[:10])
    if len(elegidos) > 10:
        lista += f"\n   … y {len(elegidos) - 10} más"
    cuantos = "1 correo" if len(elegidos) == 1 else f"{len(elegidos)} correos"
    return {"correos": elegidos}, f"mandar a la papelera de tu correo {cuantos}:\n{lista}"


@habilidad("correo_borrar", "mandar correos a la papelera", "borra el correo 2", nivel=ROJO, preparar=_preparar_borrar)
def correo_borrar(ctx, correos=None, n=None, de=None, nivel=None):
    movidos = _intentar(_correo(ctx).a_papelera, correos or [])
    if not movidos:
        raise ErrorHabilidad("No borré nada: esos correos ya no estaban en tu bandeja de entrada (o cambiaron).")
    quitados = {x["uid"] for x in movidos}
    ctx.correos_mostrados = [None if u in quitados else u for u in (getattr(ctx, "correos_mostrados", None) or [])]
    faltan = len(correos) - len(movidos)
    texto = ("He mandado a la papelera " + ("1 correo" if len(movidos) == 1 else f"{len(movidos)} correos") +
             ". Siguen ahí unos 30 días por si te arrepientes.")
    if faltan:
        texto += f" {faltan} no los toqué porque ya no estaban o habían cambiado."
    return texto


# --- calendario -------------------------------------------------------------------------------------

def _rango(cuando, hoy=None):
    """(primer día, número de días, cómo decirlo)."""
    hoy = hoy or date.today()
    k = plano(cuando or "hoy").lower().strip()
    if k in ("hoy", "para hoy"):
        return hoy, 1, "hoy"
    if k == "manana":
        return hoy + timedelta(days=1), 1, "mañana"
    if k == "pasado manana":
        return hoy + timedelta(days=2), 1, "pasado mañana"
    if k == "esta semana":
        return hoy, 7 - hoy.weekday(), "esta semana"
    if "semana" in k:
        lunes = hoy + timedelta(days=7 - hoy.weekday())
        return lunes, 7, "la semana que viene"
    for i, d in enumerate(_DIAS):
        if d in k:
            delta = (i - hoy.weekday()) % 7 or 7
            dia = hoy + timedelta(days=delta)
            return dia, 1, f"el {_DIAS_BONITOS[i]} {dia.day}"
    return hoy, 1, "hoy"


def _evento(e, con_dia=False):
    dia = f"{_DIAS_BONITOS[e['inicio'].weekday()]} {e['inicio'].day}: " if con_dia else ""
    hora = "todo el día" if e["todo_el_dia"] else f"{e['inicio'].hour}:{e['inicio'].minute:02d}"
    lugar = f" ({e['lugar']})" if e["lugar"] else ""
    return f"- {dia}{hora} — {e['titulo']}{lugar}"


@habilidad("agenda", "decirte qué tienes en el calendario", "¿qué tengo mañana?")
def agenda(ctx, cuando=None):
    cal = _calendario(ctx)
    if plano(cuando or "").lower() == "proximo":
        ahora = datetime.now()
        evs = [e for e in _intentar(cal.eventos, ahora, ahora + timedelta(days=30)) if e["inicio"] >= ahora]
        if not evs:
            return "No tienes nada en el calendario en los próximos 30 días."
        e = evs[0]
        lugar = f", en {e['lugar']}" if e["lugar"] else ""
        return f"Tu próximo evento es «{e['titulo']}», {hora_legible(e['inicio'])}{lugar}."
    dia, n, dicho = _rango(cuando)
    ini = datetime.combine(dia, datetime.min.time())
    partes = []
    try:
        evs = cal.eventos(ini, ini + timedelta(days=n)) if cal.configurado() else None
    except ErrorCorreo as e:
        evs, partes = None, [str(e)]
    recordatorios = [r for r in ctx.memoria.recordatorios() if ini.timestamp() <= r["cuando"] < (ini + timedelta(days=n)).timestamp()] \
        if hasattr(ctx.memoria, "recordatorios") else []
    lineas = []
    if evs:
        lineas.append(f"En tu calendario {dicho}:")
        lineas += [_evento(e, con_dia=n > 1) for e in evs]
    elif evs is not None:
        lineas.append(f"No tienes nada en el calendario {dicho}.")
    elif not partes:
        partes.append("(Tu calendario de Google aún no está conectado: «./aris-consola calendario».)")
    if recordatorios:
        lineas.append("Recordatorios:")
        lineas += [f"- {datetime.fromtimestamp(r['cuando']).strftime('%H:%M')} — {r['texto']}" for r in recordatorios]
    if not lineas:
        lineas.append(f"No tienes nada {dicho}.")
    texto = "\n".join(lineas + partes)
    if evs:
        primero = evs[0]
        hora = "todo el día" if primero["todo_el_dia"] else f"a las {primero['inicio'].hour}:{primero['inicio'].minute:02d}"
        voz = (f"{dicho.capitalize()} tienes {len(evs)} evento{'s' if len(evs) > 1 else ''}. "
               f"{'El primero' if len(evs) > 1 else 'Es'} {primero['titulo']}, {hora}.")
        return Respuesta(texto, voz=voz)
    return texto


@habilidad("correo_configurar", "explicarte cómo conectar tu correo y tu calendario", "configura mi correo")
def correo_configurar(ctx):
    c, cal = getattr(ctx, "correo", None), getattr(ctx, "calendario", None)
    estado = []
    if c and c.configurado():
        estado.append(f"El correo ya está conectado ({c.cuenta()}).")
    if cal and cal.configurado():
        estado.append("El calendario ya está conectado.")
    texto = ("Por seguridad, la contraseña no me la digas en voz alta. En una terminal, dentro de la carpeta de "
             "ARIS, escribe:\n  ./aris-consola correo       (tu correo y una contraseña de aplicación)\n"
             "  ./aris-consola calendario   (la dirección secreta iCal de tu Google Calendar)\n"
             "Te explica cada paso, y todo se guarda solo en este PC.")
    return Respuesta("\n".join(estado + [texto]), voz=" ".join(estado) + " Para conectarlo, usa la consola de ARIS: "
                     "te dejo en pantalla cómo.")


# --- para el saludo y los avisos ----------------------------------------------------------------------

def resumen_corto(ctx):
    """«Tienes 3 correos sin leer y 2 eventos hoy.» Sin conectarse a internet (lo ya sabido)."""
    partes = []
    c = getattr(ctx, "correo", None)
    if c and c.configurado():
        n = c.total_sin_leer if c.total_sin_leer is not None else len(c.lista(solo_sin_leer=True, limite=99))
        if n:
            partes.append(f"{n} correo{'s' if n > 1 else ''} sin leer")
    cal = getattr(ctx, "calendario", None)
    if cal and cal.configurado() and cal._ics is not None:
        try:
            hoy = [e for e in cal.del_dia(date.today()) if e["todo_el_dia"] or e["inicio"] >= datetime.now()]
        except Exception:
            hoy = []
        if hoy:
            partes.append(f"{len(hoy)} evento{'s' if len(hoy) > 1 else ''} hoy (el próximo, «{hoy[0]['titulo']}»)")
    return f" Tienes {' y '.join(partes)}." if partes else ""


def aviso_correos(nuevos):
    if not nuevos:
        return None
    importantes = [c for c in nuevos if c.get("importancia") == "importante"]
    if len(nuevos) == 1:
        c = nuevos[0]
        return f"Correo {'importante' if importantes else 'nuevo'} de {c['de_nombre']}: «{c['asunto']}»."
    if importantes:
        quien = ", ".join(f"{c['de_nombre']} («{c['asunto']}»)" for c in importantes[-3:])
        return (f"Tienes {len(nuevos)} correos nuevos; {len(importantes)} importante"
                f"{'s' if len(importantes) > 1 else ''}: de {quien}.")
    quienes = ", ".join(f"{c['de_nombre']} («{c['asunto']}»)" for c in nuevos[-3:])
    resto = f" y {len(nuevos) - 3} más" if len(nuevos) > 3 else ""
    return f"Tienes {len(nuevos)} correos nuevos: de {quienes}{resto}."


def aviso_evento(e):
    mins = max(0, round((e["inicio"] - datetime.now()).total_seconds() / 60))
    lugar = f", en {e['lugar']}" if e["lugar"] else ""
    return f"En {mins} minutos: «{e['titulo']}»{lugar}." if mins else f"Empieza ahora: «{e['titulo']}»{lugar}."
