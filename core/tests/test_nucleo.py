import os
import tempfile
import unittest
from datetime import datetime

from aris.biblioteca import Biblioteca, definiciones_de, frases, textrank
from aris.intenciones import interpretar
from aris.memoria import Memoria
from aris.nucleo import Nucleo
from aris.protocolo import ErrorProtocolo, codificar, crear, decodificar
from aris.texto import a_numero, limpiar, parse_cuando


class SistemaFalso:
    def __init__(self):
        self.lanzados, self.ejecutados, self.rc = [], [], 0

    def existe(self, programa):
        return f"/usr/bin/{programa}" if programa in ("firefox", "x-terminal-emulator", "xdg-open", "git") else None

    def lanzar(self, args):
        self.lanzados.append(args)

    def ejecutar(self, args, timeout=15):
        self.ejecutados.append(args)
        return self.rc, ""

    def notificar(self, titulo, texto):
        pass

    def aplicaciones(self):
        return {"editor de textos": "/apps/editor.desktop"}

    def estado(self):
        return {"bateria": 80, "cargando": False, "ram_libre_gb": 4.0, "ram_total_gb": 8.0,
                "disco_libre_gb": 100.0, "carga": 0.2, "nucleos": 4}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        from unittest import mock
        from aris import refinar                  # ni el diario real ni la IA de verdad en las pruebas
        for p in (mock.patch.object(refinar, "DIARIO", os.path.join(self.tmp.name, "descartes.md")),
                  mock.patch.object(refinar, "repasar_con_ia", return_value=(None, ""))):
            p.start()
            self.addCleanup(p.stop)
        self.casa = os.path.join(self.tmp.name, "casa")
        os.makedirs(os.path.join(self.casa, "Documentos"))
        for n in ("Informe_Viejo.txt", "informe nuevo.txt", "Canción.mp3"):
            open(os.path.join(self.casa, "Documentos", n), "w").close()
        self.sis = SistemaFalso()
        self.libros = os.path.join(self.tmp.name, "libros")
        os.makedirs(self.libros)
        db = os.path.join(self.tmp.name, "db", "aris.db")
        memoria = Memoria(db)
        self.bib = Biblioteca(db, self.libros)
        self.aris = Nucleo(memoria, self.sis, self.casa, biblioteca=self.bib, sentido=None, wikipedia=None)
        self.addCleanup(self.aris.memoria.cerrar)
        self.addCleanup(self.bib.cerrar)
        self.eventos = []
        # «contexto» y «plan» son solo para pintar la ventana: aquí se miran los avisos y las aprobaciones
        self.aris.oyentes.append(lambda t, d: t in ("contexto", "plan", "codigo") or self.eventos.append((t, d)))

    def di(self, frase):
        return self.aris.procesar(frase)


class Texto(unittest.TestCase):
    def test_limpiar(self):
        self.assertEqual(limpiar("  ¡Oye ARIS, abre Firefox por favor!  "), "abre Firefox")
        self.assertEqual(limpiar("Aris ¿qué hora es?"), "qué hora es")

    def test_numeros(self):
        self.assertEqual(a_numero("treinta y cinco"), 35)
        self.assertEqual(a_numero("veintidós"), 22)
        self.assertEqual(a_numero("7"), 7)

    def test_cuando(self):
        ahora = datetime(2026, 12, 1, 14, 0)
        c, resto = parse_cuando("llamar a Ana en diez minutos", ahora)
        self.assertEqual((c, resto), (datetime(2026, 12, 1, 14, 10), "llamar a Ana"))
        c, resto = parse_cuando("a las 5 y media sacar la basura", ahora)
        self.assertEqual((c, resto), (datetime(2026, 12, 1, 17, 30), "sacar la basura"))
        c, _ = parse_cuando("mañana a las 9 de la mañana ir al médico", ahora)
        self.assertEqual(c, datetime(2026, 12, 2, 9, 0))
        c, _ = parse_cuando("a las 10 revisar", ahora)
        self.assertEqual(c, datetime(2026, 12, 1, 22, 0))
        c, _ = parse_cuando("en media hora comer", ahora)
        self.assertEqual(c, datetime(2026, 12, 1, 14, 30))
        self.assertIsNone(parse_cuando("comprar pan", ahora))

    def test_gramatica(self):
        self.assertEqual(interpretar("qué hora es"), ("hora", {}))
        self.assertEqual(interpretar("sube el volumen veinte por ciento"),
                         ("volumen", {"modo": "subir", "n": "veinte"}))
        self.assertEqual(interpretar("recuerda que mi cumpleaños es en marzo"),
                         ("recordar", {"hecho": "mi cumpleaños es en marzo"}))
        self.assertEqual(interpretar("abre el segundo"), ("abrir_resultado", {"n": "segundo"}))
        self.assertIsNone(interpretar("cuéntame una historia de piratas"))

    def test_protocolo(self):
        m = crear("decir", "core", {"texto": "hola"})
        self.assertEqual(decodificar(codificar(m)), m)
        for malo in (b"no es json\n", b'{"tipo": "inventado"}\n', b'[1]\n'):
            with self.assertRaises(ErrorProtocolo):
                decodificar(malo)
        with self.assertRaises(ErrorProtocolo):
            crear("inventado", "core")


