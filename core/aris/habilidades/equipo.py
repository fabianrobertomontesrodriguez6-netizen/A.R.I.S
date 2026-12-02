"""Programas, volumen y estado del equipo."""
import os
import re

from ..texto import a_numero, clave
from . import AMARILLO, ROJO, ErrorHabilidad, habilidad, variar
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


@habilidad("abrir", "abrir un programa, archivo o carpeta", "abre firefox", requiere=True,
           accion=True)
def abrir(ctx, objetivo):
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


@habilidad("cerrar", "cerrar un programa", "cierra firefox", nivel=AMARILLO)
def cerrar(ctx, programa=None):
    if not programa:
        programa = ctx.ultimo_abierto
        if not programa:
            raise ErrorHabilidad("¿Qué cierro? Dime, por ejemplo, «cierra firefox».")
    nombres = _nombres_proceso(ctx, programa)
    if not nombres or any(n in _PROTEGIDOS for n in nombres):
        raise ErrorHabilidad(f"No voy a cerrar «{programa}»: es parte del sistema o de mí misma.")
    for nombre in nombres:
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
