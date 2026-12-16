from copy import deepcopy
from unittest.mock import patch
import xml.etree.ElementTree as ET
import re
from django.test import SimpleTestCase, TestCase
from django.template.loader import render_to_string
from django.urls import reverse
from .dominio.sla_coordinadores import contador_sla, cerrar
from .presentacion.graficos_sla import grafico_sla, graficos_reporte
from . import test_sla_coordinadores as base


def resumen(nombre='Coordinador',cumple=2,justificadas=1,sin=1,revisar=0):
    c=contador_sla();c.update(nombre=nombre,total=cumple+justificadas+sin+revisar,
        cumple=cumple,fuera_justificada=justificadas,fuera_sin_justificacion=sin,revisar=revisar)
    return cerrar(c)


class GraficosSLAFormatoTests(SimpleTestCase):
    def test_real_ajustado_y_total_usando_los_mismos_conteos_sin_mutarlos(self):
        filas=[resumen(revisar=2)];total=resumen(revisar=2)
        original=deepcopy((filas,total))
        real=grafico_sla(filas,total,ajustado=False,identificador='real',titulo='Real')
        ajustado=grafico_sla(filas,total,ajustado=True,identificador='ajustado',titulo='Ajustado')
        self.assertEqual([(g['cumple'],g['no_cumple'],g['total']) for g in real['grupos']],[(2,2,4),(2,2,4)])
        self.assertEqual([(g['cumple'],g['no_cumple'],g['total']) for g in ajustado['grupos']],[(3,1,4),(3,1,4)])
        self.assertEqual(real['grupos'][-1]['porcentaje_texto'],'50%')
        self.assertEqual(ajustado['grupos'][-1]['porcentaje_texto'],'75%')
        self.assertEqual(ajustado['revisar'],2)
        self.assertEqual((filas,total),original)

    def test_total_ponderado_no_promedia_porcentajes_de_coordinadores(self):
        filas=[resumen('A',9,0,1),resumen('B',0,0,1)]
        total=resumen('Total',9,0,2)
        g=grafico_sla(filas,total,ajustado=False,identificador='ponderado',titulo='SLA')
        self.assertEqual(g['grupos'][-1]['total'],11)
        self.assertEqual(g['grupos'][-1]['porcentaje_texto'],'81,82%')
        self.assertEqual(g['filas_tabla'][0]['celdas'][-1]['texto'],'9')
        self.assertEqual(g['filas_tabla'][2]['celdas'][-1]['texto'],'11')

    def test_cero_y_grandes_volumenes_tienen_escala_comun_y_alturas_validas(self):
        for total in (resumen(cumple=0,justificadas=0,sin=0),resumen(cumple=12000,justificadas=4500,sin=3456)):
            g=grafico_sla([],total,ajustado=True,identificador='escala',titulo='Escala')
            self.assertGreater(g['maximo'],0)
            self.assertGreaterEqual(g['maximo'],total['evaluables'])
            self.assertEqual(g['eje'][0]['valor'],'0')
            for barra in g['grupos'][0]['barras']:
                self.assertGreaterEqual(float(barra['alto']),0)
                self.assertLessEqual(float(barra['alto']),260)
                self.assertNotIn(',',barra['y'])
            self.assertEqual(len(g['grupos'][0]['barras']),3)
        vacio=grafico_sla([],resumen(cumple=0,justificadas=0,sin=0),ajustado=True,identificador='vacio',titulo='Vacío')
        self.assertEqual(vacio['grupos'][0]['porcentaje_texto'],'—')

    def test_svg_y_tabla_son_validos_con_nombres_especiales_y_los_datos_completos(self):
        filas=[resumen('<Equipo & soporte>')]
        g=grafico_sla(filas,filas[0],ajustado=True,identificador='seguro',titulo='Con justificados')
        html=render_to_string('revisiones/componentes/grafico_sla_coordinadores.html',{'grafico':g})
        svg=re.search(r'<svg\b.*?</svg>',html,re.S).group(0)
        root=ET.fromstring(svg)
        self.assertEqual(root.tag,'{http://www.w3.org/2000/svg}svg')
        self.assertIn('&lt;Equipo &amp; soporte&gt;',html)
        self.assertNotIn('<Equipo & soporte>',html)
        self.assertIn('Total evaluable',html)
        self.assertIn('75%',html)
        self.assertIn('sla-cc-accesible',html)
        self.assertEqual(g['filas_tabla'][2]['celdas'][0]['texto'],'4')

    def test_las_cuatro_vistas_tienen_ids_y_datos_independientes(self):
        total=resumen();r=dict(total=total,coordinadores=[resumen('Persona')],tipos=[resumen('B2B')])
        graficos=graficos_reporte(r)
        self.assertEqual(set(graficos),{'coord_ajustado','coord_real','tipo_ajustado','tipo_real'})
        self.assertEqual(len({g['id'] for g in graficos.values()}),4)
        self.assertEqual(graficos['coord_real']['grupos'][0]['cumple'],2)
        self.assertEqual(graficos['tipo_ajustado']['grupos'][0]['cumple'],3)


class GraficosSLAPaginaTests(TestCase):
    setUpTestData=classmethod(base.SLACoordinadoresTests.setUpTestData.__func__)
    resolver=base.SLACoordinadoresTests.resolver

    def test_renderiza_cuatro_graficos_preservando_sla_y_filtros(self):
        self.client.force_login(self.admin)
        with patch('revisiones.vistas.sla_coordinadores.coordinadores_en_peticion',side_effect=lambda req,ns:self.resolver(ns)):
            r=self.client.get(reverse('sla_coordinadores'),{'desde':'2026-11-01','hasta':'2026-11-20'})
        self.assertEqual(r.status_code,200)
        self.assertContains(r,'<figure class="sla-cc"',count=4)
        self.assertContains(r,'<svg class="sla-cc-svg"',count=4)
        self.assertContains(r,'tabla de datos del gráfico',count=4)
        self.assertEqual(r.context['reporte']['total']['porcentaje_real'],40)
        self.assertEqual(r.context['reporte']['total']['porcentaje_ajustado'],80)
        g=r.context['reporte']['graficos']
        self.assertEqual(g['coord_real']['grupos'][-1]['total'],5)
        self.assertEqual(g['coord_ajustado']['grupos'][-1]['total'],5)
        self.assertContains(r,'2 ODT por revisar')
