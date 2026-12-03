"""Programas, volumen y estado del equipo."""
import os
import re

from ..texto import a_numero, clave
from . import AMARILLO, ROJO, ErrorHabilidad, Respuesta, habilidad, variar
from .archivos import buscar_en_disco, listar_resultados

_ARTICULO = re.compile(
    r"^(?:el programa|la aplicaci[oó]n|la app|el archivo|la carpeta|el|la|los|las) ", re.I)
_PROTEGIDOS = {"python", "python3", "aris", "systemd", "init", "xorg", "x", "bash", "sh",
               "dbus-daemon", "pipewire", "pulseaudio", "wireplumber"}


# «abre X» lanza programas, no órdenes del sistema: «abre poweroff» no debe apagar el PC sin preguntar.
_NO_LANZAR = {"poweroff", "reboot", "shutdown", "halt", "systemctl", "loginctl", "init", "telinit", "rm", "dd",
              "shred", "wipefs", "mkfs", "fdisk", "sfdisk", "parted", "sudo", "su", "pkexec", "doas", "kill",
              "killall", "pkill", "chmod", "chown", "mv", "cp", "ln", "truncate", "crontab", "passwd", "userdel"}
_DIRS_ADMIN = {"/sbin", "/usr/sbin", "/usr/local/sbin"}
_ABRIENDO = ["Abriendo {x}.", "Ahí tienes {x}.", "Enseguida: {x}.", "Listo, abro {x}."]
_CERRADO = ["He cerrado {x}.", "{X} cerrado.", "Listo, cerré {x}."]


def _lanzable(ruta):
    nombre = os.path.basename(os.path.realpath(ruta))
    return not (nombre in _NO_LANZAR or nombre.startswith("mkfs") or os.path.dirname(ruta) in _DIRS_ADMIN)


_CARPETAS_XDG = {"descargas": "DOWNLOAD", "documentos": "DOCUMENTS", "imagenes": "PICTURES",
                 "fotos": "PICTURES", "musica": "MUSIC", "videos": "VIDEOS", "escritorio": "DESKTOP",
                 "plantillas": "TEMPLATES"}


def carpetas_usuario(home):
    """Carpetas estándar (Descargas, Documentos...) según ~/.config/user-dirs.dirs."""
    rutas = {}
    try:
        with open(os.path.join(home, ".config", "user-dirs.dirs"), encoding="utf-8") as f:
            for linea in f:
                m = re.match(r'XDG_(\w+)_DIR="(.*)"', linea.strip())
                if m:
                    rutas[m.group(1)] = m.group(2).replace("$HOME", home)
    except OSError:
        pass
    return {nombre: rutas[xdg] for nombre, xdg in _CARPETAS_XDG.items()
            if xdg in rutas and os.path.isdir(rutas[xdg])}


def _alias(ctx):
    from .proyectos import raiz_proyectos
    home = ctx.raiz_busqueda
    proyectos = ["xdg-open", raiz_proyectos(ctx)]
    a = {"navegador": ["x-www-browser"], "terminal": ["x-terminal-emulator"],
         "consola": ["x-terminal-emulator"], "archivos": ["xdg-open", home],
         "gestor de archivos": ["xdg-open", home], "carpeta personal": ["xdg-open", home],
         "visual studio code": ["code"], "vscode": ["code"], "vs code": ["code"], "visual studio": ["code"],
         "editor de codigo": ["code"], "editor": ["code"],
         "mis proyectos": proyectos, "proyectos": proyectos, "carpeta de proyectos": proyectos}
    for nombre, ruta in carpetas_usuario(home).items():
        a[nombre] = a["mis " + nombre] = ["xdg-open", ruta]
    if ctx.biblioteca and ctx.biblioteca.carpeta:
        for k in ("biblioteca", "mi biblioteca", "carpeta de libros", "mis libros"):
            a[k] = ["xdg-open", ctx.biblioteca.carpeta]
    return a


