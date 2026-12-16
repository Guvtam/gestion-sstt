from pathlib import Path
import shutil
import subprocess
from unittest import skipUnless
from django.test import TestCase, SimpleTestCase
from django.urls import reverse
from . import test_resumen_mensual as base
from .consultas.resumen_mensual import consultar_resumen
from .models import ODT


class ServiciosMultiplesMensualTests(TestCase):
    setUpTestData=classmethod(base.ResumenMensualTests.setUpTestData.__func__)
    crear=base.ResumenMensualTests.crear

    def setUp(self):
        self.crear(1,servicio='Servicio A',monto=100)
        self.crear(2,servicio='Servicio B',monto=0)
        self.crear(3,servicio='Servicio C',monto=500)
        self.crear(4,servicio='Servicio B',interno=True,facturar=False)
        self.client.force_login(self.admin)

    def test_dos_servicios_suman_importes_cantidades_internos_sin_duplicar(self):
        d=consultar_resumen(2026,medida='todos',servicios=['SERVICIO A','servicio b','SERVICIO A'])
        self.assertEqual(d['monto_facturado'],100)
        self.assertEqual(d['cantidad_facturada'],2)
        self.assertEqual(d['contratistas']['total_celda']['cantidad'],2)
        self.assertEqual(d['internos']['total'],1)
        self.assertEqual(len(d['opciones_servicio']),3)
        self.assertEqual(d['servicios_seleccionados'],['SERVICIO A','SERVICIO B'])

    def test_predeterminados_comparten_catalogo_principal_y_normalizacion(self):
        from .dominio.servicios import SERVICIOS_PRINCIPALES
        from .dominio.resumen_mensual import clave_servicio
        for n, servicio in enumerate(SERVICIOS_PRINCIPALES, 10):
            self.crear(n, servicio=servicio.lower(), monto=10)
        self.crear(30, servicio='MANTENIMIENTO NUEVA INSTALACION', monto=900)
        r=self.client.get(reverse('resumen_mensual'), {'anio':2026})
        self.assertFalse(r.context['errores'])
        self.assertEqual(set(r.context['servicios_seleccionados']), {clave_servicio(s) for s in SERVICIOS_PRINCIPALES})
        self.assertEqual(r.context['reporte']['cantidad_facturada'],7)
        self.assertEqual(r.context['reporte']['monto_facturado'],70)
        r=self.client.get(reverse('resumen_mensual'), {'anio':2026, 'servicios':['MANTENIMIENTO NUEVA INSTALACION']})
        self.assertEqual(r.context['reporte']['monto_facturado'],900)

    def test_vacio_explicito_no_se_convierte_en_todos(self):
        r=self.client.get(reverse('resumen_mensual'),{'anio':2026,'servicios_filtrados':'1'})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.context['reporte']['cantidad_facturada'],0)
        self.assertEqual(r.context['reporte']['internos']['total'],0)
        self.assertEqual(r.context['servicios_seleccionados'],[])
        self.assertEqual(len(r.context['reporte']['opciones_servicio']),3)

    def test_inicial_principales_y_enlace_anterior_de_servicio_siguen_funcionando(self):
        r=self.client.get(reverse('resumen_mensual'),{'anio':2026})
        self.assertEqual(r.context['servicios_seleccionados'],[])
        self.assertEqual(r.context['reporte']['cantidad_facturada'],0)
        r=self.client.get(reverse('resumen_mensual'),{'anio':2026,'servicio':'SERVICIO A'})
        self.assertEqual(r.context['reporte']['monto_facturado'],100)
        self.assertEqual(r.context['servicios_seleccionados'],['SERVICIO A'])

    def test_multiples_persisten_y_combinan_cliente_calendario_y_todos(self):
        ODT.objects.filter(numero__in=[1,2,4]).update(cuenta_completa='FIR-1 - SAAM')
        r=self.client.get(reverse('resumen_mensual'),{'anio':2026,'cliente':'SAAM','vision':'calendario','medida':'todos',
            'servicios_filtrados':'1','servicios':['SERVICIO A','SERVICIO B']})
        self.assertFalse(r.context['errores'])
        self.assertEqual(r.context['reporte']['cantidad_facturada'],2)
        self.assertEqual(r.context['reporte']['internos']['total'],1)
        self.assertContains(r,'value="SERVICIO A" checked')
        self.assertContains(r,'value="SERVICIO B" checked')
        self.assertContains(r,'Buscar servicio...')
        self.assertContains(r,'data-servicios-limpiar')
        self.assertContains(r,'type="submit">Aplicar</button>')
        self.assertContains(r,'2 ODT</small>')
        self.assertContains(r,'style="max-height:none"',count=1)

    def test_sin_fecha_respeta_seleccion_multiple_y_seleccion_vacia(self):
        ODT.objects.filter(numero__in=[1,2,3]).update(fecha_finalizacion=None)
        self.assertEqual(consultar_resumen(2026,vision='calendario',servicios=['SERVICIO A','SERVICIO B'])['sin_finalizacion'],2)
        self.assertEqual(consultar_resumen(2026,vision='calendario',servicios=[])['sin_finalizacion'],0)

    def test_servicio_sin_datos_no_oculta_error_ni_amplia_resultados(self):
        r=self.client.get(reverse('resumen_mensual'),{'anio':2026,'servicios':['NO_EXISTE'],'servicios_filtrados':'1'})
        self.assertTrue(r.context['errores'])
        self.assertEqual(r.context['reporte']['cantidad_facturada'],0)


class SelectorServiciosJSTests(SimpleTestCase):
    @skipUnless(shutil.which('node'),'Node no disponible')
    def test_buscador_contador_limpiar_y_teclado(self):
        raiz=Path(__file__).parent
        r=subprocess.run([shutil.which('node'),str(raiz/'pruebas_js/mensual_servicios.cjs'),
            str(raiz/'static/revisiones/mensual_servicios.js')],capture_output=True,text=True,timeout=15)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
