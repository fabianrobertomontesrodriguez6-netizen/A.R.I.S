"""Páginas web estáticas (HTML + CSS): hacerlas, corregirlas, editarlas en tu editor, entrenarse y aprender mirando.

Pedido de Fabián (3 dic 2026): que ARIS trabaje con editores de código y escriba código, empezando por frontend
estático; con un sistema de recompensas (lo intenta hasta que esté bien, supervisada por Groq y por él); un modo de
aprendizaje en el que mira cómo programan Fabián o Claude y luego se le hacen pruebas («cámbiame esto», «copia aquí»,
«reescribe esto»); un panel en la ventana con cada archivo que escribe y lo que hizo. Motor: `frontend.py` (piezas,
modelo, validador, recompensas, profesora), `editar_web.py` (editar archivos reales), `aprendiz.py` (mirar a Claude).
"""
import copy
import os
import re
import threading
import time

from .. import config, frontend
from .. import editar_web as ew
from . import AMARILLO, ErrorHabilidad, Respuesta, habilidad, seguir_en_fondo

WEB = {"pagina_crear", "pagina_corregir", "codigo_editar", "pagina_valorar", "codigo_otra", "pagina_deshacer",
       "observar_codigo", "pagina_entrenar"}
_propios = {}                   # ruta -> lo último que escribió ARIS (para no confundirlo con lo que escribe Fabián)
_observador = None
_aprendiz = None
_entrenando = threading.Lock()


# --- escribir un archivo y enseñarlo en el panel «Código» ------------------------------------------------------------
def escribir_archivo(ctx, ruta, contenido, accion, autor="ARIS", deshacer=True):
    antes = ""
    if os.path.isfile(ruta):
        with open(ruta, encoding="utf-8", errors="replace") as f:
            antes = f.read()
    if antes == contenido:
        return False
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(contenido)
    _propios[os.path.realpath(ruta)] = contenido
    if deshacer:
        pila = getattr(ctx, "web_deshacer", None)
        if pila is None:
            pila = ctx.web_deshacer = []
        pila.append((ruta, antes if os.path.exists(ruta) else None, time.time()))
        del pila[:-30]
    panel(ctx, ruta, antes, contenido, accion, autor)
    return True


def panel(ctx, ruta, antes, despues, accion, autor):
    lineas, mas, menos = ew.diferencias(antes, despues, os.path.basename(ruta), 40)
    ctx.emitir("codigo", {"archivo": ruta, "autor": autor, "accion": accion[:220], "mas": mas, "menos": menos,
                          "lineas": lineas})


def _leer(ruta):
    with open(ruta, encoding="utf-8", errors="replace") as f:
        return f.read()


def _slug(texto):
    s = re.sub(r"[^a-z0-9]+", "-", frontend.plano(texto)).strip("-")
    return s[:40] or "pagina"


# --- la página en la que estamos trabajando -------------------------------------------------------------------------
def _web(ctx, obligatoria=True):
    w = getattr(ctx, "web", None)
    if w and os.path.isfile(w["html"]):
        return w
    r = (getattr(ctx, "objeto", None) or {}).get("ruta")
    if r and r.endswith((".html", ".htm")) and os.path.isfile(r):
        css = ew.hoja_de(r)
        ctx.web = {"html": r, "css": css, "carpeta": os.path.dirname(r), "modelo": None}
        return ctx.web
    if obligatoria:
        raise ErrorHabilidad("No tengo ninguna página abierta. Pídeme una («hazme una página de una panadería») o "
                             "ábreme un .html tuyo y dime qué le cambio.")
    return None


def _cambiada_a_mano(w):
    for r in (w["html"], w.get("css")):
        if r and os.path.isfile(r) and _propios.get(os.path.realpath(r)) not in (None, _leer(r)):
            return True
    return False


def _describir(modelo):
    todas = frontend.piezas()
    partes = []
    for s in modelo["secciones"]:
        nombre = {"tarjetas": "tarjetas", "galeria": "galería", "formulario": "formulario de contacto",
                  "preguntas": "preguntas frecuentes", "tabla": "horario"}.get(s["pieza"], s["pieza"])
        if s.get("n") and todas.get(s["pieza"], {}).get("item") and s["pieza"] != "cabecera":
            nombre += f" ({s['n']})"
        partes.append(nombre)
    return ", ".join(partes)