# Programas por lo que hacen: «el explorador de archivos» es el que tu sistema usa para abrir carpetas (Dolphin),
# «la consola» tu terminal (Konsole)… Se pregunta al sistema (xdg-mime, kdeglobals): si cambias de programa, ARIS
# lo sigue sin tocar nada.
_PAPELES = [
    (r"(?:explorador|gestor|administrador|navegador|visor) de (?:archivos|carpetas|ficheros)|explorador|"
     r"gestor de archivos|mis archivos|los archivos|el finder", ("mime", "inode/directory")),
    (r"terminal|consola|la shell|bash|linea de comandos|linea de ordenes|prompt", ("terminal", None)),
    (r"navegador(?: web)?|(?:el )?internet|browser|explorador web", ("mime", "x-scheme-handler/https")),
    (r"editor de texto|bloc de notas|editor de notas|block de notas", ("mime", "text/plain")),
    (r"editor de codigo|el ide|editor de programacion", ("orden", ["code"])),
    (r"(?:visor|lector) de (?:pdf|documentos)|el lector de pdf", ("mime", "application/pdf")),
    (r"reproductor(?: de (?:video|videos|peliculas))?|reproductor de video", ("mime", "video/mp4")),
    (r"reproductor de musica|(?:la )?musica", ("mime", "audio/x-vorbis+ogg")),
    (r"(?:visor|galeria) de (?:imagenes|fotos)|las fotos|la galeria", ("mime", "image/png")),
    (r"(?:el )?(?:gestor|cliente|programa) de correo|el correo|el email|el mail", ("mime", "x-scheme-handler/mailto")),
    (r"calculadora", ("orden", ["kcalc", "gnome-calculator", "qalculate-qt", "galculator"])),
    (r"(?:la )?configuracion(?: del sistema)?|(?:los )?ajustes(?: del sistema)?|preferencias del sistema",
     ("orden", ["systemsettings", "gnome-control-center"])),
    (r"monitor del sistema|administrador de tareas|gestor de tareas|el task manager",
     ("orden", ["plasma-systemmonitor", "ksysguard", "gnome-system-monitor"])),
    (r"tienda(?: de (?:aplicaciones|apps|programas))?|el discover", ("orden", ["plasma-discover", "gnome-software"])),
    (r"captura(?:dor)? de pantalla|spectacle", ("orden", ["spectacle"])),
]


def _desktop(nombre):
    for d in (os.path.expanduser("~/.local/share/applications"), "/usr/share/applications",
              "/var/lib/flatpak/exports/share/applications", "/var/lib/snapd/desktop/applications"):
        r = os.path.join(d, nombre)
        if os.path.isfile(r):
            return r
    return None


def _terminal(ctx):
    try:
        with open(os.path.expanduser("~/.config/kdeglobals"), encoding="utf-8") as f:
            m = re.search(r"(?m)^TerminalApplication=(\S+)", f.read())
        if m and ctx.sistema.existe(m.group(1)):
            return m.group(1)
    except OSError:
        pass
    return next((t for t in ("konsole", "gnome-terminal", "xfce4-terminal", "kitty", "alacritty", "x-terminal-emulator")
                 if ctx.sistema.existe(t)), None)


def por_su_papel(ctx, texto):
    """(orden para lanzarlo, nombre bonito) del programa que hace eso, o None."""
    k = clave(_ARTICULO.sub("", texto)).strip()
    for patron, (tipo, valor) in _PAPELES:
        if not re.fullmatch(rf"(?:el |la |los |las |mi |un |una )?(?:{patron})", k):
            continue
        if tipo == "terminal":
            t = _terminal(ctx)
            return ([t], t) if t else None
        if tipo == "orden":
            exe = next((o for o in valor if ctx.sistema.existe(o)), None)
            return ([exe], exe) if exe else None
        rc, app = ctx.sistema.ejecutar(["xdg-mime", "query", "default", valor])
        ruta = _desktop(app.strip()) if rc == 0 and app.strip() else None
        if ruta:
            nombre = re.sub(r"(?i)^org\.\w+\.|application_\w+|\.desktop$", "", os.path.basename(ruta))
            if valor == "inode/directory":
                return (["gio", "launch", ruta, ctx.raiz_busqueda], nombre.lower())
            return (["gio", "launch", ruta], nombre.lower())
    return None


