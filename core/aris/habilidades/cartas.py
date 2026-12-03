"""Solicitudes de empleo y cartas de presentación por correo (pedido de Fabián, 3 dic: «la solicitud de empleo debe
escribirla ella por email al empleador»).

  «haz una solicitud de empleo a Excelia»   → ARIS redacta el correo (plantilla formal, solo con lo que sabe de
                                              verdad de ti: tu nombre, tu trabajo, tu correo; el currículum si lo
                                              encuentra), busca la dirección del empleador (en tus correos y, si no,
                                              en internet) y te pide aprobación antes de mandarlo.
  «mándala a rrhh@excelia.es»               → la manda ahí (también con aprobación).
  «busca el correo de Excelia»              → la dirección de correo de alguien (tus correos → internet).

Mandar un correo sale fuera y no se puede deshacer: es una orden roja (correo_enviar) y siempre espera
«aprueba N». Nunca se inventa experiencia ni datos: lo que ARIS no sabe, no lo pone.
"""
import os
import re
import urllib.parse

from ..texto import clave
from . import ROJO, ErrorHabilidad, Respuesta, habilidad

_DIRECCION = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Direcciones que no son para mandar una candidatura
_NO_SIRVE = re.compile(r"(?i)^(?:no-?reply|noreply|donotreply|mailer|newsletter|notifications?|bounce|postmaster|"
                       r"privacy|privacidad|lopd|dpo|gdpr|abuse|webmaster|example|ejemplo|usuario|tu|name|email)@"
                       r"|\.(?:png|jpe?g|gif|svg|webp)$|@(?:sentry|wix|example|dominio|domain|email)\.")
# Las mejores para una candidatura, por orden
_PREFERIDAS = ("rrhh", "empleo", "trabajo", "talento", "seleccion", "careers", "jobs", "recruiting", "recursos",
               "personas", "people", "hr", "cv", "curriculum", "info", "contacto", "hola", "hello")


def _como_lo_dijiste(ctx, texto):
    """«excelia» → «Excelia» tal como lo escribiste (la gramática trabaja en minúsculas y sin tildes)."""
    try:
        filas = ctx.memoria._q("SELECT texto FROM episodios WHERE id = ?", (ctx.turno_actual,))
        original = filas[0]["texto"] if filas else ""
    except Exception:
        original = ""
    k = clave(texto)
    palabras = original.split()
    n = len(k.split())
    for i in range(len(palabras) - n + 1):
        trozo = " ".join(palabras[i:i + n]).strip(" .,;:¿?¡!")
        if clave(trozo) == k:
            return trozo
    return " ".join(w if w.isupper() else w[:1].upper() + w[1:] for w in texto.split())


def _tu_trabajo(ctx):
    try:
        f = ctx.memoria.perfil("trabajo")
    except Exception:
        f = None
    if not f:
        return None
    dicho = re.sub(r"(?i)^trabajas\b", "trabajo", f["dicho"].strip())
    return dicho[:1].upper() + dicho[1:]


def _curriculum():
    """Tu currículum, si lo tienes guardado con ese nombre (CV, currículum, resume) en tus carpetas de siempre."""
    from .. import planificador
    home = planificador.HOME
    carpetas = [os.path.join(home, c) for c in ("Documents", "Downloads", "Desktop", "Documentos", "Descargas")]
    mejores = []
    for nombre in ("curriculum", "curriculum vitae", "cv", "resume"):
        for puntos, ruta in planificador.archivo_parecido(nombre, carpetas, profundidad=3, minimo=1.0):
            if os.path.isfile(ruta) and ruta.lower().endswith((".pdf", ".docx", ".doc", ".odt")):
                # La carta va en español: primero el CV en español (antes adjuntó el de inglés), luego el PDF
                k = clave(os.path.basename(ruta)).replace("_", " ")
                otro_idioma = bool(re.search(r"\b(?:english|ingles|en|eng|frances|french)\b", k))
                espanol = bool(re.search(r"\b(?:espanol|es|esp|spanish|castellano)\b", k))
                mejores.append((not otro_idioma, espanol, ruta.lower().endswith(".pdf"), os.path.getmtime(ruta), ruta))
    return max(mejores)[-1] if mejores else None


