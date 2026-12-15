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
    cantidades = {}
    cantidad_meses = [0 for _ in MESES]
    total_meses = [Decimal(0) if medida == "monto" else 0 for _ in MESES]
    for registro in registros:
        nombre = registro["nombre"]
        valores = filas.setdefault(nombre, [Decimal(0) if medida == "monto" else 0 for _ in MESES])
        cantidades.setdefault(nombre, [0 for _ in MESES])
        indice = registro["mes"] - 1
        valor = registro[medida] or 0
        valores[indice] += valor
        total_meses[indice] += valor
        cantidades[nombre][indice] += registro["cantidad"]
        cantidad_meses[indice] += registro["cantidad"]
    return {
        "filas": [{"nombre": nombre, "valores": valores, "total": sum(valores),
                   "celdas": [{"valor": valor, "cantidad": cantidad} for valor, cantidad in zip(valores, cantidades[nombre])],
                   "total_celda": {"valor": sum(valores), "cantidad": sum(cantidades[nombre])}}
                  for nombre, valores in sorted(filas.items(), key=lambda x: x[0].casefold())],
        "meses": total_meses, "total": sum(total_meses),
        "celdas_meses": [{"valor": valor, "cantidad": cantidad} for valor, cantidad in zip(total_meses, cantidad_meses)],
        "total_celda": {"valor": sum(total_meses), "cantidad": sum(cantidad_meses)},
    }
