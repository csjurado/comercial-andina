import json
import os
import threading
import unittest
from http.server import HTTPServer
from unittest import mock
from urllib.request import urlopen

from app.main import APP_VERSION, LIMITE_PREDETERMINADO, Manejador, limite_pedidos

# Límite predeterminado exigido para cada versión de la aplicación
LIMITE_POR_VERSION = {"1.0": 10, "2.0": 20}


def sin_limite():
    """Entorno sin la variable LIMITE_PEDIDOS."""
    entorno = {k: v for k, v in os.environ.items() if k != "LIMITE_PEDIDOS"}
    return mock.patch.dict(os.environ, entorno, clear=True)


class PruebasLimitePedidos(unittest.TestCase):

    def test_predeterminado_corresponde_a_la_version(self):
        self.assertEqual(LIMITE_PREDETERMINADO, LIMITE_POR_VERSION[APP_VERSION])

    def test_sin_variable_usa_predeterminado(self):
        with sin_limite():
            self.assertEqual(limite_pedidos(), (LIMITE_PREDETERMINADO, "predeterminado"))

    def test_variable_tiene_prioridad(self):
        with mock.patch.dict(os.environ, {"LIMITE_PEDIDOS": "5"}):
            self.assertEqual(limite_pedidos(), (5, "variable"))

    def test_variable_vacia_usa_predeterminado(self):
        with mock.patch.dict(os.environ, {"LIMITE_PEDIDOS": "  "}):
            self.assertEqual(limite_pedidos(), (LIMITE_PREDETERMINADO, "predeterminado"))

    def test_rechaza_valor_no_numerico(self):
        with mock.patch.dict(os.environ, {"LIMITE_PEDIDOS": "abc"}):
            with self.assertRaises(ValueError):
                limite_pedidos()

    def test_rechaza_valor_negativo(self):
        with mock.patch.dict(os.environ, {"LIMITE_PEDIDOS": "-1"}):
            with self.assertRaises(ValueError):
                limite_pedidos()


class PruebasRutaLimite(unittest.TestCase):
    """Respuesta HTTP real de /pedidos/limite."""

    @classmethod
    def setUpClass(cls):
        cls.servidor = HTTPServer(("127.0.0.1", 0), Manejador)
        cls.url = f"http://127.0.0.1:{cls.servidor.server_port}/pedidos/limite"
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def consultar(self):
        with urlopen(self.url, timeout=3) as respuesta:
            return respuesta.status, json.load(respuesta)

    def test_ruta_predeterminado(self):
        with sin_limite(), mock.patch.dict(os.environ, {"PORTAL_SILENCIOSO": "1"}):
            codigo, cuerpo = self.consultar()
        self.assertEqual(codigo, 200)
        self.assertEqual(cuerpo["limite_pedidos"], LIMITE_POR_VERSION[APP_VERSION])
        self.assertEqual(cuerpo["origen"], "predeterminado")
        self.assertEqual(cuerpo["version"], APP_VERSION)

    def test_ruta_con_variable(self):
        with mock.patch.dict(os.environ, {"LIMITE_PEDIDOS": "5", "PORTAL_SILENCIOSO": "1"}):
            codigo, cuerpo = self.consultar()
        self.assertEqual(codigo, 200)
        self.assertEqual(cuerpo["limite_pedidos"], 5)
        self.assertEqual(cuerpo["origen"], "variable")


if __name__ == "__main__":
    unittest.main()