def _por_lo_que_hace(ctx, objetivo):
    """«el editor de video» → el que tengas instalado; si no tienes ninguno, lo digo (y no busco archivos)."""
    from .. import aplicaciones
    if not hasattr(ctx.sistema, "aplicaciones") or type(ctx.sistema).__module__ != "aris.sistema":
        return None                              # en las pruebas, el sistema es falso: no miro el PC de verdad
    hallado = aplicaciones.por_lo_que_hace(objetivo)
    if not hallado:
        return None
    papel, apps, seguro = hallado
    if not apps:
        if not seguro:
            ctx.ninguno = papel                  # quizá es el nombre de algo: lo busco y, si no, te lo digo
            return None
        ctx.oferta = {"pregunta": f"¿Quieres que busque qué {papel} puedes instalar?", "intencion": "buscar_web",
                      "params": {"q": f"mejor {papel} gratis para linux"}}
        raise ErrorHabilidad(f"No tienes ningún {papel} instalado.")
    elegida = apps[0]
    ctx.sistema.lanzar(["gio", "launch", elegida["ruta"]])
    ctx.ultimo_abierto = elegida["nombre"]
    ctx.eleccion = elegida["nombre"]
    if len(apps) > 1:                            # la opción B del plan: el segundo que hace lo mismo
        ctx.alternativa = {"ruta": apps[1]["ruta"], "nombre": apps[1]["nombre"]}
    otros = [a["nombre"] for a in apps[1:4]]
    extra = f" También tienes {', '.join(otros[:-1]) + ' y ' + otros[-1] if len(otros) > 1 else otros[0]}." if otros else ""
    return Respuesta(f"Abriendo {elegida['nombre']} ({papel}).{extra}", voz=f"Abriendo {elegida['nombre']}.")


def _otra_del_papel(ctx, objetivo, lanzado):
    """«el editor de código» tiene un atajo fijo (code): la opción B del plan es otro programa que hace lo mismo."""
    from .. import aplicaciones
    if not hasattr(ctx.sistema, "aplicaciones") or type(ctx.sistema).__module__ != "aris.sistema":
        return
    try:
        hallado = aplicaciones.por_lo_que_hace(objetivo)
    except Exception:
        return
    if not hallado or not hallado[1]:
        return
    base = os.path.basename(lanzado).lower().removesuffix(".desktop")
    propia = next((f for f in hallado[1] if f["ruta"] == lanzado or base in (f.get("clase") or "") or
                   base == os.path.basename(f["ruta"]).lower().removesuffix(".desktop").split(".")[-1]), None)
    ctx.eleccion = propia["nombre"] if propia else base
    otra = next((f for f in hallado[1] if f is not propia), None)
    if otra:
        ctx.alternativa = {"ruta": otra["ruta"], "nombre": otra["nombre"]}


def lanzar_ficha(ctx, objetivo):
    """«abre /usr/share/applications/org.kde.kate.desktop»: la opción B de un plan apunta al programa por su ficha."""
    ruta = os.path.expanduser(str(objetivo or "").strip())
    if not (ruta.endswith(".desktop") and os.path.isfile(ruta)):
        return None
    from .. import aplicaciones
    nombre = next((f["nombre"] for f in aplicaciones.fichas() if f["ruta"] == ruta),
                  os.path.basename(ruta)[:-8])
    ctx.sistema.lanzar(["gio", "launch", ruta])
    ctx.ultimo_abierto = ctx.eleccion = nombre
    return f"Abriendo {nombre}."


_ES_DOCUMENTO = re.compile(r"(?i)\b(?:documento|(?<!de )archivo|fichero|(?<!de )pdf|libro|que esta en|que está en|esta en|está en)\b"
                           r"|\.[a-z0-9]{1,5}\b|/")


@habilidad("abrir", "abrir un programa, archivo o carpeta", "abre firefox", requiere=True,
           accion=True)
