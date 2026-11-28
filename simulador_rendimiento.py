"""Pruebas de rendimiento con índices NUMÉRICOS virtuales.

No genera ni guarda asignaturas, notas, planes ni grafos en disco.
Las pruebas miden operaciones simuladas, no el rendimiento completo de Ruta Académica.
"""
from statistics import median, mean
from time import perf_counter_ns

MAX_N = 500_000
MAX_REPETICIONES = 30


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
    vistos = {0}
    visitados = 0
    while primero is not None:
        actual = primero['valor']
        primero = primero['siguiente']
        if primero is None:
            ultimo = None
        visitados += 1
        siguiente = actual + 1
        if siguiente < limite and siguiente not in vistos:
            vistos.add(siguiente)
            nuevo = {'valor': siguiente, 'siguiente': None}
            if ultimo is None:
                primero = nuevo
            else:
                ultimo['siguiente'] = nuevo
            ultimo = nuevo
    return visitados


def ejecutar(n, repeticiones=10):
    if not isinstance(n, int) or not 1 <= n <= MAX_N:
        raise ValueError(f'Cantidad entre 1 y {MAX_N:,}.')
    if not isinstance(repeticiones, int) or not 1 <= repeticiones <= MAX_REPETICIONES:
        raise ValueError('Repeticiones entre 1 y 30.')
    # Solo índices numéricos: no se crean asignaturas académicas.
    indices = {numero: numero for numero in range(n)}
    # Se mide BFS sobre una cadena conceptual de hasta 10 000 posiciones,
    # evitando bloquear la interfaz. El tamaño explorado se informa claramente.
    limite_bfs = min(n, 10_000)
    return {
        'n': n, 'repeticiones': repeticiones, 'tipo': 'índices virtuales, sin asignaturas',
        'bfs_nodos_visitados': limite_bfs, 'bfs_parcial': limite_bfs < n,
        'resultados': [
            {'metodo': 'lineal_lista', **medir(lambda: lineal(n), repeticiones, 1)},
            {'metodo': 'indice_diccionario', **medir(lambda: indice(indices, n), repeticiones, 1000)},
            {'metodo': 'bfs_grafo_cola', **medir(lambda: bfs_virtual(limite_bfs), repeticiones, 1)}
        ],
        'nota': 'Lineal y diccionario buscan el último índice virtual; BFS explora una cadena conceptual hasta el límite informado. Son operaciones diferentes y no miden el programa completo. La construcción del índice no se cronometra.'
    }