@habilidad("pagina_crear", "hacerte una página web estática (HTML y CSS) y abrirla en tu editor",
           "hazme una página web de una cafetería con galería y formulario de contacto", requiere=True, accion=True)
def pagina_crear(ctx, pedido):
    from .proyectos import abrir_en_editor, raiz_proyectos
    modelo = frontend.entender(pedido)
    base = os.path.join(raiz_proyectos(ctx), "Paginas web")
    carpeta = os.path.join(base, _slug(modelo["titulo"]))
    n = 2
    while os.path.exists(carpeta):
        carpeta = os.path.join(base, f"{_slug(modelo['titulo'])}-{n}")
        n += 1
    html_, css = frontend.escribir(modelo)
    ruta_html, ruta_css = os.path.join(carpeta, "index.html"), os.path.join(carpeta, "estilos.css")
    escribir_archivo(ctx, ruta_html, html_, f"Página nueva: {_describir(modelo)}", deshacer=False)
    escribir_archivo(ctx, ruta_css, css, "Sus estilos (colores, letra, rejillas y móvil)", deshacer=False)
    ctx.web = {"html": ruta_html, "css": ruta_css, "carpeta": carpeta, "modelo": modelo,
               "inicial": copy.deepcopy(modelo), "correcciones": 0, "ts": time.time()}
    from .trabajo import fijar_objeto
    fijar_objeto(ctx, ruta_html)
    editor = abrir_en_editor(ctx, carpeta)
    if editor == "code":
        ctx.sistema.lanzar(["code", "--goto", ruta_html])
    problemas = frontend.revisar(html_, css)
    texto = (f"Hice «{modelo['titulo']}» en {carpeta}: {_describir(modelo)}. La abro en {editor}. "
             + ("Mi revisión: HTML y CSS correctos." if not problemas else "Mi revisión encontró: " +
                "; ".join(problemas[:3]) + "."))
    from .. import ia
    if ia.configurada():
        _supervisar_en_fondo(ctx, ctx.web)
        texto += " Se la paso a la profesora (Groq) para que me la corrija; te aviso de la nota."
    texto += " Dime qué cambio («ponle el fondo oscuro», «quita la galería», «4 fotos») o «bien» si te gusta."
    return Respuesta(texto, voz=f"Hice la página {modelo['titulo']} y la abro en tu editor.")


class _Interrumpido(Exception):
    pass


def _supervisar_en_fondo(ctx, w):
    cerrar = seguir_en_fondo(ctx)

    def guardar(html_, css):
        if _cambiada_a_mano(w) or getattr(ctx, "web", None) is not w:
            raise _Interrumpido()       # Fabián la está tocando (o ya trabajamos en otra): no le piso nada
        escribir_archivo(ctx, w["html"], html_, "Corrijo lo que me dijo la profesora", deshacer=False)
        escribir_archivo(ctx, w["css"], css, "Corrijo lo que me dijo la profesora", deshacer=False)

    def avance(i, nota, comentario):
        ctx.emitir("aviso", {"habilidad": "pagina_crear", "texto": f"Profesora, intento {i}: {nota:.0f}/10. "
                                                                    f"{comentario}"})

    def trabajar():
        try:
            r, html_, css = frontend.supervisar(w["modelo"], al_avanzar=avance, guardar=guardar)
            guardar(html_, css)
            w["supervision"] = r
            hechas = [c["hecho"] for c in r["correcciones"] if "hecho" in c]
            texto = ((f"Aprobada al intento {r['intentos']} con un {r['notas'][-1]:.0f}" if r["aprobado"] else
                      f"No llegué al aprobado en {r['intentos']} intentos (última nota {r['notas'][-1]:.0f})") +
                     f". Recompensa: {r['recompensa']}/10." + (" Corregí: " + "; ".join(hechas[:5]) + "." if hechas
                                                              else ""))
            ctx.emitir("aviso", {"habilidad": "pagina_crear", "texto": texto})
            cerrar("hecha")
        except _Interrumpido:
            ctx.emitir("aviso", {"habilidad": "pagina_crear", "texto": "Dejo la corrección con la profesora: estás "
                                                                       "tocando la página tú."})
            cerrar("cancelada")
        except Exception as e:          # noqa: BLE001 — sin internet, límite de Groq…
            ctx.emitir("aviso", {"habilidad": "pagina_crear", "texto": f"La profesora no pudo corregirme: {e}"})
            cerrar("fallida", e)
    threading.Thread(target=trabajar, daemon=True, name="profesora-html").start()


