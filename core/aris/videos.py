"""Videos cortos (Shorts/Reels/TikTok) con el programa SHORTS (Remotion + voz clonada), sin internet.

Un video sale de un guion en texto (SHORTS/guiones-aris/<nombre>.md) que escribes tú o que ARIS
prepara con frases de tus libros. ARIS lo convierte en el guion de voz de SHORTS, graba la voz
(la tuya clonada con Chatterbox, o la suya con Piper, mucho más rápida), calcula escenas y
subtítulos a partir de la voz y renderiza el MP4 con Remotion (composición `ShortAris`).

Formato del guion (.md):

    color: #38bdf8              ← opcional, antes del título (también color2, musica, etiqueta)
    # Debounce en 7 líneas      ← escena de apertura: el título
    > FRONTEND                  ← etiqueta sobre el título (opcional)
    ¿Tu buscador hace una petición por cada *tecla*?     ← lo que se dice (cada frase, un subtítulo)

    ## código search.js | LENTO                          ← editor con código («LENTO», «ANTES»… = rojo)
    ```
    input.oninput = (e) => fetch(e.target.value);
    ```
    Cada letra dispara una llamada a tu API.

    ## consola localhost:5173 | Buscador                ← consola: $ orden, ✓ bien, ✗ error, ! aviso, - texto
    ✗ Sin debounce: 8 peticiones
    ✓ Con debounce: 1 petición
    De ocho peticiones a solo una.

    ## tarjeta Para qué sirve | CLAVE                    ← tarjeta con un título grande
    Para no saturar tu servidor.

    ## final Menos requests, más velocidad | Sígueme para más
    Guarda este truco y sígueme para más.

Opciones antes del título, todas optativas: color, color2, musica, etiqueta, y para publicar:
«hashtags: #git #dev» (van primero), «descripcion: …» (sustituye a la automática), «fuente: …».

Al terminar, el MP4 se copia a tu carpeta de Videos con el nombre del video («Los diccionarios en 30
segundos.mp4») y al lado un .txt con la descripción, los créditos de los libros y los hashtags.
SHORTS vive en A.R.I.S/SHORTS; sus programas (node_modules, entornos de Python) en DATOS/shorts.

En lo que se dice: *palabra* se resalta en el subtítulo; «dicho || subtítulo» separa lo que se
pronuncia de lo que se lee; las palabras en inglés se pronuncian con PRONUNCIACION («commit» →
«cómit») y los números se dicen con letras.
"""
import glob
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import unicodedata

from . import config

log = logging.getLogger("aris")
FPS = 30
MALAS = {"antes", "lento", "mal", "error", "no", "malo", "incorrecto", "evita", "bug", "x", "✗"}
COLORES = [("#38bdf8", "#818cf8"), ("#a3e635", "#22d3ee"), ("#f472b6", "#fbbf24"), ("#fb923c", "#f43f5e"),
           ("#34d399", "#60a5fa"), ("#c084fc", "#38bdf8")]

# Cómo se pronuncian en español las palabras en inglés (sacado de tus guiones). Se amplía con
# «pronuncia X como Y» (se guarda en los ajustes de ARIS).
PRONUNCIACION = {
    "commit": "cómit", "commits": "cómits", "git": "guit", "github": "guitjab", "gitignore": "guitignór",
    ".gitignore": "punto guitignór", ".env": "punto env", "reset": "risét", "revert": "rivért",
    "push": "push", "pull": "pul", "merge": "merch", "branch": "branch", "api keys": "api kis",
    "debounce": "dibáuns", "react": "riact", "javascript": "yávascript", "typescript": "táipscript",
    "html": "hache te eme ele", "css": "ce ese ese", "frontend": "front end", "backend": "bac end",
    "python": "páiton", "json": "yéison", "npm": "ene pe eme", "node": "noud", "linux": "línux",
    "docker": "dóquer", "string": "estring", "strings": "estrings", "array": "arréi", "arrays": "arréis",
    "print": "print", "def": "def", "true": "tru", "false": "fols", "none": "non", "null": "nul",
    "tuple": "tiupl", "list": "list", "dict": "dict", "lambda": "lambda", "framework": "freimguork",
}

