"""Página de consulta mensual con históricos financieros inmutables."""
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET
from ..acceso_reportabilidad import puede_ver_resumen_mensual
from ..consultas.clientes_resumen_mensual import CLIENTES_RESUMEN
from ..consultas.resumen_mensual import anios_disponibles, consultar_resumen


@login_required
@require_GET
def resumen_mensual(request):
    if not puede_ver_resumen_mensual(request.user):
        raise PermissionDenied("No tienes permiso para consultar el resumen mensual global.")
    errores = []
    try:
        anio = int(request.GET.get("anio", timezone.localdate().year))
        if not 2000 <= anio <= 2100:
            raise ValueError
    except (ValueError, TypeError):
        anio = timezone.localdate().year
        errores.append("Selecciona un año entre 2000 y 2100.")
    vision = request.GET.get("vision", "periodo")
    medida = request.GET.get("medida", "todos")
    if vision not in ("periodo", "calendario"):
        errores.append("Selecciona una visión válida.")
        vision = "periodo"
    if medida not in ("todos", "monto", "cantidad"):
        errores.append("Selecciona Todos, Montos o Cantidades.")
        medida = "monto"
    cliente = request.GET.get("cliente", "").strip()
    if cliente not in dict(CLIENTES_RESUMEN):
        errores.append("Selecciona un cliente o segmento válido.")
    servicio = request.GET.get("servicio", "").strip()
    servicios = (request.GET.getlist("servicios") if "servicios_filtrados" in request.GET or "servicios" in request.GET else None)
    datos = consultar_resumen(anio, vision=vision, medida=medida, servicio=servicio, cliente=cliente, servicios=servicios, predeterminados=True) if not errores else None
    seleccionados = datos["servicios_seleccionados"] if datos is not None else []
    if datos is not None and set(seleccionados) - dict(datos["opciones_servicio"]).keys():
        errores.append("Algún servicio seleccionado no tiene registros en este año, cliente y visión.")
    return render(request, "revisiones/resumen_mensual.html", {
        "reporte": datos, "errores": errores, "anio": anio,
        "anios": sorted(set(anios_disponibles()) | {anio}, reverse=True),
        "vision": vision, "medida": medida, "servicio": servicio,
        "cliente": cliente, "clientes": CLIENTES_RESUMEN,
        "servicios_seleccionados": seleccionados,
    })