def abrir(ctx, objetivo):
    from .trabajo import abrir_archivo
    # «abre el explorador de archivos en /home/rocko/documents»: el gestor de archivos en esa carpeta (antes buscaba
    # un archivo llamado «explorador de archivos»)
    m = re.match(r"(?i)^(?:el |la |mi )?(?:explorador|gestor|administrador|navegador|visor) de (?:archivos|ficheros|carpetas)"
                 r"|^(?:dolphin|nautilus|thunar|nemo)\b", objetivo.strip())
    if m:
        resto = re.sub(r"(?i)^\s*(?:en|de|dentro de|sobre)\s+(?:la carpeta\s+)?", "", objetivo.strip()[m.end():]).strip()
        from .. import planificador
        carpeta = (planificador.ruta_hablada(resto) if resto else None) or (ctx.raiz_busqueda if not resto else None)
        if not carpeta:
            raise ErrorHabilidad(f"No encuentro la carpeta «{resto}».")
        from .codigo import fijar_carpeta_trabajo
        fijar_carpeta_trabajo(ctx, carpeta)
        ctx.sistema.lanzar(["xdg-open", carpeta])
        ctx.ultimo_abierto = "gestor de archivos"
        return f"Abriendo el gestor de archivos en {carpeta}."
    ficha = lanzar_ficha(ctx, objetivo)
    if ficha:
        return ficha
    if _ES_DOCUMENTO.search(objetivo) and not os.path.isdir(os.path.expanduser(objetivo.strip())):
        return abrir_archivo(ctx, objetivo)      # «abre el documento X que está en descargas»: por parecido
    papel = por_su_papel(ctx, objetivo)
    if papel:
        orden, nombre = papel
        ctx.sistema.lanzar(orden)
        ctx.ultimo_abierto = nombre
        _otra_del_papel(ctx, objetivo, orden[2] if orden[0] == "gio" else orden[0])
        return f"Abriendo {nombre}."
    ctx.ninguno = None
    tuyo = clave(_ARTICULO.sub("", objetivo).strip()) in _alias(ctx)     # lo que tú me enseñaste manda
    respuesta = None if tuyo else _por_lo_que_hace(ctx, objetivo)
    if respuesta:
        return respuesta
    obj = _ARTICULO.sub("", objetivo).strip()
    obj = re.sub(r"(?i)^(?:(?:la|mi) )?carpeta (?=\S)", "", obj) or obj
    obj = re.sub(r"(?i)^de (?=\S)", "", obj) or obj
    k = clave(obj)
    ctx.ultimo_abierto = obj
    alias = _alias(ctx).get(k)
    ruta = os.path.expanduser(obj)
    from .codigo import fijar_carpeta_trabajo     # abrir una carpeta = trabajar en ella
    if os.path.isabs(ruta) and os.path.isdir(ruta):
        fijar_carpeta_trabajo(ctx, ruta)
    elif alias and len(alias) > 1 and os.path.isdir(alias[-1]) and alias[-1] != ctx.raiz_busqueda:
        fijar_carpeta_trabajo(ctx, alias[-1])
    if alias and ctx.sistema.existe(alias[0]):
        ctx.sistema.lanzar(alias)
        _otra_del_papel(ctx, objetivo, alias[0])
        return variar(ctx, _ABRIENDO, x=obj)
    if os.path.isabs(ruta) and os.path.exists(ruta):
        ctx.sistema.lanzar(["xdg-open", ruta])
        return f"Abriendo {ruta}."
    exe = ctx.sistema.existe(k) or ctx.sistema.existe(k.replace(" ", "-"))
    if exe and not _lanzable(exe):
        raise ErrorHabilidad(f"No abro «{obj}»: es una orden del sistema, no un programa.")
    if exe:
        ctx.sistema.lanzar([exe])
        return variar(ctx, _ABRIENDO, x=obj)
    apps = ctx.sistema.aplicaciones()
    candidatas = [apps[k]] if k in apps else sorted(
        {r for nombre, r in apps.items() if k in nombre.split() or nombre.startswith(k + " ")})
    if len(candidatas) == 1:
        ctx.sistema.lanzar(["gio", "launch", candidatas[0]])
        return variar(ctx, _ABRIENDO, x=obj)
    encontrados = buscar_en_disco(ctx, obj)
    if len(encontrados) == 1:
        fijar_carpeta_trabajo(ctx, encontrados[0])
        ctx.sistema.lanzar(["xdg-open", encontrados[0]])
        return f"Abriendo {encontrados[0]}."
    if encontrados:
        return listar_resultados(ctx, encontrados, f"Hay varios «{obj}»")
    try:
        return abrir_archivo(ctx, objetivo)      # quizá con erratas o con otras palabras
    except ErrorHabilidad:
        pass
    if getattr(ctx, "ninguno", None):
        raise ErrorHabilidad(f"No tienes ningún {ctx.ninguno} instalado, ni encontré nada que se llame así.")
    raise ErrorHabilidad(f"No encontré ningún programa ni archivo llamado «{obj}».")


