"""Lo del día a día de Fabián: crear archivos donde diga, abrir documentos en pantalla completa, leérselos, copiarlos a
la biblioteca y apagar o cerrar la sesión. El planificador (planificador.py) las encadena cuando pide varias a la vez.

`ctx.objeto` es «eso» de lo que hablamos: el último archivo que abrí, creé o encontré (y su ventana). Así «ábrelo»,
«pónmelo en pantalla completa», «léemelo» o «cópiatelo» saben a qué se refieren.
"""
import os
import re
import shutil
import time

from .. import config, planificador, ventanas
from ..texto import clave
from . import AMARILLO, ROJO, ErrorHabilidad, Respuesta, habilidad

_PERMITIDAS = (os.path.expanduser("~"), "/media/" + os.path.basename(os.path.expanduser("~")))

_CODIGO = {".php", ".py", ".js", ".ts", ".css", ".html", ".sql", ".sh", ".json", ".cs", ".java", ".c", ".cpp", ".rs",
           ".go", ".rb", ".md", ".txt", ".yml", ".yaml", ".toml", ".ini", ".env", ".xml"}

_PLANTILLAS = {
    ".php": "<?php\n\n",
    ".py": "#!/usr/bin/env python3\n\n\ndef main():\n    pass\n\n\nif __name__ == \"__main__\":\n    main()\n",
    ".html": "<!DOCTYPE html>\n<html lang=\"es\">\n<head>\n    <meta charset=\"UTF-8\">\n    <title>{nombre}</title>\n"
             "</head>\n<body>\n\n</body>\n</html>\n",
    ".js": "", ".css": "", ".md": "# {nombre}\n\n", ".sh": "#!/usr/bin/env bash\nset -euo pipefail\n\n",
    ".sql": "-- {nombre}\n\n", ".json": "{{}}\n", ".txt": "",
}


def objeto(ctx):
    return getattr(ctx, "objeto", None) or {}


def fijar_objeto(ctx, ruta, ventana=None):
    ctx.objeto = {"ruta": ruta, "ventana": ventana}
    from .codigo import fijar_carpeta_trabajo
    try:
        fijar_carpeta_trabajo(ctx, ruta if os.path.isdir(ruta) else os.path.dirname(ruta))
    except Exception:
        pass


def _dentro(ruta, carpeta):
    r, c = os.path.realpath(ruta), os.path.realpath(carpeta)
    return r == c or r.startswith(c.rstrip(os.sep) + os.sep)


def _permitida(ruta):
    real = os.path.realpath(ruta)
    return any(real == p or real.startswith(p + os.sep) for p in _PERMITIDAS)


