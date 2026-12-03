"""Los programas instalados, por lo que hacen y no por cómo se llaman.

«abre el editor de video» → el editor de video que tengas (Shotcut, Kdenlive…); si no tienes ninguno, ARIS lo dice.

Cada programa se describe a sí mismo en su ficha .desktop: categorías estándar (freedesktop: AudioVideoEditing,
WordProcessor, InstantMessaging…), nombre genérico («Video Editor»), descripción y palabras clave. Muchas fichas solo
están en inglés, así que lo que dices se compara también con su traducción (el diccionario de ARIS).

  fichas()                 los programas visibles del menú: [{ruta, nombre, categorias, texto}]
  por_lo_que_hace(t)       (cómo lo dijiste, [fichas que lo hacen, mejor primero], seguro) o None si no es un papel
"""
import functools
import glob
import os
import re
import sqlite3

from . import config
from .texto import clave

DIRS = ["/usr/share/applications", "/usr/local/share/applications", os.path.expanduser("~/.local/share/applications"),
        "/var/lib/flatpak/exports/share/applications",
        os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),
        "/var/lib/snapd/desktop/applications"]

_CAMPOS = ("Name", "GenericName", "Comment", "Keywords")


def _leer(ruta):
    datos, en_entrada = {}, False
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            for linea in f:
                linea = linea.strip()
                if linea.startswith("["):
                    if en_entrada:
                        break                      # [Desktop Action …]: acciones del programa, no el programa
                    en_entrada = linea == "[Desktop Entry]"
                    continue
                if en_entrada and "=" in linea:
                    k, v = linea.split("=", 1)
                    datos[k.strip()] = v.strip()
    except OSError:
        return None
    if datos.get("Type", "Application") != "Application" or datos.get("NoDisplay") == "true" \
            or datos.get("Hidden") == "true" or not datos.get("Name"):
        return None
    return datos


def _firma():
    return tuple((d, os.path.getmtime(d)) for d in DIRS if os.path.isdir(d))


@functools.lru_cache(maxsize=2)
def _fichas(firma):
    salida, vistos = [], set()
    for d, _ in firma:
        for ruta in sorted(glob.glob(os.path.join(d, "*.desktop"))):
            base = os.path.basename(ruta)
            if base in vistos:                    # la de tu usuario manda sobre la del sistema
                continue
            datos = _leer(ruta)
            if not datos:
                continue
            vistos.add(base)
            texto = " ".join(datos.get(f"{c}[es]", "") + " " + datos.get(c, "") for c in _CAMPOS)
            es = datos.get("Name[es]") or datos["Name"]
            salida.append({"ruta": ruta, "nombre": es if len(es) <= 28 else datos["Name"],   # GIMP, no su nombre largo
                           "categorias": {c for c in datos.get("Categories", "").split(";") if c},
                           "clase": (datos.get("StartupWMClass") or "").lower(),
                           "generico": clave(datos.get("GenericName[es]", "") + " " + datos.get("GenericName", "")),
                           "texto": clave(texto.replace(";", " "))})
    return salida


def fichas():
    return _fichas(_firma())