class Oido(unittest.TestCase):
    def test_activacion(self):
        from aris.oido import extraer_orden
        self.assertEqual(extraer_orden("aries qué hora es"), ("qué hora es", False))
        self.assertEqual(extraer_orden("oye aris abre el navegador"), ("abre el navegador", False))
        self.assertEqual(extraer_orden("ares"), (None, True))
        self.assertEqual(extraer_orden("qué hora es"), (None, False))
        self.assertEqual(extraer_orden("qué hora es", atenta=True), ("qué hora es", False))
        self.assertEqual(extraer_orden("aristocrata"), (None, False))


class Ordenes(Base):
    def test_basicas(self):
        self.assertRegex(self.di("ARIS, ¿qué hora es?"), r"^Son las \d+:\d\d\.$")
        self.assertIn("Hoy es", self.di("qué día es hoy"))
        self.assertIn("batería al 80", self.di("cómo está el sistema").lower())

    def test_clasificador_entiende_variantes(self):
        self.assertRegex(self.di("me dices qué horas son"), r"^Son las")
        self.assertEqual(self.di("quiero abrir un programa"), "¿Qué abro?")
        self.assertEqual(self.di("firefox"), "Abriendo firefox.")
        self.assertIn("No te entendí", self.di("xyzzy plugh"))

    def test_habla_coloquial(self):
        """Frases tal como las escribe el usuario: abreviaturas, muletillas, cortesía, erratas."""
        self.assertRegex(self.di("Dame la hora"), r"^Son las")
        self.assertRegex(self.di("q hora es"), r"^Son las")
        self.assertRegex(self.di("puedes decirme la hora porfa"), r"^Son las")
        self.assertEqual(self.di("me puedes abrir firefox"), "Abriendo firefox.")
        self.assertEqual(self.di("ábreme firefox"), "Abriendo firefox.")
        self.assertEqual(self.di("dale, abre firefox"), "Abriendo firefox.")
        self.assertEqual(self.di("ciera firefox"), "He cerrado firefox.")
        self.assertRegex(self.di("holaaa"), r"^Buen(?:os|as) ")       # «Buenos días» o «Buenas tardes/noches»

    def test_callar(self):
        for f in ("cállate", "si si callate", "ya cállate aris", "silencio", "para", "deja de hablar"):
            self.eventos.clear()
            r = self.di(f)
            self.assertEqual(r.voz, "", f)
            self.assertIn(("callar", {}), self.eventos, f)
        self.assertEqual(self.di("pon el volumen en silencio"), "Silenciado.")

    def test_cerrar_lo_ultimo(self):
        self.di("abre firefox")
        self.assertEqual(self.di("ciérralo"), "He cerrado firefox.")
        self.assertIn("Qué cierro", self.di("ciérralo"))

    def test_vaciar_papelera_pide_permiso(self):
        r = self.di("borra la papelera")
        self.assertIn("aprobación", r)
        self.assertEqual(self.sis.ejecutados, [])
        self.di("aprueba")
        self.assertEqual(self.sis.ejecutados[-1], ["gio", "trash", "--empty"])

    def test_ayuda_por_tema(self):
        self.assertIn("programación", self.di("en qué me puedes ayudar"))
        r = self.di("ayúdame con mi código PHP")
        self.assertIn("crear un proyecto", r)
        self.assertIn("no tengo libros de PHP", r)

    def test_aprende_al_reformular(self):
        self.assertIn("No te entendí", self.di("ponme la hora en el planeta marte"))
        r = self.di("la hora")
        self.assertIn("Di «sí» y lo aprendo", r)
        self.assertIn("Aprendido", self.di("sí"))
        self.assertRegex(self.di("ponme la hora en el planeta marte"), r"^Son las")
        # una orden distinta después de no entender no se ofrece como sinónimo
        self.di("xyzzy firefox")
        self.assertNotIn("lo aprendo", self.di("cierra firefox"))

    def test_pregunta_lo_que_falta(self):
        self.assertEqual(self.di("abre"), "¿Qué abro?")
        self.assertEqual(self.di("firefox"), "Abriendo firefox.")
        self.assertEqual(self.di("recuérdame"), "¿Qué te recuerdo, y cuándo?")
        self.assertIn("Te aviso", self.di("llamar a Ana en 10 minutos"))
        self.assertEqual(self.di("busca"), "¿Qué busco?")
        self.assertEqual(self.di("olvídalo"), "Vale, lo dejo.")

    def test_repite_y_otra_vez(self):
        self.di("abre firefox")
        self.assertEqual(self.di("repite"), "Abriendo firefox.")
        n = len(self.sis.lanzados)
        self.assertEqual(self.di("otra vez"), "Abriendo firefox.")
        self.assertEqual(len(self.sis.lanzados), n + 1)

    def test_revisar_codigo(self):
        carpeta = os.path.join(self.casa, "php")
        os.makedirs(carpeta)
        with open(os.path.join(carpeta, "Ej-7.py"), "w") as f:
            f.write("import os\n\ndef f(x)\n    return x\n")
        with open(os.path.join(carpeta, "Ej-8.py"), "w") as f:
            f.write("import os\nprint(z)\n")
        self.assertIn("trabajamos en", self.di(f"trabajo en {carpeta}"))
        r = self.di("revisa el 7")
        self.assertIn("Línea 3", r)
        self.assertIn("Falta «:»", r)
        r = self.di("revisa el 8")
        self.assertIn("Importas «os» pero no lo usas", r)
        self.assertIn("Usas «z» sin haberlo definido", r)
        self.assertIn("2 con problemas", self.di("revisa todo"))
        self.assertEqual(self.di("revisa mi código").split(":")[0], "Revisé Ej-8.py (Python)")

    def test_dudas_de_la_noche(self):
        from aris import noche
        for _ in range(2):
            self.assertIn("No te entendí", self.di("qué hora marca el reloj del vecino de marte"))
        self.assertIn("No te entendí", self.di("blablabla zzz"))
        self.assertEqual(noche.preparar_dudas(self.aris), 2)
        self.assertIn("frases tuyas que no entendí", self.di("hola"))
        r = self.di("repasemos tus dudas")
        self.assertIn("no lo entendí", r)
        r2 = self.di("no")
        self.assertIn("descarto", r2)
        self.assertIn("no lo entendí", r2)                 # pasa sola a la siguiente
        self.assertIn("Ya no me quedan dudas", self.di("no"))
        self.assertEqual(len(self.aris.memoria.dudas("lista")), 0)

    def test_ensenar_con_si_te_digo(self):
        self.assertIn("Aprendido", self.di("si te digo la hora porfa significa qué hora es"))

    def test_abrir(self):
        self.assertEqual(self.di("abre Firefox"), "Abriendo Firefox.")
        self.assertEqual(self.sis.lanzados[-1], ["/usr/bin/firefox"])
        self.di("abre la terminal")
        self.assertEqual(self.sis.lanzados[-1], ["x-terminal-emulator"])
        self.di("abre el editor de textos")
        self.assertEqual(self.sis.lanzados[-1], ["gio", "launch", "/apps/editor.desktop"])
        self.di("abre la canción")
        self.assertEqual(self.sis.lanzados[-1][0], "xdg-open")
        self.assertTrue(self.sis.lanzados[-1][1].endswith("Canción.mp3"))
        self.assertIn("No encontré", self.di("abre unicornio"))

    def test_buscar_y_abrir_resultado(self):
        r = self.di("busca informe")
        self.assertIn("Encontré 2", r)
        self.di("abre el 1")
        self.assertEqual(self.sis.lanzados[-1], ["xdg-open", self.aris.ultimos_resultados[0]])
        self.assertIn("No tengo ese número", self.di("abre el 9"))

    def test_volumen(self):
        self.assertEqual(self.di("pon el volumen al cincuenta por ciento"),
                         "Volumen al 50 por ciento.")
        self.assertEqual(self.sis.ejecutados[-1],
                         ["pactl", "set-sink-volume", "@DEFAULT_SINK@", "50%"])
        self.assertEqual(self.di("sube el volumen veinte porciento"), "Volumen subido 20 por ciento.")
        self.di("baja el volumen")
        self.assertEqual(self.sis.ejecutados[-1][-1], "-10%")

    def test_memoria(self):
        self.assertEqual(self.di("recuerda que el router está en el salón"), "Anotado.")
        self.di("anota que mi médica se llama Ines")
        self.assertEqual(self.di("qué sabes sobre el router"),
                         "Me dijiste que el router está en el salón.")
        self.assertIn("Ines", self.di("qué recuerdas de mi medica"))
        self.assertIn("No tengo nada", self.di("qué sabes sobre dragones"))

    def test_recordatorio(self):
        self.assertIn("Te aviso hoy a las", self.di("recuérdame regar las plantas en un segundo")
                      .replace("mañana", "hoy"))
        self.assertIn("regar las plantas", self.di("qué recordatorios tengo"))
        import time
        self.assertEqual(self.aris.memoria.recordatorios_vencidos(time.time() + 5),
                         ["regar las plantas"])
        self.assertEqual(self.di("mis recordatorios"), "No tienes recordatorios.")
        self.assertIn("Cuándo", self.di("recuérdame comprar pan"))