def encontrar(ctx, texto, carpeta=None):
    """La ruta real de lo que dijo («el documento Fundamentos… que está en /home/descargas», «eso»)."""
    t = (texto or "").strip()
    ctx.aviso_lugar = None
    if not t or re.fullmatch(r"(?i)(?:lo|la|eso|esto|ese|este|esa|el archivo|el documento|ese archivo|ese documento)", t):
        r = objeto(ctx).get("ruta")
        if r and os.path.exists(r):
            return r
        raise ErrorHabilidad("¿Qué archivo? No tengo ninguno a mano.")
    if t.startswith(("/", "~")) and os.path.isfile(os.path.expanduser(t)):
        return os.path.expanduser(t)            # una ruta entera, aunque tenga espacios (la opción B de un plan)
    directo = os.path.expanduser(re.sub(r"\s.*", "", t)) if t.startswith(("/", "~")) else None
    if directo and os.path.isfile(directo):
        return directo
    donde = carpeta or planificador.ruta_hablada(t)
    if getattr(ctx, "pista_manda", False) and getattr(ctx, "pista_carpeta", None):
        donde = ctx.pista_carpeta          # «cierto, está en /home/documentos/cosas»: esa manda
    nombre = re.sub(r"(?i)\b(?:que )?(?:esta|está|estan|están|lo tengo|lo tienes|se encuentra|guardado)?\s*"
                    r"(?:en|dentro de)\s+(?:la carpeta\s+|el disco\s+|la particion\s+|la partición\s+)?\S+.*$", "", t)
    nombre = re.sub(r"(?i)^(?:el|la|los|las|mi|un|una)\s+(?:documento|archivo|fichero|pdf|libro)?\s*", "", nombre).strip()
    carpetas = [donde] if donde else []
    pista = getattr(ctx, "pista_carpeta", None)
    if pista and pista not in carpetas:
        carpetas.append(pista)
    carpetas += [os.path.join(planificador.HOME, c) for c in ("Downloads", "Documents", "Desktop")]
    carpetas.append(planificador.HOME)
    vistos = []
    for c in dict.fromkeys(carpetas):
        hallados = planificador.archivo_parecido(nombre or t, [c], profundidad=2 if c == planificador.HOME else 3)
        if hallados:
            mejor = hallados[0]
            empatados = [h for h in hallados if h[0] >= mejor[0] - 0.02]
            if len(empatados) == 1 or mejor[0] >= 0.99:
                ctx.eleccion = os.path.basename(mejor[1])
                otro = next((r for _, r in hallados[1:] if r != mejor[1] and os.path.isfile(r)), None)
                if otro:                        # la opción B del plan: el segundo archivo más parecido
                    ctx.alternativa = {"ruta": otro, "nombre": os.path.basename(otro)}
                if donde and not _dentro(mejor[1], donde):
                    ctx.aviso_lugar = f"En {donde} no estaba; lo encontré en {os.path.dirname(mejor[1])}."
                return mejor[1]
            vistos = empatados
            break
    if vistos:
        # El mismo archivo en varios formatos (.docx y .pdf): si dijiste cuál, ese; si no, pregunto «la de pdf…»
        quiere = (".pdf",) if re.search(r"(?i)\bpdf\b", t) else (".docx", ".doc", ".odt") \
            if re.search(r"(?i)\b(?:word|docx)\b", t) else None
        raices = {os.path.splitext(r)[0] for _, r in vistos}
        if quiere and len(raices) == 1:
            elegido = next((r for _, r in vistos if r.lower().endswith(quiere)), None)
            if elegido:
                return elegido
        from .archivos import listar_resultados
        if len(raices) == 1:
            listar_resultados(ctx, [r for _, r in vistos[:6]], "")
            formatos = " o ".join(os.path.splitext(r)[1].lstrip(".").upper() for _, r in vistos[:3])
            raise ErrorHabilidad(f"Tengo «{os.path.basename(raices.pop())}» en {formatos}. ¿Cuál abro? "
                                 "(«la de pdf», «la de word»)")
        raise ErrorHabilidad(listar_resultados(ctx, [r for _, r in vistos[:6]], f"Hay varios parecidos a «{nombre}»"))
    lugar = f" en {donde}" if donde else ""
    raise ErrorHabilidad(f"No encontré «{nombre or t}»{lugar}. ¿En qué carpeta está?")


@habilidad("abrir_archivo", "abrir un archivo o documento", "abre el documento fundamentos que está en descargas",
           requiere=True)
