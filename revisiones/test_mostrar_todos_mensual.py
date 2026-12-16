from django.test import TestCase
from django.urls import reverse
from . import test_resumen_mensual as base


class MostrarTodosMensualTests(TestCase):
    setUpTestData=classmethod(base.ResumenMensualTests.setUpTestData.__func__)
    crear=base.ResumenMensualTests.crear

    def test_tres_modos_y_default_todos_con_importes_cantidades_y_total(self):
        self.crear(1,monto=12345,servicio='MANTENIMIENTO PREVENTIVO')
        self.crear(2,monto=0,servicio='MANTENIMIENTO PREVENTIVO')
        self.client.force_login(self.admin)
        for medida in ('todos','monto','cantidad',None):
            with self.subTest(medida=medida):
                filtros={'anio':2026}
                if medida:filtros['medida']=medida
                r=self.client.get(reverse('resumen_mensual'),filtros)
                self.assertEqual(r.status_code,200)
                self.assertContains(r,'value="todos"')
                self.assertEqual(r.context['medida'],medida or 'todos')
                d=r.context['reporte']
                self.assertEqual(d['cantidad_facturada'],2)
                self.assertEqual(d['monto_facturado'],12345)
                self.assertContains(r,'style="max-height:none"',count=1)
                if medida in ('todos',None):
                    self.assertContains(r,'$ 12.345</div>')
                    self.assertContains(r,'2 ODT</small>')
                    self.assertContains(r,'value="todos" selected')
                else:
                    self.assertNotContains(r,'class="mensual-cantidad"')
                    if medida=='monto':self.assertContains(r,'$ 12.345</div>')
                    else:self.assertEqual(d['contratistas']['total'],2)
