"""SLA real y ajustado por coordinador y clasificación de cuenta."""
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET
from ..acceso_reportabilidad import puede_ver_resumen_mensual
from ..acceso_coordinadores import coordinadores_en_peticion
from ..coordinadores_softguard import CoordinadoresNoDisponibles
from ..consultas.catalogos_bandeja import servicios_disponibles
from ..consultas.carga_coordinadores import filtrar_periodo_finalizacion
from ..consultas.servicios import filtrar_servicios_equivalentes
from ..consultas.sla_coordinadores import consultar_sla
from ..dominio.catalogo_servicios import seleccion_visible
from ..dominio.servicios import SERVICIOS_PRINCIPALES
from ..models import ODT
from ..presentacion.graficos_sla import graficos_reporte


@login_required
@require_GET
def sla_coordinadores(request):
    if not puede_ver_resumen_mensual(request.user):
        raise PermissionDenied('No tienes permiso para consultar el SLA global.')
    hoy = timezone.localdate()
    parametros = request.GET.copy()
    parametros['carga_desde'] = request.GET.get('desde',hoy.replace(day=1).isoformat())
    parametros['carga_hasta'] = request.GET.get('hasta',hoy.isoformat())
    registros,periodo = filtrar_periodo_finalizacion(ODT.objects.filter(estado_softguard__iexact='Finalizado'),parametros,hoy=hoy)
    errores = list(periodo['errores'])
    if not periodo['desde'] or not periodo['hasta']:
        errores.append('Indica fecha desde y hasta para consultar el SLA.')
    tipo = request.GET.get('tipo_cliente','')
    justificacion = request.GET.get('justificacion','')
    coordinador = request.GET.get('coordinador','').strip()
    if tipo not in ('','B2B','B2C','SIN_CLASIFICAR'):
        errores.append('Selecciona un tipo de cliente válido.')
    if justificacion not in ('','con','sin'):
        errores.append('Selecciona un filtro de justificación válido.')
    opciones_servicio = servicios_disponibles() + ["__SIN_SERVICIO__"]
    seleccion = (request.GET.getlist('servicios') if 'servicios_filtrados' in request.GET or 'servicios' in request.GET else SERVICIOS_PRINCIPALES)
    seleccionados = seleccion_visible(opciones_servicio,seleccion)
    if seleccion:
        registros = filtrar_servicios_equivalentes(registros,["" if s == "__SIN_SERVICIO__" else s for s in seleccion])
    else:
        registros = registros.none()
    reporte = None
    estado = 200
    if not errores:
        try:
            reporte = consultar_sla(registros,lambda numeros:coordinadores_en_peticion(request,numeros),
                coordinador=coordinador,tipo_cliente=tipo,justificacion=justificacion)
        except CoordinadoresNoDisponibles:
            errores.append('No se pudo verificar el coordinador de todas las ODT. Los resultados no están disponibles; intenta nuevamente.')
            estado = 503
    if reporte is not None:
        reporte["graficos"] = graficos_reporte(reporte)
    pagina = Paginator(reporte['detalle'] if reporte else [],50).get_page(request.GET.get('page'))
    consulta = request.GET.copy()
    consulta.pop('page',None)
    consulta['desde'] = periodo['desde']
    consulta['hasta'] = periodo['hasta']
    return render(request,'revisiones/sla_coordinadores.html',dict(
        reporte=reporte,pagina=pagina,errores=errores,desde=periodo['desde'],hasta=periodo['hasta'],
        coordinador=coordinador,tipo_cliente=tipo,justificacion=justificacion,
        opciones_servicio=opciones_servicio,servicios_seleccionados=seleccionados,querystring=consulta.urlencode()),status=estado)