def abrir_archivo(ctx, que, completa=False):
    from .equipo import lanzar_ficha
    ficha = lanzar_ficha(ctx, que)
    if ficha:
        return ficha
    try:
        ruta = encontrar(ctx, que)
    except ErrorHabilidad:
        o = objeto(ctx).get("ruta")      # «abre el índice php» justo después de crear fundamentos.php
        ext = os.path.splitext(o or "")[1].lstrip(".").lower()
        if not (o and ext and re.search(rf"\b{ext}\b", clave(que)) and os.path.exists(o)):
            raise
        ruta = o
    if os.path.splitext(ruta)[1].lower() in _CODIGO:
        from .proyectos import abrir_en_editor
        editor = abrir_en_editor(ctx, ruta)
        fijar_objeto(ctx, ruta)
        aviso = getattr(ctx, "aviso_lugar", None)
        return f"Abrí {os.path.basename(ruta)} en {editor}." + (f" {aviso}" if aviso else "")
    antes, ya_abierto = set(), False
    try:
        vivas = ventanas.lista()
        antes = {w["id"] for w in vivas}
        ya_abierto = any(_parecido_ventana(ruta, w) >= 0.5 for w in vivas)
    except ventanas.SinVentanas:
        pass
    ctx.sistema.lanzar(["xdg-open", ruta])
    v = None
    try:
        v = ventanas.esperar_nueva(antes, lambda w: _parecido_ventana(ruta, w) > 0, tiempo=3 if ya_abierto else 12)
        if not v:                        # el programa ya estaba abierto y reutilizó su ventana
            v = max(ventanas.lista(), key=lambda w: _parecido_ventana(ruta, w), default=None)
            if v and _parecido_ventana(ruta, v) < 0.5:
                v = None
    except ventanas.SinVentanas:
        pass
    fijar_objeto(ctx, ruta, v)
    aviso = getattr(ctx, "aviso_lugar", None)
    texto = f"Abrí {os.path.basename(ruta)} ({os.path.dirname(ruta)})." + (f" {aviso}" if aviso else "")
    if completa and v:
        ventanas.pantalla_completa(v)
        texto += " En pantalla completa."
    return Respuesta(texto, voz=f"Abrí {_bonito(ruta)}." + (f" {aviso}" if aviso else ""))


def _palabras_nombre(t):
    return {str(int(w)) if w.isdigit() else w for w in re.findall(r"[a-z0-9]+", clave(t)) if len(w) > 2 or w.isdigit()}


def _parecido_ventana(ruta, w):
    """Qué parte de las palabras del nombre del archivo sale en el título de la ventana (0 a 1). Un número distinto
    (bloque 5 ≠ bloque 7) la descarta."""
    archivo = _palabras_nombre(os.path.splitext(os.path.basename(ruta))[0])
    titulo = _palabras_nombre(w.get("titulo", ""))
    if not archivo or not titulo:
        return 0.0
    if os.path.basename(ruta).lower() in w.get("titulo", "").lower():
        return 1.0
    nums_t = {x for x in titulo if x.isdigit()}
    if nums_t and any(x.isdigit() and x not in nums_t for x in archivo):
        return 0.0
    return len(archivo & titulo) / len(archivo)


def _bonito(ruta):
    return re.sub(r"[-_]+", " ", os.path.splitext(os.path.basename(ruta))[0])


@habilidad("pantalla_completa", "poner una ventana en pantalla completa", "ponlo en pantalla completa", accion=True)
def pantalla_completa(ctx, quitar=None):
    v = objeto(ctx).get("ventana")
    try:
        vivas = {w["id"]: w for w in ventanas.lista()}
        v = vivas.get(v["id"]) if v else None
        if not v and getattr(ctx, "en_plan", False):
            raise ErrorHabilidad("No tengo la ventana de lo que abrí; no toco otras.")
        v = v or ventanas.activa()
        if not v:
            raise ErrorHabilidad("No sé qué ventana poner en pantalla completa.")
        ventanas.pantalla_completa(v, quitar=bool(quitar))
    except ventanas.SinVentanas as e:
        raise ErrorHabilidad(str(e)) from None
    nombre = re.sub(r"\s+[—-]\s+[^—-]+$", "", v["titulo"]).strip() or v["clase"]
    return f"{'Quité la pantalla completa de' if quitar else 'Puse en pantalla completa'} «{nombre}»."


@habilidad("documento_leer", "leerte un documento en voz alta", "léeme el documento", requiere=True)
def documento_leer(ctx, que=None):
    from ..biblioteca import lector_para
    from .documentos import _hasta, _motivo
    ruta = encontrar(ctx, que or "")
    lector, ext = lector_para(ruta)
    if not lector:
        raise ErrorHabilidad(f"No puedo leer {os.path.basename(ruta)}: {ext}.")
    try:
        leidos = list(_hasta(lector(ruta), 300_000))
    except Exception as e:
        raise ErrorHabilidad(f"No pude leer {os.path.basename(ruta)}: {_motivo(e)}.") from None
    trozos, total = [], 0
    for _, _, _, texto in leidos:
        for p in re.split(r"\n\s*\n", texto):
            p = re.sub(r"\s+", " ", p).strip()
            if len(p.split()) >= 6:
                trozos.append(p)
                total += len(p)
        if total > 300_000:
            break
    if not trozos:
        raise ErrorHabilidad(f"No encontré texto en {os.path.basename(ruta)} (¿es un PDF escaneado?).")
    fijar_objeto(ctx, ruta, objeto(ctx).get("ventana") if objeto(ctx).get("ruta") == ruta else None)
    ctx.lectura_doc = {"ruta": ruta, "trozos": _juntar(trozos), "i": 0}
    return siguiente_trozo(ctx, intro=f"Te leo {_bonito(ruta)}. ")


