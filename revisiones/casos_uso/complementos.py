"""Complementos explícitos a una facturación anterior; nunca cambian fechas de ODT."""
from dataclasses import dataclass
import re

from django.conf import settings
from django.core import signing
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q
from django.utils import timezone

from .autorizacion import exigir_permiso_operativo
from .facturacion import CAMPOS, PERMISO, _huella_y_resumen, _monto, _registrar_requisicion, _validar_requisicion_disponible
from ..acceso_instalacion import exigir_factura_completa, limitar_pagos
from ..consultas.pagos import condicion_aprobada
from ..dominio.facturacion import FacturacionInvalida, validar_periodo
from ..dominio.servicios import servicio_efectivo
from ..facturacion_models import FacturacionContratista, FacturacionODT, PeriodoFacturacion
from ..models import ODT

SALT = "sstt.complemento-facturacion.v2"


def leer_numeros(valor):
    texto = str(valor or "").strip()
    partes = re.split(r"[\s,;]+", texto) if texto else []
    if not 1 <= len(partes) <= 100 or any(not re.fullmatch(r"[0-9]{1,10}", p) or int(p) < 1 for p in partes):
        raise FacturacionInvalida("Indica entre 1 y 100 números de ODT, separados por espacios, comas o saltos de línea.")
    numeros = tuple(sorted({int(p) for p in partes}))
    if len(numeros) != len(partes):
        raise FacturacionInvalida("Hay números de ODT repetidos en la selección.")
    return numeros


def obtener_origen(usuario, identificador, *, bloquear=False):
    exigir_permiso_operativo(usuario, PERMISO)
    consulta = FacturacionContratista.objects.select_related("periodo")
    if bloquear:
        consulta = consulta.select_for_update(of=("self",))
    try:
        origen = consulta.get(pk=identificador)
    except (FacturacionContratista.DoesNotExist, ValueError, TypeError):
        raise FacturacionInvalida("La facturación de origen no existe.") from None
    exigir_factura_completa(usuario, origen)
    validar_periodo(origen.periodo.fecha_desde, origen.periodo.fecha_hasta)
    if origen.facturacion_origen_id or not origen.items.exists():
        raise FacturacionInvalida("Selecciona una facturación original con ODT; no un complemento.")
    if origen.periodo.fecha_hasta >= timezone.localdate():
        raise FacturacionInvalida("Solo se puede complementar un período anterior ya terminado.")
    return origen


@dataclass(frozen=True)
class VistaComplemento:
    origen: object
    odts: list
    monto: object
    confirmacion: str


def _revisar(usuario, origen_id, texto_odts, motivo, requisicion, *, bloquear=False):
    origen = obtener_origen(usuario, origen_id, bloquear=bloquear)
    numeros = leer_numeros(texto_odts)
    motivo, requisicion = str(motivo or "").strip(), str(requisicion or "").strip()
    if not motivo or len(motivo) > 2000:
        raise FacturacionInvalida("El motivo es obligatorio y debe tener hasta 2.000 caracteres.")
    if not requisicion or len(requisicion) > 100:
        raise FacturacionInvalida("Indica una nueva requisición de hasta 100 caracteres.")
    _validar_requisicion_disponible(origen.periodo_id, origen.contratista, requisicion)
    consulta = limitar_pagos(usuario, ODT.objects.filter(
        numero__in=numeros, contratista=origen.contratista,
        estado_softguard__iexact="Finalizado",
        fecha_finalizacion__isnull=False,
        item_facturacion__isnull=True,
    ).filter(condicion_aprobada()).filter(
        Q(fecha_creacion__date__gt=origen.periodo.fecha_hasta)
        | Q(fecha_finalizacion__date__gt=origen.periodo.fecha_hasta)
    ))
    if bloquear:
        consulta = consulta.select_for_update(of=("self",))
    odts = list(consulta.only(*CAMPOS, "fecha_creacion").order_by("numero"))
    if {o.numero for o in odts} != set(numeros):
        raise FacturacionInvalida(
            "Todas las ODT deben existir, pertenecer al mismo contratista, estar finalizadas y aprobadas, "
            "tener fecha de creación o de finalización posterior al período de origen, una fecha de finalización registrada y no estar facturadas. "
            "También deben estar autorizadas para tu perfil. No se guardó ninguna ODT.")
    huella, _, _ = _huella_y_resumen(odts)
    # Atar la firma al registro y la instantánea original, sin recalcular sus montos.
    instantanea = [[i.odt_id, i.servicio_facturado, str(i.monto_facturado)]
                  for i in origen.items.order_by("pk")]
    contexto = {
        "version": 2, "usuario": str(usuario.pk), "origen": origen.pk,
        "periodo": origen.periodo_id, "desde": origen.periodo.fecha_desde.isoformat(),
        "hasta": origen.periodo.fecha_hasta.isoformat(), "contratista": origen.contratista,
        "requisicion_origen": origen.numero_requisicion, "instantanea": instantanea,
        "numeros": list(numeros), "huella": huella, "motivo": motivo, "requisicion": requisicion,
        "fechas_creacion": [[o.pk, o.fecha_creacion.isoformat() if o.fecha_creacion else None] for o in odts],
    }
    return origen, odts, contexto


def previsualizar_complemento(usuario, origen_id, texto_odts, motivo, requisicion):
    origen, odts, contexto = _revisar(usuario, origen_id, texto_odts, motivo, requisicion)
    return VistaComplemento(origen, odts, sum((_monto(o) for o in odts), start=0),
                           signing.dumps(contexto, salt=SALT, compress=True))


def confirmar_complemento(usuario, origen_id, texto_odts, motivo, requisicion, confirmacion):
    exigir_permiso_operativo(usuario, PERMISO)
    try:
        firmado = signing.loads(confirmacion, salt=SALT,
            max_age=getattr(settings, "SSTT_CONFIRMACION_FACTURACION_SEGUNDOS", 1800))
    except (signing.BadSignature, TypeError, ValueError):
        raise FacturacionInvalida("La confirmación no es válida o venció. Vuelve a previsualizar.") from None
    try:
        with transaction.atomic():
            origen = obtener_origen(usuario, origen_id, bloquear=True)
            PeriodoFacturacion.objects.select_for_update().get(pk=origen.periodo_id)
            origen, odts, contexto = _revisar(usuario, origen_id, texto_odts, motivo, requisicion, bloquear=True)
            if contexto != firmado:
                raise FacturacionInvalida("Los datos cambiaron desde la previsualización. Revisa nuevamente el complemento.")
            complemento = FacturacionContratista.objects.create(
                periodo_id=origen.periodo_id, contratista=origen.contratista,
                numero_requisicion=contexto["requisicion"], creado_por=usuario,
                facturacion_origen=origen, motivo_complemento=contexto["motivo"],
            )
            _registrar_requisicion(complemento, usuario, "", complemento.numero_requisicion)
            FacturacionODT.objects.bulk_create([
                FacturacionODT(facturacion=complemento, odt=o,
                    servicio_facturado=servicio_efectivo(o.servicio, o.servicio_editado), monto_facturado=_monto(o))
                for o in odts
            ])
            return complemento
    except IntegrityError:
        raise FacturacionInvalida("Las ODT o la requisición ya fueron registradas. Actualiza la previsualización.") from None
    except OperationalError as error:
        if "locked" not in str(error).lower():
            raise
        raise FacturacionInvalida("Otra operación está utilizando la base de datos. Espera y vuelve a previsualizar; no se guardó el complemento.") from None
