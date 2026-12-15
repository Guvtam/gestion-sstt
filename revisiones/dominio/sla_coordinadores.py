"""Comparación SLA real/ajustado; nunca modifica fechas ni estados de una ODT."""
from collections import Counter
import re
import unicodedata
from .indicadores import estado_sla

MOTIVOS = (("LOG", "Logística"), ("CLI", "Cliente"), ("REQ", "Requisición"), ("COM", "Comercial"))
CODIGOS = tuple(c for c, _ in MOTIVOS)
PATRON_CODIGOS = re.compile(r"(?<![\w@.])(?:LOG|CLI|REQ|COM)(?![\w@])")


def texto_normalizado(valor):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(valor or '').upper()) if not unicodedata.combining(c))


def motivos_justificacion(observaciones):
    texto = texto_normalizado(observaciones)
    encontrados = set(PATRON_CODIGOS.findall(texto))
    return tuple(c for c in CODIGOS if c in encontrados)


def evaluar_odt(creacion, finalizacion, observaciones):
    estado = estado_sla(creacion, finalizacion)
    motivos = motivos_justificacion(observaciones)
    return dict(estado=estado, motivos=motivos, tiene_justificacion=bool(motivos),
                fuera_justificada=estado == 'NO_CUMPLE' and bool(motivos),
                fuera_sin_justificacion=estado == 'NO_CUMPLE' and not motivos)


def contador_sla():
    return dict(total=0, cumple=0, fuera_justificada=0, fuera_sin_justificacion=0, revisar=0,
                con_marca=0, motivos=Counter(), motivos_fuera=Counter())


def acumular(contador, evaluacion):
    contador['total'] += 1
    contador['con_marca'] += int(evaluacion['tiene_justificacion'])
    contador['motivos'].update(evaluacion['motivos'])
    if evaluacion['estado'] == 'CUMPLE':
        contador['cumple'] += 1
    elif evaluacion['fuera_justificada']:
        contador['fuera_justificada'] += 1
        contador['motivos_fuera'].update(evaluacion['motivos'])
    elif evaluacion['fuera_sin_justificacion']:
        contador['fuera_sin_justificacion'] += 1
    else:
        contador['revisar'] += 1


def cerrar(contador):
    evaluables = contador['cumple'] + contador['fuera_justificada'] + contador['fuera_sin_justificacion']
    numerador = contador['cumple'] + contador['fuera_justificada']
    return dict(contador, evaluables=evaluables,
        no_cumple_real=contador['fuera_justificada'] + contador['fuera_sin_justificacion'],
        cumple_ajustado=numerador,
        porcentaje_real=round(contador['cumple']*100/evaluables,2) if evaluables else None,
        porcentaje_ajustado=round(numerador*100/evaluables,2) if evaluables else None,
        motivos=dict(contador['motivos']), motivos_fuera=dict(contador['motivos_fuera']))
