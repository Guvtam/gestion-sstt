"""Regularización de una factura anterior con ODT posteriores, sin duplicados."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO, StringIO
from unittest.mock import patch
from zipfile import ZipFile

from django.contrib.auth.models import User, Group
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfReader

from .acceso_instalacion import SERVICIO_INSTALACION
from .casos_uso.complementos import previsualizar_complemento, confirmar_complemento, leer_numeros, SALT
from .casos_uso.facturacion import previsualizar, confirmar
from .dominio.facturacion import FacturacionInvalida, SeleccionFacturacion
from .dominio.servicios import SERVICIOS_PRINCIPALES
from .facturacion_models import PeriodoFacturacion, FacturacionContratista, FacturacionODT, EventoRequisicion
from .models import ODT, Revision


class ComplementosTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_superuser('admin', password='test')
        self.periodo = PeriodoFacturacion.objects.create(fecha_desde=date(2026, 10, 21), fecha_hasta=date(2026, 11, 20))
        self.origen = FacturacionContratista.objects.create(periodo=self.periodo, contratista='Proveedor A', numero_requisicion='4830')
        antigua = self.crear(1, fecha=datetime(2026, 11, 5, 12))
        FacturacionODT.objects.create(facturacion=self.origen, odt=antigua, servicio_facturado=SERVICIOS_PRINCIPALES[0], monto_facturado=250000)
        self.nueva = self.crear(2)
        self.client.force_login(self.usuario)
        self.url = reverse('facturacion_complementaria', args=[self.origen.pk])
        self.fecha_hoy = patch('revisiones.casos_uso.complementos.timezone.localdate', return_value=date(2026, 12, 4))
        self.fecha_hoy.start()
        self.addCleanup(self.fecha_hoy.stop)

    def crear(self, numero, *, fecha=None, **datos):
        campos = dict(contratista='Proveedor A', servicio=SERVICIOS_PRINCIPALES[0],
            estado_softguard='Finalizado', valor_pago_tecnico=50000,
            fecha_finalizacion=timezone.make_aware(fecha or datetime(2026, 11, 25, 12)), cuenta_completa='FIR-100')
        campos.update(datos)
        return ODT.objects.create(numero=numero, **campos)

    def preview(self, **datos):
        args = dict(usuario=self.usuario, origen_id=self.origen.pk, texto_odts='2', motivo='Diferencia del período anterior', requisicion='4900')
        args.update(datos)
        return previsualizar_complemento(**args)

    def guardar(self, vista=None, **datos):
        args = dict(usuario=self.usuario, origen_id=self.origen.pk, texto_odts='2', motivo='Diferencia del período anterior', requisicion='4900')
        args.update(datos)
        vista = vista or previsualizar_complemento(**args)
        return confirmar_complemento(**args, confirmacion=vista.confirmacion)

    def test_complemento_conserva_original_fechas_y_auditoria(self):
        antes = self.nueva.fecha_finalizacion
        self.nueva.valor_pago_editado = Decimal('40000')
        self.nueva.servicio_editado = SERVICIOS_PRINCIPALES[2]
        self.nueva.save()
        vista = self.preview()
        self.assertEqual(vista.monto, 40000)
        self.assertEqual(FacturacionContratista.objects.count(), 1)
        c = self.guardar(vista)
        self.assertEqual((c.periodo_id, c.facturacion_origen_id, c.creado_por_id), (self.periodo.pk, self.origen.pk, self.usuario.pk))
        self.assertEqual(c.motivo_complemento, 'Diferencia del período anterior')
        self.assertEqual(c.items.get().monto_facturado, 40000)
        self.assertEqual(c.items.get().servicio_facturado, SERVICIOS_PRINCIPALES[2])
        self.nueva.refresh_from_db()
        self.assertEqual(self.nueva.fecha_finalizacion, antes)
        self.origen.refresh_from_db()
        self.assertEqual(self.origen.numero_requisicion, '4830')
        self.assertEqual(self.origen.items.get().odt.numero, 1)
        self.assertEqual(self.origen.items.get().monto_facturado, 250000)
        self.assertEqual(EventoRequisicion.objects.get().facturacion_id, c.pk)
        self.assertEqual(EventoRequisicion.objects.get().usuario_nombre, 'admin')
        ODT.objects.filter(numero=2).update(valor_pago_editado=1, servicio_editado='Cambio posterior')
        self.assertEqual(c.items.get().monto_facturado, 40000)
        self.assertEqual(c.items.get().servicio_facturado, SERVICIOS_PRINCIPALES[2])

    def test_no_se_vuelve_a_facturar_en_periodo_actual_ni_por_reenvio(self):
        vista = self.preview()
        self.guardar(vista)
        actual = SeleccionFacturacion(date(2026, 11, 21), date(2026, 12, 20))
        self.assertEqual(previsualizar(self.usuario, actual).cantidad, 0)
        with self.assertRaises(FacturacionInvalida): self.guardar(vista)
        self.assertEqual(FacturacionODT.objects.count(), 2)
        with transaction.atomic(), self.assertRaises(IntegrityError):
            FacturacionODT.objects.create(facturacion=self.origen, odt=self.nueva, servicio_facturado='X', monto_facturado=1)

    def test_facturacion_normal_sigue_respetando_fecha_finalizacion(self):
        self.assertEqual(previsualizar(self.usuario, SeleccionFacturacion(self.periodo.fecha_desde, self.periodo.fecha_hasta)).cantidad, 0)
        actual = SeleccionFacturacion(date(2026, 11, 21), date(2026, 12, 20))
        vista = previsualizar(self.usuario, actual)
        confirmar(self.usuario, actual, requisiciones={'Proveedor A': 'NORMAL'}, confirmacion=vista.confirmacion)
        with self.assertRaises(FacturacionInvalida): self.preview()

    def test_seleccion_mixta_invalida_no_factura_parcialmente(self):
        for datos in [{'contratista':'Proveedor B'}, {'estado_softguard':'Pendiente'}, {'fecha_finalizacion':None}]:
            with self.subTest(datos=datos):
                otra = self.crear(3, **datos)
                with self.assertRaises(FacturacionInvalida): self.guardar(texto_odts='2,3')
                otra.delete()
        self.assertEqual(FacturacionContratista.objects.count(), 1)
        self.assertFalse(EventoRequisicion.objects.exists())

    def test_rechazadas_y_en_revision_no_son_facturables(self):
        r = Revision.objects.create(odt=self.nueva, estado='RECHAZADA')
        for estado in ['RECHAZADA', 'EN_REVISION', 'OBSERVADA']:
            r.estado=estado; r.save()
            with self.assertRaises(FacturacionInvalida): self.preview()
        r.estado='APROBADA'; r.save()
        self.assertEqual(self.preview().monto, 50000)

    def test_fechas_limite_no_admite_odt_del_periodo_original(self):
        ODT.objects.filter(pk=self.nueva.pk).update(fecha_finalizacion=timezone.make_aware(datetime(2026,11,20,23,59)))
        with self.assertRaises(FacturacionInvalida): self.preview()
        ODT.objects.filter(pk=self.nueva.pk).update(fecha_finalizacion=timezone.make_aware(datetime(2026,11,21,0,0)))
        self.assertEqual(self.preview().monto, 50000)

    def test_periodo_no_terminado_y_origen_sin_items_rechazados(self):
        with patch('revisiones.casos_uso.complementos.timezone.localdate', return_value=date(2026,11,20)):
            with self.assertRaises(FacturacionInvalida): self.preview()
        FacturacionContratista.objects.create(periodo=self.periodo, contratista='Proveedor A', numero_requisicion='VACIA')
        vacia=FacturacionContratista.objects.get(numero_requisicion='VACIA')
        with self.assertRaises(FacturacionInvalida): self.preview(origen_id=vacia.pk)
        with self.assertRaises(FacturacionInvalida): self.preview(origen_id=99999)

    def test_no_complementa_un_complemento(self):
        c=self.guardar()
        self.crear(3)
        with self.assertRaises(FacturacionInvalida): self.preview(origen_id=c.pk, texto_odts='3', requisicion='4901')

    def test_requisicion_y_motivo_obligatorios_y_limites(self):
        for datos in [{'requisicion':''}, {'requisicion':'4830'}, {'requisicion':'x'*101}, {'motivo':''}, {'motivo':'x'*2001}]:
            with self.subTest(datos=datos), self.assertRaises(FacturacionInvalida): self.preview(**datos)

    def test_no_silencia_numeros_invalidos_duplicados_o_excesivos(self):
        for texto in ['', '2,2', '2,x', '-2', '0', '2.0', '2 99999', ' '.join(map(str, range(1,102)))]:
            with self.subTest(texto=texto), self.assertRaises(FacturacionInvalida): self.preview(texto_odts=texto)
        self.assertEqual(leer_numeros('3; 2\n4'), (2,3,4))

    def test_previsualizacion_obsoleta_no_guarda(self):
        for cambio in [{'valor_pago_editado':0}, {'servicio_editado':SERVICIOS_PRINCIPALES[2]}, {'contratista':'Otro'}, {'fecha_finalizacion':None}]:
            with self.subTest(cambio=cambio):
                self.nueva.refresh_from_db()
                previo={k:getattr(self.nueva,k) for k in cambio}
                vista=self.preview()
                ODT.objects.filter(pk=self.nueva.pk).update(**cambio)
                with self.assertRaises(FacturacionInvalida): self.guardar(vista)
                ODT.objects.filter(pk=self.nueva.pk).update(**previo)
        vista=self.preview()
        Revision.objects.create(odt=self.nueva, estado='RECHAZADA')
        with self.assertRaises(FacturacionInvalida): self.guardar(vista)
        self.assertEqual(FacturacionContratista.objects.count(), 1)

    def test_firma_ata_usuario_origen_motivo_requisicion_y_seleccion(self):
        vista=self.preview()
        for cambios in [{'motivo':'Otro motivo'}, {'requisicion':'4901'}, {'texto_odts':'2,3'}]:
            with self.subTest(cambios=cambios), self.assertRaises(FacturacionInvalida): self.guardar(vista, **cambios)
        otro=User.objects.create_superuser('otro',password='test')
        with self.assertRaises(FacturacionInvalida): self.guardar(vista, usuario=otro)
        self.origen.numero_requisicion='CAMBIO';self.origen.save()
        with self.assertRaises(FacturacionInvalida): self.guardar(vista)
        self.assertFalse(EventoRequisicion.objects.exists())

    def test_firma_vencida_invalida_y_sin_previsualizacion(self):
        vista=self.preview()
        for firma in ['', 'inventada', vista.confirmacion + 'x']:
            with self.assertRaises(FacturacionInvalida):
                confirmar_complemento(self.usuario,self.origen.pk,'2','Diferencia del período anterior','4900',firma)
        with patch('django.core.signing.time.time', return_value=timezone.now().timestamp()+4000):
            with self.assertRaises(FacturacionInvalida): self.guardar(vista)

    def test_fallo_de_insertar_items_revierte_cabecera_y_auditoria(self):
        vista=self.preview()
        with patch('revisiones.casos_uso.complementos.FacturacionODT.objects.bulk_create', side_effect=IntegrityError):
            with self.assertRaises(FacturacionInvalida): self.guardar(vista)
        self.assertEqual(FacturacionContratista.objects.count(), 1)
        self.assertEqual(FacturacionODT.objects.count(), 1)
        self.assertFalse(EventoRequisicion.objects.exists())

    def test_permiso_operativo_y_coordinadores(self):
        call_command('configurar_perfiles', stdout=StringIO())
        lector=User.objects.create_user('lector')
        with self.assertRaises(PermissionDenied): self.preview(usuario=lector)
        coord=User.objects.create_user('coordinador')
        coord.groups.add(Group.objects.get(name='Supervisor'), Group.objects.get(name='Coordinador'))
        with self.assertRaises(PermissionDenied): self.preview(usuario=coord)
        jp=User.objects.create_user('jiturriaga');jp.groups.add(Group.objects.get(name='Supervisor'))
        self.assertEqual(self.preview(usuario=jp).monto,50000)
        self.client.force_login(coord)
        self.assertIn(self.client.get(self.url).status_code, [302,403])

    def test_yasna_instalacion_y_origen_mixto_no_amplian_alcance(self):
        yasna=User.objects.create_user('yramirez')
        call_command('habilitar_pagos_instalacion', usuario='yramirez', stdout=StringIO())
        with self.assertRaises(PermissionDenied): self.preview(usuario=yasna)
        self.origen.items.update(servicio_facturado=SERVICIO_INSTALACION)
        # Fuente facturada autorizada, pero la ODT actual todavía es otro servicio.
        with self.assertRaises(FacturacionInvalida): self.preview(usuario=yasna)
        ODT.objects.filter(pk=self.nueva.pk).update(servicio=SERVICIO_INSTALACION)
        self.client.force_login(yasna)
        self.assertEqual(self.client.get(self.url).status_code,200)
        self.assertEqual(self.guardar(usuario=yasna).items.count(),1)

    def test_yasna_rechaza_cruzverde_y_origen_mixto(self):
        yasna=User.objects.create_user('yramirez')
        call_command('habilitar_pagos_instalacion', usuario='yramirez', stdout=StringIO())
        self.origen.items.update(servicio_facturado=SERVICIO_INSTALACION)
        ODT.objects.filter(pk=self.nueva.pk).update(servicio=SERVICIO_INSTALACION+' CRUZVERDE')
        with self.assertRaises(FacturacionInvalida): self.preview(usuario=yasna)
        mezcla=self.crear(3)
        FacturacionODT.objects.create(facturacion=self.origen,odt=mezcla,servicio_facturado=SERVICIOS_PRINCIPALES[0],monto_facturado=1)
        with self.assertRaises(PermissionDenied): self.preview(usuario=yasna)

    def test_http_get_preview_confirmar_y_error_de_formulario(self):
        self.assertContains(self.client.get(self.url),'Agregar complemento')
        self.assertEqual(FacturacionContratista.objects.count(),1)
        datos={'odts':'2','motivo':'Diferencia del período anterior','requisicion':'4900','accion':'previsualizar'}
        r=self.client.post(self.url,datos)
        self.assertContains(r,'Confirmar y guardar complemento')
        self.assertEqual(FacturacionContratista.objects.count(),1)
        firma=r.context['vista'].confirmacion
        r=self.client.post(self.url,{**datos,'accion':'confirmar','confirmacion':firma})
        self.assertEqual(r.status_code,302)
        self.assertContains(self.client.get(r.url),'Facturación complementaria')
        r=self.client.post(self.url,{**datos,'odts':'inválido'})
        self.assertEqual(r.status_code,200)
        self.assertTrue(r.context['form'].errors)

    def test_http_csrf_y_sin_confirmacion_no_escribe(self):
        c=Client(enforce_csrf_checks=True);c.force_login(self.usuario)
        self.assertEqual(c.post(self.url,{'accion':'confirmar'}).status_code,403)
        self.client.post(self.url,{'accion':'confirmar','odts':'2','motivo':'Diferencia','requisicion':'4900'})
        self.assertEqual(FacturacionContratista.objects.count(),1)

    def test_historial_totales_referencia_y_eliminacion_protegida(self):
        c=self.guardar()
        r=self.client.get(reverse('historial_facturacion'),{'periodo':self.periodo.pk})
        self.assertContains(r, 'Complemento del registro')
        self.assertEqual(r.context['resumen_costos']['total'], 300000)
        self.assertContains(self.client.get(reverse('detalle_facturacion',args=[self.origen.pk])),'Complementos registrados')
        r=self.client.post(reverse('eliminar_periodo_facturacion',args=[self.periodo.pk]),{'motivo':'Prueba','confirmacion':'ELIMINAR'})
        self.assertEqual(r.status_code,302)
        self.assertTrue(FacturacionContratista.objects.filter(pk=c.pk).exists())
        self.assertEqual(FacturacionODT.objects.count(),2)

    def test_pdf_zip_identifica_complemento_y_conserva_importes(self):
        c=self.guardar()
        with patch('revisiones.casos_uso.exportacion_pdf.consultar_historial_odt',return_value=[]):
            r=self.client.get(reverse('exportar_aprobados_pdf'),{'periodo':self.periodo.pk,'seleccion':'1','facturacion':c.pk})
        self.assertEqual(r.status_code,200)
        with ZipFile(BytesIO(r.content)) as z:
            self.assertEqual(len(z.namelist()),1)
            pdf=z.read(z.namelist()[0])
        texto=''.join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)
        for dato in ['Facturación complementaria','4830','4900','Diferencia del período anterior','50.000']:
            self.assertIn(dato,texto)
        r=self.client.post(reverse('informe_periodos_pdf'),{'seleccion':str(self.periodo.pk)})
        texto=''.join(p.extract_text() for p in PdfReader(BytesIO(r.content)).pages)
        self.assertIn('Complemento del registro',texto)
        self.assertIn('Diferencia del período anterior',' '.join(texto.split()))

    def test_montos_cero_y_multiples_odt_se_conservan(self):
        self.crear(3,valor_pago_tecnico=1)
        ODT.objects.filter(pk=self.nueva.pk).update(valor_pago_editado=0)
        c=self.guardar(texto_odts='3,2')
        self.assertEqual(set(c.items.values_list('monto_facturado',flat=True)),{Decimal(0),Decimal(1)})

    def test_bloqueo_sqlite_muestra_error_reintentable_sin_escrituras(self):
        from django.db import OperationalError
        vista=self.preview()
        with patch('revisiones.casos_uso.complementos.FacturacionODT.objects.bulk_create',side_effect=OperationalError('database is locked')):
            with self.assertRaises(FacturacionInvalida):self.guardar(vista)
        self.assertEqual(FacturacionContratista.objects.count(),1)
        self.assertFalse(EventoRequisicion.objects.exists())

    def test_lista_complementos_no_expone_requisiciones_de_otro_servicio_a_yasna(self):
        self.guardar()
        self.origen.items.update(servicio_facturado=SERVICIO_INSTALACION)
        yasna=User.objects.create_user('yramirez')
        call_command('habilitar_pagos_instalacion',usuario='yramirez',stdout=StringIO())
        self.client.force_login(yasna)
        r=self.client.get(reverse('detalle_facturacion',args=[self.origen.pk]))
        self.assertEqual(r.status_code,200)
        self.assertNotContains(r,'4900')
        self.assertEqual(list(r.context['complementos']),[])

    def test_historial_no_ofrece_complementos_de_periodos_abiertos(self):
        with patch('django.utils.timezone.localdate',return_value=date(2026,11,20)):
            r=self.client.get(reverse('historial_facturacion'),{'periodo':self.periodo.pk})
            self.assertNotContains(r,'Agregar complemento')

    def test_odt_creada_fuera_y_finalizada_dentro_del_periodo_se_admite(self):
        creacion=timezone.make_aware(datetime(2026,12,3,10,46))
        finalizacion=timezone.make_aware(datetime(2026,11,20,10,47))
        ODT.objects.filter(pk=self.nueva.pk).update(fecha_creacion=creacion,fecha_finalizacion=finalizacion)
        vista=self.preview()
        c=self.guardar(vista)
        self.assertEqual(c.periodo_id,self.periodo.pk)
        self.assertEqual(c.items.get().odt_id,self.nueva.pk)
        self.nueva.refresh_from_db()
        self.assertEqual((self.nueva.fecha_creacion,self.nueva.fecha_finalizacion),(creacion,finalizacion))
        self.assertEqual(self.origen.items.count(),1)
        self.assertEqual(self.origen.items.get().monto_facturado,250000)
        with self.assertRaises(FacturacionInvalida):self.preview(requisicion='4901')

    def test_creacion_posterior_no_exime_finalizacion_registrada(self):
        ODT.objects.filter(pk=self.nueva.pk).update(fecha_creacion=timezone.make_aware(datetime(2026,12,3)),fecha_finalizacion=None)
        with self.assertRaises(FacturacionInvalida):self.preview()

    def test_creacion_limite_de_dia_y_firma_obsoleta(self):
        final=timezone.make_aware(datetime(2026,11,20,10))
        ODT.objects.filter(pk=self.nueva.pk).update(fecha_creacion=timezone.make_aware(datetime(2026,11,20,23,59)),fecha_finalizacion=final)
        with self.assertRaises(FacturacionInvalida):self.preview()
        ODT.objects.filter(pk=self.nueva.pk).update(fecha_creacion=timezone.make_aware(datetime(2026,11,21,0,0)))
        vista=self.preview()
        ODT.objects.filter(pk=self.nueva.pk).update(fecha_creacion=timezone.make_aware(datetime(2026,12,3)))
        with self.assertRaises(FacturacionInvalida):self.guardar(vista)
        self.assertEqual(FacturacionContratista.objects.count(),1)

    def test_http_previsualiza_creacion_real_y_finalizacion_del_periodo(self):
        ODT.objects.filter(pk=self.nueva.pk).update(fecha_creacion=timezone.make_aware(datetime(2026,12,3,10,46)),fecha_finalizacion=timezone.make_aware(datetime(2026,11,20,10,47)))
        r=self.client.post(self.url,{'accion':'previsualizar','odts':'2','motivo':'Ajuste posterior','requisicion':'4900'})
        self.assertContains(r,'03/12/2026 10:46')
        self.assertContains(r,'20/11/2026 10:47')
        self.assertContains(r,'Confirmar y guardar complemento')


from django.test import TransactionTestCase
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


class MigracionComplementosTests(TransactionTestCase):
    def test_migracion_conserva_datos_anteriores_y_no_crea_complementos(self):
        anterior=[('revisiones','0017_requisiciones_multiples')]
        nueva=[('revisiones','0018_complemento_facturacion')]
        executor=MigrationExecutor(connection)
        try:
            executor.migrate(anterior)
            apps=executor.loader.project_state(anterior).apps
            p=apps.get_model('revisiones','PeriodoFacturacion').objects.create(fecha_desde=date(2026,10,21),fecha_hasta=date(2026,11,20))
            f=apps.get_model('revisiones','FacturacionContratista').objects.create(periodo=p,contratista='Proveedor',numero_requisicion='4830')
            o=apps.get_model('revisiones','ODT').objects.create(numero=90000,valor_pago_editado=0)
            i=apps.get_model('revisiones','FacturacionODT').objects.create(facturacion=f,odt=o,servicio_facturado='HISTORICO',monto_facturado=Decimal('123456.50'))
            executor=MigrationExecutor(connection);executor.migrate(nueva)
            apps=executor.loader.project_state(nueva).apps
            f2=apps.get_model('revisiones','FacturacionContratista').objects.get(pk=f.pk)
            self.assertEqual((f2.periodo_id,f2.numero_requisicion,f2.facturacion_origen_id,f2.motivo_complemento),(p.pk,'4830',None,''))
            i2=apps.get_model('revisiones','FacturacionODT').objects.get(pk=i.pk)
            self.assertEqual((i2.odt_id,i2.facturacion_id,i2.servicio_facturado,i2.monto_facturado),(o.pk,f.pk,'HISTORICO',Decimal('123456.50')))
            self.assertEqual(apps.get_model('revisiones','ODT').objects.get(pk=o.pk).valor_pago_editado,0)
        finally:
            executor=MigrationExecutor(connection);executor.migrate(executor.loader.graph.leaf_nodes())