_UNIDADES = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once",
             "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete", "dieciocho", "diecinueve", "veinte",
             "veintiuno", "veintidós", "veintitrés", "veinticuatro", "veinticinco", "veintiséis", "veintisiete",
             "veintiocho", "veintinueve"]
_DECENAS = ["", "", "", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa"]
_CENTENAS = ["", "ciento", "doscientos", "trescientos", "cuatrocientos", "quinientos", "seiscientos",
             "setecientos", "ochocientos", "novecientos"]


def numero_en_letras(n):
    if n < 30:
        return _UNIDADES[n]
    if n < 100:
        d, u = divmod(n, 10)
        return _DECENAS[d] + (f" y {_UNIDADES[u]}" if u else "")
    if n == 100:
        return "cien"
    if n < 1000:
        c, r = divmod(n, 100)
        return _CENTENAS[c] + (f" {numero_en_letras(r)}" if r else "")
    if n < 1_000_000:
        m, r = divmod(n, 1000)
        return ("mil" if m == 1 else f"{numero_en_letras(m)} mil") + (f" {numero_en_letras(r)}" if r else "")
    return str(n)


def _plano(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def para_voz(texto, extra=None):
    """Lo que se pronuncia: sin marcas, con las palabras en inglés y los números en español."""
    t = texto.replace("*", "").replace("`", "")
    dic = dict(PRONUNCIACION, **(extra or {}))
    for palabra in sorted(dic, key=len, reverse=True):
        t = re.sub(rf"(?i)(?<![\w.]){re.escape(palabra)}(?!\w)", dic[palabra], t)
    t = re.sub(r"(\d+)\s*ms\b", lambda m: f"{m.group(1)} milisegundos", t)
    t = re.sub(r"(\d+)\s*%", lambda m: f"{m.group(1)} por ciento", t)
    t = re.sub(r"(?<![\w.])\d{1,6}(?![\w.])", lambda m: numero_en_letras(int(m.group())), t)
    return re.sub(r"\s+", " ", t).strip()


def trozos(frase, maximo=9):
    """Una frase en subtítulos de pocas palabras: corta en las comas y, si sigue larga, por la mitad."""
    partes = [p.strip() for p in re.split(r"(?<=[,;:])\s+", frase) if p.strip()]
    salida = []
    for p in partes:
        ws = p.split()
        while len(ws) > maximo:
            n = max(3, (len(ws) + 1) // 2 if len(ws) <= 2 * maximo else maximo)
            salida.append(" ".join(ws[:n]))
            ws = ws[n:]
        if ws:
            if salida and len(ws) <= 2 and not re.search(r"[,;:.]$", salida[-1]):
                salida[-1] += " " + " ".join(ws)        # no dejar una palabra sola en pantalla
            else:
                salida.append(" ".join(ws))
    return salida


def frases_de(texto):
    return [f.strip() for f in re.split(r"(?<=[.!?])\s+(?=[¿¡A-ZÁÉÍÓÚÑ0-9*\"«])", texto.strip()) if f.strip()]


# --- guion: leer el .md -------------------------------------------------------------------------------

class ErrorGuion(ValueError):
    pass


def leer_guion(texto, extra_pronunciacion=None):
    """Del .md a {opciones, segmentos (guion de voz de SHORTS), visuales (por escena)}."""
    opciones, secciones, actual, en_codigo = {}, [], None, False
    for n, linea in enumerate(texto.splitlines(), 1):
        crudo = linea.rstrip()
        if actual is not None and crudo.strip().startswith("```"):
            en_codigo = not en_codigo
            actual["tiene_codigo"] = True
            continue
        if en_codigo:
            actual["codigo"].append(crudo)
            continue
        s = crudo.strip()
        if not s or s.startswith("<!--"):
            continue
        if s.startswith("## ") or (s.startswith("# ") and not secciones):
            cab = s.lstrip("#").strip()
            actual = {"cabecera": cab, "titulo": s.startswith("# "), "dicho": [], "codigo": [], "consola": [],
                      "etiqueta": None, "linea": n, "tiene_codigo": False}
            secciones.append(actual)
            continue
        if actual is None:
            m = re.match(r"^([\wáéíóúñ ]+):\s*(.+)$", s)
            if m:
                opciones[_plano(m.group(1)).strip()] = m.group(2).strip()
                continue
            raise ErrorGuion(f"Línea {n}: el guion debe empezar por «# título».")
        if s.startswith(">") and actual["titulo"]:
            actual["etiqueta"] = s.lstrip("> ").strip()
        elif re.match(r"^(?:\$ |✓|✗|! |- |ok |x )", s) and _plano(actual["cabecera"]).startswith("consola"):
            actual["consola"].append(s)
        else:
            actual["dicho"].append(s)
    if en_codigo:
        raise ErrorGuion("Hay un bloque de código ``` sin cerrar.")
    if not secciones:
        raise ErrorGuion("El guion está vacío: empieza con «# título» y lo que quieres que diga.")
    segmentos, visuales = [], {}
    for i, sec in enumerate(secciones):
        nombre = f"e{i}"
        visuales[nombre] = _visual(sec)
        chunks = []
        for linea in sec["dicho"]:
            if "||" in linea:
                dicho, sub = (x.strip() for x in linea.split("||", 1))
                chunks.append({"tts": dicho, "caption": sub})
                continue
            for frase in frases_de(linea):
                partes = trozos(frase)
                for p in partes:
                    chunks.append({"tts": para_voz(p, extra_pronunciacion), "caption": _cerrar_marcas(p)})
        if not chunks:
            raise ErrorGuion(f"La escena «{sec['cabecera']}» (línea {sec['linea']}) no dice nada: "
                             "escribe debajo lo que quieres que diga.")
        segmentos.append({"scene": nombre, "chunks": chunks})
    return {"opciones": opciones, "segments": segmentos, "visuales": visuales}


def _cerrar_marcas(texto):
    """Un subtítulo cortado por la mitad de un *resaltado* lo cierra."""
    return texto + "*" if texto.count("*") % 2 else texto


def _visual(sec):
    cab = sec["cabecera"]
    principal, _, detalle = (x.strip() for x in cab.partition("|"))
    if sec["titulo"]:
        v = {"type": "hook", "kicker": (sec["etiqueta"] or "").upper(), "title": principal}
        if detalle:
            v["subtitle"] = detalle
        return v
    tipo, _, resto = principal.partition(" ")
    tipo = _plano(tipo)
    if tipo in ("codigo", "code"):
        if not sec["codigo"]:
            raise ErrorGuion(f"La escena de código (línea {sec['linea']}) no tiene código entre ```.")
        v = {"type": "code", "filename": resto or "main", "code": "\n".join(sec["codigo"]).strip("\n")}
        if detalle:
            v["badge"] = {"text": detalle.upper(), "tone": "bad" if _plano(detalle) in MALAS else "good"}
        return v
    if tipo in ("consola", "navegador", "browser"):
        tipos = {"$": "cmd", "✓": "ok", "ok": "ok", "✗": "err", "x": "err", "!": "warn", "-": "log"}
        lineas = []
        for l in sec["consola"]:
            marca, _, texto = l.partition(" ")
            lineas.append({"kind": tipos.get(marca, "log"), "text": texto.strip() or marca})
        return {"type": "browser", "url": resto or "localhost:3000", "title": detalle or "Consola", "lines": lineas}
    if tipo in ("final", "cta"):
        return {"type": "cta", "title": resto or "Sígueme para más", "subtitle": detalle or "Sígueme para más"}
    if tipo in ("tarjeta", "titulo", "card"):
        return {"type": "hook", "kicker": detalle.upper(), "title": resto or principal}
    raise ErrorGuion(f"No conozco la escena «{tipo}» (línea {sec['linea']}). Usa: código, consola, tarjeta o final.")


# --- escenas a partir de la voz (lo mismo que src/shorts/voiced.ts) ----------------------------------

def escenas(timings, visuales):
    snap = lambda s: round(s * FPS) / FPS
    segs = timings["segments"]
    salida = []
    for i, seg in enumerate(segs):
        inicio = 0 if i == 0 else snap((segs[i - 1]["to"] + seg["from"]) / 2)
        fin = snap(timings["total"]) if i == len(segs) - 1 else snap((seg["to"] + segs[i + 1]["from"]) / 2)
        v = dict(visuales[seg["scene"]], seconds=round(fin - inicio, 4))
        if v["type"] == "code":
            v.setdefault("typingSeconds", round(v["seconds"] * 0.55, 3))
        salida.append(v)
    return salida


# --- el trabajo: voz + render en segundo plano -------------------------------------------------------

def carpeta_shorts(memoria=None):
    candidatas = [os.environ.get("ARIS_SHORTS"), memoria.ajuste("carpeta_shorts") if memoria else None,
                  config.SHORTS, os.path.join(config.HOME, "Desktop", "SHORTS"),
                  os.path.join(config.HOME, "Escritorio", "SHORTS")]
    for c in candidatas:
        if c and os.path.isfile(os.path.join(c, "remotion.config.ts")):
            return c
    return None


def slug(texto):
    s = re.sub(r"[^a-z0-9]+", "-", _plano(texto)).strip("-")
    return s[:40].strip("-") or "video"


class Trabajo:
    """Un video en marcha. Solo uno a la vez: el i5 no da para más."""

    def __init__(self, shorts, nombre, guion_md, voz="tuya", al_avisar=None, extra_pronunciacion=None):
        self.shorts, self.nombre, self.ruta_guion, self.voz = shorts, nombre, guion_md, voz
        self.al_avisar = al_avisar or (lambda texto: None)
        self.extra = extra_pronunciacion or {}
        self.paso, self.detalle, self.inicio = "preparando", "", time.time()
        self.hecho, self.error, self.salida = False, None, None
        self._proceso = None
        self._cancelado = False
        self.al_terminar = None     # fn(trabajo): para apuntar en mis tareas cómo acabó

    # rutas dentro de SHORTS
    def _r(self, *p):
        return os.path.join(self.shorts, *p)

    def estado(self):
        mins = (time.time() - self.inicio) / 60
        return f"{self.paso}{': ' + self.detalle if self.detalle else ''} (llevo {mins:.0f} min)"

    def cancelar(self):
        self._cancelado = True
        p = self._proceso
        if p and p.poll() is None:
            p.terminate()

    def empezar(self):
        threading.Thread(target=self._trabajar, daemon=True).start()

    def _trabajar(self):
        try:
            self._hacer()
        except Exception as e:
            self.error = str(e)
            log.exception("fallo al hacer el video %s", self.nombre)
            if not self._cancelado:
                self.al_avisar(f"No pude terminar el video «{self.nombre}»: {e}")
        finally:
            self.hecho = True
            if self.al_terminar:
                try:
                    self.al_terminar(self)
                except Exception:
                    log.exception("fallo al apuntar el final del video")

    def _hacer(self):
        with open(self.ruta_guion, encoding="utf-8") as f:
            g = leer_guion(f.read(), self.extra)
        guion_voz = self._r("voz", "guiones", f"{self.nombre}.json")
        os.makedirs(os.path.dirname(guion_voz), exist_ok=True)
        with open(guion_voz, "w", encoding="utf-8") as f:
            json.dump({"_nota": "Generado por ARIS desde guiones-aris/" + os.path.basename(self.ruta_guion),
                       "segments": g["segments"]}, f, ensure_ascii=False, indent=2)
        self._voz(g["segments"])
        with open(self._r("src", "shorts", f"{self.nombre}.timings.json"), encoding="utf-8") as f:
            timings = json.load(f)
        props = self._props(g, timings)
        ruta_props = self._r("voz", "guiones", f"{self.nombre}.props.json")
        with open(ruta_props, "w", encoding="utf-8") as f:
            json.dump(props, f, ensure_ascii=False, indent=2)
        self.paso, self.detalle = "montando el video", f"{timings['total']:.0f} s de voz"
        os.makedirs(self._r("out"), exist_ok=True)
        salida = self._r("out", f"{self.nombre}.mp4")
        self._ejecutar(["npx", "remotion", "render", "src/index.ts", "ShortAris", salida,
                        f"--props={ruta_props}", "--log=error"], "render")
        self.salida = salida
        titulo = titulo_de(g)
        self.entregado = entregar(salida, titulo, descripcion(titulo, g))
        aviso = ""
        if not 30 <= timings["total"] <= 45:
            aviso = f" Ojo: dura {timings['total']:.0f} s, fuera de tus 30–45 s; recorta o alarga el guion."
        mins = (time.time() - self.inicio) / 60
        self.al_avisar(f"Tu video «{titulo}» está listo ({timings['total']:.0f} s, en {mins:.0f} min): "
                       f"{self.entregado[0]}, con su descripción y hashtags en {os.path.basename(self.entregado[1])}. "
                       f"Di «abre el video» para verlo.{aviso}")

    def _voz(self, segmentos):
        tomas = self._r("voz", "tomas", self.nombre)
        os.makedirs(tomas, exist_ok=True)
        ruta_huellas = os.path.join(tomas, "huellas.json")
        try:
            with open(ruta_huellas, encoding="utf-8") as f:
                huellas = json.load(f)
        except (OSError, ValueError):
            huellas = {}
        nuevas = {}
        for i, seg in enumerate(segmentos):
            texto = " ".join(c["tts"] for c in seg["chunks"])
            nuevas[str(i)] = hashlib.sha1(f"{self.voz}|{texto}".encode()).hexdigest()[:12]
            if huellas.get(str(i)) != nuevas[str(i)]:            # cambió esa frase: se graba otra vez
                try:
                    os.remove(os.path.join(tomas, f"{i}.wav"))
                except FileNotFoundError:
                    pass
        for ruta in glob.glob(os.path.join(tomas, "*.wav")):    # segmentos que ya no existen
            if int(os.path.basename(ruta)[:-4]) >= len(segmentos):
                os.remove(ruta)
        faltan = [i for i in range(len(segmentos)) if not os.path.isfile(os.path.join(tomas, f"{i}.wav"))]
        python_voz = config.PYTHON_VOZ                      # portátil, en sistema/<plataforma>/python-voz
        if self.voz == "aris" and faltan:
            for n, i in enumerate(faltan, 1):
                self.paso, self.detalle = "grabando con mi voz", f"frase {n} de {len(faltan)}"
                texto = " ".join(c["tts"] for c in segmentos[i]["chunks"])
                orden = [config.VENV_PYTHON, "-m", "piper", "-m", config.VOZ, "--output_file",
                         os.path.join(tomas, f"{i}.wav")]
                if config.HABLANTE:
                    orden += ["--speaker", str(config.HABLANTE)]
                self._ejecutar(orden, "piper", entrada=texto + "\n")
            faltan = []
        if faltan:
            if not os.path.isfile(python_voz) or not os.path.isfile(self._r("voz", "ref.wav")):
                raise RuntimeError("no encuentro la voz clonada (sistema/…/python-voz y SHORTS/voz/ref.wav); "
                                   "di «hazlo con tu voz» para usar la mía")
            self.paso = "grabando con tu voz"
            self.detalle = f"{len(faltan)} frases, unos {2 + 4 * len(faltan)} min"
            self._ejecutar([python_voz, "voz/generar_voz.py", self.nombre], "voz",
                           al_leer=lambda l: self._progreso_voz(l, len(faltan)))
        else:
            self.paso, self.detalle = "uniendo la voz", ""
            self._ejecutar([python_voz if os.path.isfile(python_voz) else config.VENV_PYTHON,
                            "voz/generar_voz.py", self.nombre, "--montar"], "voz")
        with open(ruta_huellas, "w", encoding="utf-8") as f:
            json.dump(nuevas, f)

    def _progreso_voz(self, linea, total):
        m = re.match(r"\[(\d+)\]", linea)
        if m:
            self._grabadas = getattr(self, "_grabadas", 0) + 1
            self.detalle = f"frase {self._grabadas} de {total} grabada"

    def _props(self, g, timings):
        o = g["opciones"]
        k = int(hashlib.sha1(self.nombre.encode()).hexdigest(), 16)
        c1, c2 = COLORES[k % len(COLORES)]
        musicas = sorted(os.path.basename(m) for m in glob.glob(self._r("public", "music", "*.mp3")))
        musica = o.get("musica")
        if musica and not musica.endswith(".mp3"):
            musica += ".mp3"
        if not musica or musica not in musicas:
            musica = musicas[k % len(musicas)] if musicas else None
        segs = timings["segments"]
        cfg = {
            "id": o.get("etiqueta", "ARIS · " + self.nombre.replace("-", " ").upper())[:28],
            "accent": o.get("color", c1), "accent2": o.get("color2", c2),
            "musicFile": f"music/{musica}" if musica else "music/short3.mp3",
            "voice": {"file": f"voz/{self.nombre}.wav", "endsAt": segs[-1]["to"]},
            "scenes": escenas(timings, g["visuales"]),
            "captions": [c for s in segs for c in s["captions"]],
        }
        return {"music": bool(musica), "musicVolume": 0.25, "voice": True, "screenRecording": False, "config": cfg}

    def _ejecutar(self, orden, que, entrada=None, al_leer=None):
        if self._cancelado:
            raise RuntimeError("cancelado")
        entorno = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONUNBUFFERED="1",
                       REMOTION_DISABLE_TELEMETRY="1")
        self._proceso = p = subprocess.Popen(
            orden, cwd=self.shorts, env=entorno, text=True, stdin=subprocess.PIPE if entrada else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if entrada:
            p.stdin.write(entrada)
            p.stdin.close()
        ultimas = []
        for linea in p.stdout:
            linea = linea.rstrip()
            ultimas = (ultimas + [linea])[-15:]
            if al_leer:
                al_leer(linea)
        p.wait()
        if self._cancelado:
            raise RuntimeError("cancelado")
        if p.returncode != 0:
            log.error("%s falló:\n%s", que, "\n".join(ultimas))
            pista = next((l for l in reversed(ultimas) if re.search(r"(?i)error|exception", l)), ultimas[-1] if ultimas
                         else "sin salida")
            raise RuntimeError(f"falló {que}: {pista[:200]}")


# --- entregar: el MP4 con su nombre y un .txt con la descripción y los hashtags ------------------------

# Créditos de los libros con licencia libre que ARIS usa para los guiones (la licencia pide citarlos).
CREDITOS = {
    "pro git": "«Pro Git», de Scott Chacon y Ben Straub (CC BY-NC-SA 3.0)",
    "python para todos": "«Python para todos», de Charles Severance (CC BY-NC-SA 3.0)",
    "python": "la documentación oficial de Python (Python Software Foundation)",
}
HASHTAGS_BASE = ["#programacion", "#aprendeaprogramar", "#codigo", "#programador", "#tecnologia", "#shorts",
                 "#reels", "#tiktok"]
_LENGUAJES = {"python": "#python", "git": "#git", "github": "#github", "javascript": "#javascript", "js": "#javascript",
              "php": "#php", "java": "#java", "html": "#html", "css": "#css", "sql": "#sql", "bash": "#bash",
              "linux": "#linux", "docker": "#docker", "react": "#react", "typescript": "#typescript",
              "c++": "#cpp", "c#": "#csharp", "frontend": "#frontend", "backend": "#backend", "node": "#nodejs",
              "next": "#nextjs", "commit": "#commit", "api": "#api", "api keys": "#apikeys", ".env": "#variablesdeentorno",
              "debounce": "#debounce", "seguridad": "#seguridad", "base de datos": "#basesdedatos",
              "terminal": "#terminal", "flexbox": "#flexbox", "promesas": "#promesas", "funciones": "#funciones",
              "bucle": "#bucles", "recursion": "#recursividad", "poo": "#poo", "clases": "#poo",
              "diccionario": "#diccionarios", "tupla": "#tuplas", "lista": "#listas", "variables": "#variables",
              "rama": "#ramas", "merge": "#merge", "docker": "#docker", "regex": "#regex", "json": "#json"}
_VACIAS = set("""el la los las un una unos unas de del en y o a al con para por que como es son en 30 segundos
treinta segundos tu tus mi mis te lo sin mas menos este esta lineas linea minuto minutos""".split())


def _sin_marcas(t):
    return re.sub(r"\s+", " ", t.replace("*", "").replace("`", "")).strip()


def _unir_subtitulos(subs):
    """Subtítulos sueltos («¿Un commit que no debías?», «Tranquilo», «Se deshace sin perder nada») → texto
    con su puntuación: punto donde el siguiente empieza en mayúscula; si no, una coma o nada."""
    salida = ""
    for i, s in enumerate(subs):
        s = _sin_marcas(s)
        if not s:
            continue
        sig = _sin_marcas(subs[i + 1]) if i + 1 < len(subs) else ""
        if not re.search(r"[.!?…:]$", s):
            if not sig or re.match(r"^[¿¡A-ZÁÉÍÓÚÑ0-9]", sig):
                s += "."
            elif not s.endswith(","):
                s += ""
        salida = (salida + " " + s).strip()
    return salida


def titulo_de(g):
    """El título del video: el de su escena de apertura."""
    for v in g["visuales"].values():
        if v.get("type") == "hook" and v.get("title"):
            return _sin_marcas(v["title"])
    return "Video"


def nombre_de_archivo(titulo):
    n = re.sub(r'[\\/:*?"<>|\n\r\t]+', " ", titulo).strip(" .")
    return re.sub(r"\s+", " ", n)[:80] or "Video"


def hashtags(titulo, g, extra=None):
    """Del tema, el lenguaje y los de siempre; los del guion («hashtags: #a #b») van primero."""
    o = g.get("opciones", {})
    tags = [t if t.startswith("#") else "#" + t for t in re.findall(r"#?[\wñáéíóú]+", o.get("hashtags", ""))]
    dicho = " ".join(c["caption"] for seg in g.get("segments", []) for c in seg.get("chunks", []))
    texto = _plano(" ".join([titulo, dicho, o.get("etiqueta", "")]
                            + [v.get("kicker", "") for v in g["visuales"].values()]
                            + [v.get("filename", "") for v in g["visuales"].values()]).replace("*", ""))
    for k, tag in _LENGUAJES.items():
        if re.search(rf"(?<![\w+#.]){re.escape(k)}(?![\w+#])", texto) or (k == "python" and ".py" in texto) \
                or (k == "javascript" and re.search(r"\.js\b", texto)) or (k == "php" and ".php" in texto):
            tags.append(tag)
    # El tema solo si el título lo es («Los diccionarios en 30 segundos»): de un título como «Deshaz tu
    # último commit» las palabras sueltas darían hashtags sin sentido (#deshaz).
    m = re.match(r"(?i)^(.+?) en (?:\d+|treinta) segundos$", titulo.strip())
    if m:
        tema = [w for w in re.findall(r"[a-z0-9ñ+#]+", _plano(m.group(1))) if w not in _VACIAS and len(w) > 1]
        if 0 < len(tema) <= 3:
            tags.insert(len(tags) and 1, "#" + "".join(tema))
    apertura = next((v for v in g["visuales"].values() if v.get("type") == "hook"), {})
    k = _plano(apertura.get("kicker", "")).strip()       # la etiqueta de apertura: SEGURIDAD, FRONTEND…
    if k and len(k.split()) == 1 and k not in ("tema", "aprende", "clave"):
        tags.append("#" + re.sub(r"[^a-z0-9ñ]", "", k))
    tags += list(extra or []) + HASHTAGS_BASE
    vistos, salida = set(), []
    for t in tags:
        k = _plano(t)
        if k not in vistos and len(t) > 2:
            vistos.add(k)
            salida.append(k)
    return salida[:15]


def descripcion(titulo, g, fuentes=None):
    """Texto para publicar: título, de qué va (lo que dice el video), créditos, llamada a seguir y hashtags."""
    o = g.get("opciones", {})
    if o.get("descripcion"):
        cuerpo = o["descripcion"]
    else:
        partes = []
        segs = g["segments"]
        for i, seg in enumerate(segs):
            v = g["visuales"].get(seg["scene"], {})
            if v.get("type") == "cta" or (i == 0 and len(segs) > 2 and v.get("type") == "hook"
                                          and re.search(r"(?i)treinta segundos|30 segundos", " ".join(
                                              c["caption"] for c in seg["chunks"]))):
                if i == 0:      # el gancho («¿Sabes qué son…?») sí, «te lo explico en 30 s» no
                    partes.append(_sin_marcas(seg["chunks"][0]["caption"]))
                continue
            partes.append(_unir_subtitulos([c["caption"] for c in seg["chunks"]]))
        texto = " ".join(p for p in partes if p)
        texto = re.sub(r"(?i)\s*(?:mira este ejemplo, sacado de tus libros|fíjate en este ejemplo)\.?", "", texto)
        frases = [f for f in frases_de(texto) if len(f) > 4]
        cuerpo = ""
        for f in frases:
            if len(cuerpo) + len(f) > 320 and cuerpo:
                break
            cuerpo = (cuerpo + " " + f).strip()
    fuentes = list(fuentes or [])
    for v in g["visuales"].values():
        m = re.search(r"(?i)fuente:\s*(.+)$", v.get("subtitle", "") or "")
        if m and m.group(1).strip() not in fuentes:
            fuentes.append(m.group(1).strip())
    if o.get("fuente"):
        fuentes.insert(0, o["fuente"])
    creditos = []
    for f in fuentes:
        k = _plano(f)
        c = next((v for clave, v in CREDITOS.items() if clave in k and (clave != "python" or "para todos" not in k)), None)
        if c is None and "mis libros" not in k:
            c = f"«{f}»"
        if c and c not in creditos:
            creditos.append(c)
    lineas = [titulo, "", cuerpo]
    if creditos:
        lineas += ["", "📚 Fuente: " + "; ".join(creditos) + "."]
    lineas += ["", "👉 Guárdalo para cuando lo necesites y sígueme para más.", "",
               " ".join(hashtags(titulo, g))]
    return "\n".join(lineas).strip() + "\n"


def guion_existente(shorts, n):
    """Lo que hace falta para describir un short hecho a mano (Short3…): su apertura y su guion de voz."""
    visuales, segmentos = {}, []
    try:
        with open(os.path.join(shorts, "src", "shorts", f"short{n}.ts"), encoding="utf-8") as f:
            ts = f.read()
        for m in re.finditer(r"(\w+):\s*\{type:\s*'(hook|cta)'(?:,\s*kicker:\s*'([^']*)')?,\s*title:\s*'([^']*)'", ts):
            visuales[m.group(1)] = {"type": m.group(2), "kicker": m.group(3) or "", "title": m.group(4)}
    except OSError:
        pass
    try:
        with open(os.path.join(shorts, "voz", "guiones", f"short{n}.json"), encoding="utf-8") as f:
            segmentos = json.load(f).get("segments", [])
    except (OSError, ValueError):
        pass
    if not any(v["type"] == "hook" for v in visuales.values()):
        visuales["hook"] = {"type": "hook", "title": f"Short {n}"}
    return {"opciones": {}, "segments": segmentos, "visuales": visuales}


def entregar(mp4, titulo, texto, carpeta=None):
    """Copia el MP4 a tu carpeta de Videos con el nombre del video y deja al lado el .txt para publicarlo.
    Devuelve (ruta del mp4, ruta del txt)."""
    carpeta = carpeta or config.VIDEOS
    os.makedirs(carpeta, exist_ok=True)
    base = os.path.join(carpeta, nombre_de_archivo(titulo))
    destino, txt = base + ".mp4", base + ".txt"
    shutil.copyfile(mp4, destino)
    with open(txt, "w", encoding="utf-8") as f:
        f.write(texto)
    return destino, txt


def herramientas_listas(shorts):
    """Lo que falta para hacer videos (lista vacía si está todo)."""
    falta = []
    if not shutil.which("npx"):
        falta.append("Node.js (npx)")
    if not os.path.isdir(os.path.join(shorts, "node_modules", "remotion")):
        falta.append("las dependencias de SHORTS (npm install, una vez con internet)")
    return falta