def _juntar(parrafos, largo=700):
    """Trozos de ~700 caracteres (unos 40 s de voz), sin cortar párrafos."""
    salida, actual = [], ""
    for p in parrafos:
        if actual and len(actual) + len(p) > largo:
            salida.append(actual)
            actual = ""
        actual = (actual + " " + p).strip()
    if actual:
        salida.append(actual)
    return salida


def siguiente_trozo(ctx, intro=""):
    l = getattr(ctx, "lectura_doc", None)
    if not l or l["i"] >= len(l["trozos"]):
        ctx.lectura_doc = None
        raise ErrorHabilidad("Ya terminé de leerlo.")
    trozo = l["trozos"][l["i"]]
    l["i"] += 1
    quedan = len(l["trozos"]) - l["i"]
    if quedan:
        ctx.oferta = {"pregunta": "¿Sigo leyendo?", "intencion": "seguir_leyendo", "params": {}}
    return Respuesta(f"{intro}{trozo}", voz=f"{intro}{trozo}")


@habilidad("biblioteca_copiar", "copiar un documento a mi biblioteca y aprendérmelo", "cópiate ese documento",
           accion=True)
def biblioteca_copiar(ctx, que=None):
    ruta = encontrar(ctx, que or "")
    from ..biblioteca import lector_para
    lector, motivo = lector_para(ruta)
    if not lector:
        raise ErrorHabilidad(f"No puedo aprenderme {os.path.basename(ruta)}: {motivo}.")
    destino_dir = os.path.join(config.BIBLIOTECA, "Documentos")
    os.makedirs(destino_dir, exist_ok=True)
    destino = os.path.join(destino_dir, os.path.basename(ruta))
    if os.path.exists(destino):
        return f"Ya lo tengo en mi biblioteca ({destino})."
    shutil.copy2(ruta, destino)
    fijar_objeto(ctx, ruta, objeto(ctx).get("ventana"))
    from .libros import libro_anadir
    libro_anadir(ctx, destino)
    return (f"Me copié {os.path.basename(ruta)} a mi biblioteca y lo estoy leyendo; te aviso cuando lo tenga.",
            {"ruta": destino})


def _partes_crear(texto):
    """«un archivo llamado fundamentos.php dentro de la carpeta /PROYECTOS en la partición ARIS» → (nombre, carpeta)"""
    m = re.search(r"([\w.-]+\.[A-Za-z0-9]{1,5})\b", texto)
    nombre = m.group(1) if m else None
    if not nombre:
        m = re.search(r"(?i)(?:llamad[oa]|que se llame|de nombre)\s+[«\"']?([\w.-]+)", texto)
        nombre = m.group(1) if m else None
    resto = texto.replace(nombre, " ") if nombre else texto
    carpeta = planificador.ruta_hablada(resto)
    return nombre, carpeta


@habilidad("crear_archivo", "crear un archivo donde me digas", "crea un archivo llamado notas.txt en el escritorio",
           requiere=True, accion=True, nivel=AMARILLO)
