"""Internet, solo cuando lo pides: buscar en el navegador y el tiempo (Open-Meteo, gratis y sin cuenta)."""
import json
import re
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

from ..texto import plano
from . import ErrorHabilidad, Respuesta, habilidad

_SITIOS = {   # dónde buscar: plantilla de la URL
    "google": "https://www.google.com/search?q={q}", "youtube": "https://www.youtube.com/results?search_query={q}",
    "github": "https://github.com/search?q={q}&type=repositories", "stackoverflow": "https://stackoverflow.com/search?q={q}",
    "stack overflow": "https://stackoverflow.com/search?q={q}", "wikipedia": "https://es.wikipedia.org/w/index.php?search={q}",
    "mercadolibre": "https://listado.mercadolibre.com/{q}", "amazon": "https://www.amazon.es/s?k={q}",
    "imagenes": "https://www.google.com/search?tbm=isch&q={q}", "mapas": "https://www.google.com/maps/search/{q}",
    "maps": "https://www.google.com/maps/search/{q}", "traductor": "https://translate.google.com/?sl=auto&tl=es&text={q}",
}


# Lo que es para que lo veas tú (videos, tiendas, mapas, imágenes) se abre en tu navegador; lo demás lo busco yo
# por dentro, con mi navegador interno, y me lo aprendo.
_PARA_VER = ("youtube", "mercadolibre", "amazon", "imagenes", "mapas", "maps", "traductor")


def _abrir_en_tu_navegador(ctx, q, k):
    plantilla = next((v for s, v in _SITIOS.items() if s in k), _SITIOS["google"])
    url = plantilla.format(q=urllib.parse.quote_plus(q))
    navegador = ctx.sistema.existe("firefox") or ctx.sistema.existe("xdg-open")
    if not navegador:
        raise ErrorHabilidad("No encuentro un navegador.")
    ctx.sistema.lanzar([navegador, url])
    donde = next((s for s in _SITIOS if s in k), "Google")
    return f"Te abro «{q}» en {donde.capitalize() if donde != 'Google' else 'Google'}, en tu navegador."


@habilidad("buscar_web", "buscar en internet",
           "busca en internet cómo instalar docker", requiere=True, accion=True)
def buscar_web(ctx, q, sitio=None):
    q = q.strip(" ?¿.")
    if not q:
        raise ErrorHabilidad("¿Qué busco?")
    k = plano(sitio or "").lower().strip()
    if "navegador" in k or "firefox" in k or any(s in k for s in _PARA_VER):
        return _abrir_en_tu_navegador(ctx, q, k)
    if "github" in k or "stack" in k:
        q = f"{q} site:{'github.com' if 'github' in k else 'stackoverflow.com'}"
    if not getattr(ctx, "internet", None):
        return _abrir_en_tu_navegador(ctx, q, k)       # esta ARIS no busca por dentro (pruebas)
    from .. import navegador as nav
    from ..internet import SinInternet
    try:
        resultados = nav.buscar(q, 6, nav.compartido())
    except (SinInternet, OSError) as e:
        raise ErrorHabilidad(f"No pude buscar en internet ({e}).") from None
    except nav.SinNavegador as e:
        raise ErrorHabilidad(str(e)) from None
    from .saber import documentarse
    try:
        aprendido = documentarse(ctx, re.sub(r"\s*site:\S+", "", q))
    except ErrorHabilidad as e:
        aprendido = Respuesta(str(e))
    ctx.ultimas_fuentes = (getattr(ctx, "ultimas_fuentes", None) or []) + [
        f"{r['titulo']} ({r['url']})" for r in resultados[:5]]
    return Respuesta(str(aprendido), voz=getattr(aprendido, "voz", None) or str(aprendido)[:600])


@habilidad("abrir_web", "abrir una página web", "abre youtube", requiere=True, accion=True)
def abrir_web(ctx, sitio):
    s = sitio.strip().lower()
    if not re.match(r"https?://", s):
        conocidos = {"youtube": "youtube.com", "gmail": "mail.google.com", "github": "github.com", "google": "google.com",
                     "facebook": "facebook.com", "whatsapp": "web.whatsapp.com", "chatgpt": "chatgpt.com",
                     "linkedin": "linkedin.com", "calendario": "calendar.google.com", "drive": "drive.google.com",
                     "stackoverflow": "stackoverflow.com", "twitter": "x.com", "instagram": "instagram.com"}
        s = "https://" + conocidos.get(plano(s).replace(" ", ""), s if "." in s else plano(s).replace(" ", "") + ".com")
    navegador = ctx.sistema.existe("firefox") or ctx.sistema.existe("xdg-open")
    if not navegador:
        raise ErrorHabilidad("No encuentro un navegador.")
    ctx.sistema.lanzar([navegador, s])
    return f"Abriendo {s.split('//', 1)[1].rstrip('/')}."


