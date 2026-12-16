"""Geometría de gráficos de columnas: usa los conteos SLA existentes, sin recalcular reglas."""
from math import ceil
from textwrap import wrap

COLORES = (("cumple", "Cumple", "#3479b7", "#23598a"),
           ("no_cumple", "No cumple", "#ca4943", "#96332f"),
           ("total", "Total", "#9ebc43", "#718b2e"))


def numero(valor):
    return f'{valor:.2f}'.rstrip('0').rstrip('.')


def cantidad(valor):
    return format(valor, ',d').replace(',', '.')


def porcentaje(valor):
    return '—' if valor is None else numero(valor).replace('.', ',') + '%'


def escala(maximo):
    objetivo = max(1, ceil(maximo / 6))
    magnitud = 1
    while objetivo > 10 * magnitud:
        magnitud *= 10
    paso = next(k * magnitud for k in (1,2,5,10) if k * magnitud >= objetivo)
    return paso, paso * 6


def grafico_sla(filas, total, *, ajustado, identificador, titulo):
    grupos = []
    for fila in [*filas, dict(total, nombre='TOTAL')]:
        grupos.append(dict(nombre=fila['nombre'],
            cumple=fila['cumple_ajustado'] if ajustado else fila['cumple'],
            no_cumple=fila['fuera_sin_justificacion'] if ajustado else fila['no_cumple_real'],
            total=fila['evaluables'],
            porcentaje=fila['porcentaje_ajustado'] if ajustado else fila['porcentaje_real']))
    n = len(grupos)
    largo_valor = max(len(cantidad(g[clave])) for g in grupos for clave, *_ in COLORES)
    espacio_minimo = max(150, 3*largo_valor*7+24)
    ancho = max(1200, 100 + n * espacio_minimo)
    izquierda, arriba, alto = 100, 58, 260
    base = arriba + alto
    espacio = (ancho - izquierda) / n
    paso, maximo = escala(max(g['total'] for g in grupos))
    lineas = [wrap(g['nombre'], width=max(12,int(espacio/6.5))) or [''] for g in grupos]
    cabecera_alto = max(len(ls) for ls in lineas) * 14 + 14
    inicio_datos = base + cabecera_alto
    filas_tabla = []
    series = [(clave,nombre,color) for clave,nombre,color,_ in COLORES] + [('porcentaje','% Cumplimiento','#77598e')]
    for i,(clave,nombre,color) in enumerate(series):
        filas_tabla.append(dict(nombre=nombre,color=color,top=numero(inicio_datos+i*25),
            y=numero(inicio_datos+i*25+17),marca_y=numero(inicio_datos+i*25+8),
            celdas=[dict(x=numero(izquierda+(j+.5)*espacio),texto=porcentaje(g[clave]) if clave=='porcentaje' else cantidad(g[clave]))
                    for j,g in enumerate(grupos)]))
    altura = inicio_datos + 4*25 + 8
    for i,g in enumerate(grupos):
        centro = izquierda+(i+.5)*espacio
        ancho_barra = min(30,(espacio-28)/3)
        separacion = max(4, largo_valor*7-ancho_barra+4)
        origen = centro - (3*ancho_barra+2*separacion)/2
        barras = []
        for j,(clave,nombre,color,lado) in enumerate(COLORES):
            x = origen+j*(ancho_barra+separacion)
            h = g[clave]*alto/maximo
            y = base-h
            barras.append(dict(clave=clave,nombre=nombre,valor=g[clave],texto=cantidad(g[clave]),
                color=color,lado=lado,x=numero(x),y=numero(y),ancho=numero(ancho_barra),alto=numero(h),
                etiqueta_x=numero(x+ancho_barra/2),etiqueta_y=numero(y-10),
                tapa=' '.join(f'{numero(a)},{numero(b)}' for a,b in ((x,y),(x+4,y-4),(x+ancho_barra+4,y-4),(x+ancho_barra,y))),
                costado=' '.join(f'{numero(a)},{numero(b)}' for a,b in ((x+ancho_barra,y),(x+ancho_barra+4,y-4),(x+ancho_barra+4,base-4),(x+ancho_barra,base)))))
        g.update(x=numero(centro),porcentaje_texto=porcentaje(g['porcentaje']),barras=barras,
            linea_fin=numero(min(float(b['y']) for b in barras)-25),
            nombre_lineas=[dict(texto=t,y=numero(base+17+k*14)) for k,t in enumerate(lineas[i])])
    return dict(id=identificador,titulo=titulo,ajustado=ajustado,grupos=grupos,
        ancho=str(ancho),alto=numero(altura),minimo=max(900,100+n*110),
        plot_x=str(izquierda),plot_y=str(arriba),plot_ancho=str(ancho-izquierda),plot_alto=str(alto),base=str(base),
        tabla_y=str(base),cabecera_alto=str(cabecera_alto),tabla_alto=numero(altura-base-8),
        columnas=[numero(izquierda+i*espacio) for i in range(n+1)],
        lineas_tabla=[numero(inicio_datos+i*25) for i in range(5)],
        total_x=numero(izquierda+(n-1)*espacio),columna_ancho=numero(espacio),
        eje=[dict(valor=cantidad(i*paso),y=numero(base-i*alto/6),etiqueta_y=numero(base-3 if i == 0 else base-i*alto/6+4)) for i in range(7)],
        filas_tabla=filas_tabla,maximo=maximo,revisar=total['revisar'])


def graficos_reporte(reporte):
    graficos = {clave: grafico_sla(reporte[origen],reporte['total'],ajustado=ajustado,identificador=clave,titulo=titulo)
            for clave,origen,ajustado,titulo in (
                ('coord_ajustado','coordinadores',True,'Por coordinador · con justificaciones'),
                ('coord_real','coordinadores',False,'Por coordinador · sin ajuste por justificaciones'),
                ('tipo_ajustado','tipos',True,'B2B vs B2C · con justificaciones'),
                ('tipo_real','tipos',False,'B2B vs B2C · sin ajuste por justificaciones'))}

    if 'terreno' in reporte:
        terreno = reporte['terreno']
        for clave, ajustado, titulo in (
                ('terreno_ajustado', True, 'En terreno por coordinador · con justificaciones'),
                ('terreno_real', False, 'En terreno por coordinador · sin ajuste por justificaciones')):
            graficos[clave] = grafico_sla(terreno['coordinadores'], terreno['total'],
                ajustado=ajustado, identificador=clave, titulo=titulo)
    return graficos
