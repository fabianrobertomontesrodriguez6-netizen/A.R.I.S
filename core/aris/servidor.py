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
        self.recargar = False           # True: al salir, el núcleo se reinicia con el código nuevo
        self._parar = None
        self._srv = None
        self._inodo = None

    async def servir(self):
        self._loop = asyncio.get_running_loop()
        await self._liberar_socket()
        os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
        servidor = self._srv = await asyncio.start_unix_server(self._cliente, path=self.ruta)
        os.chmod(self.ruta, 0o600)
        self._inodo = os.stat(self.ruta).st_ino
        self.nucleo.oyentes.append(self._desde_nucleo)
        log.info("ARIS escuchando en %s", self.ruta)
        reloj = asyncio.create_task(self._reloj())
        parar = self._parar = asyncio.Event()
        for senal in (signal.SIGINT, signal.SIGTERM):
            self._loop.add_signal_handler(senal, parar.set)
        try:
            await parar.wait()          # hasta Ctrl+C o `kill`: así se cierran voz y socket
        finally:
            reloj.cancel()
            self._srv.close()
            # Se cierran las conexiones a mano: si no, cerrar el servidor espera a que la ventana se vaya, y la
            # ventana espera al núcleo (así se quedó colgada la primera recarga, el 2 dic).
            for w in list(self.clientes):
                try:
                    w.close()
                except Exception:
                    pass
            if self._mi_socket():       # solo si sigue siendo el mío (no el de otra ARIS que arrancó después)
                os.unlink(self.ruta)

    def _mi_socket(self):
        try:
            return os.stat(self.ruta).st_ino == self._inodo
        except OSError:
            return False

    async def _vigilar_socket(self):
        """Si mi socket desapareció o lo pisó otro proceso, lo vuelvo a crear: si no, la ventana y el oído
        no podrían volver a conectarse aunque yo siga vivo. Las conexiones abiertas siguen funcionando."""
        if self._mi_socket():
            return
        try:
            _, w = await asyncio.open_unix_connection(self.ruta)
            w.close()
            return                      # hay otra ARIS viva en esa ruta: no se la quito
        except OSError:
            pass
        log.warning("mi socket desapareció; lo vuelvo a crear en %s", self.ruta)
        if os.path.exists(self.ruta):
            os.unlink(self.ruta)
        viejo = self._srv
        self._srv = await asyncio.start_unix_server(self._cliente, path=self.ruta)
        os.chmod(self.ruta, 0o600)
        self._inodo = os.stat(self.ruta).st_ino
        viejo.close()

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
        elif tipo == "pedir_contexto":              # la ventana se acaba de conectar: dónde estoy mirando
            escritor.write(codificar(crear("contexto", ORIGEN, self.nucleo.contexto_ui(), re=m["id"])))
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

    def _avisar(self, titulo, texto):
        """Notificación del escritorio y, si no es de noche, también en voz alta."""
        self.nucleo.sistema.notificar(titulo, texto)
        self.difundir(crear("aviso", ORIGEN, {"texto": texto, "habilidad": titulo.lower()}))
        if self._de_dia():
            self.decir(texto)

    @staticmethod
    def _de_dia():
        """De noche, los avisos solo por escrito: que ARIS no hable a las 3 de la mañana."""
        from datetime import datetime
        return 8 <= datetime.now().hour < 23

    async def _documentarse_pendiente(self):
        """Lo que quise buscar sin conexión: si ya hay internet, me lo aprendo y aviso."""
        if getattr(self, "_documentando", False):
            return
        self._documentando = True
        try:
            from .internet import reintentar
            await asyncio.to_thread(reintentar, self.nucleo)
        except Exception:
            log.exception("no pude documentarme")
        finally:
            self._documentando = False

    async def _revisar_correo(self):
        c = getattr(self.nucleo, "correo", None)
        if not c or not c.configurado() or getattr(self, "_correo_ocupado", False):
            return
        self._correo_ocupado = True
        try:
            from .habilidades.correo import aviso_correos
            texto = aviso_correos(await asyncio.to_thread(c.revisar))
            if texto:
                self._avisar("Correo", texto)
        except Exception as e:
            log.warning("no pude revisar el correo: %s", e)
        finally:
            self._correo_ocupado = False

    async def _revisar_calendario(self):
        cal = getattr(self.nucleo, "calendario", None)
        if not cal or not cal.configurado():
            return
        try:
            from .habilidades.correo import aviso_evento
            for e in await asyncio.to_thread(cal.por_avisar, 15):
                self._avisar("Calendario", aviso_evento(e))
        except Exception as e:
            log.warning("no pude revisar el calendario: %s", e)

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
            # Desde el disco USB, la primera búsqueda en los libros carga todos los vectores (hasta 1–2 min):
            # mejor hacerlo ya, en segundo plano, que en tu primera pregunta.
            def precalentar():
                try:
                    b.responder("qué es una variable")
                except Exception:
                    log.exception("no pude precargar la biblioteca")
            import threading
            threading.Thread(target=precalentar, daemon=True).start()
        self._mapa_en_fondo()
        self._redactor_en_fondo()
        if self.nucleo.memoria.ajuste("observar_claude") == "1":      # Fabián le dijo «mira lo que hace Claude»
            try:
                from .habilidades.paginas import arrancar_aprendiz
                arrancar_aprendiz(self.nucleo)
            except Exception:
                log.exception("no pude volver a mirar a Claude")
        from . import recarga
        vigia = recarga.Vigia() if recarga.activa() and self.nucleo.carpeta_cerebro else None
        while True:
            await asyncio.sleep(2)
            vueltas += 1
            if vueltas % 5 == 0:            # cada 10 s: ¿sigue ahí mi socket?
                try:
                    await self._vigilar_socket()
                except Exception:
                    log.exception("fallo al vigilar el socket")
            if vigia and vueltas % 2 == 0:  # cada 4 s: ¿código nuevo? → recarga en caliente
                try:
                    if await asyncio.to_thread(vigia.toca, self.nucleo):
                        self.difundir(crear("aviso", ORIGEN, {"habilidad": "recarga", "texto":
                            "Me actualizo con lo que he aprendido. Vuelvo en unos segundos."}))
                        await asyncio.sleep(0.5)
                        self.recargar = True
                        self._parar.set()
                        return
                except Exception:
                    log.exception("fallo al vigilar el código")
            if b and vueltas % 60 == 0:      # cada 2 minutos: ¿libros nuevos? ¿pasajes sin vector?
                b.sincronizar_en_fondo()
                b.vectorizar_en_fondo()
                self._mapa_en_fondo()
                self._redactor_en_fondo()
            if self.nucleo.carpeta_cerebro and vueltas % 450 == 30:   # al minuto y cada 15 min: tareas-diarias.md
                from . import diarias
                diarias.crear_si_falta()
                if diarias.pendientes():
                    diarias.en_fondo(self.nucleo)
            if vueltas % 30 == 0:
                from . import aprendizaje, noche
                if noche.toca(self.nucleo):
                    noche.en_fondo(self.nucleo)
                elif aprendizaje.toca(self.nucleo):     # cada hora: aprende lo que no sabía
                    aprendizaje.en_fondo(self.nucleo)
            if vueltas % 300 == 7 and getattr(self.nucleo, "internet", None):   # cada 10 min: ¿volvió internet?
                asyncio.create_task(self._documentarse_pendiente())
            if vueltas % 150 == 1:          # cada 5 minutos: ¿correos nuevos?
                asyncio.create_task(self._revisar_correo())
            if vueltas % 30 == 2:           # cada minuto: ¿empieza algo del calendario en 15 min?
                asyncio.create_task(self._revisar_calendario())
            try:
                for texto in await asyncio.to_thread(self.nucleo.recordatorios_vencidos):
                    self.nucleo.sistema.notificar("Recordatorio", texto)
                    self.decir(f"Recordatorio: {texto}.")
            except Exception:
                log.exception("fallo en el reloj")
