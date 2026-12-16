"""Resumen de históricos facturados e internos finalizados, sin SQL externo."""
from datetime import date, datetime, time
from decimal import Decimal
from django.db.models import Case, Count, F, IntegerField, Q, Sum, Value, When
from django.db.models.functions import Coalesce, NullIf, Trim
from django.utils import timezone
from ..dominio.resumen_mensual import MESES, clave_servicio, es_tecnico_interno, matriz_mensual
from ..facturacion_models import FacturacionODT
from ..dominio.servicios import SERVICIOS_PRINCIPALES
from ..models import ODT
from .clientes_resumen_mensual import filtrar_cliente, coincide_servicio_cliente

SIN_SERVICIO = "__SIN_SERVICIO__"


def limites_mes(anio, mes, periodo=False):
    inicio = date(anio, mes, 1)
    siguiente = date(anio + (mes == 12), mes % 12 + 1, 1)
    if periodo:
        anterior = date(anio - (mes == 1), (mes - 2) % 12 + 1, 21)
        return anterior, inicio.replace(day=21)
    return inicio, siguiente


def _agrupar(qs, *, campo_fecha, anio, periodo, fecha_simple, nombre, servicio, monto):
    limites = [limites_mes(anio, m, periodo) for m in range(1, 13)]
    if not fecha_simple:
        limites = [(timezone.make_aware(datetime.combine(a, time.min)),
                    timezone.make_aware(datetime.combine(b, time.min))) for a, b in limites]
    desde, hasta = limites[0][0], limites[-1][1]
    condiciones = [When(**{campo_fecha + "__gte": a, campo_fecha + "__lt": b}, then=Value(m))
                   for m, (a, b) in enumerate(limites, 1)]
    return list(qs.filter(**{campo_fecha + "__gte": desde, campo_fecha + "__lt": hasta})
        .order_by().annotate(mes=Case(*condiciones, output_field=IntegerField()),
                            nombre_reporte=nombre, servicio_reporte=servicio)
        .values("mes", "nombre_reporte", "servicio_reporte")
        .annotate(cantidad=Count("pk"), monto=Sum(monto)))


def anios_disponibles():
    # Años locales; un registro sin finalización sigue visible en período facturado.
    valores = {timezone.localdate().year}
    valores.update(ODT.objects.filter(fecha_finalizacion__isnull=False)
                   .datetimes("fecha_finalizacion", "year"))
    # datetimes() produce fechas truncadas, sin cargar las ODT.
    valores = {v.year if hasattr(v, "year") else v for v in valores}
    valores.update(FacturacionODT.objects.values_list("facturacion__periodo__fecha_hasta__year", flat=True).distinct())
    return sorted((v for v in valores if v is not None), reverse=True)


def consultar_resumen(anio, *, vision="periodo", medida="cantidad", servicio="", cliente="", servicios=None, predeterminados=False):
    medida = "monto" if medida == "todos" else medida
    base_historial = filtrar_cliente(FacturacionODT.objects.all(), cliente, historico=True)
    historial = _agrupar(base_historial,
        campo_fecha="facturacion__periodo__fecha_hasta" if vision == "periodo" else "odt__fecha_finalizacion",
        anio=anio, periodo=False, fecha_simple=vision == "periodo",
        nombre=Coalesce(NullIf(Trim(F("facturacion__contratista")), Value("")), Value("Sin contratista")),
        servicio=F("servicio_facturado"), monto=F("monto_facturado"))
    nombre_interno = Coalesce(NullIf(Trim(F("contratista")), Value("")), Trim(F("tecnico")))
    candidatos = ODT.objects.filter(estado_softguard__iexact="Finalizado").filter(
        Q(contratista__icontains="INTERNO") | Q(tecnico__icontains="INTERNO"))
    candidatos = filtrar_cliente(candidatos, cliente)
    internos = _agrupar(candidatos, campo_fecha="fecha_finalizacion", anio=anio,
        periodo=vision == "periodo", fecha_simple=False, nombre=nombre_interno,
        servicio=Coalesce("servicio_editado", "servicio"), monto=Value(Decimal(0)))
    internos = [r for r in internos if es_tecnico_interno(r["nombre_reporte"])]
    historial = [r for r in historial if coincide_servicio_cliente(r["servicio_reporte"], cliente)]
    internos = [r for r in internos if coincide_servicio_cliente(r["servicio_reporte"], cliente)]
    # Un interno facturado se cuenta una vez en la matriz de servicios; su actividad
    # operativa se muestra además en la tabla separada de internos.
    opciones = {}
    for r in historial + internos:
        clave = clave_servicio(r["servicio_reporte"]) or SIN_SERVICIO
        opciones.setdefault(clave, " ".join(str(r["servicio_reporte"] or "").split()) or "Sin servicio")
    valores = servicios if servicios is not None else ([servicio] if servicio else None)
    if valores is None and predeterminados:
        principales = {clave_servicio(s) for s in SERVICIOS_PRINCIPALES}
        valores = [s for s in opciones if s in principales]
    seleccion = (None if valores is None else {
        clave_servicio(valor) if valor != SIN_SERVICIO else valor for valor in valores
    })
    if seleccion is not None:
        historial = [r for r in historial if (clave_servicio(r["servicio_reporte"]) or SIN_SERVICIO) in seleccion]
        internos = [r for r in internos if (clave_servicio(r["servicio_reporte"]) or SIN_SERVICIO) in seleccion]
    facturadas_internas = [r for r in historial if es_tecnico_interno(r["nombre_reporte"])]
    externos = [r for r in historial if not es_tecnico_interno(r["nombre_reporte"])]
    def registros(filas, por_servicio=False):
        return [dict(r, nombre=opciones[clave_servicio(r["servicio_reporte"]) or SIN_SERVICIO]
                     if por_servicio else r["nombre_reporte"]) for r in filas]
    servicios = matriz_mensual(registros(historial, True), medida=medida)
    contratistas = matriz_mensual(registros(externos), medida=medida)
    actividad_interna = matriz_mensual(registros(internos), medida="cantidad")
    internos_facturados = matriz_mensual(registros(facturadas_internas), medida=medida)
    omitidas_calendario = 0
    if vision == "calendario":
        sin_fecha = base_historial.filter(odt__fecha_finalizacion__isnull=True,
            facturacion__periodo__fecha_hasta__year=anio).order_by().values("servicio_facturado").annotate(cantidad=Count("pk"))
        omitidas_calendario = sum(r["cantidad"] for r in sin_fecha
            if coincide_servicio_cliente(r["servicio_facturado"], cliente)
            and (seleccion is None or (clave_servicio(r["servicio_facturado"]) or SIN_SERVICIO) in seleccion))
    return dict(servicios=servicios, contratistas=contratistas, internos=actividad_interna,
        internos_facturados=internos_facturados,
        opciones_servicio=sorted(opciones.items(), key=lambda x: x[1].casefold()),
        servicios_seleccionados=sorted(opciones if seleccion is None else seleccion),
        cantidad_facturada=sum(r["cantidad"] for r in historial), monto_facturado=sum((r["monto"] or 0 for r in historial), Decimal(0)),
        sin_finalizacion=omitidas_calendario,
        columnas=[{"nombre": nombre, "desde": limites_mes(anio, mes, vision == "periodo")[0],
                   "hasta_exclusivo": limites_mes(anio, mes, vision == "periodo")[1]}
                  for mes, nombre in enumerate(MESES, 1)])
