"""Tu escritorio (KDE Plasma): captura de pantalla, fondo, brillo y la música que suena.

La música se controla por MPRIS (el estándar de Linux que usan Spotify, VLC, Firefox, Elisa…), con qdbus6.
"""
import os
import re
from datetime import datetime

from ..texto import a_numero, plano
from . import ErrorHabilidad, habilidad

_BRILLO = ["org.kde.Solid.PowerManagement", "/org/kde/Solid/PowerManagement/Actions/BrightnessControl"]
_MPRIS = "/org/mpris/MediaPlayer2"


def _qdbus(ctx):
    q = ctx.sistema.existe("qdbus6") or ctx.sistema.existe("qdbus")
    if not q:
        raise ErrorHabilidad("No encuentro qdbus (KDE) para hablar con el escritorio.")
    return q


def _carpeta_imagenes(ctx):
    from .equipo import carpetas_usuario
    c = carpetas_usuario(os.path.expanduser("~")).get("imagenes") or os.path.expanduser("~/Imágenes")
    return os.path.join(c, "Capturas")


@habilidad("captura", "hacer una captura de pantalla", "haz una captura de pantalla", accion=True)
def captura(ctx):
    carpeta = _carpeta_imagenes(ctx)
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, datetime.now().strftime("Captura %Y-%m-%d %H-%M-%S.png"))
    if ctx.sistema.existe("spectacle"):
        rc, salida = ctx.sistema.ejecutar(["spectacle", "-b", "-n", "-f", "-o", ruta], timeout=20)
    elif ctx.sistema.existe("ffmpeg"):
        rc, salida = ctx.sistema.ejecutar(["ffmpeg", "-v", "error", "-y", "-f", "x11grab", "-i",
                                           os.environ.get("DISPLAY", ":0"), "-frames:v", "1", ruta], timeout=20)
    else:
        raise ErrorHabilidad("No tengo con qué hacer capturas (spectacle o ffmpeg).")
    if rc != 0:
        raise ErrorHabilidad(f"No pude hacer la captura: {salida[-150:]}")
    ctx.ultimos_resultados = [ruta]
    return f"Captura guardada en {ruta}. Di «abre el 1» para verla."


@habilidad("fondo", "cambiar el fondo de pantalla", "pon de fondo la foto playa", requiere=True, accion=True)
def fondo(ctx, imagen):
    from .archivos import buscar_en_disco
    ruta = os.path.expanduser(imagen.strip())
    if not os.path.isfile(ruta):
        candidatos = [r for r in buscar_en_disco(ctx, re.sub(r"(?i)^(?:la |el )?(?:foto|imagen) ", "", imagen))
                      if r.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp"))]
        if not candidatos:
            raise ErrorHabilidad(f"No encuentro ninguna imagen «{imagen}».")
        if len(candidatos) > 1:
            from .archivos import listar_resultados
            raise ErrorHabilidad(listar_resultados(ctx, candidatos, f"Hay varias imágenes «{imagen}»; dime la ruta"))
        ruta = candidatos[0]
    if not ctx.sistema.existe("plasma-apply-wallpaperimage"):
        raise ErrorHabilidad("Solo sé cambiar el fondo en KDE Plasma.")
    rc, salida = ctx.sistema.ejecutar(["plasma-apply-wallpaperimage", ruta])
    if rc != 0:
        raise ErrorHabilidad(f"No pude cambiar el fondo: {salida[-150:]}")
    return f"Fondo cambiado: {os.path.basename(ruta)}."


def _brillo_actual(ctx, q):
    rc, a = ctx.sistema.ejecutar([q, *_BRILLO, "brightness"])
    rc2, m = ctx.sistema.ejecutar([q, *_BRILLO, "brightnessMax"])
    try:
        return int(a.strip()), int(m.strip())
    except ValueError:
        raise ErrorHabilidad("No pude leer el brillo de la pantalla.") from None


@habilidad("brillo", "cambiar el brillo de la pantalla", "sube el brillo", requiere=True, accion=True)
def brillo(ctx, modo, n=None):
    q = _qdbus(ctx)
    actual, maximo = _brillo_actual(ctx, q)
    pct = round(100 * actual / maximo) if maximo else 0
    if modo == "consultar":
        return f"El brillo está al {pct} por ciento."
    try:
        cantidad = min(100, a_numero(n)) if n else 20
    except ValueError:
        cantidad = 20
    nuevo = cantidad if modo == "fijar" else pct + cantidad if modo == "subir" else pct - cantidad
    nuevo = max(5, min(100, nuevo))                      # nunca a 0: la pantalla quedaría negra
    rc, salida = ctx.sistema.ejecutar([q, *_BRILLO, "setBrightness", str(round(maximo * nuevo / 100))])
    if rc != 0:
        raise ErrorHabilidad(f"No pude cambiar el brillo: {salida[-150:]}")
    return f"Brillo al {nuevo} por ciento."


# --- música ---------------------------------------------------------------------------------------------

def _reproductores(ctx, q):
    rc, salida = ctx.sistema.ejecutar([q])
    return [l.strip() for l in salida.splitlines() if l.strip().startswith("org.mpris.MediaPlayer2.")]


def _elegir_reproductor(ctx, q):
    players = _reproductores(ctx, q)
    if not players:
        raise ErrorHabilidad("No hay ningún reproductor abierto (Spotify, VLC, el navegador…). Ábrelo primero.")
    for p in players:                                    # el que esté sonando, si hay alguno
        rc, estado = ctx.sistema.ejecutar([q, p, _MPRIS, "org.mpris.MediaPlayer2.Player.PlaybackStatus"])
        if estado.strip() == "Playing":
            return p
    return next((p for p in players if "spotify" in p), players[0])


def _nombre(p):
    return p.split(".")[-1].split("_")[0].replace("instance", "").capitalize()


@habilidad("musica", "controlar la música que suena", "pausa la música", accion=True)
def musica(ctx, modo):
    q = _qdbus(ctx)
    p = _elegir_reproductor(ctx, q)
    if modo == "que":
        rc, meta = ctx.sistema.ejecutar([q, p, _MPRIS, "org.mpris.MediaPlayer2.Player.Metadata"])
        titulo = re.search(r"xesam:title: (.+)", meta)
        artista = re.search(r"xesam:artist: (.+)", meta)
        if not titulo:
            return f"En {_nombre(p)} no sé qué suena."
        return f"Suena «{titulo.group(1).strip()}»" + (f", de {artista.group(1).strip()}" if artista else "") + "."
    metodo = {"pausar": "Pause", "seguir": "Play", "alternar": "PlayPause", "siguiente": "Next",
              "anterior": "Previous", "parar": "Stop"}[modo]
    rc, salida = ctx.sistema.ejecutar([q, p, _MPRIS, f"org.mpris.MediaPlayer2.Player.{metodo}"])
    if rc != 0:
        raise ErrorHabilidad(f"El reproductor no respondió: {salida[-120:]}")
    return {"pausar": "Pausado.", "seguir": "Sigo con la música.", "alternar": "Hecho.", "siguiente": "Siguiente canción.",
            "anterior": "Canción anterior.", "parar": "Música parada."}[modo] + f" ({_nombre(p)})"