class Permisos(Base):
    def test_rojo_espera_aprobacion(self):
        ruta = os.path.join(self.casa, "Documentos", "Informe_Viejo.txt")
        r = self.di("borra el archivo informe viejo")
        self.assertIn("Necesito tu aprobación", r)
        self.assertIn(ruta, r)
        self.assertEqual(self.sis.ejecutados, [])
        self.assertEqual(self.eventos[-1][0], "pedir_aprobacion")
        pid = self.eventos[-1][1]["pendiente"]
        self.assertIn(ruta, self.di("qué hay pendiente"))
        self.assertIn("mandado a la papelera", self.di(f"aprueba {pid}"))
        self.assertEqual(self.sis.ejecutados, [["gio", "trash", ruta]])
        self.assertIn("No hay nada pendiente", self.di("pendientes"))
        self.assertIn("papelera", self.di("qué hiciste hoy"))

    def test_rechazar(self):
        self.di("borra informe nuevo")
        self.assertIn("Descartado", self.di("rechaza"))
        self.assertEqual(self.sis.ejecutados, [])
        self.assertEqual(self.di("aprueba"), "No hay nada pendiente.")

    def test_rojo_fuera_de_casa_y_ambiguo(self):
        self.assertIn("fuera de tu carpeta", self.di("borra /etc/passwd"))
        self.assertIn("Hay varios", self.di("borra informe"))
        self.assertEqual(self.aris.memoria.pendientes(), [])

    def test_amarillo_avisa(self):
        self.assertEqual(self.di("cierra firefox"), "He cerrado firefox.")
        self.assertEqual(self.eventos[-1][0], "aviso")
        self.assertIn("No voy a cerrar", self.di("cierra python3"))
        self.sis.rc = 1
        self.assertIn("No hay ningún programa", self.di("cierra gimp"))


