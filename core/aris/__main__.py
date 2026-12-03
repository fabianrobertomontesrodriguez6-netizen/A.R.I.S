"""Uso:  python3 -m aris servir | chat | decir "frase" | escuchar | medir | aprender"""
import argparse
import asyncio
import logging
import os
import sys

from . import config


def _servir(args):
    from .nucleo import Nucleo
    from .servidor import Servidor
    from .voz import Voz
    voz = None
    if not args.sin_voz:
        if Voz.disponible():
            voz = Voz()
        else:
            logging.warning("sin voz: faltan Piper o el modelo en %s", config.MODELOS)
    servidor = None
    try:
        servidor = Servidor(Nucleo(), voz=voz)
        asyncio.run(servidor.servir())
    except KeyboardInterrupt:
        pass
    finally:
        if voz:
            voz.cerrar()
        try:
            from .navegador import cerrar_compartido
            cerrar_compartido()
        except Exception:
            logging.exception("no pude cerrar el navegador interno")
    if servidor and servidor.recargar:
        from .recarga import reiniciar
        reiniciar()             # mismo proceso, código nuevo: la ventana se reconecta sola


def _conectar(al_recibir=None):
    from .cliente import Cliente
    try:
        return Cliente(al_recibir=al_recibir)
    except OSError:
        return None


def _mostrar(m):
    d = m["datos"]
    if m["tipo"] == "decir":
        print(f"\nARIS: {d.get('texto', '')}")
    elif m["tipo"] == "aviso":
        print(f"\n[aviso] {d.get('texto', '')}")
    elif m["tipo"] == "pedir_aprobacion":
        print(f"\n[pendiente {d.get('pendiente')}] {d.get('descripcion', '')}")


def _chat(args):
    cliente = _conectar(_mostrar)
    if cliente:
        preguntar = cliente.preguntar
        print("Conectado a ARIS. Escribe una orden (Ctrl+D para salir).")
    else:
        from .nucleo import Nucleo
        preguntar = Nucleo().procesar
        print("ARIS en modo local, sin servidor: los recordatorios no sonarán. "
              "Escribe una orden (Ctrl+D para salir).")
    while True:
        try:
            frase = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if frase:
            print(f"ARIS: {preguntar(frase) or '(sin respuesta)'}")


def _decir(args):
    cliente = _conectar()
    if cliente:
        print(cliente.preguntar(" ".join(args.frase)))
    else:
        from .nucleo import Nucleo
        print(Nucleo().procesar(" ".join(args.frase)))


def _escuchar(args):
    # Vosk vive en un entorno virtual propio; si no estamos en él, nos relanzamos allí.
    if os.path.isfile(config.VENV_PYTHON) and \
            os.path.realpath(sys.prefix) != os.path.realpath(os.path.dirname(os.path.dirname(config.VENV_PYTHON))):
        os.execv(config.VENV_PYTHON, [config.VENV_PYTHON, "-m", "aris", "escuchar"])
    from .oido import escuchar
    escuchar()


def _medir(args):
    """Cuánto entiende ARIS con el conjunto fijo de frases (tests/frases_reales.txt)."""
    from .aprendizaje import FRASES_REALES, medir
    from .nucleo import Nucleo
    nucleo = Nucleo()
    bien, total, fallos = medir(nucleo)
    if not total:
        print(f"No hay frases en {FRASES_REALES}")
        return
    for frase, esperada, obtenida in fallos:
        print(f"  ✗ «{frase}»: esperaba {esperada}, entendí {obtenida}")
    print(f"Acierto: {bien}/{total} ({100 * bien / total:.0f} %)"
          + ("" if nucleo.clasificador.con_sentido else " — sin el modelo de sentido"))
    from .aprendizaje import FRASES_NUEVAS, leer_frases
    nuevas = leer_frases(FRASES_NUEVAS)
    if nuevas:
        bien, total, fallos = medir(nucleo, nuevas)
        print("\nFrases nuevas (no se usan para ajustar; miden si generaliza):")
        for frase, esperada, obtenida in fallos:
            print(f"  ✗ «{frase}»: esperaba {esperada}, entendí {obtenida}")
        print(f"Acierto: {bien}/{total} ({100 * bien / total:.0f} %)")


def _aprender(args):
    """Un ciclo de aprendizaje ahora mismo, sin esperar a la hora."""
    from . import aprendizaje
    from .nucleo import Nucleo
    print(aprendizaje.ciclo(Nucleo()))


def _config_correo(args):
    """Conecta tu correo: la contraseña se escribe sin verse y se guarda solo en este PC (permisos 600)."""
    import getpass
    from .correo import RUTA_CORREO, Correo, ErrorCorreo, guardar_secreto, servidor_para
    print("Conectar tu correo con ARIS (solo lectura: no borra, no envía, no marca nada como leído).\n")
    usuario = input("Tu dirección de correo: ").strip()
    servidor = servidor_para(usuario)
    if "gmail" in servidor:
        print("\nGmail necesita una «contraseña de aplicación» (no la tuya normal):\n"
              "  1. Entra en https://myaccount.google.com/apppasswords (hace falta tener la verificación en dos pasos).\n"
              "  2. Crea una con el nombre «ARIS» y copia las 16 letras.\n"
              "  3. IMAP debe estar activado: Gmail → Configuración → Reenvío y correo POP/IMAP.\n")
    otro = input(f"Servidor IMAP [{servidor}]: ").strip()
    clave = getpass.getpass("Contraseña de aplicación (no se ve al escribir): ").replace(" ", "")
    datos = {"usuario": usuario, "clave": clave, "servidor": otro or servidor, "puerto": 993}
    guardar_secreto(RUTA_CORREO, datos)
    try:
        n = Correo(config.BASE_DATOS).probar()
        print(f"\nConectado. Tienes {n} correos sin leer. ARIS revisará tu correo cada 5 minutos y te avisará.")
    except ErrorCorreo as e:
        print(f"\nNo funcionó: {e}\nVuelve a intentarlo con «./aris-consola correo».")


