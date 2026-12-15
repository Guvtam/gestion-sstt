"""Opciones de navegación y destinos de regreso internos; no concede permisos."""
from urllib.parse import urlencode, urlsplit

from django.urls import Resolver404, resolve, reverse
from django.utils.http import url_has_allowed_host_and_scheme

from .acceso_instalacion import pagos_instalacion
from .acceso_coordinadores import es_coordinador_sstt
from .acceso_reportabilidad import puede_ver_resumen_mensual
from .acceso_cuentas import puede_consultar_cuentas, puede_editar_cuentas


def agrupar_opciones(opciones):
    por_nombre = {opcion["nombre"]: opcion for opcion in opciones}
    secciones = []
    for nombre, titulo, destinos in (
        ("bandeja", "", ("bandeja",)),
        ("pagos_instalacion", "", ("pagos_instalacion",)),
        ("bandeja_creacion", "", ("bandeja_creacion",)),
        ("odt_modificadas", "", ("odt_modificadas",)),
        ("visitas", "Visitas", ("calendario_servicios", "mantenimientos_preventivos")),
        ("analisis", "Análisis", ("analisis_odt", "estadisticas_correcciones", "resumen_mensual", "sla_coordinadores")),
        ("historial_facturacion", "", ("historial_facturacion",)),
        ("administracion", "Administración", ("contratistas:listado", "administrar_cuentas")),
    ):
        enlaces = [por_nombre[destino] for destino in destinos if destino in por_nombre]
        if not enlaces:
            continue
        # Los accesos de un solo destino permanecen directos para perfiles limitados.
        secciones.append({"nombre": nombre, "texto": titulo, "enlaces": enlaces,
                          "desplegable": len(enlaces) > 1,
                          "activa": any(enlace["activa"] for enlace in enlaces)})
    return secciones


def datos_menu(request, contexto):
    usuario = request.user
    if not usuario.is_authenticated:
        return {}
    bandeja = usuario.has_perm("revisiones.ver_bandeja_sstt")
    coordinador = contexto.get("es_coordinador")
    if coordinador is None or pagos_instalacion(usuario):
        coordinador = es_coordinador_sstt(usuario)
    opciones = []

    def agregar(nombre, texto, permitido, activos=()):
        if permitido:
            opciones.append({"nombre": nombre, "texto": texto, "url": reverse(nombre),
                             "activos": (nombre, *activos)})

    agregar("bandeja", "Gestión de pagos", bandeja, ("detalle",))
    agregar("pagos_instalacion", "Pagos nueva instalación", pagos_instalacion(usuario))
    agregar("calendario_servicios", "Calendario de visitas", bandeja or usuario.has_perm("revisiones.ver_calendario_sstt"), ("detalle_calendario",))
    agregar("sla_coordinadores", "Cumplimiento SLA", puede_ver_resumen_mensual(usuario))
    agregar("resumen_mensual", "Resumen mensual", puede_ver_resumen_mensual(usuario))
    agregar("analisis_odt", "Análisis de ODT", bandeja and not coordinador and usuario.has_perm("revisiones.revisar_pago_sstt"))
    agregar("bandeja_creacion", "ODT por creación", bandeja and not coordinador)
    agregar("odt_modificadas", "Seguimiento de cambios", bandeja and not coordinador)
    agregar("mantenimientos_preventivos", "Mantenimientos preventivos", bandeja and not coordinador)
    agregar("estadisticas_correcciones", "Análisis por coordinador", bandeja and not coordinador)
    agregar("historial_facturacion", "Facturación", (not coordinador or pagos_instalacion(usuario)) and usuario.has_perm("revisiones.exportar_pagos_sstt"),
            ("facturacion_previsualizar", "facturacion_complementaria", "detalle_facturacion", "historial_requisiciones"))
    agregar("contratistas:listado", "Administrar contratistas" if usuario.has_perm("contratistas.gestionar_contratistas_sstt") else "Consultar contratistas", True,
            ("contratistas:detalle", "contratistas:nuevo", "contratistas:editar", "contratistas:equivalencias", "contratistas:vinculacion_softguard"))
    agregar("administrar_cuentas", "Administrar cuentas SSTT" if puede_editar_cuentas(usuario) else "Consultar cuentas y CECO", puede_consultar_cuentas(usuario))
    actual = getattr(getattr(request, "resolver_match", None), "view_name", "")
    permitidas = {nombre for opcion in opciones for nombre in opcion["activos"]}
    for opcion in opciones:
        opcion["activa"] = actual in opcion["activos"]
    inicio = reverse("bandeja" if bandeja else "calendario_servicios")
    volver = inicio
    if actual.startswith("contratistas:") and actual != "contratistas:listado":
        volver = reverse("contratistas:listado")
    elif actual in ("detalle_facturacion", "historial_requisiciones"):
        factura = contexto.get("facturacion") or contexto.get("factura")
        volver = reverse("historial_facturacion")
        if factura:
            volver += "?" + urlencode({"periodo": factura.periodo_id})
    # Un enlace directo tiene un regreso predecible; una visita desde otra
    # pantalla conserva su querystring sin aceptar destinos externos o acciones.
    referente = getattr(request, "META", {}).get("HTTP_REFERER", "")
    if referente and url_has_allowed_host_and_scheme(referente, {request.get_host()}, require_https=request.is_secure()):
        partes = urlsplit(referente)
        try:
            anterior = resolve(partes.path).view_name
        except Resolver404:
            anterior = None
        if anterior in permitidas and partes.path != request.path:
            volver = partes.path + ("?" + partes.query if partes.query else "")
    if actual == "detalle_calendario":
        volver = contexto.get("volver_calendario", reverse("calendario_servicios"))
    return {"opciones": opciones, "secciones": agrupar_opciones(opciones), "volver": volver,
            "en_inicio": getattr(request, "path", "") == inicio and volver == inicio,
            "usuario_id": usuario.pk}
