"""Etiquetas únicas de filtro sin alterar nombres guardados ni unir servicios distintos."""
from .servicios import SERVICIOS_PRINCIPALES, normalizar_servicio

PREFERIDOS = {normalizar_servicio(s): s for s in (*SERVICIOS_PRINCIPALES, 'MANTENIMIENTO NUEVA INSTALACION')}


def nombres_unicos(valores):
    nombres = {}
    for valor in sorted((str(v) for v in valores if v is not None)):
        limpio = ' '.join(valor.split())
        clave = normalizar_servicio(limpio)
        if clave:
            nombres.setdefault(clave, PREFERIDOS.get(clave, limpio))
    return sorted(nombres.values())


def seleccion_visible(opciones, seleccion):
    por_clave = {normalizar_servicio(opcion): opcion for opcion in opciones}
    return list(dict.fromkeys(por_clave[clave] for valor in seleccion
                              if (clave := normalizar_servicio(valor)) in por_clave))
