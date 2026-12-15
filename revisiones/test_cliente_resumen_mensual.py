from . import test_resumen_mensual as base
from django.urls import reverse
from .consultas.resumen_mensual import consultar_resumen
from .consultas.clientes_resumen_mensual import CLIENTES_RESUMEN
from .models import ODT


# Reutilizar solo los fixtures, sin ejecutar de nuevo la batería heredada.
from django.test import TestCase


class ClienteResumenMensualTests(TestCase):
    setUpTestData = classmethod(base.ResumenMensualTests.setUpTestData.__func__)
    crear = base.ResumenMensualTests.crear

    def setUp(self):
        for numero, cuenta, tipo, interno, servicio in (
            (1, "FIR-1 - COCA-COLA TALCA", "B2B", False, "MANTENIMIENTO PREVENTIVO"),
            (2, "FIR-2 - SAAM IQUIQUE", "B2C", False, "MANTENIMIENTO RENOVACIÓN"),
            (3, "FIR-3 - SAAM VALPARAISO", "B2C", True, "MANTENIMIENTO RENOVACIÓN"),
            (4, "FIR-4 - ABASTIBLE", "B2B", False, "MANTENIMIENTO PREVENTIVO"),
            (5, "FIR-5 - CRUZVERDE", "B2C", False, "MANTENIMIENTO RENOVACIÓN"),
            (6, "FIR-6 - TATTERSAL", "B2B", False, "MANTENIMIENTO PREVENTIVO"),
            (7, "FIR-7 - SAAMER", "B2B", False, "OTRO"),
        ):
            odt = self.crear(numero, interno=interno, facturar=not interno, servicio=servicio, monto=numero * 100)
            ODT.objects.filter(pk=odt.pk).update(cuenta_completa=cuenta, tipo_cliente=tipo)

    def test_cada_cliente_del_excel_filtra_por_cuenta(self):
        for cliente, total in (("COCA_COLA",100),("SAAM",200),("ABASTIBLE",400),("CRUZ_VERDE",500),("TATTERSALL",600)):
            with self.subTest(cliente=cliente):
                d = consultar_resumen(2026, cliente=cliente, medida="monto")
                self.assertEqual(d["monto_facturado"],total)
                self.assertEqual(d["cantidad_facturada"],1)
                self.assertEqual(d["servicios"]["total"],total)
                self.assertEqual(d["contratistas"]["total"],total)
                self.assertEqual(d["internos"]["total"],int(cliente=="SAAM"))

    def test_segmentos_y_todas_no_duplican_facturacion(self):
        a=consultar_resumen(2026,cliente="B2B");b=consultar_resumen(2026,cliente="B2C");t=consultar_resumen(2026)
        self.assertEqual(a["cantidad_facturada"],4)
        self.assertEqual(b["cantidad_facturada"],2)
        self.assertEqual(a["monto_facturado"]+b["monto_facturado"],t["monto_facturado"])
        self.assertEqual(a["internos"]["total"],0)
        self.assertEqual(b["internos"]["total"],1)

    def test_atajos_preventivos_renovacion_combinados_con_servicio(self):
        self.assertEqual(consultar_resumen(2026,cliente="PREVENTIVOS")["cantidad_facturada"],3)
        d=consultar_resumen(2026,cliente="RENOVACION")
        self.assertEqual(d["cantidad_facturada"],2)
        self.assertEqual(d["internos"]["total"],1)
        self.assertEqual(consultar_resumen(2026,cliente="PREVENTIVOS",servicio="MANTENIMIENTO RENOVACION")["cantidad_facturada"],0)

    def test_calendario_y_cantidad_respetan_cliente(self):
        d=consultar_resumen(2026,cliente="SAAM",vision="calendario",medida="cantidad")
        self.assertEqual(d["servicios"]["meses"][10],1)
        self.assertEqual(d["internos"]["meses"][10],1)

    def test_advertencia_sin_fecha_respeta_cliente_y_servicio(self):
        ODT.objects.filter(numero__in=[1,2]).update(fecha_finalizacion=None)
        self.assertEqual(consultar_resumen(2026,cliente="SAAM",vision="calendario")["sin_finalizacion"],1)
        self.assertEqual(consultar_resumen(2026,cliente="ABASTIBLE",vision="calendario")["sin_finalizacion"],0)
        self.assertEqual(consultar_resumen(2026,cliente="SAAM",vision="calendario",servicio="OTRO")["sin_finalizacion"],0)

    def test_selector_persistente_con_otras_opciones_y_cliente_invalido(self):
        self.client.force_login(self.admin)
        r=self.client.get(reverse("resumen_mensual"),{"anio":2026,"cliente":"SAAM","medida":"cantidad","vision":"calendario","servicio":"MANTENIMIENTO RENOVACION"})
        self.assertEqual(r.status_code,200)
        self.assertContains(r,'value="SAAM" selected')
        self.assertEqual(r.context["reporte"]["cantidad_facturada"],1)
        self.assertEqual(len(r.context["clientes"]),10)
        for clave,nombre in CLIENTES_RESUMEN:self.assertContains(r,nombre)
        r=self.client.get(reverse("resumen_mensual"),{"cliente":"NO_EXISTE"})
        self.assertTrue(r.context["errores"])
        self.assertIsNone(r.context["reporte"])