# --- correcciones de Fabián -------------------------------------------------------------------------------------------
@habilidad("pagina_corregir", "cambiar la página según lo que me digas", "ponle el fondo oscuro", requiere=True,
           nivel=AMARILLO)
def pagina_corregir(ctx, cambio):
    w = _web(ctx)
    ops = frontend.ops_de_frase(cambio) if w.get("modelo") and not _cambiada_a_mano(w) else []
    if not ops:
        return codigo_editar(ctx, cambio)
    hechas, fallos = [], []
    for op in ops:
        try:
            hechas.append(frontend.aplicar(w["modelo"], op))
        except ValueError as e:
            fallos.append(str(e))
    if not hechas:
        return codigo_editar(ctx, cambio)
    html_, css = frontend.escribir(w["modelo"])
    escribir_archivo(ctx, w["html"], html_, f"Fabián: «{cambio}» → " + "; ".join(hechas))
    escribir_archivo(ctx, w["css"], css, f"Fabián: «{cambio}» → " + "; ".join(hechas))
    w["correcciones"] = w.get("correcciones", 0) + 1
    w.setdefault("ops_fabian", []).extend(ops)
    ctx.ultima_web = {"tipo": "modelo"}
    return ("Hecho: " + "; ".join(hechas) + "." + (" No pude: " + "; ".join(fallos) + "." if fallos else "") +
            " ¿Así está bien?")


# --- editar el archivo de verdad («copia esto aquí», «cambia el título por…») -----------------------------------------
@habilidad("codigo_editar", "editar tu HTML o CSS: copiar, mover, borrar, reescribir y cambiar estilos",
           "copia la primera tarjeta debajo de la portada", requiere=True, nivel=AMARILLO)
def codigo_editar(ctx, orden, alt=0):
    w = _web(ctx)
    html_ = _leer(w["html"])
    css = _leer(w["css"]) if w.get("css") and os.path.isfile(w["css"]) else ""
    try:
        nuevo_html, nuevo_css, que = ew.ejecutar(html_, css, orden, alt=alt)
    except ValueError as e:
        raise ErrorHabilidad(f"No pude: {e}. Puedo copiar, mover, borrar, reescribir el texto, añadir secciones de "
                             "mi repertorio y cambiar estilos («pon el fondo de la cabecera en rojo»). Para «esto» y "
                             "«aquí» selecciona el trozo en el editor y guarda el archivo antes.") from None
    if nuevo_css != css and not w.get("css"):
        raise ErrorHabilidad("Esta página no enlaza ninguna hoja de estilos (<link rel=\"stylesheet\">); no sé "
                             "dónde poner el estilo.")
    cambios = 0
    cambios += escribir_archivo(ctx, w["html"], nuevo_html, f"«{orden}» → {que}")
    if w.get("css"):
        cambios += escribir_archivo(ctx, w["css"], nuevo_css, f"«{orden}» → {que}")
    if w.get("modelo") and nuevo_html != html_:
        w["modelo"] = None              # el archivo ya no sale del modelo: a partir de aquí se edita a mano
    problemas = frontend.revisar_html(nuevo_html, fragmento=True) + frontend.revisar_css(nuevo_css)
    tags = re.findall(r"(?:^|\s)(?:\w+ «([\w-]+)»|(\w+))", que)
    ctx.ultima_web = {"tipo": "edicion", "orden": orden, "alt": alt, "que": que,
                      "elegidos": [("." + a) if a else b for a, b in tags[:1]]}
    if not cambios:
        return f"Lo intenté ({que}), pero el archivo quedó igual."
    return (f"Hecho: {que}." + (" Ojo, mi revisión ve: " + "; ".join(problemas[:2]) + "." if problemas else "") +
            " Si no era eso, dime «esa no» y pruebo con otro.")


