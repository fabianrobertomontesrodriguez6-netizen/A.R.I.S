"""Aprender con una IA externa (Groq), como un alumno que pregunta a otro profesor.

ARIS sigue sin llevar un modelo de lenguaje dentro: sus redes son las de siempre. La IA externa se usa para dos cosas:
- **Entrenar** («aprende de la IA»): le pide otras formas de decir cada orden que ARIS ya sabe hacer. Con ellas
  entrena una red candidata y se examina con los dos exámenes; solo se la queda si no empeora. Las frases que coincidan
  con las de los exámenes se tiran (si no, el examen dejaría de ser honesto).
- **Preguntar** («pregúntale a la IA qué es docker compose»): responde citando a la IA y lo guarda en su biblioteca
  (Biblioteca/Internet/IA (Groq)/) para saberlo sin conexión la próxima vez.

Decisión de Fabián (2 dic 2026): Groq, entrenando con sus respuestas. Se usa un modelo de licencia Apache 2.0
(openai/gpt-oss-120b), que permite usar sus respuestas para entrenar. A Groq solo se manda lo que se pregunta y las
frases de ejemplo genéricas de las órdenes (nunca correos, notas ni tus correcciones).

La clave se configura con «./aris-consola groq» y se guarda en datos/usuario/groq.json (no se lee desde aquí para
mostrarla nunca).
"""
import json
import logging
import os
import re
import time
import urllib.error
import urllib.request

from . import config
from .texto import plano

