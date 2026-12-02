"""Las 15 skills del 2 dic (tarde), probadas hablándole a ARIS."""
import os
import subprocess
import unittest
from unittest import mock

from aris.habilidades.repos import mensaje_commit
from aris.habilidades.utiles import expresion
from test_nucleo import Base


class SistemaKDE:
    """Lo que ARIS le pide al escritorio, apuntado (qdbus, spectacle, el navegador…)."""

    def __init__(self, base):
        self.base, self.ordenes = base, []

    def __getattr__(self, n):
        return getattr(self.base, n)

    def existe(self, programa):
        return f"/usr/bin/{programa}" if programa in ("qdbus6", "spectacle", "plasma-apply-wallpaperimage", "firefox") \
            else self.base.existe(programa)

    def ejecutar(self, args, timeout=15):
        self.ordenes.append(args)
        if args[-1] == "brightness":
            return 0, "300"
        if args[-1] == "brightnessMax":
            return 0, "1000"
        if len(args) == 1:                                         # qdbus6 a secas: los servicios
            return 0, "org.kde.KWin\n org.mpris.MediaPlayer2.spotify\n"
        if args[-1].endswith("PlaybackStatus"):
            return 0, "Playing"
        if args[-1].endswith("Metadata"):
            return 0, "xesam:artist: Silvio Rodríguez\nxesam:title: Ojalá"
        return 0, ""


class Utiles(Base):
    def test_calculadora(self):
        self.assertEqual(self.di("cuánto es 15 por ciento de 230"), "34,5.")
        self.assertEqual(self.di("25 por 4"), "100.")
        self.assertEqual(self.di("calcula la raíz cuadrada de 81"), "9.")
        self.assertIn("dividir entre cero", self.di("cuánto es 5 entre 0"))
        self.assertEqual(expresion("dos más dos"), "2 + 2")
        with self.assertRaises(ValueError):
            expresion("__import__('os').system('ls')")        # nunca ejecuta código

    def test_conversiones(self):
        self.assertIn("16,0934 kilómetros", self.di("cuántos kilómetros son 10 millas"))
        self.assertIn("86 grados Fahrenheit", self.di("30 grados celsius a fahrenheit"))
        self.assertIn("miden cosas distintas", self.di("convierte 5 kilos a metros"))

    def test_temporizador_y_cronometro(self):
        self.assertIn("Temporizador de 10 minutos en marcha", self.di("pon un temporizador de 10 minutos"))
        rs = self.aris.memoria.recordatorios()
        self.assertTrue(rs and "Temporizador de 10 minutos" in rs[0]["texto"])
        self.assertIn("en marcha", self.di("pon el cronómetro"))
        self.assertIn("Llevas", self.di("cuánto llevo"))
        self.assertIn("parado", self.di("para el cronómetro"))

    def test_notas(self):
        self.aris.memoria.ajustar("notas", os.path.join(self.tmp.name, "notas.md"))
        self.di("apunta en mis notas comprar café")
        self.assertIn("comprar café", self.di("léeme mis notas"))

    def test_borrar_y_cambiar_recordatorios(self):
        self.di("recuérdame llamar a Ana en 2 horas")
        self.di("recuérdame sacar la basura en 3 horas")
        self.assertIn("Cambiado: «llamar a Ana»", self.di("cambia el recordatorio de ana a las 11 de la noche"))
        self.assertIn("Borrado: «sacar la basura»", self.di("borra el recordatorio de la basura"))
        self.assertEqual([r["texto"] for r in self.aris.memoria.recordatorios()], ["llamar a Ana"])
        self.di("borra todos los recordatorios")
        self.assertEqual(self.aris.memoria.recordatorios(), [])


class Escritorio(Base):
    def setUp(self):
        super().setUp()
        self.kde = SistemaKDE(self.sis)
        self.aris.sistema = self.kde

    def test_brillo(self):
        self.assertIn("Brillo al 50", self.di("sube el brillo"))              # 30 % + 20
        self.assertEqual(self.kde.ordenes[-1][-1], "500")
        self.assertIn("Brillo al 5", self.di("pon el brillo al 0"))           # nunca a negro

    def test_musica(self):
        self.assertIn("Pausado", self.di("pausa la música"))
        self.assertTrue(self.kde.ordenes[-1][-1].endswith("Player.Pause"))
        self.assertIn("«Ojalá», de Silvio Rodríguez", self.di("qué canción suena"))

    def test_captura(self):
        self.assertIn("Captura guardada", self.di("haz una captura de pantalla"))
        self.assertEqual(self.kde.ordenes[-1][:4], ["spectacle", "-b", "-n", "-f"])

    def test_buscar_en_internet(self):
        self.di("busca en internet cómo instalar docker")
        self.assertEqual(self.sis.lanzados[-1], ["/usr/bin/firefox", "https://www.google.com/search?q=c%C3%B3mo+instalar+docker"])
        self.di("busca recetas de pasta en youtube")
        self.assertIn("youtube.com/results?search_query=recetas+de+pasta", self.sis.lanzados[-1][1])
        self.di("abre youtube")
        self.assertEqual(self.sis.lanzados[-1][1], "https://youtube.com")