def redactar(ctx, empresa, puesto=None, tipo="solicitud", adjunto=None):
    from .persona import nombre_usuario
    nombre = nombre_usuario(ctx) or ""
    cuenta = None
    try:
        cuenta = ctx.correo.cuenta() if getattr(ctx, "correo", None) else None
    except Exception:
        pass
    trabajo = _tu_trabajo(ctx)
    if puesto:
        asunto = f"Candidatura para el puesto de {puesto}"
        objetivo = f"al puesto de {puesto}"
    else:
        asunto = "Solicitud de empleo" if tipo != "presentacion" else "Carta de presentación"
        objetivo = "a los puestos que tengan abiertos que encajen con mi perfil"
    lineas = ["Estimado equipo de selección de " + empresa + ":", ""]
    if tipo == "presentacion":
        lineas.append(f"Me pongo en contacto con ustedes para presentarme y ofrecerles mi candidatura {objetivo}.")
    else:
        lineas.append(f"Me dirijo a ustedes para presentar mi solicitud de empleo {objetivo} en {empresa}.")
    if trabajo:
        lineas += ["", f"{trabajo}, donde he desarrollado mi experiencia profesional."]
    lineas += ["", f"Me motiva la posibilidad de formar parte de {empresa} y aportar mi trabajo, mi compromiso y mis "
                   "ganas de seguir aprendiendo."]
    if adjunto:
        lineas.append("Les adjunto mi currículum, donde encontrarán más detalles sobre mi trayectoria.")
    lineas += ["", "Quedo a su disposición para ampliar cualquier información o mantener una entrevista cuando les "
                   "venga bien.", "", "Un cordial saludo,", nombre]
    if cuenta:
        lineas.append(cuenta)
    return asunto, "\n".join(lineas).strip() + "\n"


# --- la dirección del empleador -------------------------------------------------------------------------

def _puntos(direccion, quien):
    usuario, _, dominio = direccion.lower().partition("@")
    p = 0
    palabras = [w for w in clave(quien).split() if len(w) > 2]
    if any(w in dominio for w in palabras):
        p += 10                                  # del dominio de la empresa
    for i, pref in enumerate(_PREFERIDAS):
        if usuario.startswith(pref) or f".{pref}" in usuario or f"{pref}." in usuario:
            p += 8 - i * 0.3
            break
    return p


def buscar_direccion(ctx, quien):
    """[(direccion, de_dónde)] para escribir a `quien`, mejor primero: tus correos y luego su web."""
    halladas = []
    c = getattr(ctx, "correo", None)
    if c:
        try:
            for d, nombre, n in c.direcciones(quien):
                if not _NO_SIRVE.search(d):
                    halladas.append((d, f"te ha escrito {n} {'vez' if n == 1 else 'veces'}"))
        except Exception:
            pass
    if halladas:
        return halladas
    try:
        from .. import navegador as nav
        nv = nav.compartido()
        resultados = nav.buscar(f"{quien} correo contacto empleo trabaja con nosotros", 6, nv)
    except Exception:
        return []
    vistas = {}
    palabras = [w for w in clave(quien).split() if len(w) > 2]
    for r in resultados[:6]:
        texto_r = clave(r.get("titulo", "") + " " + r.get("url", ""))
        if palabras and not any(w in texto_r for w in palabras):
            continue                             # una página que no es de esa empresa
        try:
            pagina = nav.leer(r["url"], nv, minimo=0)
        except Exception:
            continue
        for d in set(_DIRECCION.findall(urllib.parse.unquote(pagina or ""))):
            d = d.strip(".").lower()
            if not _NO_SIRVE.search(d):
                vistas.setdefault(d, urllib.parse.urlsplit(r["url"]).netloc.removeprefix("www."))
        if len(vistas) >= 3:
            break
    orden = sorted(vistas.items(), key=lambda x: -_puntos(x[0], quien))
    return [(d, f"en {sitio}") for d, sitio in orden if _puntos(d, quien) >= 8][:3]


@habilidad("correo_direccion", "buscar la dirección de correo de una empresa o persona",
           "busca el correo de Excelia", requiere=True)
def correo_direccion(ctx, quien):
    quien = _como_lo_dijiste(ctx, re.sub(r"(?i)^(?:la empresa|el|la)\s+", "", quien.strip(" ?.")))
    halladas = buscar_direccion(ctx, quien)
    if not halladas:
        raise ErrorHabilidad(f"No encontré la dirección de correo de {quien} ni en tus correos ni en su web. "
                             "Si la tienes (en la oferta de empleo, por ejemplo), dímela.")
    ctx.direccion_hallada = {"quien": quien, "direccion": halladas[0][0]}
    lineas = [f"- {d} ({donde})" for d, donde in halladas]
    return f"La dirección de {quien} que encontré:\n" + "\n".join(lineas)


# --- la solicitud ---------------------------------------------------------------------------------------

@habilidad("carta_crear", "escribir una solicitud de empleo o carta de presentación y mandarla por correo al empleador",
           "hazme una solicitud de empleo para Excelia", requiere=True)