@habilidad("codigo_otra", "probar con otro elemento cuando me equivoqué al editar", "esa no, la otra")
def codigo_otra(ctx):
    u = getattr(ctx, "ultima_web", None)
    if not u or u.get("tipo") != "edicion":
        raise ErrorHabilidad("No acabo de editar nada que pueda cambiar por otro.")
    _deshacer_uno(ctx, silencioso=True)
    ew.premiar_eleccion(u["orden"], False, u.get("elegidos") or [])
    frontend.apuntar({"pedido": u["orden"], "supervisor": "fabian", "tipo": "edicion", "aprobado": False,
                      "recompensa": 0, "intentos": u["alt"] + 1, "notas": [0]})
    try:
        return codigo_editar(ctx, u["orden"], alt=u["alt"] + 1)
    except ErrorHabilidad:
        raise ErrorHabilidad("Lo deshice, pero no tengo otro candidato. Selecciónalo en el editor y dime la orden "
                             "con «esto».") from None


@habilidad("pagina_valorar", "apuntarme si lo que hice en la página está bien (mi recompensa)", "bien, así está bien")
def pagina_valorar(ctx, valor="bien"):
    w = _web(ctx, obligatoria=False)
    u = getattr(ctx, "ultima_web", None) or {}
    positivo = not re.search(r"\b(mal|no me gusta|horrible|feo|fea)\b", frontend.plano(valor))
    if u.get("tipo") == "edicion":
        ew.premiar_eleccion(u["orden"], positivo, u.get("elegidos") or [])
        frontend.apuntar({"pedido": u["orden"], "supervisor": "fabian", "tipo": "edicion", "aprobado": positivo,
                          "recompensa": frontend.recompensa(10, u["alt"] + 1) if positivo else 0,
                          "intentos": u["alt"] + 1, "notas": [10 if positivo else 0]})
        ctx.ultima_web = None
        return ("Apuntado: a la próxima elijo así." if positivo else
                "Apuntado. Dime «esa no» y pruebo con otro, o «deshaz el cambio de la página».")
    if not w or not w.get("inicial"):
        return "Gracias, Señor." if positivo else "¿Qué le cambio?"
    if not positivo:
        return "Dime qué le cambio: por ejemplo «quita la galería», «pon el fondo oscuro» o «4 tarjetas»."
    final = w.get("modelo") or w["inicial"]
    valor_ = frontend.recompensa(10, w.get("correcciones", 0) + 1)
    frontend.premiar(w["inicial"]["pedido"], w["inicial"], final, valor_, peso=2.0, ops=w.get("ops_fabian", []))
    frontend.apuntar({"pedido": w["inicial"]["pedido"], "supervisor": "fabian", "aprobado": True,
                      "recompensa": valor_, "intentos": w.get("correcciones", 0) + 1, "notas": [10],
                      "correcciones": [{"op": o, "hecho": "Fabián"} for o in w.get("ops_fabian", [])]})
    w["inicial"] = copy.deepcopy(final)
    w["correcciones"], w["ops_fabian"] = 0, []
    return (f"Gracias, Señor. Recompensa: {valor_}/10" + (" (a la primera)." if valor_ == 10 else
                                                          ", por las correcciones que me hiciste.") +
            " Me lo apunto para la próxima página parecida.")


def _deshacer_uno(ctx, silencioso=False):
    pila = getattr(ctx, "web_deshacer", None) or []
    if not pila:
        raise ErrorHabilidad("No tengo cambios de código que deshacer.")
    ruta, antes, ts = pila.pop()
    juntos = [(ruta, antes)]
    while pila and abs(pila[-1][2] - ts) < 2:          # el HTML y el CSS de una misma orden van juntos
        r, a, _ = pila.pop()
        juntos.append((r, a))
    for r, a in juntos:
        if a is None:
            os.remove(r)
        else:
            escribir_archivo(ctx, r, a, "Deshago el último cambio", deshacer=False)
    return [os.path.basename(r) for r, _ in juntos]


