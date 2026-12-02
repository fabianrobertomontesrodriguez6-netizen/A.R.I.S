"""ARIS portátil: si el disco cambia de nombre, de PC o de punto de montaje, las rutas guardadas se arreglan solas."""
import os
import tempfile
import unittest
from unittest import mock

from aris import config
from aris.biblioteca import Biblioteca
from aris.memoria import Memoria
from test_nucleo import Base


class Reubicar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.unidad = os.path.join(self.tmp.name, "media", "ana", "DISCO")          # el disco, con otro nombre
        os.makedirs(os.path.join(self.unidad, "PROYECTOS", "Juego"))
        os.makedirs(os.path.join(self.unidad, "A.R.I.S", "Biblioteca", "Python"))

    def test_disco_renombrado(self):
        r = config.reubicar("/media/rocko/NAILY/PROYECTOS/Juego", [self.unidad])
        self.assertEqual(r, os.path.join(self.unidad, "PROYECTOS", "Juego"))

    def test_el_final_mas_largo_gana(self):
        os.makedirs(os.path.join(self.unidad, "Juego"))                           # otra «Juego» más arriba
        r = config.reubicar("/media/rocko/NAILY/PROYECTOS/Juego", [self.unidad])
        self.assertEqual(r, os.path.join(self.unidad, "PROYECTOS", "Juego"))

    def test_lo_que_existe_no_se_toca_y_lo_perdido_se_queda_igual(self):
        self.assertEqual(config.reubicar(self.unidad), self.unidad)
        self.assertEqual(config.reubicar("/no/existe/nada", [self.unidad]), "/no/existe/nada")

    def test_ruta_de_windows(self):
        r = config.reubicar("E:\\PROYECTOS\\Juego", [self.unidad])
        self.assertEqual(r, os.path.join(self.unidad, "PROYECTOS", "Juego"))

    def test_libros_movidos_no_se_releen(self):
        bib = os.path.join(self.unidad, "A.R.I.S", "Biblioteca")
        libro = os.path.join(bib, "Python", "glosario.txt")
        with open(libro, "w", encoding="utf-8") as f:
            f.write("Una tupla es una secuencia inmutable de valores.\n" * 20)
        db = os.path.join(self.tmp.name, "aris.db")
        b = Biblioteca(db, bib)
        b.sincronizar()
        viejo = "/home/rocko/ARIS-Biblioteca/Python/glosario.txt"                    # como estaba antes
        b._db.execute("UPDATE libros SET ruta = ?", (viejo,))
        b._db.commit()
        b.cerrar()
        b = Biblioteca(db, bib)
        self.addCleanup(b.cerrar)
        self.assertEqual([l["ruta"] for l in b.libros()], [libro])
        self.assertEqual(b.sincronizar(), [])                                         # nada nuevo que leer


    def test_copia_vieja_que_sigue_existiendo_no_duplica(self):
        bib = os.path.join(self.unidad, "A.R.I.S", "Biblioteca")
        vieja = os.path.join(self.tmp.name, "home", "ARIS-Biblioteca")
        os.makedirs(vieja)
        for c in (bib, vieja):
            with open(os.path.join(c, "glosario.txt"), "w", encoding="utf-8") as f:
                f.write("Una tupla es una secuencia inmutable de valores.\n" * 20)
        db = os.path.join(self.tmp.name, "aris.db")
        b = Biblioteca(db, vieja)
        b.sincronizar()
        b.cerrar()
        b = Biblioteca(db, bib)
        self.addCleanup(b.cerrar)
        b.sincronizar()
        b.cerrar()
        b = Biblioteca(db, bib)                                 # como estaba: leído dos veces, una por carpeta
        b._db.execute("INSERT INTO libros(titulo, ruta, formato, huella, fragmentos, ts) "
                      "SELECT titulo, ?, formato, huella, fragmentos, ts FROM libros", (os.path.join(vieja, "glosario.txt"),))
        b._db.commit()
        b.cerrar()
        b = Biblioteca(db, bib)
        self.addCleanup(b.cerrar)
        self.assertEqual([l["ruta"] for l in b.libros()], [os.path.join(bib, "glosario.txt")])


class Proyectos(Base):
    def test_avisa_si_los_proyectos_no_viajan_con_ella(self):
        os.makedirs(os.path.join(self.casa, "Proyectos"))
        with mock.patch.object(config, "UNIDAD", "/media/otro-disco"):
            r = self.di(f"mis proyectos están en {os.path.join(self.casa, 'Proyectos')}")
        self.assertIn("no está en el disco donde vivo", r)

    def test_ajustes_se_reubican_al_arrancar(self):
        from aris.nucleo import reubicar_ajustes
        real = os.path.join(self.tmp.name, "NUEVO", "PROYECTOS")
        os.makedirs(real)
        m = self.aris.memoria
        m.ajustar("proyectos", "/media/viejo/DISCO-QUE-NO-EXISTE/PROYECTOS")
        with mock.patch.object(config, "UNIDAD", os.path.join(self.tmp.name, "NUEVO")):
            reubicar_ajustes(m)
        self.assertEqual(m.ajuste("proyectos"), real)
