from unittest.mock import patch
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from . import test_sla_coordinadores as base
from .models import ODT
from .dominio.terreno_sla import es_odt_terreno
from .consultas.sla_coordinadores import consultar_sla
from .presentacion.graficos_sla import graficos_reporte


class ClasificacionTerrenoTests(SimpleTestCase):
    def test_exige_etiqueta_de_tecnico_y_no_solo_nombre_o_texto_parecido(self):
        for valor in ('T. INTERNO - ServicioViña','t.externo - Uno','EXTERNO - Dos','Yasna, T. INTERNO - Santiago'):
            self.assertTrue(es_odt_terreno(valor,''), valor)
        self.assertTrue(es_odt_terreno('Nombre técnico','T. EXTERNO - Empresa'))
        for valor in ('','Yasna Ramírez','Sin técnico','Empresa Internacional','T. EXTERNOS - Otro'):
            self.assertFalse(es_odt_terreno(valor,''), valor)


class TerrenoSLATests(TestCase):
    setUpTestData=classmethod(base.SLACoordinadoresTests.setUpTestData.__func__)
    resolver=base.SLACoordinadoresTests.resolver

    def setUp(self):
        ODT.objects.filter(numero__in=[1,2,6]).update(tecnico='T. INTERNO - Santiago')
        ODT.objects.filter(numero=3).update(tecnico='T. EXTERNO - Uno')
        ODT.objects.filter(numero=4).update(tecnico='Nombre técnico',contratista='T. EXTERNO - Dos')
        ODT.objects.filter(numero=5).update(tecnico='Yasna Ramírez')

    def consultar(self, **filtros):
        return consultar_sla(ODT.objects.all(), self.resolver, **filtros)

    def test_subconjunto_terreno_totales_justificaciones_y_fechas_invalidas(self):
        r=self.consultar();t=r['terreno']['total']
        self.assertEqual(r['total']['total'],7)
        self.assertEqual((t['total'],t['evaluables'],t['cumple'],t['fuera_justificada'],t['fuera_sin_justificacion'],t['revisar']),(5,4,1,2,1,1))
        self.assertEqual((t['porcentaje_real'],t['porcentaje_ajustado']),(25,75))
        self.assertEqual(sum(g['total'] for g in r['terreno']['coordinadores']),5)
        self.assertEqual(sum(o['terreno'] for o in r['detalle']),5)
        g=graficos_reporte(r)
        self.assertEqual(g['terreno_real']['grupos'][-1]['total'],4)
        self.assertEqual(g['terreno_ajustado']['grupos'][-1]['cumple'],3)
        self.assertEqual(g['coord_real']['grupos'][-1]['total'],5)

    def test_filtros_y_vacio_no_amplian_el_subconjunto(self):
        self.assertEqual(self.consultar(coordinador='jtapia')['terreno']['total']['total'],2)
        self.assertEqual(self.consultar(tipo_cliente='B2B')['terreno']['total']['total'],2)
        t=self.consultar(justificacion='con')['terreno']['total']
        self.assertEqual((t['total'],t['cumple_ajustado'],t['revisar']),(3,2,1))
        ODT.objects.update(tecnico='',contratista='')
        r=self.consultar();self.assertEqual(r['terreno']['total']['total'],0)
        self.assertIsNone(r['terreno']['total']['porcentaje_real'])
        self.assertEqual(graficos_reporte(r)['terreno_real']['grupos'][-1]['porcentaje_texto'],'—')

    def test_pagina_conserva_graficos_y_agrega_ajustado_antes_de_real(self):
        self.client.force_login(self.admin)
        with patch('revisiones.vistas.sla_coordinadores.coordinadores_en_peticion',side_effect=lambda req,ns:self.resolver(ns)):
            r=self.client.get(reverse('sla_coordinadores'),{'desde':'2026-11-01','hasta':'2026-11-20'})
        self.assertEqual(r.status_code,200)
        self.assertContains(r,'<figure class="sla-cc"',count=6)
        self.assertContains(r,'Total en terreno')
        html=r.content.decode()
        self.assertLess(html.index('id="titulo-terreno_ajustado'),html.index('id="titulo-terreno_real'))