# --- el tiempo -------------------------------------------------------------------------------------------

_CODIGOS = {0: "despejado", 1: "casi despejado", 2: "parcialmente nublado", 3: "nublado", 45: "con niebla", 48: "con niebla",
            51: "con llovizna débil", 53: "con llovizna", 55: "con llovizna intensa", 61: "con lluvia débil", 63: "con lluvia",
            65: "con lluvia fuerte", 66: "con lluvia helada", 67: "con lluvia helada", 71: "con nieve débil", 73: "con nieve",
            75: "con nieve fuerte", 80: "con chubascos", 81: "con chubascos", 82: "con chubascos fuertes",
            95: "con tormenta", 96: "con tormenta y granizo", 99: "con tormenta y granizo"}


def _json(url):
    peticion = urllib.request.Request(url, headers={"User-Agent": "ARIS-tiempo"})
    with urllib.request.urlopen(peticion, timeout=12) as r:
        return json.load(r)


def _lugar(ctx, ciudad):
    if not ciudad:
        guardada = ctx.memoria.ajuste("ciudad")
        if guardada:
            return json.loads(guardada)
        raise ErrorHabilidad("¿De qué ciudad? Dímelo una vez: «vivo en La Habana» o «el tiempo en Madrid».")
    try:
        datos = _json("https://geocoding-api.open-meteo.com/v1/search?count=1&language=es&name="
                      + urllib.parse.quote(ciudad.strip()))
    except Exception:
        raise ErrorHabilidad("No pude consultar el tiempo (hace falta internet).") from None
    r = (datos.get("results") or [None])[0]
    if not r:
        raise ErrorHabilidad(f"No encuentro la ciudad «{ciudad}».")
    return {"nombre": r["name"], "pais": r.get("country", ""), "lat": r["latitude"], "lon": r["longitude"]}


@habilidad("ciudad_ajuste", "recordar en qué ciudad vives (para el tiempo)", "vivo en La Habana", requiere=True, accion=True)
def ciudad_ajuste(ctx, ciudad):
    lugar = _lugar(ctx, ciudad)
    ctx.memoria.ajustar("ciudad", json.dumps(lugar, ensure_ascii=False))
    return f"Hecho: para el tiempo uso {lugar['nombre']} ({lugar['pais']})."


@habilidad("clima", "decirte el tiempo que hace o hará", "¿va a llover mañana?")
def clima(ctx, ciudad=None, cuando=None, cuando2=None):
    cuando = cuando or cuando2
    lugar = _lugar(ctx, ciudad)
    try:
        d = _json(f"https://api.open-meteo.com/v1/forecast?latitude={lugar['lat']}&longitude={lugar['lon']}"
                  "&current=temperature_2m,weather_code,wind_speed_10m,relative_humidity_2m"
                  "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
                  "&timezone=auto&forecast_days=7")
    except Exception:
        raise ErrorHabilidad("No pude consultar el tiempo (hace falta internet).") from None
    k = plano(cuando or "").lower()
    dias = d["daily"]
    donde = lugar["nombre"]
    if k in ("", "hoy", "ahora") and not ciudad or k in ("ahora",):
        c = d["current"]
        hoy_lluvia = dias["precipitation_probability_max"][0]
        texto = (f"En {donde} ahora: {round(c['temperature_2m'])} grados, {_CODIGOS.get(c['weather_code'], 'variable')}, "
                 f"humedad {c['relative_humidity_2m']} %. Hoy entre {round(dias['temperature_2m_min'][0])} y "
                 f"{round(dias['temperature_2m_max'][0])} grados, probabilidad de lluvia {hoy_lluvia} %.")
        return texto
    i = 1 if "manana" in k and "pasado" not in k else 2 if "pasado" in k else 0
    if "semana" in k:
        lineas = [f"El tiempo en {donde} estos días:"]
        for j, fecha in enumerate(dias["time"]):
            f = date.fromisoformat(fecha)
            lineas.append(f"- {['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom'][f.weekday()]} {f.day}: "
                          f"{_CODIGOS.get(dias['weather_code'][j], 'variable')}, {round(dias['temperature_2m_min'][j])}–"
                          f"{round(dias['temperature_2m_max'][j])} °C, lluvia {dias['precipitation_probability_max'][j]} %")
        return Respuesta("\n".join(lineas), voz=lineas[0] + " Te lo dejo en pantalla.")
    dicho = ["hoy", "mañana", "pasado mañana"][i]
    lluvia = dias["precipitation_probability_max"][i]
    return (f"{dicho.capitalize()} en {donde}: {_CODIGOS.get(dias['weather_code'][i], 'variable')}, entre "
            f"{round(dias['temperature_2m_min'][i])} y {round(dias['temperature_2m_max'][i])} grados; probabilidad de lluvia "
            f"{lluvia} %" + (". Lleva paraguas." if lluvia >= 60 else "."))
