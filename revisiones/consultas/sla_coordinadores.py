"""Consulta acotada por período y servicios; coordinadores resueltos por lotes."""
from ..coordinadores_softguard import CoordinadoresNoDisponibles
from ..cuentas_utils import cargar_catalogo_cuentas
from ..dominio.cuentas import tipo_cliente_cuenta
from ..dominio.servicios import servicio_efectivo
from ..dominio.terreno_sla import es_odt_terreno
from ..dominio.sla_coordinadores import MOTIVOS, evaluar_odt, contador_sla, acumular, cerrar

TAMANO_LOTE = 250


def consultar_sla(registros, resolver, *, coordinador='', tipo_cliente='', justificacion=''):
    grupos = {}
    grupos_terreno = {}
    total_terreno = contador_sla()
    tipos = {tipo: contador_sla() for tipo in ('B2B','B2C','SIN_CLASIFICAR')}
    total = contador_sla()
    detalle = []
    opciones = {}
    lote = []

    def procesar(filas):
        responsables = resolver([o.numero for o in filas])
        catalogo = cargar_catalogo_cuentas(o.cuenta_completa for o in filas)
        for odt in filas:
            info = responsables.get(odt.numero)
            if (not isinstance(info,dict) or not isinstance(info.get('identificado'),bool)
                    or info.get('disponible',True) is False
                    or info['identificado'] and not info.get('usuario')):
                raise CoordinadoresNoDisponibles()
            usuario = str(info['usuario']) if info['identificado'] else 'SIN_IDENTIFICAR'
            nombre = str(info.get('nombre') or usuario) if info['identificado'] else 'Sin coordinador identificado'
            opciones[usuario] = nombre
            if coordinador and coordinador != usuario:
                continue
            tipo = tipo_cliente_cuenta(odt.cuenta_completa, catalogo)
            if tipo_cliente and tipo_cliente != tipo:
                continue
            evaluacion = evaluar_odt(odt.fecha_creacion,odt.fecha_finalizacion,odt.observaciones_insumos)
            if justificacion == 'con' and not evaluacion['tiene_justificacion']:
                continue
            if justificacion == 'sin' and evaluacion['tiene_justificacion']:
                continue
            grupo = grupos.setdefault(usuario,dict(contador_sla(),usuario=usuario,nombre=nombre))
            for destino in (total,grupo,tipos[tipo]):
                acumular(destino,evaluacion)
            terreno = es_odt_terreno(odt.tecnico, odt.contratista)
            if terreno:
                grupo_terreno = grupos_terreno.setdefault(usuario, dict(contador_sla(), usuario=usuario, nombre=nombre))
                for destino in (total_terreno, grupo_terreno):
                    acumular(destino, evaluacion)
            detalle.append(dict(terreno=terreno, numero=odt.numero,coordinador=nombre,cuenta=odt.cuenta_completa,
                tipo_cliente=tipo,servicio=servicio_efectivo(odt.servicio,odt.servicio_editado),
                creacion=odt.fecha_creacion,finalizacion=odt.fecha_finalizacion,
                duracion=(odt.fecha_finalizacion-odt.fecha_creacion) if odt.fecha_creacion and odt.fecha_finalizacion else None,
                observaciones=(odt.observaciones_insumos or '')[:500],**evaluacion))

    for odt in registros.order_by('-fecha_finalizacion','-numero').only(
            'numero','cuenta_completa','fecha_creacion','fecha_finalizacion',
            'observaciones_insumos','servicio','servicio_editado','tecnico','contratista').iterator(chunk_size=TAMANO_LOTE):
        lote.append(odt)
        if len(lote)==TAMANO_LOTE:
            procesar(lote)
            lote=[]
    if lote:
        procesar(lote)
    filas = sorted((cerrar(grupo) for grupo in grupos.values()),key=lambda g:(-g['total'],g['nombre'].casefold(),g['usuario']))
    resumen = cerrar(total)
    terreno = dict(total=cerrar(total_terreno), coordinadores=sorted(
        (cerrar(grupo) for grupo in grupos_terreno.values()),
        key=lambda g: (-g['total'], g['nombre'].casefold(), g['usuario'])))
    return dict(total=resumen,coordinadores=filas,terreno=terreno,
        tipos=[dict(cerrar(tipos[t]),nombre=t if t != 'SIN_CLASIFICAR' else 'Sin clasificar') for t in tipos],
        opciones_coordinador=sorted((dict(usuario=u,nombre=n) for u,n in opciones.items()),key=lambda d:d['nombre'].casefold()),
        motivos=[dict(codigo=c,nombre=n,total=resumen['motivos'].get(c,0),fuera=resumen['motivos_fuera'].get(c,0)) for c,n in MOTIVOS],
        detalle=detalle)
