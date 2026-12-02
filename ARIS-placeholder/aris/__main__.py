"""Uso:  python3 -m aris servir | chat | decir "frase" | escuchar"""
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
    try:
        asyncio.run(Servidor(Nucleo(), voz=voz).servir())
    except KeyboardInterrupt:
        pass
    finally:
        if voz:
            voz.cerrar()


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
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    _morir_con_el_padre()
    args.fn(args)


if __name__ == "__main__":
    main()