def carta_crear(ctx, empresa, puesto=None, tipo="solicitud", para=None):
    empresa = re.sub(r"(?i)^(?:la empresa|la compania|la compañia|el|la)\s+", "", (empresa or "").strip(" .,"))
    m = re.search(r"(?i)\s*(?:a|al correo|en|,)?\s*(?P<d>[\w.+-]+@[\w-]+(?:\.[\w-]+)+)", empresa)
    if m:                                        # «a Excelia en rrhh@excelia.es»
        para = para or m.group("d")
        empresa = empresa[:m.start()].strip(" ,") or empresa
    if not empresa:
        raise ErrorHabilidad("¿A qué empresa va dirigida la solicitud?")
    m = re.match(r"(?i)(?P<e>.+?)\s+(?:para|como|de) (?:el )?(?:puesto|cargo|plaza|vacante) de (?P<p>.+)$", empresa)
    if m and not puesto:
        empresa, puesto = m.group("e"), m.group("p")
    empresa = _como_lo_dijiste(ctx, empresa)
    puesto = _como_lo_dijiste(ctx, puesto) if puesto else None
    tipo = "presentacion" if re.search(r"presentacion|presentación", tipo or "") else "solicitud"
    adjunto = _curriculum()
    asunto, cuerpo = redactar(ctx, empresa, puesto, tipo, adjunto)
    ctx.borrador = {"empresa": empresa, "asunto": asunto, "cuerpo": cuerpo, "adjuntos": [adjunto] if adjunto else []}
    nota_cv = (f"Adjunto tu currículum: {os.path.basename(adjunto)}." if adjunto else
               "No encontré tu currículum (un archivo llamado «CV» o «currículum» en Documentos o Descargas): "
               "va sin adjunto.")
    hallada = getattr(ctx, "direccion_hallada", None) or {}
    if not para and clave(hallada.get("quien", "")) == clave(empresa):
        para = hallada.get("direccion")          # «busca el correo de Excelia» justo antes
    if not para:
        halladas = buscar_direccion(ctx, empresa)
        if halladas:
            para, donde = halladas[0]
            nota_cv += f"\nLa dirección de {empresa} la saqué {donde}: {para}."
    if not para:
        ctx.reintento = {"nombre": "correo_enviar", "params": {}, "hueco": "para"}
        return Respuesta(f"Te he redactado la solicitud para {empresa}:\n\nAsunto: {asunto}\n\n{cuerpo}\n{nota_cv}\n\n"
                         f"No encontré la dirección de correo de {empresa}. ¿A qué dirección se la mando?",
                         voz=f"Te he redactado la solicitud para {empresa}. No encontré su correo: ¿a qué dirección "
                             "se la mando?")
    texto = ctx.ejecutar("correo_enviar", {"para": para})      # orden roja: espera tu «aprueba N»
    return Respuesta(f"{nota_cv}\n\n{texto}", voz=getattr(texto, "voz", None) or str(texto).split("\n")[0])


def _preparar_envio(ctx, para, asunto=None, cuerpo=None, adjuntos=None):
    b = getattr(ctx, "borrador", None) or {}
    asunto = asunto or b.get("asunto")
    cuerpo = cuerpo or b.get("cuerpo")
    adjuntos = adjuntos if adjuntos is not None else b.get("adjuntos", [])
    m = _DIRECCION.search(para or "")
    if not m:
        raise ErrorHabilidad(f"«{para}» no es una dirección de correo. Dímela así: nombre@empresa.com.")
    if not asunto or not cuerpo:
        raise ErrorHabilidad("No tengo ningún correo redactado para mandar. Pídeme primero la solicitud.")
    para = m.group(0)
    extra = "".join(f"\nAdjunto: {os.path.basename(a)}" for a in adjuntos)
    return ({"para": para, "asunto": asunto, "cuerpo": cuerpo, "adjuntos": adjuntos},
            f"mandar este correo a {para}:\nAsunto: {asunto}{extra}\n\n{cuerpo.strip()}\n")


@habilidad("correo_enviar", "mandar un correo (siempre con tu aprobación)", "mándala a rrhh@empresa.com",
           requiere=True, nivel=ROJO, preparar=_preparar_envio)
def correo_enviar(ctx, para, asunto=None, cuerpo=None, adjuntos=None):
    from ..correo import ErrorCorreo
    c = getattr(ctx, "correo", None)
    if not c:
        raise ErrorHabilidad("El correo no está disponible en esta ARIS.")
    try:
        c.enviar(para, asunto, cuerpo, adjuntos or [])
    except ErrorCorreo as e:
        raise ErrorHabilidad(str(e)) from None
    return f"Enviado a {para}: «{asunto}»."