def _config_calendario(args):
    from .correo import RUTA_CALENDARIO, Calendario, ErrorCorreo, guardar_secreto, leer_secreto
    from datetime import date
    print("Conectar tu Google Calendar (solo lectura).\n\n"
          "  1. Abre https://calendar.google.com → ⚙ Configuración → en la izquierda, tu calendario.\n"
          "  2. Baja hasta «Integrar el calendario» y copia la «Dirección secreta en formato iCal».\n"
          "     (Es privada: quien la tenga ve tu calendario. Solo se guarda en este PC.)\n")
    urls = list((leer_secreto(RUTA_CALENDARIO) or {}).get("urls", []))
    while True:
        url = input("Pega la dirección (o Enter para terminar): ").strip()
        if not url:
            break
        if not url.startswith("https://"):
            print("Debe empezar por https://")
            continue
        urls.append(url)
    if not urls:
        print("No guardé nada.")
        return
    guardar_secreto(RUTA_CALENDARIO, {"urls": list(dict.fromkeys(urls))})
    try:
        n = len(Calendario(config.BASE_DATOS).del_dia(date.today()))
        print(f"\nConectado: hoy tienes {n} eventos. ARIS te avisará 15 minutos antes de cada uno.")
    except ErrorCorreo as e:
        print(f"\nNo funcionó: {e}")


def _config_groq(args):
    """Guarda la clave de Groq (no se muestra al escribirla) y comprueba que funciona."""
    import getpass
    from .correo import guardar_secreto
    from . import ia
    print("Crea una clave gratis en https://console.groq.com/keys y pégala aquí (no se verá al escribir).")
    clave = getpass.getpass("Clave de Groq: ").strip().strip("\"'").strip()
    if not clave:
        print("No guardé nada.")
        return
    if not clave.startswith("gsk_") or len(clave) < 40 or any(c.isspace() for c in clave):
        print(f"Eso no parece una clave de Groq (empiezan por «gsk_» y tienen unos 56 caracteres; la tuya tiene "
              f"{len(clave)}). Cópiala entera de console.groq.com/keys y vuelve a intentarlo.")
        return
    guardar_secreto(ia.RUTA_CLAVE, {"clave": clave, "modelo": ia.MODELO})
    try:
        r = ia.preguntar([{"role": "user", "content": "Responde solo: listo"}], maximo=300)
        print(f"Conectado con Groq ({ia.MODELO}): {r}. Ya puedes decirle a ARIS «aprende de la ia».")
    except ia.SinIA as e:
        print(f"Guardada, pero no funcionó: {e}")


def _morir_con_el_padre():
    """Si la ventana que nos lanzó desaparece (aunque sea de golpe), nos apagamos también."""
    padre = os.environ.get("ARIS_PADRE")
    if not padre:
        return
    import signal
    import threading
    import time

    def vigilar():
        while os.getppid() == int(padre):
            time.sleep(2)
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Thread(target=vigilar, daemon=True).start()


def main():
    p = argparse.ArgumentParser(prog="aris", description="A.R.I.S — núcleo")
    sub = p.add_subparsers(dest="orden", required=True)
    s = sub.add_parser("servir", help="arranca el núcleo (y la voz si está instalada)")
    s.add_argument("--sin-voz", action="store_true")
    s.set_defaults(fn=_servir)
    sub.add_parser("chat", help="conversación por texto").set_defaults(fn=_chat)
    d = sub.add_parser("decir", help="envía una sola frase")
    d.add_argument("frase", nargs="+")
    d.set_defaults(fn=_decir)
    sub.add_parser("escuchar", help="micrófono: di «ARIS» y la orden").set_defaults(fn=_escuchar)
    sub.add_parser("medir", help="porcentaje de órdenes bien entendidas (tests/frases_reales.txt)") \
        .set_defaults(fn=_medir)
    sub.add_parser("aprender", help="un ciclo de aprendizaje ahora (normalmente va solo, cada hora)") \
        .set_defaults(fn=_aprender)
    sub.add_parser("correo", help="conectar tu correo (IMAP, solo lectura)").set_defaults(fn=_config_correo)
    sub.add_parser("calendario", help="conectar tu Google Calendar (dirección iCal)").set_defaults(fn=_config_calendario)
    sub.add_parser("groq", help="conectar la IA de Groq para que ARIS aprenda con ella").set_defaults(fn=_config_groq)
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    _morir_con_el_padre()
    args.fn(args)


if __name__ == "__main__":
    main()