class Aprendizaje(Base):
    def test_ensenar_y_usar(self):
        r = self.di("cuando diga modo trabajo haz abre firefox y luego abre la terminal")
        self.assertIn("2 pasos", r)
        self.di("modo trabajo")
        self.assertEqual(self.sis.lanzados, [["/usr/bin/firefox"], ["x-terminal-emulator"]])
        self.di("ARIS, modo de trabajo")          # parecido, no idéntico
        self.assertEqual(len(self.sis.lanzados), 4)
        self.assertIn("modo trabajo", self.di("qué te he enseñado"))
        self.assertIn("Olvidado", self.di("olvida modo trabajo"))
        self.assertIn("No te entendí", self.di("modo trabajo"))

    def test_no_aprende_pasos_desconocidos(self):
        self.assertIn("No sé hacer", self.di("cuando diga magia haz bailar la conga"))

    def test_corregir(self):
        self.assertIn("No te entendí", self.di("dame el parte"))
        self.assertIn("Batería", self.di("eso significa cómo está el sistema"))
        self.assertIn("Batería", self.di("dame el parte"))

    def test_recursion(self):
        self.di("cuando diga ping haz qué hora es")
        self.aris.memoria.habilidad_guardar("ping", ["ping"])
        self.assertIn("se llama a sí misma", self.di("ping"))

    def test_persistencia(self):
        self.di("recuerda que la llave está en el cajón")
        ruta = os.path.join(self.tmp.name, "db", "aris.db")
        otra = Nucleo(Memoria(ruta), self.sis, self.casa, biblioteca=None, sentido=None, wikipedia=None)
        self.addCleanup(otra.memoria.cerrar)
        self.assertIn("cajón", otra.procesar("qué sabes de la llave"))


