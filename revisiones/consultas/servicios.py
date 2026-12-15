"""Expresiones SQL de lectura: respetan el valor editado, incluso vacío."""
from django.db.models import Value
from django.db.models.functions import Coalesce, Replace, Trim, Upper


def servicio_normalizado():
    expresion = Trim(Coalesce("servicio_editado", "servicio"))
    # Traducir antes de Upper para cubrir tildes minúsculas incluso en SQLite.
    for original, destino in zip("áéíóúÁÉÍÓÚ", "aeiouAEIOU"):
        expresion = Replace(expresion, Value(original), Value(destino))
    return Upper(expresion)


def filtrar_servicios_equivalentes(registros, servicios):
    """Mismo servicio efectivo ignorando tildes/caso/espacios; conserva el alcance recibido."""
    import re
    from django.db.models import Q
    from ..dominio.servicios import normalizar_servicio
    if not servicios:
        return registros
    vocales = {"A": "[AÁ]", "E": "[EÉ]", "I": "[IÍ]", "O": "[OÓ]", "U": "[UÚ]"}
    alternativas = []
    for clave in sorted({normalizar_servicio(s) for s in servicios}):
        tokens = ["".join(vocales.get(c, re.escape(c)) for c in token) for token in clave.split()]
        alternativas.append(r"\s+".join(tokens))
    patron = r"^\s*(?:" + "|".join(alternativas) + r")\s*$"
    return registros.filter(Q(servicio_editado__isnull=True, servicio__iregex=patron)
                            | Q(servicio_editado__iregex=patron))
