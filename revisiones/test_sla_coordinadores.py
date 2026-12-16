from datetime import datetime, timedelta
from io import StringIO
from unittest.mock import patch
from django.contrib.auth.models import Group, Permission, User
from django.core.management import call_command
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from .models import ODT, CatalogoCuenta
from .coordinadores_softguard import CoordinadoresNoDisponibles
from .dominio.sla_coordinadores import motivos_justificacion, evaluar_odt, contador_sla, acumular, cerrar
from .consultas.sla_coordinadores import consultar_sla


class ReglasSLACoordinadorTests(SimpleTestCase):
    def test_codigos_independientes_sin_distinguir_caso_y_con_delimitadores(self):
        self.assertEqual(motivos_justificacion('log (cLi) REQ: [com] LOG/CLI'),('LOG','CLI','REQ','COM'))
        self.assertEqual(motivos_justificacion(None),())

    def test_no_detecta_subcadenas_palabras_completas_otros_codigos_ni_dominios(self):
        texto='comunicación cliente logística requisición comercial LOGISTICA CLI123 REQ_1 REG TEC archivo.log usuario@empresa.com log@empresa.cl'
        self.assertEqual(motivos_justificacion(texto),())

    def test_48_horas_exactas_inclusive_y_una_fraccion_fuera(self):
        inicio=timezone.make_aware(datetime(2026,11,1,12))
        self.assertEqual(evaluar_odt(inicio,inicio+timedelta(hours=48),'')['estado'],'CUMPLE')
        self.assertEqual(evaluar_odt(inicio,inicio+timedelta(hours=48,microseconds=1),'')['estado'],'NO_CUMPLE')

    def test_ajuste_no_modifica_real_y_mantiene_denominador(self):
        inicio=timezone.make_aware(datetime(2026,11,1,12))
        c=contador_sla()
        for horas,texto in ((24,''),(70,'LOG CLI REQ COM'),(80,'sin códigos')):
            acumular(c,evaluar_odt(inicio,inicio+timedelta(hours=horas),texto))
        d=cerrar(c)
        self.assertEqual((d['total'],d['evaluables'],d['cumple'],d['fuera_justificada'],d['fuera_sin_justificacion']),(3,3,1,1,1))
        self.assertEqual(d['porcentaje_real'],33.33)
        self.assertEqual(d['porcentaje_ajustado'],66.67)
        self.assertEqual(sum(d['motivos_fuera'].values()),4)

    def test_datos_invalidos_aun_con_codigo_no_entran_al_cumplimiento(self):
        inicio=timezone.make_aware(datetime(2026,11,1,12))
        c=contador_sla()
        for creacion,fin in ((None,inicio),(inicio,None),(inicio,inicio-timedelta(hours=1))):
            acumular(c,evaluar_odt(creacion,fin,'LOG'))
        d=cerrar(c)
        self.assertEqual(d['revisar'],3)
        self.assertEqual(d['evaluables'],0)
        self.assertEqual(d['fuera_justificada'],0)
        self.assertIsNone(d['porcentaje_real'])
        self.assertIsNone(d['porcentaje_ajustado'])


class SLACoordinadoresTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('configurar_perfiles',stdout=StringIO())
        cls.admin=User.objects.create_superuser('admin',password='prueba')
        cls.fin=timezone.make_aware(datetime(2026,11,5,12))
        CatalogoCuenta.objects.create(codigo_cuenta='FIR-1',tipo_cliente='B2B')
        CatalogoCuenta.objects.create(codigo_cuenta='FIR-2',tipo_cliente='B2C')
        for n,horas,observacion,cuenta in (
            (1,24,'','FIR-1'),(2,72,'(LOG)','FIR-1'),(3,72,'Fallo de comunicación','FIR-2'),
            (4,72,'[CLI] req: pendiente','FIR-2'),(5,48,'COM','FIR-1'),(6,None,'LOG','FIR-2'),(7,-1,'','FIR-1')):
            ODT.objects.create(numero=n,cuenta_completa=cuenta+' - Cuenta',tipo_cliente='B2C',
                fecha_creacion=cls.fin-timedelta(hours=horas) if horas is not None else None,
                fecha_finalizacion=cls.fin,estado_softguard='Finalizado',
                servicio='MANTENIMIENTO PREVENTIVO' if n==4 else 'MANTENCION CORRECTIVA CON COBRO',
                observaciones_insumos=observacion)

    def resolver(self,numeros):
        return {n:dict(identificado=n!=7,usuario='yramirez' if n<4 else 'jtapia',
                       nombre='Yasna Ramírez' if n<4 else 'Josué Tapia') for n in numeros}

    def consultar(self,**filtros):
        return consultar_sla(ODT.objects.all(),self.resolver,**filtros)

    def get(self,**filtros):
        self.client.force_login(self.admin)
        with patch('revisiones.vistas.sla_coordinadores.coordinadores_en_peticion',side_effect=lambda req,ns:self.resolver(ns)):
            return self.client.get(reverse('sla_coordinadores'),dict(desde='2026-11-01',hasta='2026-11-20',**filtros))

    def test_totales_y_porcentajes_reales_y_ajustados_ponderados(self):
        d=self.consultar();t=d['total']
        self.assertEqual((t['total'],t['evaluables'],t['cumple'],t['fuera_justificada'],t['fuera_sin_justificacion'],t['revisar']),(7,5,2,2,1,2))
        self.assertEqual((t['porcentaje_real'],t['porcentaje_ajustado']),(40,80))
        self.assertEqual(sum(f['total'] for f in d['coordinadores']),7)
        self.assertEqual(sum(f['evaluables'] for f in d['coordinadores']),5)
        self.assertEqual(sum(f['total'] for f in d['tipos']),7)

    def test_tipo_cliente_viene_del_catalogo_no_del_coordinador_ni_proyeccion_antigua(self):
        d=self.consultar();tipos={r['nombre']:r for r in d['tipos']}
        self.assertEqual(tipos['B2B']['total'],4)
        self.assertEqual(tipos['B2C']['total'],3)
        self.assertEqual(tipos['B2B']['porcentaje_ajustado'],100)
        self.assertEqual(tipos['B2C']['porcentaje_ajustado'],50)
        self.assertIsNone(tipos['Sin clasificar']['porcentaje_real'])

    def test_filtros_coordinador_tipo_y_marcas_sin_duplicar(self):
        d=self.consultar(coordinador='jtapia',tipo_cliente='B2C',justificacion='con')
        self.assertEqual({o['numero'] for o in d['detalle']},{4,6})
        self.assertEqual(d['total']['fuera_justificada'],1)
        self.assertEqual(d['total']['revisar'],1)
        self.assertEqual(len(d['opciones_coordinador']),3)
        self.assertEqual(self.consultar(justificacion='sin')['total']['total'],3)

    def test_sin_coordinador_identificado_es_grupo_propio(self):
        d=self.consultar(coordinador='SIN_IDENTIFICAR')
        self.assertEqual(d['total']['total'],1)
        self.assertEqual(d['coordinadores'][0]['nombre'],'Sin coordinador identificado')
        self.assertIsNone(d['total']['porcentaje_real'])

    def test_motivos_superpuestos_no_aumentan_justificadas(self):
        d=self.consultar()
        motivos={m['codigo']:m for m in d['motivos']}
        self.assertEqual(motivos['LOG']['total'],2)
        self.assertEqual(motivos['LOG']['fuera'],1)
        self.assertEqual(motivos['COM']['fuera'],0)
        self.assertEqual(motivos['CLI']['fuera'],1)
        self.assertEqual(motivos['REQ']['fuera'],1)
        self.assertEqual(d['total']['fuera_justificada'],2)

    def test_resolucion_por_lotes_sin_consultas_por_odt(self):
        ODT.objects.bulk_create([ODT(numero=n,cuenta_completa='FIR-1 - Cuenta',fecha_creacion=self.fin,
            fecha_finalizacion=self.fin,estado_softguard='Finalizado') for n in range(8,402)])
        lotes=[]
        def resolver(ns):
            lotes.append(len(ns));return self.resolver(ns)
        with CaptureQueriesContext(connection) as consultas:
            d=consultar_sla(ODT.objects.all(),resolver)
        self.assertEqual(lotes,[250,151])
        self.assertEqual(d['total']['total'],401)
        self.assertEqual(len(consultas),3)
        self.assertTrue(all(c['sql'].lstrip().upper().startswith('SELECT') for c in consultas))

    def test_respuestas_incompletas_o_no_disponibles_no_crean_sin_identificar(self):
        for resolver in (lambda ns:{},lambda ns:{n:{'identificado':True,'usuario':None} for n in ns},
                         lambda ns:{n:{'identificado':False,'disponible':False} for n in ns}):
            with self.assertRaises(CoordinadoresNoDisponibles):consultar_sla(ODT.objects.all(),resolver)

    def test_pagina_renderiza_comparaciones_y_detalle_incluye_preventivos(self):
        r=self.get()
        self.assertEqual(r.status_code,200)
        self.assertContains(r,'SLA real · sin ajuste')
        self.assertContains(r,'SLA ajustado · con justificaciones')
        self.assertContains(r,'Cumplimiento por coordinador')
        self.assertContains(r,'B2B y B2C')
        self.assertEqual(r.context['reporte']['total']['total'],7)
        self.assertIn(4,{o['numero'] for o in r.context['pagina']})
        self.assertContains(r,'aria-current="page"',count=3)

    def test_estado_finalizado_y_limites_de_fecha_inclusivos(self):
        ODT.objects.filter(numero=1).update(estado_softguard='Abierto')
        ODT.objects.filter(numero=2).update(fecha_finalizacion=self.fin.replace(day=20,hour=23,minute=59,second=59))
        ODT.objects.filter(numero=3).update(fecha_finalizacion=self.fin.replace(day=21,hour=0,minute=0,second=0))
        r=self.get()
        numeros={o['numero'] for o in r.context['reporte']['detalle']}
        self.assertNotIn(1,numeros)
        self.assertIn(2,numeros)
        self.assertNotIn(3,numeros)

    def test_filtro_multiple_servicio_y_seleccion_vacia_explicita(self):
        r=self.get(servicios=['MANTENIMIENTO PREVENTIVO'],servicios_filtrados='1')
        self.assertEqual(r.context['reporte']['total']['total'],1)
        self.assertEqual(r.context['reporte']['total']['porcentaje_ajustado'],100)
        r=self.get(servicios_filtrados='1')
        self.assertEqual(r.context['reporte']['total']['total'],0)
        self.assertIsNone(r.context['reporte']['total']['porcentaje_real'])

    def test_seleccion_inicial_usa_principales_y_permite_otro_servicio(self):
        from .dominio.servicios import SERVICIOS_PRINCIPALES
        from .dominio.catalogo_servicios import seleccion_visible
        ODT.objects.filter(numero=1).update(servicio='OTRO SERVICIO')
        r=self.get()
        self.assertEqual(r.context['servicios_seleccionados'], seleccion_visible(r.context['opciones_servicio'], SERVICIOS_PRINCIPALES))
        self.assertEqual(r.context['reporte']['total']['total'],6)
        r=self.get(servicios=['OTRO SERVICIO'],servicios_filtrados='1')
        self.assertEqual(r.context['reporte']['total']['total'],1)

    def test_sin_servicio_no_es_predeterminado_pero_se_puede_filtrar(self):
        ODT.objects.filter(numero=1).update(servicio='')
        r=self.get()
        self.assertEqual(r.context['reporte']['total']['total'],6)
        r=self.get(servicios=['__SIN_SERVICIO__'],servicios_filtrados='1')
        self.assertEqual(r.context['reporte']['total']['total'],1)
        self.assertEqual(r.context['reporte']['total']['porcentaje_real'],100)
        self.assertContains(r,'Sin servicio')

    def test_error_de_resolver_se_muestra_sin_indicadores_parciales(self):
        self.client.force_login(self.admin)
        with patch('revisiones.vistas.sla_coordinadores.coordinadores_en_peticion',side_effect=CoordinadoresNoDisponibles()):
            r=self.client.get(reverse('sla_coordinadores'),{'desde':'2026-11-01','hasta':'2026-11-20'})
        self.assertEqual(r.status_code,503)
        self.assertIsNone(r.context['reporte'])
        self.assertNotContains(r,'class="sla-kpis"',status_code=503)

    def test_periodos_y_opciones_invalidas_no_consultan_coordinadores(self):
        self.client.force_login(self.admin)
        for filtros in ({'desde':'invalida'},{'desde':'2026-11-21','hasta':'2026-11-01'},
                        {'desde':'','hasta':''},{'tipo_cliente':'OTRO'},{'justificacion':'OTRO'}):
            with patch('revisiones.vistas.sla_coordinadores.coordinadores_en_peticion') as resolver:
                r=self.client.get(reverse('sla_coordinadores'),filtros)
            self.assertEqual(r.status_code,200)
            self.assertTrue(r.context['errores'])
            self.assertIsNone(r.context['reporte'])
            resolver.assert_not_called()

    def test_paginacion_conserva_filtros_y_totales(self):
        ODT.objects.bulk_create([ODT(numero=n,fecha_creacion=self.fin,fecha_finalizacion=self.fin,
            estado_softguard='Finalizado',servicio='MANTENIMIENTO PREVENTIVO',cuenta_completa='FIR-1 - Cuenta') for n in range(8,69)])
        r=self.get(page=2,servicios=['MANTENIMIENTO PREVENTIVO'],servicios_filtrados='1',tipo_cliente='B2B')
        self.assertEqual(r.context['reporte']['total']['total'],61)
        self.assertEqual(len(r.context['pagina']),11)
        self.assertIn('servicios=MANTENIMIENTO+PREVENTIVO',r.context['querystring'])
        self.assertIn('tipo_cliente=B2B',r.context['querystring'])

    def test_anonimo_y_perfiles_limitados_no_acceden_al_sla_global(self):
        url=reverse('sla_coordinadores')
        self.assertEqual(self.client.get(url).status_code,302)
        for grupo in ('Coordinador','Calendario de visitas'):
            u=User.objects.create_user(grupo);u.groups.add(Group.objects.get(name=grupo))
            self.client.force_login(u)
            self.assertIn(self.client.get(url).status_code,(302,403))
        u=User.objects.create_user('instalacion')
        call_command('habilitar_pagos_instalacion',usuario='instalacion',stdout=StringIO())
        self.client.force_login(u)
        self.assertEqual(self.client.get(url).status_code,403)

    def test_supervisor_con_permisos_y_metodos_de_solo_consulta(self):
        u=User.objects.create_user('supervisor');self.client.force_login(u)
        self.assertEqual(self.client.get(reverse('sla_coordinadores')).status_code,403)
        u.user_permissions.add(*Permission.objects.filter(codename__in=['ver_bandeja_sstt','revisar_pago_sstt']))
        with patch('revisiones.vistas.sla_coordinadores.coordinadores_en_peticion',side_effect=lambda req,ns:self.resolver(ns)):
            r=self.client.get(reverse('sla_coordinadores'),{'desde':'2026-11-01','hasta':'2026-11-20'})
        self.assertEqual(r.status_code,200)
        self.assertEqual(self.client.post(reverse('sla_coordinadores')).status_code,405)
