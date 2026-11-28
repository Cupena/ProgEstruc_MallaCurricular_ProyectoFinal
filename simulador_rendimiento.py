"""Pruebas de rendimiento con índices NUMÉRICOS virtuales.

No genera ni guarda asignaturas, notas, planes ni grafos en disco.
Las pruebas miden operaciones simuladas, no el rendimiento completo de Ruta Académica.
"""
from statistics import median, mean
from time import perf_counter_ns


def medir(accion, repeticiones, iteraciones):
    accion()
    tiempos = []
    for _ in range(repeticiones):
        comienzo = perf_counter_ns()
        for _ in range(iteraciones):
            accion()
        tiempos.append((perf_counter_ns() - comienzo) / iteraciones / 1e6)
    return {'mediana_ms': median(tiempos), 'media_ms': mean(tiempos),
            'min_ms': min(tiempos), 'max_ms': max(tiempos)}


def lineal(n):
    for numero in range(n):
        if numero == n - 1:
            return numero
    return None


def indice(d, n):
    return d.get(n - 1)


def bfs_virtual(limite):
    """Recorre una cadena conceptual 0→1→... mediante cola enlazada FIFO.
    No construye materias ni almacena un grafo de asignaturas.
    """
    primero = ultimo = {'valor': 0, 'siguiente': None}
    visitados = 0
    while primero is not None:
        actual = primero['valor']
        primero = primero['siguiente']
        if primero is None:
            ultimo = None
        visitados += 1
        siguiente = actual + 1
        if siguiente < limite:
            nuevo = {'valor': siguiente, 'siguiente': None}
            if ultimo is None:
                primero = nuevo
            else:
                ultimo['siguiente'] = nuevo
            ultimo = nuevo
    return visitados


def ejecutar(n, repeticiones=10):
    if type(n) is not int or n < 1:
        raise ValueError('La cantidad debe ser un número entero positivo.')
    if type(repeticiones) is not int or repeticiones < 1:
        raise ValueError('Las repeticiones deben ser un número entero positivo.')
    # Solo índices numéricos: no se crean asignaturas académicas.
    indices = {numero: numero for numero in range(n)}
    # BFS recorre toda la cadena virtual solicitada, sin topes artificiales.
    limite_bfs = n
    return {
        'n': n, 'repeticiones': repeticiones, 'tipo': 'índices virtuales, sin asignaturas',
        'bfs_nodos_visitados': limite_bfs, 'bfs_parcial': False,
        'resultados': [
            {'metodo': 'lineal_lista', **medir(lambda: lineal(n), repeticiones, 1)},
            {'metodo': 'indice_diccionario', **medir(lambda: indice(indices, n), repeticiones, 1000)},
            {'metodo': 'bfs_grafo_cola', **medir(lambda: bfs_virtual(limite_bfs), repeticiones, 1)}
        ],
        'nota': 'Lineal y diccionario buscan el último índice virtual; BFS explora toda la cadena conceptual solicitada. Son operaciones diferentes y no miden el programa completo. La construcción del índice no se cronometra.'
    }