LIBRO = """Curso de Git
***********

1. Ramas
========

Una rama es simplemente un apuntador móvil a una confirmación. La rama por defecto se llama
master. Puedes tener tantas ramas como quieras en tu repositorio.

Para crear una rama nueva usa el comando git branch seguido del nombre. Después cambia a
ella con git checkout para empezar a trabajar en la rama nueva.

   $ git branch pruebas
   $ git checkout pruebas

2. Confirmaciones
=================

Una confirmación es una foto del proyecto en un momento dado. Cada confirmación guarda
quién la hizo, cuándo y por qué, y apunta a la confirmación anterior.

Si te equivocas en la última confirmación puedes rehacerla con git commit --amend, que
reemplaza la confirmación anterior por una nueva con tus cambios corregidos.

Glosario
========

repositorio
   El almacén donde Git guarda toda la historia de tu proyecto y sus versiones.

índice
   La zona donde preparas los cambios antes de crear una confirmación nueva.
"""


class Libros(Base):
    def setUp(self):
        super().setUp()
        with open(os.path.join(self.libros, "Curso_de_Git.txt"), "w", encoding="utf-8") as f:
            f.write(LIBRO)
        self.assertEqual(self.bib.sincronizar(), [("Curso de Git", self.bib.libros()[0]["fragmentos"])])

    def test_catalogo_y_resincronizar(self):
        self.assertIn("Curso de Git", self.di("qué libros tienes"))
        self.assertEqual(self.bib.sincronizar(), [])          # sin cambios no relee
        self.assertIn("He olvidado", self.di("olvida el libro curso de git"))
        self.assertEqual(self.bib.sincronizar(), [])          # ni lo vuelve a leer
        self.assertIn("Todavía no tengo libros", self.di("qué es una rama"))

    def test_definir_con_cita(self):
        r = self.di("qué es una rama en git")
        self.assertTrue(r.startswith("Una rama es simplemente un apuntador móvil"), r)
        self.assertNotIn("«Curso de Git»", r)                 # no dice las fuentes…
        self.assertIn("«Curso de Git», 1. Ramas", self.di("de dónde lo sacaste"))     # …salvo que se las pidas
        self.assertTrue(r.voz.startswith("Una rama es"), r.voz)
        self.assertNotIn("Fuentes", r)
        self.assertNotIn("Fuentes", r.voz)
        self.assertIn("El almacén donde Git guarda", self.di("qué es un repositorio"))

    def test_pregunta_y_navegacion(self):
        r = self.di("cómo deshago la última confirmación")
        self.assertIn("git commit --amend", r)
        self.assertIn("2. Confirmaciones", self.di("léelo"))
        self.assertIn("Glosario", self.di("sigue leyendo"))
        self.di("ábrelo")
        self.assertEqual(self.sis.lanzados[-1][0], "xdg-open")

    def test_pregunta_no_entendida_va_a_los_libros(self):
        r = self.di("cómo cambio a una rama nueva")
        self.assertIn("git checkout", r)

    def test_conversacion_sigue_el_tema(self):
        self.assertIn("apuntador", self.di("qué es una rama en git"))
        r = self.di("¿y una confirmación?")
        self.assertIn("foto del proyecto", r)
        self.assertIn("git branch", self.di("dame un ejemplo de rama"))
        self.assertIn("rama", self.di("¿para qué sirve?").lower())

    def test_respuesta_compuesta_sin_repetir(self):
        r = self.di("cómo deshago la última confirmación")
        frases_ = [f for f in r.split("\n")[0].split(". ") if f]
        self.assertEqual(len(frases_), len(set(frases_)))
        self.assertIn("Di «léelo»", r)

    def test_mapa_de_conceptos(self):
        from aris.conceptos import Mapa
        self.aris.mapa = Mapa(self.bib)
        self.assertGreater(self.aris.mapa.construir(), 0)
        self.assertTrue(self.di("¿es una rama un apuntador?").startswith("Sí"))
        self.assertIn("confirmación", self.di("mapa de confirmación"))

    def test_resumen(self):
        r = self.di("resume el capítulo 1 del curso de git")
        self.assertIn("Resumen de 1. Ramas", r)
        self.assertIn("apuntador móvil", r)
        self.assertIn("De qué trata «Curso de Git»", self.di("de qué trata el libro curso de git"))

    def test_examen(self):
        r = self.di("pregúntame")
        self.assertIn("¿Qué es esto?", r)
        termino = self.aris.examen["termino"]
        self.assertIn("Correcto", self.di(f"es el {termino}"))
        self.assertIn("Has repasado 1", self.di("cómo voy"))
        self.di("otra")
        termino = self.aris.examen["termino"]
        self.assertIn("No. Era", self.di("una tostadora"))
        self.di("otra")
        self.assertIn("Era «", self.di("no sé"))
        self.assertIn("No te he preguntado", self.di("no sé"))

    def test_partes(self):
        self.assertEqual(frases("Hola mundo de prueba. Esto es otra frase aquí.\n\n   x = [1, 2]"),
                         ["Hola mundo de prueba.", "Esto es otra frase aquí."])
        self.assertIn(("rama", "Una rama es una línea de trabajo independiente.", False),
                      definiciones_de("Una rama es una línea de trabajo independiente."))
        self.assertEqual(textrank(["a b c d"] * 3, k=5), [0, 1, 2])