@habilidad("pagina_deshacer", "deshacer el último cambio que hice en tu código", "deshaz el cambio de la página",
           nivel=AMARILLO)
def pagina_deshacer(ctx):
    archivos = _deshacer_uno(ctx)
    w = getattr(ctx, "web", None)
    if w:
        w["modelo"] = None
    return "Deshecho en " + " y ".join(archivos) + "."


# --- entrenamiento con la profesora -----------------------------------------------------------------------------------
@habilidad("pagina_entrenar", "entrenarme haciendo páginas web con la profesora (Groq) y sus notas",
           "entrénate en html y css")
def pagina_entrenar(ctx, n=None):
    from .. import ia
    from ..texto import a_numero
    if not ia.configurada():
        raise ErrorHabilidad("Para entrenarme con la profesora necesito la clave de Groq («./aris-consola groq»).")
    if not _entrenando.acquire(blocking=False):
        return "Ya estoy entrenando; te aviso al terminar."
    try:
        total = max(1, min(8, int(a_numero(str(n)) if n else 3)))
    except (TypeError, ValueError):
        total = 3
    cerrar = seguir_en_fondo(ctx)

    def avisar(texto):
        ctx.emitir("aviso", {"habilidad": "pagina_entrenar", "texto": texto})

    def trabajar():
        resultados = []
        try:
            lista = frontend.encargos(total)
            avisar(f"La profesora me puso {len(lista)} encargos. Empiezo con «{lista[0]}»." if lista else
                   "La profesora no me dio encargos.")
            for i, encargo in enumerate(lista, 1):
                modelo = frontend.entender(encargo)
                carpeta = os.path.join(frontend.CARPETA, "practicas", time.strftime("%Y%m%d-%H%M") + "-" +
                                       _slug(modelo["titulo"]))

                def guardar(h, c, carpeta=carpeta, encargo=encargo):
                    escribir_archivo(ctx, os.path.join(carpeta, "index.html"), h, f"Práctica: «{encargo}»",
                                     deshacer=False)
                    escribir_archivo(ctx, os.path.join(carpeta, "estilos.css"), c, f"Práctica: «{encargo}»",
                                     deshacer=False)
                r, h, c = frontend.supervisar(modelo, guardar=guardar)
                resultados.append(r)
                avisar(f"Encargo {i}/{len(lista)}: {'aprobado' if r['aprobado'] else 'suspendido'} en {r['intentos']}"
                       f" intento(s), notas {', '.join(f'{x:.0f}' for x in r['notas'])}; recompensa {r['recompensa']}.")
                edicion = _practicar_edicion(ctx, carpeta, encargo)
                if edicion:
                    avisar(edicion)
                time.sleep(20)
            if resultados:
                media = sum(r["recompensa"] for r in resultados) / len(resultados)
                avisar(f"Entrenamiento terminado: {sum(r['aprobado'] for r in resultados)} de {len(resultados)} "
                       f"aprobados, recompensa media {media:.1f}/10. «Cómo vas con html» para ver mi progreso.")
            cerrar("hecha")
        except Exception as e:          # noqa: BLE001
            avisar(f"Paré el entrenamiento: {e}")
            cerrar("fallida", e)
        finally:
            _entrenando.release()
    threading.Thread(target=trabajar, daemon=True, name="entrenar-html").start()
    return Respuesta(f"Me pongo a entrenar con la profesora: {total} encargos. Cada uno lo intento hasta que me "
                     "lo apruebe (o 6 veces) y luego me pone pruebas de edición. Lo verás en el panel de código; "
                     "te aviso con las notas.", voz="Me pongo a entrenar HTML y CSS con la profesora.")