def _nombres_proceso(ctx, programa):
    """Nombres con los que puede correr un programa: «vscode» corre como «code»,
    «terminal» como el emulador que haya instalado..."""
    k = clave(_ARTICULO.sub("", programa))
    nombres = []
    alias = _alias(ctx).get(k)
    for orden in ([alias[0]] if alias and alias[0] != "xdg-open" else []) + [k, k.replace(" ", "-")]:
        exe = ctx.sistema.existe(orden)
        if exe:
            nombres.append(os.path.basename(os.path.realpath(exe)))
    nombres += [k.replace(" ", "-"), k.replace(" ", "")]
    # pkill -x compara con el nombre del proceso, que el núcleo corta a 15 caracteres
    return list(dict.fromkeys(n[:15] for n in nombres if n))


def _con_claude_dentro():
    """Procesos (y sus padres) donde corre una sesión de Claude Code: la terminal donde Fabián trabaja conmigo no se
    cierra nunca por un «cierra la consola»."""
    padres, claude = {}, []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/stat") as f:
                campos = f.read().rsplit(")", 1)[1].split()
            padres[int(d)] = int(campos[1])
            with open(f"/proc/{d}/comm") as f:
                if f.read().strip() == "claude":
                    claude.append(int(d))
        except (OSError, IndexError, ValueError):
            continue
    salida = set()
    for pid in claude:
        while pid > 1 and pid not in salida:
            salida.add(pid)
            pid = padres.get(pid, 0)
    return salida


def _cerrar_por_lo_que_hace(ctx, programa):
    """«cierra el editor de video» → cierra las ventanas de Shotcut, como si pulsaras la X (te deja guardar)."""
    from .. import aplicaciones, ventanas
    if type(ctx.sistema).__module__ != "aris.sistema":
        return None
    hallado = aplicaciones.por_lo_que_hace(programa)
    if not hallado or not hallado[1]:
        return None
    papel, apps, _ = hallado
    try:
        abiertas = ventanas.lista()
    except ventanas.SinVentanas:
        return None
    cerradas, intocables = [], _con_claude_dentro() | {os.getpid()}
    for f in apps:
        mias = [w for w in abiertas if aplicaciones.es_su_ventana(f, w) and w.get("pid") not in intocables
                and not set(w["clase"].split()) & _PROTEGIDOS]
        if mias:
            for w in mias:
                ventanas.cerrar(w)
            cerradas.append(f["nombre"])
    if not cerradas:
        if any(aplicaciones.es_su_ventana(f, w) and w.get("pid") in intocables for f in apps for w in abiertas):
            raise ErrorHabilidad(f"El único {papel} abierto es donde trabajas con Claude; ese no lo cierro.")
        raise ErrorHabilidad(f"No tienes ningún {papel} abierto.")
    if ctx.ultimo_abierto in cerradas:
        ctx.ultimo_abierto = None
    return f"Cerré {' y '.join(cerradas)}."


