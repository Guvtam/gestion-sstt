from io import StringIO
from pathlib import Path
import csv
import tempfile
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User, Group, Permission
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from .dominio.cuentas import es_cuenta_db, ceco_db_si_vacio
from .models import CatalogoCuenta, ODT
from .casos_uso.cuentas import actualizar_cuenta
from .casos_uso.sincronizacion import ejecutar_sincronizacion


class MejorasCuentasTests(TestCase):
    def setUp(self):
        call_command('configurar_perfiles',stdout=StringIO())
        self.admin=User.objects.create_superuser('admin',password='test')
        self.coordinador=User.objects.create_user('consulta')
        self.coordinador.groups.add(Group.objects.get(name='Coordinador'))
        self.cuenta=CatalogoCuenta.objects.create(codigo_cuenta='CAM-0001',nombre_cuenta='Cliente prueba',ceco='50-30-01',tipo_cliente='B2B')
        self.url=reverse('administrar_cuentas')
        self.guardar=reverse('guardar_cuenta',args=[self.cuenta.pk])

    def test_prefijo_db_con_variantes_y_sin_falsos_positivos(self):
        for nombre in ['DB - COCA COLA','DB-OPTICA',' db - Cliente','DB','DB: Cliente','DB–Cliente','DB Cliente']:
            self.assertTrue(es_cuenta_db(nombre), nombre)
            self.assertEqual(ceco_db_si_vacio(nombre,' \t\n'),'99-99-99')
            self.assertEqual(ceco_db_si_vacio(nombre,'50-01-01'),'50-01-01')
        for nombre in ['',None,'DBNET Cliente','DB2 - Cliente','Cliente DB','ADByC']:
            self.assertFalse(es_cuenta_db(nombre),nombre)
            self.assertEqual(ceco_db_si_vacio(nombre,''),'')

    def test_modelo_asigna_solo_vacios_y_no_modifica_otros_datos(self):
        db=CatalogoCuenta.objects.create(codigo_cuenta='CAM-2',nombre_cuenta='DB-Cliente',ceco=' ',tipo_cliente='B2C',observaciones='Manual',requiere_revision_ceco=True,actualizado_por=self.admin)
        db.refresh_from_db()
        self.assertEqual(db.ceco,'99-99-99')
        self.assertFalse(db.requiere_revision_ceco)
        self.assertEqual((db.tipo_cliente,db.observaciones,db.actualizado_por_id),('B2C','Manual',self.admin.pk))
        db.ceco='50-99-01';db.save()
        db.nombre_cuenta='DB - Nombre actualizado';db.save()
        db.refresh_from_db();self.assertEqual(db.ceco,'50-99-01')
        self.cuenta.refresh_from_db();self.assertEqual(self.cuenta.ceco,'50-30-01')

    def test_guardado_campos_parciales_incluye_ceco_predeterminado(self):
        CatalogoCuenta.objects.filter(pk=self.cuenta.pk).update(ceco='')
        self.cuenta.refresh_from_db();self.cuenta.nombre_cuenta='DB - Cambio'
        self.cuenta.save(update_fields=['nombre_cuenta'])
        self.cuenta.refresh_from_db()
        self.assertEqual(self.cuenta.ceco,'99-99-99')

    def test_guardado_manual_no_reemplaza_ceco_informado_db(self):
        self.cuenta.nombre_cuenta='DB - Cliente';self.cuenta.save()
        actualizar_cuenta(self.admin,cuenta_id=self.cuenta.pk,tipo='B2B',ceco='50-01-02',observaciones='Manual')
        self.cuenta.refresh_from_db();self.assertEqual(self.cuenta.ceco,'50-01-02')
        actualizar_cuenta(self.admin,cuenta_id=self.cuenta.pk,tipo='B2B',ceco=' ',observaciones='Manual')
        self.cuenta.refresh_from_db();self.assertEqual(self.cuenta.ceco,'99-99-99')
        self.assertFalse(self.cuenta.requiere_revision_ceco)

    def test_sync_nuevas_cuentas_db_y_simulacion_sin_escritura(self):
        datos=[{'Numero':1,'CuentaCompleta':'FIR - 900 - DB-OPTICA','Tecnico':'T. EXTERNO - Proveedor'}]
        ejecutar_sincronizacion(lambda:iter(datos),simular=True)
        self.assertFalse(CatalogoCuenta.objects.filter(codigo_cuenta='FIR-900').exists())
        ejecutar_sincronizacion(lambda:iter(datos))
        nueva=CatalogoCuenta.objects.get(codigo_cuenta='FIR-900')
        self.assertEqual((nueva.nombre_cuenta,nueva.ceco,nueva.requiere_revision_ceco),('DB-OPTICA','99-99-99',False))
        nueva.ceco='50-20-01';nueva.save()
        ejecutar_sincronizacion(lambda:iter(datos))
        nueva.refresh_from_db();self.assertEqual(nueva.ceco,'50-20-01')

    def test_completar_catalogo_bulk_aplica_db_y_preserva_existentes(self):
        ODT.objects.create(numero=1,cuenta_completa='CAM-100 - DB - Cliente')
        ODT.objects.create(numero=2,cuenta_completa='CAM-0001 - DB - Renombre')
        call_command('completar_catalogo_cuentas',simular=True,stdout=StringIO())
        self.assertFalse(CatalogoCuenta.objects.filter(codigo_cuenta='CAM-100').exists())
        call_command('completar_catalogo_cuentas',stdout=StringIO())
        self.assertEqual(CatalogoCuenta.objects.get(codigo_cuenta='CAM-100').ceco,'99-99-99')
        self.cuenta.refresh_from_db();self.assertEqual(self.cuenta.ceco,'50-30-01')

    def test_csv_bulk_aplica_db_solo_vacios(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta=Path(tmp)/'cuentas.csv'
            with ruta.open('w',newline='',encoding='utf-8') as f:
                w=csv.writer(f);w.writerow(['codigo_cuenta','nombre_cuenta','ceco','tipo_cliente','requiere_revision_ceco','observaciones'])
                w.writerow(['FIR-901','DB - Nuevo','','B2B','1','Importado'])
                w.writerow(['FIR-902','DB - Manual','50-01-01','B2C','0','Manual'])
            call_command('importar_catalogo_cuentas',str(ruta),simular=True,stdout=StringIO())
            self.assertFalse(CatalogoCuenta.objects.filter(codigo_cuenta='FIR-901').exists())
            call_command('importar_catalogo_cuentas',str(ruta),stdout=StringIO())
        nueva=CatalogoCuenta.objects.get(codigo_cuenta='FIR-901')
        self.assertEqual((nueva.ceco,nueva.requiere_revision_ceco),('99-99-99',False))
        self.assertEqual(CatalogoCuenta.objects.get(codigo_cuenta='FIR-902').ceco,'50-01-01')

    def test_coordinador_busca_cuenta_y_ceco_sin_controles_de_edicion(self):
        self.client.force_login(self.coordinador)
        for q in ['CAM-0001','Cliente prueba','50-30-01']:
            r=self.client.get(self.url,{'q':q})
            self.assertEqual(r.status_code,200)
            self.assertContains(r,'Cliente prueba')
            self.assertContains(r,'Solo consulta')
            self.assertFalse(r.context['puede_editar'])
            for control in ['name="ceco"','name="observaciones"','name="tipo_cliente"','data-guardar-cuenta','>Guardar<']:
                self.assertNotContains(r,control)
        r=self.client.post(self.guardar,{'tipo_cliente':'B2C','ceco':'99-99-99'})
        self.assertEqual(r.status_code,403)
        self.cuenta.refresh_from_db();self.assertEqual(self.cuenta.ceco,'50-30-01')

    def test_coordinador_con_permiso_admin_sigue_sin_edicion(self):
        self.coordinador.user_permissions.add(Permission.objects.get(codename='administrar_cuentas_sstt'))
        self.client.force_login(self.coordinador)
        self.assertFalse(self.client.get(self.url).context['puede_editar'])
        self.assertEqual(self.client.post(self.guardar,{'tipo_cliente':'B2C','ceco':'99'}).status_code,403)

    def test_anonimo_ajeno_e_inactivo_no_acceden(self):
        self.assertEqual(self.client.get(self.url).status_code,302)
        for usuario in [User.objects.create_user('ajeno'),User.objects.create_user('inactivo',is_active=False)]:
            self.client.force_login(usuario)
            self.assertIn(self.client.get(self.url).status_code,[302,403])

    def test_get_de_consulta_no_actualiza_cecos_legacy(self):
        CatalogoCuenta.objects.bulk_create([CatalogoCuenta(codigo_cuenta='CAM-3',nombre_cuenta='DB - Legacy',ceco='')])
        self.client.force_login(self.coordinador)
        self.client.get(self.url)
        self.assertEqual(CatalogoCuenta.objects.get(codigo_cuenta='CAM-3').ceco,'')

    def test_guardado_conserva_todos_filtros_pagina_y_ancla(self):
        self.client.force_login(self.admin)
        query='q=Cliente+prueba&tipo=B2B&pendientes=1&estado_ceco=con&page=3'
        r=self.client.post(self.guardar,{'tipo_cliente':'B2B','ceco':'50-30-02','observaciones':'Actualizado','retorno_query':query})
        u=urlsplit(r.url)
        self.assertEqual(u.path,self.url)
        self.assertEqual(parse_qs(u.query),parse_qs(query))
        self.assertEqual(u.fragment,f'cuenta-{self.cuenta.pk}')
        self.cuenta.refresh_from_db();self.assertEqual(self.cuenta.ceco,'50-30-02')

    def test_error_validacion_conserva_contexto_sin_cambiar_datos(self):
        self.client.force_login(self.admin)
        r=self.client.post(self.guardar,{'tipo_cliente':'INVALIDO','retorno_query':'q=Cliente&page=2'})
        self.assertEqual(parse_qs(urlsplit(r.url).query),{'q':['Cliente'],'page':['2']})
        self.assertEqual(urlsplit(r.url).fragment,f'cuenta-{self.cuenta.pk}')
        self.cuenta.refresh_from_db();self.assertEqual(self.cuenta.ceco,'50-30-01')

    def test_retorno_nunca_redirige_fuera_del_catalogo(self):
        self.client.force_login(self.admin)
        r=self.client.post(self.guardar,{'tipo_cliente':'B2B','ceco':'50','retorno_query':'next=https://otro.cl&url=//otro.cl&page=../../x&q=%2F%2Fotro.cl'})
        self.assertEqual(urlsplit(r.url).path,self.url)
        self.assertEqual(parse_qs(urlsplit(r.url).query),{'q':['//otro.cl']})

    def test_pagina_y_fila_tras_guardar_y_perder_coincidencia_con_filtro(self):
        CatalogoCuenta.objects.bulk_create([CatalogoCuenta(codigo_cuenta=f'FIR-{i:04}',nombre_cuenta='Cliente') for i in range(120)])
        self.client.force_login(self.admin)
        r=self.client.get(self.url,{'q':'Cliente','page':'2','estado_ceco':'sin'})
        self.assertContains(r,'data-guardar-cuenta')
        self.assertContains(r,'name="retorno_query"')
        cuenta=r.context['cuentas'][0]
        r=self.client.post(reverse('guardar_cuenta',args=[cuenta.pk]),{'tipo_cliente':'B2C','ceco':'50','retorno_query':'q=Cliente&page=2&estado_ceco=sin'},follow=True)
        self.assertEqual(r.context['pagina'].number,2)
        self.assertEqual(r.context['estado_ceco'],'sin')
        self.assertEqual(r.context['busqueda'],'Cliente')


class MigracionCecoDBTests(TransactionTestCase):
    def test_migracion_repetible_solo_actualiza_db_sin_ceco(self):
        anterior=[('revisiones','0018_complemento_facturacion')]
        nueva=[('revisiones','0019_ceco_db_vacio')]
        executor=MigrationExecutor(connection)
        try:
            executor.migrate(anterior)
            apps=executor.loader.project_state(anterior).apps
            Cuenta=apps.get_model('revisiones','CatalogoCuenta')
            vacia=Cuenta.objects.create(codigo_cuenta='CAM-1',nombre_cuenta=' db-Cliente',ceco=' \t',tipo_cliente='B2B',observaciones='Preservar',requiere_revision_ceco=True)
            manual=Cuenta.objects.create(codigo_cuenta='CAM-2',nombre_cuenta='DB - Manual',ceco='50-01-01',requiere_revision_ceco=True)
            otra=Cuenta.objects.create(codigo_cuenta='CAM-3',nombre_cuenta='Otro',ceco='',requiere_revision_ceco=True)
            falso=Cuenta.objects.create(codigo_cuenta='CAM-4',nombre_cuenta='DBNET',ceco='')
            timestamp=vacia.actualizado_en
            executor=MigrationExecutor(connection);executor.migrate(nueva)
            apps=executor.loader.project_state(nueva).apps
            Cuenta=apps.get_model('revisiones','CatalogoCuenta')
            v=Cuenta.objects.get(pk=vacia.pk)
            self.assertEqual((v.ceco,v.requiere_revision_ceco,v.tipo_cliente,v.observaciones,v.actualizado_en),('99-99-99',False,'B2B','Preservar',timestamp))
            m=Cuenta.objects.get(pk=manual.pk)
            self.assertEqual((m.ceco,m.requiere_revision_ceco),('50-01-01',True))
            self.assertEqual(Cuenta.objects.get(pk=otra.pk).ceco,'')
            self.assertEqual(Cuenta.objects.get(pk=falso.pk).ceco,'')
            from importlib import import_module
            import_module('revisiones.migrations.0019_ceco_db_vacio').completar_db(apps,type('Editor',(),{'connection':connection})())
            self.assertEqual(Cuenta.objects.get(pk=vacia.pk).ceco,'99-99-99')
        finally:
            executor=MigrationExecutor(connection);executor.migrate(executor.loader.graph.leaf_nodes())