def _practicar_edicion(ctx, carpeta, encargo):
    """La profesora pide 2 cambios en palabras; los hago en el archivo y ella dice si acerté. Si fallo, pruebo con
    el siguiente candidato (hasta 3) y aprendo qué elemento era."""
    from .. import ia
    ruta_h, ruta_c = os.path.join(carpeta, "index.html"), os.path.join(carpeta, "estilos.css")
    html_, css = _leer(ruta_h), _leer(ruta_c)
    try:
        ordenes = frontend.ordenes_edicion(html_, encargo)
    except Exception as e:              # noqa: BLE001
        return f"No hubo pruebas de edición: {e}"
    bien = 0
    for orden in ordenes:
        acierto, intentos = False, 0
        for alt in range(3):
            intentos += 1
            try:
                h2, c2, que = ew.ejecutar(html_, css, orden, alt=alt)
            except ValueError as e:
                frontend.apuntar({"pedido": orden, "supervisor": "groq", "tipo": "edicion", "aprobado": False,
                                  "recompensa": 0, "intentos": intentos, "notas": [0], "comentario": str(e)})
                break
            time.sleep(15)
            try:
                juicio = frontend.juzgar_edicion(orden, html_, css, h2, c2)
            except ia.SinIA:
                return None
            tags = re.findall(r"(?:^|\s)(?:\w+ «([\w-]+)»|(\w+))", que)
            ew.premiar_eleccion(orden, juicio["correcto"], [("." + a) if a else b for a, b in tags[:1]])
            if juicio["correcto"]:
                escribir_archivo(ctx, ruta_h, h2, f"Prueba: «{orden}» → {que}", deshacer=False)
                escribir_archivo(ctx, ruta_c, c2, f"Prueba: «{orden}» → {que}", deshacer=False)
                html_, css, acierto = h2, c2, True
                break
        bien += acierto
        frontend.apuntar({"pedido": orden, "supervisor": "groq", "tipo": "edicion", "aprobado": acierto,
                          "recompensa": frontend.recompensa(10, intentos) if acierto else 0, "intentos": intentos,
                          "notas": [10 if acierto else 0]})
    return f"Pruebas de edición: {bien} de {len(ordenes)} bien." if ordenes else None


@habilidad("pagina_progreso", "decirte cómo voy aprendiendo HTML y CSS (notas y recompensas)", "cómo vas con html")
def pagina_progreso(ctx):
    r = frontend.resumen_progreso()
    if not r:
        return "Aún no tengo notas de HTML. Dime «entrénate en html» o pídeme una página."
    paginas = [x for x in r["ultimos"] if x.get("tipo") != "edicion"]
    texto = (f"Llevo {r['total']} ejercicios de HTML y CSS: {r['aprobados']} aprobados, {r['a_la_primera']} a la "
             f"primera. Recompensa media de los últimos 10: {r['media']}/10"
             + (f" (antes {r['media_antes']})." if r["media_antes"] is not None else ".") +
             f" Piezas aprendidas: {r['piezas']}. Correcciones tuyas: {r['de_fabian']}.")
    if paginas:
        ultimo = paginas[-1]
        texto += f"\nÚltimo: «{ultimo['pedido'][:80]}» → {'aprobado' if ultimo.get('aprobado') else 'suspendido'}"
        texto += f", recompensa {ultimo.get('recompensa', 0)}."
    return texto


# --- modo aprendizaje: mirar cómo programas tú -------------------------------------------------------------------------
@habilidad("observar_codigo", "mirar cómo programas (HTML y CSS) y aprenderme tus piezas", "mira cómo programo")
def observar_codigo(ctx, carpeta=None):
    global _observador
    from .trabajo import encontrar
    if carpeta:
        try:
            ruta = encontrar(ctx, carpeta)
        except ErrorHabilidad:
            ruta = os.path.expanduser(carpeta.strip())
        carpeta = ruta if os.path.isdir(ruta) else os.path.dirname(ruta)
    else:
        w = _web(ctx, obligatoria=False)
        from .codigo import _carpeta_trabajo
        carpeta = (w or {}).get("carpeta") or _carpeta_trabajo(ctx)
    if not carpeta or not os.path.isdir(carpeta):
        raise ErrorHabilidad("Dime qué carpeta miro: «mira cómo programo en /ruta/al/proyecto».")
    if _observador:
        _observador.parar.set()

    def al_ver(ruta, lineas, mas, menos, aprendidas):
        real = os.path.realpath(ruta)
        if _propios.get(real) is not None and _propios[real] == _leer(ruta):
            return                      # lo escribí yo
        ctx.emitir("codigo", {"archivo": ruta, "autor": "Fabián",
                              "accion": "Te veo escribir" + (": me aprendo " + ", ".join(f"«{a}»" for a in aprendidas)
                                                             if aprendidas else ""),
                              "mas": mas, "menos": menos, "lineas": lineas})
    _observador = ew.Observador(carpeta, al_ver, origen="Fabián")
    _observador.empezar()
    ctx.observando = carpeta
    return (f"Modo aprendizaje: miro {carpeta}. Cada vez que guardes un .html o .css lo verás en el panel de código y "
            "me aprenderé sus secciones como piezas (con un comentario <!-- aris: palabras --> me dices cómo se piden). "
            "Luego ponme a prueba: «copia esto aquí», «cambia el título por…», «pon el fondo de la cabecera en rojo».")