def crear_archivo(ctx, que):
    nombre, carpeta = _partes_crear(que)
    if not nombre:
        raise ErrorHabilidad("¿Cómo se llama el archivo? Dímelo con su extensión, por ejemplo «notas.txt».")
    if not carpeta:
        carpeta = getattr(ctx, "carpeta_trabajo", None) or os.path.join(planificador.HOME, "Desktop")
    if not _permitida(carpeta):
        raise ErrorHabilidad(f"Solo creo archivos en tu carpeta personal o en tus discos: {carpeta}")
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, nombre)
    if os.path.exists(ruta):
        fijar_objeto(ctx, ruta)
        return f"{ruta} ya existía; no lo toco. Lo tengo a mano por si quieres abrirlo."
    ext = os.path.splitext(nombre)[1].lower()
    contenido = _PLANTILLAS.get(ext, "").format(nombre=os.path.splitext(nombre)[0])
    with open(ruta, "x", encoding="utf-8") as f:
        f.write(contenido)
    fijar_objeto(ctx, ruta)
    ctx.oferta = {"pregunta": "¿Te lo abro en el editor?", "intencion": "abrir_archivo", "params": {"que": ruta}}
    return f"Creé {ruta}.", {"ruta": ruta}


def _preparar_apagar(ctx, modo):
    return {"modo": modo}, {"apagar": "apagar el equipo", "reiniciar": "reiniciar el equipo",
                            "sesion": "cerrar tu sesión"}[modo]


@habilidad("apagar", "apagar, reiniciar o cerrar la sesión", "apaga el equipo", nivel=ROJO, preparar=_preparar_apagar)
def apagar(ctx, modo="apagar"):
    from .escritorio import _qdbus
    if modo == "sesion":
        try:
            q = _qdbus(ctx)
            rc, salida = ctx.sistema.ejecutar([q, "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown.logout"])
        except ErrorHabilidad:
            rc, salida = 1, ""
        if rc != 0:
            sid = os.environ.get("XDG_SESSION_ID")
            rc, salida = ctx.sistema.ejecutar(["loginctl", "terminate-session", sid] if sid else ["false"])
        if rc != 0:
            raise ErrorHabilidad(f"No pude cerrar la sesión: {salida}")
        return "Cierro la sesión. Hasta luego."
    orden = ["systemctl", "poweroff"] if modo == "apagar" else ["systemctl", "reboot"]
    time.sleep(1.5)                 # que llegue a decirlo antes de apagarse
    rc, salida = ctx.sistema.ejecutar(orden)
    if rc != 0:
        raise ErrorHabilidad(f"No pude {'apagar' if modo == 'apagar' else 'reiniciar'}: {salida}")
    return "Apagando. Hasta luego." if modo == "apagar" else "Reinicio el equipo."


# --- la consola: «abre la consola y ejecuta ls -la», «corre npm install en la terminal» ---------------------------

# Lo que borra, sobrescribe, mata procesos, toca el sistema o reescribe git: siempre con tu «aprueba N».
_PELIGROSO = re.compile(r"(?:^|[;&|(`]\s*|\$\(\s*|\b(?:xargs|exec|env|nohup|time)\s+)(?:sudo|su|pkexec|doas|rm|rmdir|shred|"
                        r"unlink|truncate|dd|mkfs\S*|wipefs|fdisk|sfdisk|parted|mkswap|shutdown|reboot|poweroff|halt|"
                        r"init|telinit|systemctl|loginctl|kill|pkill|killall|chmod|chown|chattr|crontab|userdel|"
                        r"usermod|passwd|mount|umount|find\s.*-(?:delete|exec)|git\s+(?:reset\s+--hard|clean|push\s+.*"
                        r"(?:-f\b|--force)|branch\s+-D|checkout\s+--\s|restore)|:\(\)\s*\{)\b"
                        r"|>\s*/dev/|/etc/|/boot/|(?:curl|wget)[^|]*\|\s*(?:ba|z|da)?sh|\s>\s*\S")


def _comando(texto):
    cmd = re.sub(r"(?i)^(?:el |la )?(?:comando|orden)\s+", "", (texto or "").strip()).strip("«»\"'` ")
    cmd = re.sub(r"(?i)\s+(?:en|dentro de) (?:la |una )?(?:consola|terminal)$", "", cmd)
    return cmd


