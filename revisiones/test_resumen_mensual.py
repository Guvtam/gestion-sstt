from datetime import date, datetime
from decimal import Decimal
from io import StringIO
from zoneinfo import ZoneInfo
from django.contrib.auth.models import Group, Permission, User
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from .consultas.resumen_mensual import anios_disponibles, consultar_resumen, limites_mes
from .dominio.resumen_mensual import es_tecnico_interno, matriz_mensual
from .facturacion_models import FacturacionContratista, FacturacionODT, PeriodoFacturacion
from .models import ODT

TZ = ZoneInfo("America/Santiago")


class ResumenMensualTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("configurar_perfiles", stdout=StringIO())
        cls.admin = User.objects.create_superuser("admin", password="prueba")
        cls.periodo = PeriodoFacturacion.objects.create(fecha_desde=date(2026, 10, 21), fecha_hasta=date(2026, 11, 20))
        cls.factura = FacturacionContratista.objects.create(periodo=cls.periodo, contratista="T. EXTERNO - Uno", numero_requisicion="123")

    def crear(self, numero=1, *, fecha="2026-11-20T12:00:00", interno=False, servicio="Servicio A", monto=100, facturar=True, factura=None):
        o = ODT.objects.create(numero=numero, fecha_finalizacion=datetime.fromisoformat(fecha).replace(tzinfo=TZ) if fecha else None,
            estado_softguard="Finalizado", contratista="T. INTERNO - ServicioViña" if interno else "T. EXTERNO - Uno",
            tecnico="T. INTERNO - ServicioViña" if interno else "T. EXTERNO - Uno", servicio=servicio, valor_pago_tecnico=monto)
        if facturar:
            FacturacionODT.objects.create(odt=o, facturacion=factura or self.factura,
                servicio_facturado=servicio, monto_facturado=monto)
        return o

    def test_periodo_y_calendario_colocan_complemento_en_meses_diferentes(self):
        complemento = FacturacionContratista.objects.create(periodo=self.periodo, contratista=self.factura.contratista,
            numero_requisicion="124", facturacion_origen=self.factura, motivo_complemento="Diferencia")
        self.crear(1)
        self.crear(2, fecha="2026-12-03T10:00:00", monto=50, factura=complemento)
        periodo = consultar_resumen(2026, medida="monto")
        calendario = consultar_resumen(2026, vision="calendario", medida="monto")
        self.assertEqual(periodo["contratistas"]["meses"][10], 150)
        self.assertEqual(calendario["contratistas"]["meses"][10:12], [100, 50])
        self.assertEqual(periodo["cantidad_facturada"], 2)
        self.assertEqual(len(periodo["contratistas"]["filas"]), 1)

    def test_usa_snapshots_y_no_modificaciones_posteriores_de_odt(self):
        o = self.crear(monto=17000)
        ODT.objects.filter(pk=o.pk).update(servicio="Otro", servicio_editado="Tercero", valor_pago_tecnico=999, valor_pago_editado=0)
        datos = consultar_resumen(2026, medida="monto")
        self.assertEqual(datos["monto_facturado"], 17000)
        self.assertEqual(datos["servicios"]["filas"][0]["nombre"], "Servicio A")

    def test_no_facturadas_no_entran_en_importes_ni_cantidades_historicas(self):
        self.crear(1, monto=0)
        self.crear(2, facturar=False, monto=50000)
        datos = consultar_resumen(2026, medida="cantidad")
        self.assertEqual(datos["cantidad_facturada"], 1)
        self.assertEqual(datos["monto_facturado"], 0)
        self.assertEqual(datos["servicios"]["total"], 1)

    def test_filtro_servicio_aplica_historial_e_internos_y_normaliza_tildes(self):
        self.crear(1, servicio="MANTENIMIENTO RENOVACIÓN", monto=1234)
        self.crear(2, servicio="OTRO", monto=8000)
        self.crear(3, servicio="mantenimiento renovación", interno=True, facturar=False)
        self.crear(4, servicio="OTRO", interno=True, facturar=False)
        datos = consultar_resumen(2026, servicio="MANTENIMIENTO RENOVACION", medida="cantidad")
        self.assertEqual(datos["cantidad_facturada"], 1)
        self.assertEqual(datos["monto_facturado"], 1234)
        self.assertEqual(datos["internos"]["total"], 1)
        self.assertEqual(len(datos["servicios"]["filas"]), 1)
        self.assertEqual(len(datos["opciones_servicio"]), 2)

    def test_internos_periodo_corte_local_dia_20_21_y_anio_anterior(self):
        self.crear(1, interno=True, facturar=False, fecha="2026-11-20T23:59:59")
        self.crear(2, interno=True, facturar=False, fecha="2026-11-21T00:00:00")
        self.crear(3, interno=True, facturar=False, fecha="2025-12-21T00:00:00")
        self.crear(4, interno=True, facturar=False, fecha="2026-12-21T00:00:00")
        periodo = consultar_resumen(2026)
        calendario = consultar_resumen(2026, vision="calendario")
        self.assertEqual(periodo["internos"]["meses"][10:], [1, 1])
        self.assertEqual(periodo["internos"]["meses"][0], 1)
        self.assertEqual(periodo["internos"]["total"], 3)
        self.assertEqual(calendario["internos"]["meses"][10:], [2, 1])

    def test_interno_sin_contratista_usa_tecnico_y_excluye_no_finalizadas(self):
        o = self.crear(interno=True, facturar=False)
        ODT.objects.filter(pk=o.pk).update(contratista="")
        otro = self.crear(2, interno=True, facturar=False)
        ODT.objects.filter(pk=otro.pk).update(estado_softguard="Abierto")
        self.assertEqual(consultar_resumen(2026)["internos"]["total"], 1)

    def test_interno_facturado_separa_importes_sin_duplicar_total(self):
        f = FacturacionContratista.objects.create(periodo=self.periodo, contratista="T. INTERNO - ServicioViña", numero_requisicion="125")
        self.crear(interno=True, factura=f, monto=2500)
        d = consultar_resumen(2026, medida="monto")
        self.assertEqual(d["servicios"]["total"], 2500)
        self.assertEqual(d["contratistas"]["total"], 0)
        self.assertEqual(d["internos_facturados"]["total"], 2500)
        self.assertEqual(d["internos"]["total"], 1)

    def test_sin_fecha_aparece_en_periodo_y_se_advierte_en_calendario(self):
        self.crear(fecha=None)
        self.assertEqual(consultar_resumen(2026)["cantidad_facturada"], 1)
        d = consultar_resumen(2026, vision="calendario")
        self.assertEqual(d["cantidad_facturada"], 0)
        self.assertEqual(d["sin_finalizacion"], 1)

    def test_totales_horizontales_verticales_y_precision_decimal(self):
        self.crear(1, monto=Decimal("100.25"), servicio="A")
        self.crear(2, monto=Decimal("5.75"), servicio="B")
        d = consultar_resumen(2026, medida="monto")
        for tabla in (d["servicios"], d["contratistas"]):
            self.assertEqual(sum(tabla["meses"]), Decimal("106.00"))
            self.assertEqual(sum(r["total"] for r in tabla["filas"]), tabla["total"])
            self.assertTrue(all(len(r["valores"]) == 12 for r in tabla["filas"]))

    def test_anio_vacio_y_servicio_vacio_explicitos(self):
        self.crear(servicio="")
        self.assertEqual(consultar_resumen(2026, servicio="__SIN_SERVICIO__")["cantidad_facturada"], 1)
        d = consultar_resumen(2025)
        self.assertEqual(d["servicios"]["filas"], [])
        self.assertEqual(d["servicios"]["meses"], [0] * 12)

    def test_anios_disponibles_incluye_periodos_y_finalizaciones(self):
        self.crear(fecha="2024-12-30T12:00:00")
        self.assertIn(2024, anios_disponibles())
        self.assertIn(2026, anios_disponibles())

    def test_consultas_acotadas_sin_n_mas_uno_ni_escrituras(self):
        self.crear(1)
        with CaptureQueriesContext(connection) as consultas:
            consultar_resumen(2026)
        self.assertEqual(len(consultas), 2)
        self.assertTrue(all(c["sql"].lstrip().upper().startswith("SELECT") for c in consultas))

    def test_pagina_renderiza_tablas_filtros_y_menu(self):
        self.crear(servicio="MANTENIMIENTO PREVENTIVO")
        self.crear(2, interno=True, facturar=False, servicio="MANTENIMIENTO PREVENTIVO")
        self.client.force_login(self.admin)
        r = self.client.get(reverse("resumen_mensual"), {"anio": 2026, "medida": "cantidad"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Servicios facturados por mes")
        self.assertContains(r, "Servicios realizados por técnicos internos")
        self.assertContains(r, 'class="mensual-tabla"', count=3)
        self.assertContains(r, "data-tabla-desplazable", count=3)
        self.assertContains(r, 'name="vision"', count=1)
        self.assertContains(r, 'name="servicios_filtrados"', count=1)
        self.assertContains(r, 'name="servicios"', count=1)
        self.assertContains(r, 'aria-current="page"', count=1)
        self.assertEqual(r.context["reporte"]["cantidad_facturada"], 1)

    def test_filtros_invalidos_sin_mostrar_resultados_enganosos(self):
        self.client.force_login(self.admin)
        for parametros in ({"anio":"abc"}, {"anio":"9999"}, {"vision":"otro"}, {"medida":"otro"}):
            r = self.client.get(reverse("resumen_mensual"), parametros)
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.context["errores"])
            self.assertIsNone(r.context["reporte"])

    def test_permisos_anonimo_coordinador_calendario_e_instalacion(self):
        self.assertEqual(self.client.get(reverse("resumen_mensual")).status_code, 302)
        for grupo in ("Coordinador", "Calendario de visitas"):
            u = User.objects.create_user(grupo)
            u.groups.add(Group.objects.get(name=grupo))
            self.client.force_login(u)
            self.assertIn(self.client.get(reverse("resumen_mensual")).status_code, (302, 403))
        limitado = User.objects.create_user("solo_instalacion")
        call_command("habilitar_pagos_instalacion", usuario="solo_instalacion", stdout=StringIO())
        self.client.force_login(limitado)
        self.assertEqual(self.client.get(reverse("resumen_mensual")).status_code, 403)

    def test_supervision_accede_solo_con_ambos_permisos_y_no_admite_post(self):
        u = User.objects.create_user("supervision")
        self.client.force_login(u)
        self.assertEqual(self.client.get(reverse("resumen_mensual")).status_code, 403)
        u.user_permissions.add(*Permission.objects.filter(codename__in=["ver_bandeja_sstt", "revisar_pago_sstt"]))
        self.assertEqual(self.client.get(reverse("resumen_mensual")).status_code, 200)
        self.assertEqual(self.client.post(reverse("resumen_mensual")).status_code, 405)

    def test_limites_y_clasificacion_no_confunden_externos(self):
        self.assertEqual(limites_mes(2026, 1, True), (date(2025,12,21), date(2026,1,21)))
        self.assertEqual(limites_mes(2026, 12), (date(2026,12,1), date(2027,1,1)))
        self.assertTrue(es_tecnico_interno("t. interno - Viña"))
        self.assertFalse(es_tecnico_interno("T. EXTERNO - Interno SPA"))
        self.assertFalse(es_tecnico_interno("T. INTERNOSPA"))
        self.assertEqual(matriz_mensual([], medida="cantidad")["total"], 0)