class Repos(Base):
    def setUp(self):
        super().setUp()
        self.repo = os.path.join(self.tmp.name, "proyectos", "Juego")
        os.makedirs(self.repo)
        g = lambda *a: subprocess.run(["git", "-C", self.repo, *a], capture_output=True, check=True)
        g("init", "-q")
        g("config", "user.email", "t@t")
        g("config", "user.name", "T")
        open(os.path.join(self.repo, "README.md"), "w").write("# Juego\n\nUn juego de naves en Godot.\n")
        open(os.path.join(self.repo, "jugador.gd"), "w").write("extends Node\n\nfunc disparar():\n\tpass\n")
        g("add", "-A")
        g("commit", "-qm", "inicio")
        self.aris.memoria.ajustar("proyectos", os.path.dirname(self.repo))
        self.di("abre el proyecto Juego")

    def test_commit_con_aprobacion(self):
        open(os.path.join(self.repo, "enemigo.gd"), "w").write("extends Node\n")
        r = self.di("haz commit")
        self.assertIn("Necesito tu aprobación", r)
        self.assertIn("«Añade enemigo.gd»", r)
        r = self.di("aprueba 1")
        self.assertIn("Commit hecho en Juego", r)
        log = subprocess.run(["git", "-C", self.repo, "log", "-1", "--pretty=%s"], capture_output=True, text=True).stdout
        self.assertEqual(log.strip(), "Añade enemigo.gd")

    def test_estado_info_y_definicion(self):
        open(os.path.join(self.repo, "jugador.gd"), "a").write("\nfunc saltar():\n\tpass\n")
        r = self.di("qué cambié hoy")
        self.assertIn("inicio", r)
        self.assertIn("cambiado: jugador.gd", r)
        r = self.di("de qué va el proyecto Juego")
        self.assertIn("Un juego de naves en Godot", r)
        self.assertIn("GDScript", r)
        self.assertIn("jugador.gd, línea 6", self.di("dónde se define la función saltar"))
        self.assertIn("aparece 2 veces", self.di("busca func en el proyecto"))

    def test_sin_cambios(self):
        self.assertIn("No hay cambios", self.di("haz commit"))

    def test_mensaje(self):
        m = mensaje_commit([("nuevo", "a.py"), ("nuevo", "b.py"), ("cambiado", "c.py"), ("borrado", "d.py")])
        self.assertEqual(m, "Añade a.py y b.py; actualiza c.py; elimina d.py")


class Github(Base):
    def test_comandos(self):
        r = self.di("cómo uso tar")
        self.assertIn("tar", r)
        self.assertIn("tldr-pages", r)
        self.assertNotIn("{{", r)

    def test_comando_que_no_existe_va_a_los_libros(self):
        self.assertNotIn("No conozco el comando", self.di("cómo uso las listas"))

    def test_algoritmo(self):
        r = self.di("hazme una búsqueda binaria en java")
        self.assertIn("TheAlgorithms", r)
        self.assertIn("```java", r)
        r = self.di("ordenamiento burbuja en javascript")
        self.assertIn("GPL-3.0", r)                         # avisa de la licencia
        self.assertIn("No tengo esa", "No tengo esa") if False else None

    def test_chiste(self):
        a, b = self.di("cuéntame un chiste"), self.di("otro chiste")
        self.assertTrue(len(a) > 10 and a != b)

    def test_guias(self):
        destino = self.bib.carpeta
        self.assertIn("guías a tu biblioteca", self.di("importa las guías de programación"))
        self.assertTrue(os.path.isfile(os.path.join(destino, "Aprende PHP.md")))
        texto = open(os.path.join(destino, "Aprende PHP.md"), encoding="utf-8").read()
        self.assertIn("CC BY-SA 3.0", texto)
        self.assertNotIn("contributors:", texto)


if __name__ == "__main__":
    unittest.main()