class Proyectos(Base):
    def test_crear_y_abrir(self):
        raiz = os.path.join(self.tmp.name, "proyectos")
        os.makedirs(raiz)
        self.assertIn("Entendido", self.di(f"mis proyectos están en {raiz}"))
        r = self.di("crea un proyecto de c++ llamado mi calculadora")
        self.assertIn("Proyecto de C++ creado", r)
        ruta = os.path.join(raiz, "mi_calculadora")
        self.assertTrue(os.path.isfile(os.path.join(ruta, "main.cpp")))
        with open(os.path.join(ruta, "Makefile")) as f:
            self.assertIn("mi_calculadora", f.read())
        self.assertEqual(self.eventos[-1][0], "aviso")
        self.assertIn("Ya existe", self.di("crea un proyecto llamado mi calculadora"))
        self.di("crea un proyecto llamado notas")
        self.assertTrue(os.path.isfile(os.path.join(raiz, "notas", "main.py")))
        self.assertIn("Abriendo notas", self.di("abre el proyecto notas"))
        self.assertIn("mi_calculadora", self.di("qué proyectos tengo"))
        self.di("abre mis proyectos")
        self.assertEqual(self.sis.lanzados[-1], ["xdg-open", raiz])


if __name__ == "__main__":
    unittest.main()
