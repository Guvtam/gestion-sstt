from decimal import Decimal
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from .dominio.resumen_mensual import matriz_mensual
from . import test_resumen_mensual as base
from .models import ODT


class MontoCantidadMatrizTests(SimpleTestCase):
    def test_importe_y_cantidad_reconcilian_filas_columnas_y_totales_incluso_monto_cero(self):
        tabla = matriz_mensual([
            dict(nombre="Uno", mes=1, monto=Decimal("100.25"), cantidad=2),
            dict(nombre="Uno", mes=1, monto=Decimal("0"), cantidad=1),
            dict(nombre="Uno", mes=2, monto=Decimal("50.75"), cantidad=1),
            dict(nombre="Dos", mes=1, monto=Decimal("300"), cantidad=4),
        ], medida="monto")
        uno = next(f for f in tabla["filas"] if f["nombre"] == "Uno")
        self.assertEqual(uno["celdas"][0], {"valor":Decimal("100.25"), "cantidad":3})
        self.assertEqual(uno["total_celda"], {"valor":Decimal("151"), "cantidad":4})
        self.assertEqual(tabla["celdas_meses"][0], {"valor":Decimal("400.25"), "cantidad":7})
        self.assertEqual(tabla["total_celda"], {"valor":Decimal("451"), "cantidad":8})
        self.assertEqual(tabla["total_celda"]["valor"], tabla["total"])
        self.assertEqual(len(uno["celdas"]),12)
        self.assertEqual(uno["celdas"][11], {"valor":0,"cantidad":0})

    def test_render_cantidad_solo_y_monto_con_singular_plural_y_cero(self):
        for cantidad, etiqueta in ((0,"0 ODT"),(1,"1 ODT"),(3,"3 ODT")):
            contexto={"celda":{"valor":0,"cantidad":cantidad},"medida":"monto"}
            html=render_to_string("revisiones/componentes/celda_mensual.html",contexto)
            self.assertIn("<div>$ 0</div>",html)
            self.assertIn('class="mensual-cantidad" style="display:block;font-size:10px;font-weight:400;color:#71849a;margin-top:3px;line-height:1.3">'+etiqueta+'</small>',html)
            contexto["medida"]="cantidad"
            self.assertNotIn('<small',render_to_string("revisiones/componentes/celda_mensual.html",contexto))


class MontoCantidadPaginaTests(TestCase):
    setUpTestData = classmethod(base.ResumenMensualTests.setUpTestData.__func__)
    crear = base.ResumenMensualTests.crear

    def test_monto_filtrado_por_cliente_y_servicio_y_internos_sin_cantidad_duplicada(self):
        self.crear(1,monto=100)
        self.crear(2,monto=0)
        self.crear(3,monto=999)
        self.crear(4,interno=True,facturar=False)
        ODT.objects.filter(numero__in=[1,2,4]).update(cuenta_completa="FIR-1 - SAAM")
        ODT.objects.filter(numero=3).update(cuenta_completa="FIR-2 - OTRO")
        self.client.force_login(self.admin)
        r=self.client.get(reverse("resumen_mensual"),{"anio":2026,"medida":"monto","cliente":"SAAM","servicio":"SERVICIO A"})
        self.assertEqual(r.status_code,200)
        tabla=r.context["reporte"]["contratistas"]
        self.assertEqual(tabla["total_celda"],{"valor":100,"cantidad":2})
        self.assertContains(r,'class="mensual-cantidad" style="display:block;font-size:10px;font-weight:400;color:#71849a;margin-top:3px;line-height:1.3">2 ODT</small>',count=8)
        self.assertEqual(r.context["reporte"]["internos"]["total"],1)
        interna=r.content.decode().split('Servicios realizados por técnicos internos</h2>',1)[1]
        self.assertNotIn('class="mensual-cantidad"',interna)
        r=self.client.get(reverse("resumen_mensual"),{"anio":2026,"medida":"cantidad"})
        self.assertNotContains(r,'class="mensual-cantidad"')