@habilidad("observar_parar", "dejar de mirar cómo programas", "deja de mirar")
def observar_parar(ctx):
    global _observador
    if not _observador:
        return "No estaba mirando ninguna carpeta."
    _observador.parar.set()
    aprendidas = _observador.aprendidas
    _observador = None
    ctx.observando = None
    return ("Dejo de mirar. " + (f"Me aprendí {len(aprendidas)} piezas: " + ", ".join(aprendidas[:10]) + "."
                                 if aprendidas else "No vi piezas nuevas."))


# --- mirar a Claude -------------------------------------------------------------------------------------------------
def arrancar_aprendiz(ctx):
    """Empieza a mirar a Claude (al pedirlo, y al arrancar si lo dejaste activado)."""
    global _aprendiz
    from .. import aprendiz

    def al_codigo(ruta, antes, despues, accion):
        panel(ctx, ruta, antes, despues, accion, "Claude")

    def al_pieza(ruta):
        if os.path.isfile(ruta):
            try:
                for p in ew.piezas_de_archivo(ruta):
                    try:
                        frontend.aprender_pieza(p["nombre"], p, origen="Claude")
                    except ValueError:
                        pass
            except Exception:           # noqa: BLE001
                pass
    if _aprendiz and _aprendiz.activo:
        return False
    _aprendiz = aprendiz.Aprendiz(al_codigo=al_codigo, al_pieza=al_pieza)
    return _aprendiz.empezar()


@habilidad("observar_claude", "mirar cómo trabaja Claude contigo y aprenderme sus pasos", "mira lo que hace claude")
def observar_claude(ctx, parar=None):
    global _aprendiz
    if parar:
        if _aprendiz:
            _aprendiz.detener()
            _aprendiz = None
        ctx.memoria.ajustar("observar_claude", "0")
        return "Dejo de mirar a Claude."
    if not os.path.isdir(os.path.expanduser("~/.claude/projects")):
        raise ErrorHabilidad("No encuentro los registros de Claude Code en este PC (~/.claude/projects).")
    nuevo = arrancar_aprendiz(ctx)
    ctx.memoria.ajustar("observar_claude", "1")
    return ("Miro a Claude: " if nuevo else "Ya estaba mirando a Claude: ") + (
        "lo que le pides, cada paso que da (qué herramienta, para qué, en qué archivo) y lo que te responde. Los "
        "archivos que escriba salen en el panel de código y su HTML/CSS me lo aprendo. No guardo lo que devuelven sus "
        "herramientas. Pregúntame «qué aprendiste de Claude» o «cómo hizo Claude lo de…».")