# Papeles habituales: (cómo se dice, cómo lo nombro, categorías — basta con que la ficha tenga TODAS las de un grupo —,
# palabras que lo delatan en su descripción). El orden importa: lo más concreto primero.
_PAPELES = [
    (r"editor(?:es)? de (?:video|videos|peliculas)|(?:programa|app|algo|aplicacion) para (?:editar|montar) (?:video|"
     r"videos)|montador de video|editor de montaje", "editor de video",
     [{"AudioVideoEditing", "Video"}], ["video editor", "editor de video", "video editing", "montaje de video"]),
    (r"editor(?:es)? de (?:audio|sonido|musica)|(?:programa|app|algo) para editar (?:audio|sonido|musica)",
     "editor de audio", [{"AudioVideoEditing", "Audio"}], ["audio editor", "sound editor", "editor de audio"]),
    (r"grabador(?:a)? de (?:la )?pantalla|(?:programa|app|algo) para grabar (?:la )?pantalla|grabar (?:la )?pantalla",
     "grabador de pantalla", [], ["screen recorder", "screencast", "grabador de pantalla", "screen recording"]),
    (r"grabador(?:a)? de (?:audio|voz|sonido)|grabadora", "grabador de audio", [{"Audio", "Recorder"}],
     ["sound recorder", "audio recorder", "voice recorder"]),
    (r"editor(?:es)? de (?:imagen|imagenes|fotos|fotografias)|(?:programa|app|algo) para (?:editar|retocar) "
     r"(?:fotos|imagenes)|el photoshop", "editor de imágenes", [{"RasterGraphics"}],
     ["image editor", "photo editor", "editor de imagen", "edite fotografias"]),
    (r"(?:programa|app|algo) (?:de|para) (?:dibujo|dibujar|disenar|diseno grafico)|editor (?:de )?vectorial",
     "programa de dibujo", [{"VectorGraphics"}, {"RasterGraphics"}], ["drawing", "illustration", "dibujo"]),
    (r"(?:editor|programa|app) (?:de )?(?:3d|modelado(?: 3d)?)", "programa de 3D", [{"3DGraphics"}], ["3d"]),
    (r"procesador(?:es)? de textos?|(?:el )?word|(?:programa|algo) para escribir documentos",
     "procesador de textos", [{"WordProcessor"}], ["word processor"]),
    (r"hojas? de calculo|(?:el )?excel", "hoja de cálculo", [{"Spreadsheet"}], ["spreadsheet"]),
    (r"(?:programa de )?presentaciones|(?:el )?powerpoint|diapositivas", "programa de presentaciones",
     [{"Presentation"}], ["presentation"]),
    (r"(?:programa|app|aplicacion|cliente) de (?:mensajeria|mensajes|chat)|(?:la )?mensajeria|el chat",
     "programa de mensajería", [{"InstantMessaging"}, {"Chat"}], ["messaging", "messenger"]),
    (r"(?:programa|app|cliente) de (?:videollamadas|videoconferencias?|reuniones)|videollamadas?",
     "programa de videollamadas", [{"VideoConference"}], ["video call", "videoconference", "meeting"]),
    (r"(?:cliente|programa|gestor) (?:de )?torrents?|(?:el )?torrent|gestor de descargas|programa de descargas",
     "programa de descargas", [{"P2P"}, {"FileTransfer"}], ["torrent", "download manager"]),
    (r"grabador(?:a)? de (?:discos|cd|cds|dvd|dvds)|(?:programa|algo) para (?:quemar|grabar) (?:un )?(?:cd|dvd|disco)",
     "grabador de discos", [{"DiscBurning"}], ["disc burning", "cd burner"]),
    (r"(?:la )?camara(?: web)?|(?:la )?webcam", "programa de cámara", [], ["webcam", "camera", "photo booth"]),
    (r"(?:un |algun |los |mis )?juegos?|(?:algo|programa) para jugar", "juego", [{"Game"}], []),
    (r"(?:editor|programa) de (?:codigo|programacion)|(?:el |un )?ide|entorno de desarrollo",
     "editor de código", [{"IDE"}, {"Development", "TextEditor"}], ["code editor", "ide"]),
    (r"(?:gestor|cliente|programa|editor|visor) de (?:bases? de datos|sql|sqlite|mysql)", "gestor de bases de datos",
     [{"Database"}], ["database", "sqlite", "sql client"]),
    (r"(?:compresor|descompresor)(?: de archivos)?|(?:programa|algo) para (?:comprimir|descomprimir)|el winrar|el zip",
     "compresor de archivos", [{"Archiving"}, {"Compression"}], ["archive manager", "archiver"]),
    (r"maquinas? virtual(?:es)?|(?:programa|algo) de virtualizacion|virtualizador", "programa de máquinas virtuales",
     [{"Emulator"}], ["virtual machine", "virtualization"]),
    (r"(?:programa|app|algo) (?:de|para) (?:escanear|escaner)|el escaner", "programa de escáner", [{"Scanning"}],
     ["scanner", "scan"]),
    (r"(?:cliente|programa|gestor) de (?:correo|email|mail)", "programa de correo", [{"Email"}], ["mail client"]),
    (r"(?:el )?reproductor(?: de (?:video|videos|peliculas|multimedia))?", "reproductor de video",
     [{"Video", "Player"}, {"AudioVideo", "Player"}], ["media player", "video player"]),
    (r"reproductor de (?:musica|audio|canciones)", "reproductor de música", [{"Audio", "Player"}], ["music player"]),
    (r"(?:el )?ajedrez", "juego de ajedrez", [], ["chess"]),
    (r"(?:el )?terminal|(?:la )?consola", "terminal", [{"TerminalEmulator"}], ["terminal"]),
    (r"(?:el )?navegador(?: web)?", "navegador web", [{"WebBrowser"}], ["web browser"]),
    (r"(?:el )?(?:explorador|gestor|administrador) de (?:archivos|carpetas|ficheros)", "explorador de archivos",
     [{"FileManager"}], ["file manager"]),
    (r"(?:el )?editor de (?:texto|textos|notas)|bloc de notas", "editor de texto", [{"TextEditor"}], ["text editor"]),
    (r"(?:la )?calculadora", "calculadora", [{"Calculator"}], ["calculator"]),
    (r"(?:el )?(?:monitor del sistema|administrador de tareas|gestor de tareas)", "monitor del sistema",
     [{"Monitor"}], ["system monitor", "task manager"]),
]

