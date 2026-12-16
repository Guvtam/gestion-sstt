from html.parser import HTMLParser
from urllib.parse import urlsplit, parse_qs
from unittest.mock import patch
from django.test import TestCase
from django.urls import reverse
from . import test_sla_coordinadores as base
from .models import ODT


class Navegadores(HTMLParser):
    def __init__(self, html):
        super().__init__();self.resultados=[];self.actual=None;self.feed(html)
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=='nav' and 'paginacion-numerada' in a.get('class',''):
            self.actual=dict(etiqueta=a.get('aria-label'),enlaces=[],actuales=[])
            self.resultados.append(self.actual)
        elif self.actual is not None:
            if tag=='a':self.actual['enlaces'].append(a['href'])
            if a.get('aria-current')=='page':self.actual['actuales'].append(a.get('aria-label'))
    def handle_endtag(self, tag):
        if tag=='nav':self.actual=None


class DetalleSLAPaginacionTests(TestCase):
    setUpTestData=classmethod(base.SLACoordinadoresTests.setUpTestData.__func__)
    resolver=base.SLACoordinadoresTests.resolver

    def setUp(self):
        ODT.objects.bulk_create([ODT(numero=n,cuenta_completa='FIR-1 - Cuenta',fecha_creacion=self.fin,
            fecha_finalizacion=self.fin,estado_softguard='Finalizado',servicio='MANTENIMIENTO PREVENTIVO') for n in range(8,188)])
        self.client.force_login(self.admin)

    def get(self,**filtros):
        with patch('revisiones.vistas.sla_coordinadores.coordinadores_en_peticion',side_effect=lambda req,ns:self.resolver(ns)):
            return self.client.get(reverse('sla_coordinadores'),dict(desde='2026-11-01',hasta='2026-11-20',**filtros))

    def test_paginacion_arriba_y_abajo_con_los_mismos_numeros(self):
        r=self.get(page=2)
        self.assertEqual(r.context['reporte']['total']['total'],187)
        self.assertEqual(r.context['pagina'].number,2)
        navs=Navegadores(r.content.decode()).resultados
        self.assertEqual(len(navs),2)
        self.assertEqual([n['etiqueta'] for n in navs],['Paginación superior del detalle SLA','Paginación inferior del detalle SLA'])
        self.assertEqual(navs[0]['enlaces'],navs[1]['enlaces'])
        self.assertEqual(navs[0]['actuales'],['Página 2 actual'])
        self.assertEqual(navs[1]['actuales'],['Página 2 actual'])
        destinos={parse_qs(urlsplit(u).query)['page'][0] for u in navs[0]['enlaces']}
        self.assertEqual(destinos,{'1','3','4'})
        self.assertTrue(all(urlsplit(u).fragment=='detalle-sla' for n in navs for u in n['enlaces']))
        html=r.content.decode()
        self.assertLess(html.index('Paginación superior del detalle SLA'),html.index('class="sla-tabla-wrap sla-detalle-scroll"'))
        self.assertGreater(html.index('Paginación inferior del detalle SLA'),html.index('class="sla-tabla-wrap sla-detalle-scroll"'))

    def test_enlaces_conservan_filtros_y_servicios_multiples(self):
        filtros=dict(page=2,servicios_filtrados='1',servicios=['MANTENIMIENTO PREVENTIVO','MANTENCION CORRECTIVA CON COBRO'],
                     coordinador='jtapia',tipo_cliente='B2B',justificacion='sin')
        r=self.get(**filtros)
        navs=Navegadores(r.content.decode()).resultados
        for nav in navs:
            for url in nav['enlaces']:
                q=parse_qs(urlsplit(url).query)
                self.assertEqual(q['servicios'],filtros['servicios'])
                for campo in ('coordinador','tipo_cliente','justificacion','servicios_filtrados'):
                    self.assertEqual(q[campo],[filtros[campo]])
                self.assertEqual(q['desde'],['2026-11-01'])
                self.assertEqual(q['hasta'],['2026-11-20'])
                self.assertEqual(len(q['page']),1)

    def test_cuenta_y_tipo_son_celdas_distintas_y_contenedor_desplazable(self):
        r=self.get()
        self.assertContains(r,'<th>Cuenta</th><th>Tipo de cliente</th>')
        self.assertNotContains(r,'Cuenta / tipo')
        self.assertContains(r,'<td class="sla-cuenta">FIR-1 - Cuenta</td><td class="sla-tipo-cliente">B2B</td>')
        self.assertContains(r,'class="sla-tabla-wrap sla-detalle-scroll"',count=1)
        self.assertContains(r,'aria-label="Detalle de ODT con desplazamiento vertical"',count=1)

    def test_pagina_invalida_ultima_y_resultado_vacio_conservan_navegacion(self):
        for entrada,esperada in (('invalida',1),('9999',4)):
            r=self.get(page=entrada)
            self.assertEqual(r.context['pagina'].number,esperada)
            navs=Navegadores(r.content.decode()).resultados
            self.assertEqual(len(navs),2)
            self.assertTrue(all(n['actuales']==[f'Página {esperada} actual'] for n in navs))
        r=self.get(servicios_filtrados='1')
        self.assertEqual(r.context['reporte']['total']['total'],0)
        self.assertContains(r,'colspan="11"')
        self.assertEqual(len(Navegadores(r.content.decode()).resultados),2)
