from django.test import SimpleTestCase, TestCase
from django.template.loader import render_to_string
from django.urls import reverse
from .dominio.resumen_mensual import matriz_mensual
from . import test_resumen_mensual as base


class AlturaTablaMensualTests(SimpleTestCase):
    def test_sin_limite_muestra_todas_las_filas_y_no_cambia_el_contenido(self):
        tabla=matriz_mensual([dict(nombre=f"Contratista {n}",mes=11,cantidad=2,monto=100) for n in range(40)],medida="monto")
        contexto=dict(tabla=tabla,titulo="Contratistas por mes",medida="todos",sin_limite=True)
        html=render_to_string("revisiones/componentes/tabla_mensual.html",contexto)
        self.assertIn('style="max-height:none"',html)
        self.assertIn('Contratista 39',html)
        self.assertIn('2 ODT</small>',html)
        self.assertIn('80 ODT</small>',html)
        contexto["sin_limite"]=False
        self.assertNotIn('max-height:none',render_to_string("revisiones/componentes/tabla_mensual.html",contexto))


class AlturaContratistasPaginaTests(TestCase):
    setUpTestData=classmethod(base.ResumenMensualTests.setUpTestData.__func__)
    crear=base.ResumenMensualTests.crear

    def test_pagina_aplica_altura_solo_a_contratistas_y_conserva_monto_cantidad(self):
        self.crear(monto=12345,servicio='MANTENIMIENTO PREVENTIVO')
        self.client.force_login(self.admin)
        r=self.client.get(reverse("resumen_mensual"),{"anio":2026,"medida":"todos"})
        self.assertEqual(r.status_code,200)
        self.assertContains(r,'style="max-height:none"',count=1)
        self.assertContains(r,'$ 12.345</div>')
        self.assertContains(r,'1 ODT</small>')