def _abrir_consola(ctx, cmd):
    from .equipo import _terminal
    t = _terminal(ctx)
    if not t:
        raise ErrorHabilidad("No encuentro ninguna terminal instalada.")
    carpeta = getattr(ctx, "carpeta_trabajo", None) or os.path.expanduser("~")
    if not os.path.isdir(carpeta):
        carpeta = os.path.expanduser("~")
    guion = f"cd {shlex_quote(carpeta)} && {cmd}; echo; echo '— ARIS: terminado (código '$?'). Puedes seguir aquí.'; exec bash"
    if os.path.basename(t) == "konsole":
        orden = [t, "--workdir", carpeta, "-e", "bash", "-c", guion]
    else:
        orden = [t, "-e", "bash", "-c", guion]
    ctx.sistema.lanzar(orden)
    ctx.ultimo_abierto = os.path.basename(t)
    return f"Abrí la consola en {carpeta} y ejecuté: {cmd}"


def shlex_quote(s):
    import shlex
    return shlex.quote(s)


def _preparar_peligroso(ctx, cmd):
    return {"cmd": _comando(cmd)}, f"ejecutar en la consola «{_comando(cmd)}»"


@habilidad("consola_ejecutar", "ejecutar un comando en una consola a la vista", "abre la consola y ejecuta ls -la",
           requiere=True, accion=True, nivel=AMARILLO)
def consola_ejecutar(ctx, cmd):
    cmd = _comando(cmd)
    if not cmd:
        raise ErrorHabilidad("¿Qué comando ejecuto?")
    if _PELIGROSO.search(cmd):
        return ctx.ejecutar("consola_peligrosa", {"cmd": cmd})
    primero = re.match(r"[^\s;&|()]+", cmd).group(0) if re.match(r"[^\s;&|()]+", cmd) else cmd.split()[0]
    if not (ctx.sistema.existe(primero) or primero.startswith(("./", "/", "~")) or primero in (
            "cd", "echo", "export", "source", ".", "for", "if", "while", "history", "alias", "type")):
        raise ErrorHabilidad(f"«{primero}» no es un comando que tenga instalado. Dímelo tal cual lo escribirías en la "
                             "consola.")
    return _abrir_consola(ctx, cmd)


@habilidad("consola_peligrosa", "ejecutar un comando delicado en la consola", "ejecuta sudo apt update", nivel=ROJO,
           preparar=_preparar_peligroso)
def consola_peligrosa(ctx, cmd):
    return _abrir_consola(ctx, cmd)


# --- Claude Code en una terminal: «ábreme una terminal con una sesión de Claude» --------------------------------

def _claude(ctx):
    """La ruta de `claude` aunque no esté en el PATH de ARIS (npm lo pone en ~/.npm-global/bin)."""
    for c in (ctx.sistema.existe("claude"), os.path.expanduser("~/.npm-global/bin/claude"),
              os.path.expanduser("~/.local/bin/claude"), "/usr/local/bin/claude"):
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


@habilidad("claude_abrir", "abrir una terminal con una sesión de Claude Code", "ábreme una terminal con Claude",
           accion=True)
def claude_abrir(ctx, donde=None):
    from .equipo import _terminal
    exe = _claude(ctx)
    if not exe:
        raise ErrorHabilidad("No encuentro Claude Code instalado en este PC.")
    t = _terminal(ctx)
    if not t:
        raise ErrorHabilidad("No encuentro ninguna terminal instalada.")
    carpeta = planificador.ruta_hablada(donde) if donde else None
    if donde and not carpeta:
        raise ErrorHabilidad(f"No encuentro la carpeta «{donde}».")
    carpeta = carpeta or getattr(ctx, "carpeta_trabajo", None) or planificador.HOME
    if not os.path.isdir(carpeta):
        carpeta = planificador.HOME
    # bash -l: con tu PATH de siempre (npm, ~/.local/bin); al salir de Claude te queda la consola abierta
    guion = f"cd {shlex_quote(carpeta)} && {shlex_quote(exe)}; exec bash"
    orden = ([t, "--workdir", carpeta, "-e", "bash", "-lc", guion] if os.path.basename(t) == "konsole"
             else [t, "-e", "bash", "-lc", guion])
    ctx.sistema.lanzar(orden)
    ctx.ultimo_abierto = os.path.basename(t)
    return f"Abrí una terminal con Claude Code en {carpeta}."
