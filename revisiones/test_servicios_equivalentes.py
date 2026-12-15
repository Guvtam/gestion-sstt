from datetime import date, datetime
from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from .models import ODT
from .dominio.servicios import normalizar_servicio
from .dominio.facturacion import SeleccionFacturacion
from .consultas.catalogos_bandeja import servicios_disponibles, filtrar_opciones_ajax
from .consultas.filtros_bandeja import filtrar_disponibles, filtrar_tabla
from .consultas.servicios import filtrar_servicios_equivalentes
from .consultas.facturacion import odts_facturables
from .consultas.exportacion_pdf import odts_aprobadas

CRUZ='MANTENIMIENTO NUEVA INSTALACION CRUZVERDE'
NORMAL='MANTENIMIENTO NUEVA INSTALACION'


class ServiciosEquivalentesTests(TestCase):
    def setUp(self):
        self.fecha=timezone.make_aware(datetime(2026,11,5,12))
        for numero,servicio,editado in (
            (1,CRUZ,None),(2,'  mantenimiento  nueva instalación\tcruzverde  ',None),
            (3,'MANTENIMIENTO NUEVA INSTALACIÓN CRUZVERDE',None),
            (4,NORMAL,None),(5,'MANTENIMIENTO NUEVA INSTALACIÓN',None),
            (6,CRUZ,NORMAL),(7,NORMAL,'mantenimiento nueva instalación cruzverde'),
            (8,CRUZ,''),
        ):
            ODT.objects.create(numero=numero,servicio=servicio,servicio_editado=editado,
                contratista='Proveedor',tecnico='Proveedor',estado_softguard='Finalizado',valor_pago_tecnico=100,
                fecha_creacion=self.fecha,fecha_finalizacion=self.fecha)
        self.filtros={'estado':'Finalizado','fecha_desde':'2026-10-21','fecha_hasta':'2026-11-20','revision':'','q':''}

    def numeros(self,qs):return set(qs.values_list('numero',flat=True))

    def test_catalogo_unico_por_tildes_espacios_y_caso_sin_unir_instalaciones(self):
        with self.assertNumQueries(2):opciones=servicios_disponibles()
        claves=[normalizar_servicio(s) for s in opciones]
        self.assertEqual(len(claves),len(set(claves)))
        self.assertEqual(claves.count(CRUZ),1)
        self.assertEqual(claves.count(NORMAL),1)
        self.assertIn(CRUZ,opciones)
        self.assertIn(NORMAL,opciones)

    def test_elige_variantes_originales_y_editadas_y_respeta_edicion_vacia(self):
        self.assertEqual(self.numeros(filtrar_servicios_equivalentes(ODT.objects.all(),[CRUZ])),{1,2,3,7})
        self.assertEqual(self.numeros(filtrar_servicios_equivalentes(ODT.objects.all(),[NORMAL])),{4,5,6})
        self.assertEqual(self.numeros(filtrar_servicios_equivalentes(ODT.objects.all(),[CRUZ,NORMAL])),{1,2,3,4,5,6,7})
        self.assertFalse(filtrar_servicios_equivalentes(ODT.objects.filter(numero=4),[CRUZ]).exists())

    def test_compatibilidad_enlace_antiguo_con_tildes(self):
        self.assertEqual(self.numeros(filtrar_servicios_equivalentes(ODT.objects.all(),['MANTENIMIENTO NUEVA INSTALACIÓN CRUZVERDE'])),{1,2,3,7})

    def test_bandeja_contratistas_ajax_facturacion_y_pdf_tienen_mismo_alcance(self):
        base=ODT.objects.all();esperados={1,2,3,7}
        self.assertEqual(self.numeros(filtrar_disponibles(base,filtros=self.filtros,servicios_seleccionados=[CRUZ],campo_fecha='fecha_finalizacion')),esperados)
        self.assertEqual(self.numeros(filtrar_tabla(base,filtros=self.filtros,servicios_seleccionados=[CRUZ],
            contratistas_seleccionados=['Proveedor'],campo_fecha='fecha_finalizacion',por_creacion=False,
            numero_exacto=None,avisar_fecha=lambda _:None)),esperados)
        self.assertEqual(self.numeros(filtrar_opciones_ajax(base,campo_fecha='fecha_finalizacion',servicios=[CRUZ])),esperados)
        seleccion=SeleccionFacturacion(date(2026,10,21),date(2026,11,20),servicios=(CRUZ,))
        self.assertEqual(self.numeros(odts_facturables(seleccion)),esperados)
        self.assertEqual({o.numero for o in odts_aprobadas('Proveedor',seleccion.desde,seleccion.hasta,servicios=[CRUZ])},esperados)

    def test_caracteres_especiales_no_se_interpretan_como_regex(self):
        ODT.objects.filter(numero=1).update(servicio='SERVICIO [EXTRA] (1)')
        self.assertEqual(self.numeros(filtrar_servicios_equivalentes(ODT.objects.all(),['SERVICIO [EXTRA] (1)'])),{1})
        self.assertFalse(filtrar_servicios_equivalentes(ODT.objects.all(),['.*']).exists())

    def test_bandeja_marca_opcion_unica_aunque_url_contenga_variante(self):
        u=User.objects.create_superuser('admin',password='prueba');self.client.force_login(u)
        with patch('revisiones.vistas.bandeja.coordinadores_para_mostrar',side_effect=lambda r,ns:{n:{'nombre':'Responsable','identificado':True} for n in ns}):
            r=self.client.get(reverse('bandeja'),{'fecha_desde':'2026-10-21','fecha_hasta':'2026-11-20',
                'servicios':['MANTENIMIENTO NUEVA INSTALACIÓN CRUZVERDE'],'contratistas_filtrados':'1','contratista':'Proveedor'})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.context['servicios_seleccionados'],[CRUZ])
        self.assertEqual({o.numero for o in r.context['registros']},{1,2,3,7})
        self.assertEqual([normalizar_servicio(s) for s in r.context['servicios']].count(CRUZ),1)