@habilidad("cerrar", "cerrar un programa", "cierra firefox", nivel=AMARILLO)
def cerrar(ctx, programa=None):
    if not programa:
        programa = ctx.ultimo_abierto
        if not programa:
            raise ErrorHabilidad("¿Qué cierro? Dime, por ejemplo, «cierra firefox».")
    por_papel = _cerrar_por_lo_que_hace(ctx, programa)
    if por_papel:
        return por_papel
    nombres = _nombres_proceso(ctx, programa)
    if not nombres or any(n in _PROTEGIDOS for n in nombres):
        raise ErrorHabilidad(f"No voy a cerrar «{programa}»: es parte del sistema o de mí misma.")
    intocables = _con_claude_dentro() if type(ctx.sistema).__module__ == "aris.sistema" else set()
    for nombre in nombres:
        if intocables:
            rc, salida = ctx.sistema.ejecutar(["pgrep", "-u", str(os.getuid()), "-x", nombre])
            pids = [p for p in salida.split() if p.isdigit() and int(p) not in intocables] if rc == 0 else []
            rc = ctx.sistema.ejecutar(["kill", *pids])[0] if pids else (1 if rc != 0 else 2)
            if rc == 2:
                raise ErrorHabilidad(f"No cierro «{programa}»: ahí está abierta tu sesión de trabajo con Claude.")
        else:
            rc, _ = ctx.sistema.ejecutar(["pkill", "-u", str(os.getuid()), "-x", nombre])
        if rc == 0:
            if ctx.ultimo_abierto and clave(ctx.ultimo_abierto) == clave(programa):
                ctx.ultimo_abierto = None
            return variar(ctx, _CERRADO, x=programa, X=programa[:1].upper() + programa[1:])
    raise ErrorHabilidad(f"No hay ningún programa abierto llamado «{programa}».")


@habilidad("volumen", "cambiar el volumen", "sube el volumen", requiere=True, accion=True)
def volumen(ctx, modo, n=None):
    try:
        cantidad = min(a_numero(n), 100) if n is not None else 10
    except ValueError:
        raise ErrorHabilidad("No entendí cuánto volumen.") from None
    if modo in ("silenciar", "sonar"):
        args = ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if modo == "silenciar" else "0"]
        dicho = "Silenciado." if modo == "silenciar" else "Sonido activado."
    else:
        valor = {"subir": f"+{cantidad}%", "bajar": f"-{cantidad}%", "fijar": f"{cantidad}%"}[modo]
        args = ["pactl", "set-sink-volume", "@DEFAULT_SINK@", valor]
        dicho = {"subir": f"Volumen subido {cantidad} por ciento.",
                 "bajar": f"Volumen bajado {cantidad} por ciento.",
                 "fijar": f"Volumen al {cantidad} por ciento."}[modo]
    rc, salida = ctx.sistema.ejecutar(args)
    if rc != 0:
        raise ErrorHabilidad(f"No pude cambiar el volumen: {salida}")
    return dicho


@habilidad("estado", "decir cómo está el equipo", "cómo está el sistema")
def estado(ctx):
    e = ctx.sistema.estado()
    partes = []
    if "bateria" in e:
        partes.append(f"batería al {e['bateria']} por ciento"
                      + (", cargando" if e.get("cargando") else ""))
    if "ram_libre_gb" in e:
        partes.append(f"{e['ram_libre_gb']:.1f} de {e['ram_total_gb']:.1f} gigas de memoria libres")
    if "disco_libre_gb" in e:
        partes.append(f"{e['disco_libre_gb']:.0f} gigas libres en disco")
    if "carga" in e:
        uso = e["carga"] / e["nucleos"]
        partes.append("el procesador está " + (
            "tranquilo" if uso < 0.5 else "ocupado" if uso < 1 else "saturado"))
    if not partes:
        raise ErrorHabilidad("No pude leer el estado del equipo.")
    return (", ".join(partes) + ".").capitalize()


def _preparar_avion(ctx, activar="si"):
    activar = "no" if str(activar).lower() in ("no", "false", "0") else "si"
    return {"activar": activar}, ("activar el modo avión (apagar el wifi y la red móvil)" if activar == "si"
                                  else "quitar el modo avión (volver a encender el wifi)")


@habilidad("modo_avion", "activar o quitar el modo avión", "pon el modo avión", nivel=ROJO,
           preparar=_preparar_avion)
def modo_avion(ctx, activar="si"):
    """Toca la red: espera tu aprobación (nivel rojo)."""
    encender = str(activar).lower() in ("no", "false", "0")
    if not ctx.sistema.existe("nmcli"):
        raise ErrorHabilidad("No encuentro NetworkManager (nmcli) para cambiar la red.")
    rc, salida = ctx.sistema.ejecutar(["nmcli", "radio", "all", "on" if encender else "off"])
    if rc != 0:
        raise ErrorHabilidad(f"No pude cambiar la red: {salida}")
    return "Modo avión quitado: el wifi vuelve a estar encendido." if encender else \
        "Modo avión activado: wifi y red móvil apagados."
