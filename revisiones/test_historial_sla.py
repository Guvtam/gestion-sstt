from unittest.mock import patch
from django.contrib.auth.models import User, Permission
from django.test import TestCase
from django.urls import reverse
from . import test_sla_coordinadores as base


class HistorialSLATests(TestCase):
    setUpTestData=classmethod(base.SLACoordinadoresTests.setUpTestData.__func__)
    resolver=base.SLACoordinadoresTests.resolver

    def pagina(self, usuario):
        self.client.force_login(usuario)
        with patch('revisiones.vistas.sla_coordinadores.coordinadores_en_peticion',side_effect=lambda req,ns:self.resolver(ns)):
            return self.client.get(reverse('sla_coordinadores'),{'desde':'2026-11-01','hasta':'2026-11-20'})

    def test_historial_reutiliza_modal_y_control_por_odt_sin_carga_anticipada(self):
        with patch('revisiones.coordinadores_softguard.consultar_historial_odt') as consulta:
            r=self.pagina(self.admin)
        self.assertEqual(r.status_code,200)
        self.assertContains(r,'class="history-row btn-historial-odt alt"',count=7)
        self.assertContains(r,'id="modalHistorial"',count=1)
        self.assertContains(r,'historial_facturacion_odt.js',count=1)
        self.assertContains(r,'data-numero="1" data-url="'+reverse('historial_odt',args=[1])+'"')
        self.assertContains(r,'mensual_servicios.js',count=1)
        self.assertEqual(r.context['reporte']['total']['total'],7)
        consulta.assert_not_called()

    def test_supervisor_sin_permiso_historial_no_recibe_botones_modal_o_script(self):
        usuario=User.objects.create_user('supervisor_historial')
        usuario.user_permissions.add(*Permission.objects.filter(codename__in=['ver_bandeja_sstt','revisar_pago_sstt']))
        r=self.pagina(usuario)
        self.assertEqual(r.status_code,200)
        self.assertNotContains(r,'btn-historial-odt')
        self.assertNotContains(r,'id="modalHistorial"')
        self.assertNotContains(r,'historial_facturacion_odt.js')
        self.assertEqual(r.context['reporte']['total']['total'],7)
