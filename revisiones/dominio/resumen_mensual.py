"""Matrices mensuales de consulta; importes Decimal, una ODT por registro."""
from decimal import Decimal
import re
import unicodedata

MESES = ("Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic")


def es_tecnico_interno(nombre):
    texto = str(nombre or "").strip().upper()
    return bool(re.match(r"^T\.?\s*INTERNO(?=$|[\s\-:])", texto))


def clave_servicio(nombre):
    texto = " ".join(str(nombre or "").split()).upper()
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def matriz_mensual(registros, *, medida="cantidad"):
    """Recibe nombre, mes y cantidad/monto ya agregados; no accede a SQL."""
    filas = {}
    total_meses = [Decimal(0) if medida == "monto" else 0 for _ in MESES]
    for registro in registros:
        nombre = registro["nombre"]
        valores = filas.setdefault(nombre, [Decimal(0) if medida == "monto" else 0 for _ in MESES])
        indice = registro["mes"] - 1
        valor = registro[medida] or 0
        valores[indice] += valor
        total_meses[indice] += valor
    return {
        "filas": [{"nombre": nombre, "valores": valores, "total": sum(valores)}
                  for nombre, valores in sorted(filas.items(), key=lambda x: x[0].casefold())],
        "meses": total_meses, "total": sum(total_meses),
    }
