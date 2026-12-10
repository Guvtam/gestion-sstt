"""Consulta del catálogo y guardado autorizado conservando filtros y ubicación."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Q, Value
from django.db.models.functions import Coalesce, Trim
from django.shortcuts import redirect, render
from django.http import Http404, QueryDict
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from ..acceso_cuentas import puede_consultar_cuentas, puede_editar_cuentas
from django.views.decorators.http import require_POST, require_safe
from ..casos_uso.cuentas import actualizar_cuenta
from ..dominio.administracion_cuentas import CuentaInvalida, CuentaNoEncontrada
from ..models import CatalogoCuenta


@login_required
@require_safe
def administrar_cuentas(request):
    if not puede_consultar_cuentas(request.user):
        raise PermissionDenied("No tienes permiso para consultar cuentas.")

    busqueda = request.GET.get("q", "").strip()
    tipo = request.GET.get("tipo", "").strip()
    pendientes = request.GET.get("pendientes", "").strip()
    estado_ceco = request.GET.get("estado_ceco", "").strip()
    if estado_ceco not in ("sin", "con", "revisar"):
        estado_ceco = ""

    catalogo = CatalogoCuenta.objects.annotate(ceco_limpio=Trim(Coalesce("ceco", Value(""))))
    cuentas = catalogo.all()
    sin_ceco = Q(ceco_limpio="")
    por_revisar = sin_ceco | Q(requiere_revision_ceco=True)

    if busqueda:
        cuentas = cuentas.filter(
            Q(codigo_cuenta__icontains=busqueda)
            | Q(nombre_cuenta__icontains=busqueda)
            | Q(ceco__icontains=busqueda)
        )

    if tipo in ("B2B", "B2C", "SIN_CLASIFICAR"):
        cuentas = cuentas.filter(tipo_cliente=tipo)

    if estado_ceco == "sin":
        cuentas = cuentas.filter(sin_ceco)
    elif estado_ceco == "con":
        cuentas = cuentas.exclude(sin_ceco)
    elif estado_ceco == "revisar":
        cuentas = cuentas.filter(por_revisar)

    if pendientes == "1":
        cuentas = cuentas.filter(
            Q(tipo_cliente="SIN_CLASIFICAR")
            | por_revisar
        )

    total_cuentas = CatalogoCuenta.objects.count()

    sin_clasificar = CatalogoCuenta.objects.filter(
        tipo_cliente="SIN_CLASIFICAR"
    ).count()

    revisar_ceco = catalogo.filter(por_revisar).count()

    pagina = Paginator(
        cuentas.order_by("codigo_cuenta"),
        50
    ).get_page(request.GET.get("page"))

    parametros = request.GET.copy()
    parametros.pop("page", None)

    return render(
        request,
        "revisiones/administrar_cuentas.html",
        {
            "pagina": pagina,
            "puede_editar": puede_editar_cuentas(request.user),
            "retorno_query": _parametros_retorno(request.GET),
            "cuentas": pagina.object_list,
            "busqueda": busqueda,
            "tipo": tipo,
            "pendientes": pendientes,
            "estado_ceco": estado_ceco,
            "total_cuentas": total_cuentas,
            "sin_clasificar": sin_clasificar,
            "revisar_ceco": revisar_ceco,
            "querystring": parametros.urlencode(),
        },
    )



@login_required
@permission_required("revisiones.administrar_cuentas_sstt", raise_exception=True)
@require_POST
def guardar_cuenta(request, cuenta_id):

    try:
        resultado = actualizar_cuenta(
            request.user, cuenta_id=cuenta_id,
            tipo=request.POST.get("tipo_cliente", ""),
            ceco=request.POST.get("ceco", ""),
            observaciones=request.POST.get("observaciones", ""),
        )
    except CuentaInvalida as error:
        messages.error(request, str(error))
        return redirect(_volver(request, cuenta_id))
    except CuentaNoEncontrada:
        raise Http404("Cuenta no encontrada.") from None
    messages.success(
        request,
        f"Cuenta {resultado.codigo} actualizada. {resultado.odts_actualizadas} ODT sincronizadas.",
    )
    return redirect(_volver(request, cuenta_id))


def _parametros_retorno(datos):
    # Reconstruir únicamente filtros propios. Nunca aceptar una URL de retorno.
    parametros = QueryDict(mutable=True)
    for campo in ("q", "tipo", "pendientes", "estado_ceco", "page"):
        if campo in datos:
            valor = datos.get(campo, "")
            if campo == "page" and (not valor.isascii() or not valor.isdigit() or len(valor) > 8 or int(valor) < 1):
                continue
            parametros[campo] = valor
    return parametros.urlencode()


def _volver(request, cuenta_id):
    query = _parametros_retorno(QueryDict(request.POST.get("retorno_query", "")))
    return reverse("administrar_cuentas") + ("?" + query if query else "") + f"#cuenta-{cuenta_id}"