@habilidad("claude_lecciones", "contarte lo que aprendí mirando a Claude", "qué aprendiste de claude")
def claude_lecciones(ctx, que=None):
    from .. import aprendiz
    if que:
        halladas = aprendiz.buscar(que)
        if not halladas:
            return f"No vi a Claude hacer nada sobre «{que}»."
        l = halladas[0]
        pasos = l["pasos"]
        lista = "\n".join(f"{i}. {p['que']}" for i, p in enumerate(pasos[:15], 1))
        mas = f"\n… y {len(pasos) - 15} pasos más." if len(pasos) > 15 else ""
        cuando = time.strftime("%d/%m %H:%M", time.localtime(l.get("inicio", 0)))
        return Respuesta(f"El {cuando} le pediste: «{l['pedido'][:200]}»\nCómo lo hizo ({len(pasos)} pasos):\n{lista}"
                         f"{mas}\n\nLo que te respondió: {l['respuesta'][:500]}",
                         voz=f"Lo hizo en {len(pasos)} pasos; te los dejo en pantalla.")
    todas = aprendiz.lecciones()
    activo = bool(_aprendiz and _aprendiz.activo)
    if not todas:
        return ("Estoy mirando a Claude, pero aún no terminó ninguna tarea." if activo else
                "Aún no miré a Claude. Dime «mira lo que hace Claude».")
    herramientas = {}
    for l in todas:
        for p in l["pasos"]:
            herramientas[p["herramienta"]] = herramientas.get(p["herramienta"], 0) + 1
    top = ", ".join(f"{k} ({v})" for k, v in sorted(herramientas.items(), key=lambda x: -x[1])[:5])
    ultimas = "\n".join(f"- «{l['pedido'][:90]}» ({len(l['pasos'])} pasos)" for l in todas[-3:])
    return (f"Vi a Claude hacer {len(todas)} tareas{' (sigo mirando)' if activo else ''}. Lo que más usa: {top}.\n"
            f"Las últimas:\n{ultimas}\nPregúntame «cómo hizo Claude lo de …» para ver los pasos.")


# --- qué orden es para la página (lo llama el núcleo antes de su gramática general) ------------------------------------
_VALORAR = re.compile(r"(?:(?:muy |esta |asi esta |asi )?(?:bien|perfecto|perfecta|genial|excelente|correcto|me gusta"
                      r"|eso es|asi si|buen trabajo|muy bien hecho)|(?:esta |)mal|no me gusta)(?: aris)?(?: senor)?")
_OTRA = re.compile(r"(?:no,? )?(?:esa|ese|eso) no(?: era)?(?:,? (?:la|el) otr[oa])?|(?:la|el) otr[oa]|te equivocaste"
                   r"(?: de (?:elemento|sitio|seccion))?|no era (?:esa|ese|eso)|prueba con otr[oa]")


def desvio(ctx, t, interpretado):
    """Si estamos trabajando en una página y lo que dices es para ella, (intención, parámetros); si no, None."""
    p = frontend.plano(t).strip(" .!¡¿?")
    ultima = getattr(ctx, "habilidad_anterior", None) or ""
    w = getattr(ctx, "web", None)
    reciente = ultima in WEB or bool(re.search(r"\b(pagina|web|html|css)\b", p))
    if not reciente or not (w or ultima in WEB):
        return None
    if interpretado and interpretado[0] in WEB | {"pagina_progreso", "observar_parar", "observar_claude",
                                                  "claude_lecciones", "pagina_entrenar"}:
        return None
    if _OTRA.fullmatch(p) and (getattr(ctx, "ultima_web", None) or {}).get("tipo") == "edicion":
        return "codigo_otra", {}
    if _VALORAR.fullmatch(p) and ultima in WEB:
        return "pagina_valorar", {"valor": t}
    if re.fullmatch(r"(?:deshaz|deshace|revierte|vuelve atras)(?: (?:el|ese|lo|eso|ultimo|cambio|lo ultimo))*", p):
        return "pagina_deshacer", {}
    if _web(ctx, obligatoria=False) is None:
        return None
    if w and w.get("modelo") and frontend.ops_de_frase(t):
        return "pagina_corregir", {"cambio": t}
    try:
        w2 = _web(ctx, obligatoria=False)
        html_ = _leer(w2["html"])
        css = _leer(w2["css"]) if w2.get("css") and os.path.isfile(w2["css"]) else ""
        if not re.search(r"\b(?:esto|eso|aqui|aca|alli|ahi|alla)\b", p):     # sin tocar la selección al probar
            ew.ejecutar(html_, css, t)
        elif not re.match(r"(?:copia|duplica|mueve|pasa|lleva|borra|quita|elimina|cambia|reescribe|pon|centra)", p):
            return None
        return "codigo_editar", {"orden": t}
    except (ValueError, OSError):
        return None