log = logging.getLogger("aris")
logging.getLogger("httpx").setLevel(logging.WARNING)      # el SDK de Groq apunta cada petición: no hace falta
RUTA_CLAVE = os.path.join(config.DATOS, "groq.json")
CARPETA = os.path.join(config.DATOS_PROYECTO, "ia")
CACHE = os.path.join(CARPETA, "entrenamiento.json")
URL = "https://api.groq.com/openai/v1/chat/completions"
MODELO = "openai/gpt-oss-120b"          # Apache 2.0: se puede entrenar con sus respuestas
# Si el proyecto de Groq bloquea uno («blocked at the project level»), se prueba el siguiente.
MODELOS = [MODELO, "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]
_usable = None                          # el primero que funcionó en esta ejecución
POR_ETIQUETA = 8                        # frases nuevas por orden (para no ahogar tus propios ejemplos)
POR_PETICION = 6                        # órdenes por petición
PAUSA = 40                              # segundos entre peticiones: la capa gratuita da ~1000 tokens de salida/min
MAX_SALIDA = 900                        # tokens por respuesta (por debajo de ese límite por minuto)


class SinIA(Exception):
    """No hay clave, no hay internet o la IA no respondió."""


def configurada():
    return os.path.isfile(RUTA_CLAVE)


def _clave():
    from .correo import leer_secreto
    datos = leer_secreto(RUTA_CLAVE) or {}
    if not datos.get("clave"):
        raise SinIA("No tengo clave de Groq. Configúrala con «./aris-consola groq» en mi carpeta.")
    return datos["clave"], datos.get("modelo") or MODELO


def preguntar(mensajes, temperatura=0.4, maximo=1500, json_pedido=False, abrir=None):
    """Una petición a Groq. Devuelve el texto de la respuesta. Usa el SDK oficial (groq-python); `abrir` (las
    pruebas, sin internet) usa la petición HTTP a mano."""
    clave, modelo = _clave()
    if abrir is None:
        return _con_sdk(clave, modelo, mensajes, temperatura, maximo, json_pedido)
    cuerpo = {"model": modelo, "messages": mensajes, "temperature": temperatura, "max_completion_tokens": maximo}
    if json_pedido:
        cuerpo["response_format"] = {"type": "json_object"}
    if "gpt-oss" in modelo:
        cuerpo["reasoning_effort"] = "low"      # que gaste los tokens en responder, no en pensar
    peticion = urllib.request.Request(URL, data=json.dumps(cuerpo).encode(), method="POST", headers={
        "Authorization": f"Bearer {clave}", "Content-Type": "application/json", "User-Agent": "ARIS-asistente/1.0"})
    for intento in range(3):
        try:
            with (abrir or urllib.request.urlopen)(peticion, timeout=60) as r:
                datos = json.loads(r.read())
            return datos["choices"][0]["message"]["content"].strip()
        except urllib.error.HTTPError as e:
            if e.code == 429 and intento < 2:          # demasiadas peticiones: esperar y reintentar
                time.sleep(float(e.headers.get("retry-after") or 10))
                continue
            cuerpo_error = e.read()[:500]
            try:
                detalle = json.loads(cuerpo_error).get("error", {}).get("message", "")[:200]
            except Exception:
                detalle = cuerpo_error.decode("utf-8", "replace").strip()[:120]
            if e.code == 401:
                raise SinIA("Groq dice que la clave no es válida (" + (detalle or "401") + "). Crea otra en "
                            "console.groq.com/keys y guárdala con «./aris-consola groq».") from None
            if e.code == 403:
                raise SinIA("Groq bloqueó la petición (403" + (f": {detalle}" if detalle else "") + "). Suele ser la "
                            "red o el país desde el que se conecta.") from None
            raise SinIA(f"Groq respondió con un error ({e.code}){': ' + detalle if detalle else ''}.") from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as e:
            raise SinIA(f"No pude hablar con Groq: {e}") from None
    raise SinIA("Groq está saturada; lo intento más tarde.")


def _con_sdk(clave, modelo, mensajes, temperatura, maximo, json_pedido):
    """Prueba el modelo guardado y, si el proyecto lo bloquea, los siguientes de MODELOS."""
    global _usable
    import groq
    candidatos = list(dict.fromkeys([m for m in (_usable, modelo) if m] + MODELOS))
    for i, m in enumerate(candidatos):
        try:
            texto = _una(groq, clave, m, mensajes, temperatura, maximo, json_pedido)
            if m != _usable:
                log.info("ia: uso el modelo %s de Groq", m)
            _usable = m
            return texto
        except (groq.PermissionDeniedError, groq.NotFoundError) as e:
            if i + 1 < len(candidatos):
                log.info("ia: el modelo %s no está disponible (%s); pruebo otro", m, _mensaje(e)[:80])
                continue
            raise SinIA("Tu proyecto de Groq no deja usar ninguno de mis modelos (" + ", ".join(candidatos) +
                        "). Actívalos en console.groq.com/settings/project/limits.") from None


def modelo_actual():
    return _usable or MODELO


def _una(groq, clave, modelo, mensajes, temperatura, maximo, json_pedido):
    cliente = groq.Groq(api_key=clave, timeout=60, max_retries=2)      # reintenta solo los 429 y 5xx
    extra = {}
    if json_pedido:
        extra["response_format"] = {"type": "json_object"}
    if "gpt-oss" in modelo:
        extra["reasoning_effort"] = "low"       # que gaste los tokens en responder, no en pensar
    elif "qwen" in modelo:
        extra["reasoning_effort"] = "none"      # sin pensar: el razonamiento gasta los tokens de salida gratis
    try:
        r = cliente.chat.completions.create(model=modelo, messages=mensajes, temperature=temperatura,
                                            max_completion_tokens=maximo, **extra)
    except (groq.PermissionDeniedError, groq.NotFoundError):
        raise                                   # quien llama prueba otro modelo
    except groq.AuthenticationError as e:
        raise SinIA(f"Groq dice que la clave no es válida ({_mensaje(e)}). Crea otra en console.groq.com/keys y "
                    "guárdala con «./aris-consola groq».") from None
    except groq.RateLimitError as e:
        raise SinIA(f"Llegué al límite gratuito de Groq por ahora ({_mensaje(e)}); lo intento más tarde.") from None
    except (groq.APIConnectionError, groq.APITimeoutError):
        raise SinIA("No pude conectar con Groq (¿sin internet?).") from None
    except groq.APIStatusError as e:
        raise SinIA(f"Groq respondió con un error ({e.status_code}: {_mensaje(e)}).") from None
    texto = r.choices[0].message.content or ""
    return re.sub(r"<think>.*?</think>", "", texto, flags=re.S).strip()


def _mensaje(e):
    cuerpo = getattr(e, "body", None)
    if isinstance(cuerpo, dict):
        cuerpo = cuerpo.get("error", cuerpo)
        if isinstance(cuerpo, dict) and cuerpo.get("message"):
            return str(cuerpo["message"])[:200]
    return str(e)[:200]


# --- preguntar y aprenderlo ---------------------------------------------------------------------------

SISTEMA_PREGUNTA = ("Eres un profesor que responde en español de forma clara, correcta y breve (3 a 8 frases). "
                    "Si es de programación, añade un ejemplo de código corto en un bloque ```. Sin relleno ni saludos.")


def responder(tema, abrir=None):
    """Pregunta a la IA y devuelve un documento como los de internet.py (para guardarlo en la biblioteca)."""
    texto = preguntar([{"role": "system", "content": SISTEMA_PREGUNTA}, {"role": "user", "content": tema}],
                      abrir=abrir)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    parrafos = [p.strip() for p in texto.split("\n\n") if len(p.strip()) > 40 and not p.strip().startswith("```")]
    codigo = re.search(r"```\w*\n(.+?)```", texto, re.S)
    titulo = tema.strip(" ?¿.").capitalize()[:90]
    return {"titulo": titulo, "url": "https://groq.com", "fuente": "IA (Groq)", "texto": texto,
            "licencia": f"respuesta generada por {modelo_actual()} (Apache 2.0)", "parrafos": parrafos,
            "codigo": codigo.group(1) if codigo else None, "desambiguacion": False, "opciones": []}


# --- entrenar: otras formas de decir cada orden ---------------------------------------------------------

SISTEMA_FRASES = (
    "Ayudas a entrenar a un asistente de voz en español llamado ARIS. Para cada orden te doy qué hace y unos ejemplos. "
    "Escribe frases NUEVAS y variadas con las que una persona le pediría eso: coloquiales, cortas y largas, con y sin "
    "«por favor», preguntas indirectas, como se habla en España y en Latinoamérica (Cuba incluida), sin tildes a veces "
    "y alguna errata leve. No repitas los ejemplos. Responde SOLO con JSON: {\"<orden>\": [\"frase\", ...], ...}")


def _normal(f):
    return " ".join(sorted(set(re.findall(r"[a-z0-9ñ]+", plano(f).lower()))))


def generar(nucleo, por_etiqueta=POR_ETIQUETA, abrir=None, al_avanzar=None):
    """Pide a la IA frases nuevas para cada orden y las guarda en datos/ia/entrenamiento.json. Devuelve los pares."""
    from .aprendizaje import FRASES_NUEVAS, leer_frases
    from .habilidades import REGISTRO
    from .intenciones import EJEMPLOS
    examen = {_normal(f) for f, _ in leer_frases() + leer_frases(FRASES_NUEVAS)}
    conocidas = {_normal(f) for frases in EJEMPLOS.values() for f in frases}
    etiquetas = [e for e in sorted(EJEMPLOS) if EJEMPLOS[e]]
    pares, tirados = [], 0
    for i in range(0, len(etiquetas), POR_PETICION):
        grupo = etiquetas[i:i + POR_PETICION]
        pedido = {}
        for e in grupo:
            h = REGISTRO.get(e.split("/")[0])
            pedido[e] = {"que_hace": (h.descripcion if h else e.replace("_", " ")) + (f" ({e.split('/')[1]})" if "/" in e else ""),
                         "ejemplos": EJEMPLOS[e][:6]}
        try:
            texto = preguntar([{"role": "system", "content": SISTEMA_FRASES},
                               {"role": "user", "content": f"Escribe {por_etiqueta} frases por orden.\n"
                                                           + json.dumps(pedido, ensure_ascii=False)}],
                              temperatura=0.9, maximo=MAX_SALIDA, json_pedido=True, abrir=abrir)
            datos = json.loads(texto)
        except ValueError:
            log.warning("ia: respuesta que no es JSON para %s", grupo)
            continue
        for e in grupo:
            for f in (datos.get(e) or [])[:por_etiqueta]:
                if not isinstance(f, str):
                    continue
                f = plano(f).lower().strip(" ?¿!¡.\"'")
                n = _normal(f)
                if not f or len(f) > 120 or n in conocidas:
                    continue
                if n in examen:                 # el examen tiene que seguir siendo honesto
                    tirados += 1
                    continue
                conocidas.add(n)
                pares.append((f, e))
        if al_avanzar:
            al_avanzar(min(i + POR_PETICION, len(etiquetas)), len(etiquetas))
        if i + POR_PETICION < len(etiquetas):
            time.sleep(PAUSA)
    os.makedirs(CARPETA, exist_ok=True)
    with open(CACHE, "w", encoding="utf-8") as fh:
        json.dump({"modelo": modelo_actual(), "fecha": time.strftime("%Y-%m-%d %H:%M"), "tirados_por_examen": tirados,
                   "pares": pares}, fh, ensure_ascii=False)
    log.info("ia: %d frases nuevas de %d órdenes (%d tiradas por coincidir con el examen)", len(pares),
             len(etiquetas), tirados)
    return pares


def pares_ia(memoria):
    """Las frases de la IA, solo si ARIS se las quedó (ajuste «usar_ia» = 1)."""
    if memoria.ajuste("usar_ia") != "1":
        return []
    try:
        with open(CACHE, encoding="utf-8") as fh:
            return [tuple(p) for p in json.load(fh)["pares"]]
    except (OSError, ValueError, KeyError):
        return []


def probar(nucleo, al_terminar=None, abrir=None, al_avanzar=None):
    """Genera frases con la IA, entrena una red candidata y se examina antes y después. Se queda con ellas solo si
    no empeora en ninguno de los dos exámenes. Devuelve el resumen (o None si ya estaba aprendiendo)."""
    from . import aprendizaje
    from .aprendizaje import FRASES_NUEVAS, TOLERANCIA, leer_frases, medir
    from .cerebro import Cerebro
    if not aprendizaje._trabajando.acquire(blocking=False):
        return None
    m = nucleo.memoria
    previo = m.ajuste("usar_ia")
    try:
        fijo, nuevas = leer_frases(), leer_frases(FRASES_NUEVAS)
        antes = (medir(nucleo, fijo)[0], medir(nucleo, nuevas)[0])
        pares = generar(nucleo, abrir=abrir, al_avanzar=al_avanzar)
        if not pares:
            r = {"frases": 0, "aceptada": False, "motivo": "la IA no dio frases útiles"}
        else:
            m.ajustar("usar_ia", "1")
            candidato = Cerebro(nucleo.sentido, nucleo.carpeta_cerebro, nucleo.biblioteca)
            candidato.entrenar(nucleo.pares_entrenamiento())
            despues = (medir(nucleo, fijo, candidato)[0], medir(nucleo, nuevas, candidato)[0])
            aceptada = despues[0] >= antes[0] - TOLERANCIA * len(fijo) and despues[1] >= antes[1]
            if aceptada:
                with nucleo._lock:
                    nucleo.clasificador = candidato
            else:
                m.ajustar("usar_ia", previo or "0")
            r = {"frases": len(pares), "aceptada": aceptada, "fijo": (antes[0], despues[0], len(fijo)),
                 "nuevas": (antes[1], despues[1], len(nuevas))}
        m.ajustar("ia_resumen", json.dumps(r))
        log.info("aprender de la IA: %s", r)
        if al_terminar:
            al_terminar(r)
        return r
    except SinIA as e:
        m.ajustar("usar_ia", previo or "0")
        log.warning("aprender de la IA: no pude (%s)", e)
        r = {"frases": 0, "aceptada": False, "motivo": str(e)}
        if al_terminar:
            al_terminar(r)
        return r
    except Exception:
        m.ajustar("usar_ia", previo or "0")
        log.exception("fallo al aprender de la IA")
        return None
    finally:
        aprendizaje._trabajando.release()
