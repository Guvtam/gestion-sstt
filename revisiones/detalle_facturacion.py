
from django.contrib.auth.decorators import (
    login_required,
    permission_required,
)
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from .facturacion_models import (
    FacturacionContratista,
    FacturacionODT,
)
from .acceso_instalacion import limitar_pagos, pagos_instalacion
from .cuentas_utils import normalizar_codigo_cuenta, cargar_catalogo_cuentas, tipo_cliente_cuenta


@login_required
@permission_required(
    "revisiones.exportar_pagos_sstt",
    raise_exception=True,
)
@require_GET
def detalle_facturacion(request, facturacion_id):

    facturacion = get_object_or_404(
        FacturacionContratista.objects.select_related("periodo", "facturacion_origen", "creado_por"),
        pk=facturacion_id,
    )

    items = list(
        limitar_pagos(request.user, FacturacionODT.objects.filter(facturacion=facturacion), historico=True)
        .select_related("odt")
        .order_by("odt__numero")
    )

    if not items and pagos_instalacion(request.user):
        from django.http import Http404
        raise Http404("Facturación no encontrada.")

    catalogo = cargar_catalogo_cuentas(item.odt.cuenta_completa for item in items)

    # Asignar a cada ODT su clasificación real.
    for item in items:
        codigo = normalizar_codigo_cuenta(
            item.odt.cuenta_completa
        )

        cuenta = catalogo.get(codigo)

        item.odt.tipo_cliente_catalogo = tipo_cliente_cuenta(item.odt.cuenta_completa, catalogo)

        item.odt.ceco_catalogo = (
            (cuenta.ceco or "").strip() if cuenta else ""
        )

    from .consultas.resumen_facturacion import resumir_items
    resumen = resumir_items(items, catalogo=catalogo)
    con_cobro = resumen["categorias"]["correctiva_con_cobro"]
    sin_cobro = resumen["categorias"]["correctiva_sin_cobro"]
    renovacion = resumen["categorias"]["renovacion"]
    preventivo = resumen["categorias"]["preventivo"]

    from .acceso_instalacion import exigir_factura_completa
    from django.core.exceptions import PermissionDenied
    from django.utils import timezone
    puede_complementar = (not facturacion.facturacion_origen_id and bool(items)
                          and facturacion.periodo.fecha_hasta < timezone.localdate())
    try:
        exigir_factura_completa(request.user, facturacion)
    except PermissionDenied:
        puede_complementar = False
    complementos = facturacion.complementos.order_by("creado_en", "pk")
    if pagos_instalacion(request.user):
        complementos = complementos.filter(items__in=limitar_pagos(
            request.user, FacturacionODT.objects.all(), historico=True)).distinct()
    return render(
        request,
        "revisiones/detalle_facturacion.html",
        {
            "facturacion": facturacion,
            "puede_complementar": puede_complementar,
            "complementos": complementos,
            "items": items,
            "cantidad": len(items),
            "monto_total": resumen["total"],
            "cantidad_con_cobro": con_cobro["cantidad"],
            "monto_con_cobro": con_cobro["monto"],
            "cantidad_sin_cobro": sin_cobro["cantidad"],
            "monto_sin_cobro": sin_cobro["monto"],
            "cantidad_renovacion": renovacion["cantidad"],
            "monto_renovacion": renovacion["monto"],
            "cantidad_preventivo": preventivo["cantidad"],
            "monto_preventivo": preventivo["monto"],
            "acuerdo_comercial": resumen["categorias"]["acuerdo_comercial"],
            "presupuesto": resumen["categorias"]["presupuesto"],
            "nueva_instalacion_cruzverde": resumen["categorias"]["nueva_instalacion_cruzverde"],
        },
    )