# Cuando ARIS no tiene el papel en la tabla: «el traductor», «un programa para hacer partituras»…
_CABEZA = re.compile(r"^(?:el |la |los |las |un |una |mi |mis |algun |alguna |algún )?(?:editor|editora|reproductor|"
                     r"grabador|grabadora|visor|lector|gestor|administrador|cliente|programa|aplicacion|app|herramienta|"
                     r"procesador|conversor|convertidor|descargador|traductor|simulador|emulador|generador|"
                     r"organizador|planificador|algo)\b(?:es)?(?: (?:de|para|que) (?P<que>.+))?$")
_RELLENO = {"de", "del", "para", "que", "el", "la", "los", "las", "un", "una", "y", "o", "en", "con", "mi", "mis", "a",
            "programa", "aplicacion", "app", "herramienta", "algo", "sirva", "sirve", "pueda", "hacer", "instalado",
            "tengo", "tenga"}


def _tiene(f, grupos, palabras):
    """Cuánto encaja: el primer grupo de categorías vale más que los siguientes; decirlo en su descripción suma."""
    cat = next((len(grupos) - i for i, g in enumerate(grupos) if g <= f["categorias"]), 0)
    dice = any(re.search(rf"\b{re.escape(p)}", f["texto"]) for p in palabras)
    return 2 * cat + dice


@functools.lru_cache(maxsize=256)
def _ingles(palabra):
    """Las traducciones más comunes de una palabra (diccionario de ARIS, solo lectura)."""
    ruta = os.path.join(config.DATOS_PROYECTO, "diccionarios", "diccionario.db")
    try:
        db = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
        try:
            filas = db.execute("SELECT en_clave FROM pares WHERE es_clave = ? ORDER BY orden LIMIT 6",
                               (palabra,)).fetchall()
        finally:
            db.close()
    except sqlite3.Error:
        return ()
    return tuple(dict.fromkeys(e for (e,) in filas if e and " " not in e))


def _raiz(p):
    return p[:max(4, len(p) - 2)] if len(p) > 5 else p


def _general(que):
    """Fichas cuya descripción dice todo lo que pediste (en español o traducido)."""
    palabras = [w for w in re.findall(r"[a-z0-9]+", que) if w not in _RELLENO and len(w) > 2]
    if not palabras:
        return []
    variantes = [{_raiz(w), *(_raiz(e) for e in _ingles(w))} for w in palabras]
    salida = []
    for f in fichas():
        palabras_f = f["texto"].split()
        aciertos = sum(any(x.startswith(v) for v in vs for x in palabras_f) for vs in variantes)
        if aciertos == len(variantes):
            en_generico = all(any(x.startswith(v) for v in vs for x in f["generico"].split()) for vs in variantes)
            salida.append((2 if en_generico else 1, f))
    salida.sort(key=lambda x: (-x[0], x[1]["nombre"].lower()))
    return [f for _, f in salida]


def por_lo_que_hace(texto):
    """(cómo lo nombro, [programas que lo hacen, mejor primero], seguro). None si lo dicho no es un papel sino un
    nombre («abre firefox»): entonces se busca por nombre como siempre. Lista vacía = no tienes ninguno. `seguro`:
    es un papel conocido (tabla); si no, puede que sea el nombre de algo y conviene buscarlo antes de decir que no."""
    k = clave(texto).strip()
    k = re.sub(r"^(?:el|la|los|las|un|una|mi|mis|algun|alguna)\s+", "", k)
    from .planificador import corregir
    for intento in dict.fromkeys((k, clave(corregir(k)))):     # «editor de nvideo» → «editor de video»
        for patron, nombre, grupos, palabras in _PAPELES:
            if re.fullmatch(patron, intento):
                puntuados = [(_tiene(f, grupos, palabras), f) for f in fichas()]
                buenos = sorted((x for x in puntuados if x[0]), key=lambda x: (-x[0], x[1]["nombre"].lower()))
                return nombre, [f for _, f in buenos], True
    m = _CABEZA.match(k)
    if m:
        return k, _general(m.group("que") or k), False
    return None


def es_su_ventana(f, w):
    """¿La ventana `w` (de ventanas.lista) es del programa de la ficha `f`?"""
    clase = w.get("clase", "")
    if not clase:
        return False
    nombres = {f["clase"], os.path.splitext(os.path.basename(f["ruta"]))[0].lower(),
               os.path.splitext(os.path.basename(f["ruta"]))[0].split(".")[-1].lower(), clave(f["nombre"])}
    return any(n and n in clase.split() for n in nombres) or any(n and n in clase for n in nombres if len(n) > 4)
