"""Servidor de aris-core: socket Unix, un mensaje JSON por línea."""
import asyncio
import logging
import os
import signal

from . import config
from .protocolo import ErrorProtocolo, codificar, crear, decodificar

log = logging.getLogger("aris")
ORIGEN = "core"


class Servidor:
    def __init__(self, nucleo, ruta=None, voz=None):
        self.nucleo = nucleo
        self.ruta = ruta or config.SOCKET
        self.voz = voz                  # objeto con .decir(texto) o None
        self.clientes = set()
        self._loop = None

    async def servir(self):
        self._loop = asyncio.get_running_loop()
        await self._liberar_socket()
        os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
        servidor = await asyncio.start_unix_server(self._cliente, path=self.ruta)
        os.chmod(self.ruta, 0o600)
        self.nucleo.oyentes.append(self._desde_nucleo)
        log.info("ARIS escuchando en %s", self.ruta)
        reloj = asyncio.create_task(self._reloj())
        parar = asyncio.Event()
        for senal in (signal.SIGINT, signal.SIGTERM):
            self._loop.add_signal_handler(senal, parar.set)
        try:
            async with servidor:
                await parar.wait()      # hasta Ctrl+C o `kill`: así se cierran voz y socket
        finally:
            reloj.cancel()
            if os.path.exists(self.ruta):
                os.unlink(self.ruta)

    async def _liberar_socket(self):
        if not os.path.exists(self.ruta):
            return
        try:
            _, w = await asyncio.open_unix_connection(self.ruta)
            w.close()
        except OSError:
            os.unlink(self.ruta)        # socket huérfano de una ejecución anterior
        else:
            raise SystemExit(f"ARIS ya está en marcha en {self.ruta}")

    # --- salida ------------------------------------------------------------
    def difundir(self, mensaje, excepto=None):
        datos = codificar(mensaje)
        for w in list(self.clientes):
            if w is excepto:
                continue
            try:
                w.write(datos)
            except Exception:
                self.clientes.discard(w)

    def decir(self, texto, re=None):
        if not texto:
            return
        voz = getattr(texto, "voz", None)
        datos = {"texto": str(texto)}
        if voz:
            datos["voz"] = voz          # lo que se dice en voz alta, si difiere de la pantalla
        self.difundir(crear("decir", ORIGEN, datos, re=re))
        if self.voz:
            self.voz.decir(texto if voz is None else voz)     # voz="" -> no se dice nada

    def _desde_nucleo(self, tipo, datos):
        """El núcleo trabaja en otro hilo; los avisos vuelven al bucle de asyncio."""
        if tipo == "callar":
            if self.voz:
                self.voz.callar()
            return
        self._loop.call_soon_threadsafe(self.difundir, crear(tipo, ORIGEN, datos))
        if tipo == "aviso":
            self.nucleo.sistema.notificar("ARIS", datos.get("texto", ""))

    # --- entrada -----------------------------------------------------------
    async def _cliente(self, lector, escritor):
        self.clientes.add(escritor)
        try:
            while linea := await lector.readline():
                if linea.strip():
                    await self._mensaje(linea, escritor)
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            self.clientes.discard(escritor)
            escritor.close()

    async def _mensaje(self, linea, escritor):
        try:
            m = decodificar(linea)
        except ErrorProtocolo as e:
            escritor.write(codificar(crear("error", ORIGEN, {"texto": str(e)})))
            return
        tipo, datos = m["tipo"], m["datos"]
        if tipo == "texto_oido":
            self.difundir(m, excepto=escritor)      # la interfaz muestra lo dicho por voz
            self.difundir(crear("estado", ORIGEN, {"estado": "pensando"}))
            texto = await asyncio.to_thread(
                self.nucleo.procesar, str(datos.get("texto", "")), m["origen"])
            self.decir(texto, re=m["id"])
            self.difundir(crear("estado", ORIGEN, {"estado": "reposo"}))
        elif tipo == "respuesta_aprobacion":
            texto = await asyncio.to_thread(
                self.nucleo.resolver_pendiente, datos.get("pendiente"), bool(datos.get("aprobado")))
            self.decir(texto, re=m["id"])
        elif tipo == "estado":
            self.difundir(m, excepto=escritor)      # p. ej. aris-audio avisa a la interfaz de que escucha
        else:
            escritor.write(codificar(crear(
                "error", ORIGEN, {"texto": f"el núcleo no atiende mensajes '{tipo}'"}, re=m["id"])))

    def _mapa_en_fondo(self):
        """El mapa de conceptos se rehace cuando cambian los libros (unos segundos)."""
        mapa = getattr(self.nucleo, "mapa", None)
        if not mapa or getattr(self, "_mapa_ocupado", False) or mapa.al_dia():
            return
        self._mapa_ocupado = True

        def trabajar():
            try:
                mapa.construir(self.nucleo.memoria.todos_los_hechos())
            except Exception:
                log.exception("fallo al construir el mapa de conceptos")
            finally:
                self._mapa_ocupado = False

        import threading
        threading.Thread(target=trabajar, daemon=True).start()

    def _redactor_en_fondo(self):
        """El redactor aprende de los libros cuando cambian (unos segundos, sin bloquear)."""
        if self.nucleo.biblioteca:
            from .cerebro import redactor_al_dia
            import threading
            threading.Thread(target=redactor_al_dia, args=(self.nucleo,), daemon=True).start()

    async def _reloj(self):
        vueltas = 0
        b = self.nucleo.biblioteca
        if b:
            b.sincronizar_en_fondo()
            if b.sentido and b.pendientes_sentido() > 200:
                self.nucleo.emitir("aviso", {"habilidad": "biblioteca", "texto":
                    "Estoy releyendo tus libros para entenderlos por su significado. Puedes usarme "
                    "mientras; tardo un rato la primera vez y luego busco mucho mejor."})
            b.vectorizar_en_fondo(lambda n: n > 200 and self.nucleo.emitir("aviso", {
                "habilidad": "biblioteca", "texto": "Listo: ya busco en tus libros por significado."}))
        self._mapa_en_fondo()
        self._redactor_en_fondo()
        while True:
            await asyncio.sleep(2)
            vueltas += 1
            if b and vueltas % 60 == 0:      # cada 2 minutos: ¿libros nuevos? ¿pasajes sin vector?
                b.sincronizar_en_fondo()
                b.vectorizar_en_fondo()
                self._mapa_en_fondo()
                self._redactor_en_fondo()
            if vueltas % 30 == 0:
                from . import noche
                if noche.toca(self.nucleo):
                    noche.en_fondo(self.nucleo)
            try:
                for texto in await asyncio.to_thread(self.nucleo.recordatorios_vencidos):
                    self.nucleo.sistema.notificar("Recordatorio", texto)
                    self.decir(f"Recordatorio: {texto}.")
            except Exception:
                log.exception("fallo en el reloj")
