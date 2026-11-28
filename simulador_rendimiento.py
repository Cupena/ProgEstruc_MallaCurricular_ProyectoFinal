"""Simulador de rendimiento con posiciones numéricas virtuales.

No crea asignaturas ni edita planes. El grafo conceptual consta de una cadena
única (conectar_todos=True) o una cadena más vértices aislados (False).
"""
from statistics import median, mean
from time import perf_counter_ns


def medir(accion, repeticiones, iteraciones=1):
    accion()  # calentamiento
    tiempos = []
    for _ in range(repeticiones):
        inicio = perf_counter_ns()
        for _ in range(iteraciones):
            accion()
        tiempos.append((perf_counter_ns() - inicio) / iteraciones / 1e6)
    return {'mediana_ms': median(tiempos), 'media_ms': mean(tiempos),
            'min_ms': min(tiempos), 'max_ms': max(tiempos)}


def lineal(n):
    for numero in range(n):
        if numero == n - 1:
            return numero
    return None


def indice(d, n):
    return d.get(n - 1)


def es_aislado(numero, conectar_todos):
    # En modo desconectado, 4, 9, 14, ... carecen de aristas.
    return not conectar_todos and numero % 5 == 4


def sucesor(numero, n, conectar_todos):
    """Siguiente nodo en la cadena principal; no genera una lista de aristas."""
    siguiente = numero + 1
    if not conectar_todos and siguiente % 5 == 4:
        siguiente += 1
    return siguiente if siguiente < n else None


def recorrer_cadena(n, conectar_todos):
    """BFS desde el nodo 0 usando cola enlazada FIFO, solo alcanzables."""
    primero = ultimo = {'valor': 0, 'siguiente': None}
    visitados = 0
    while primero is not None:
        actual = primero['valor']
        primero = primero['siguiente']
        if primero is None:
            ultimo = None
        visitados += 1
        nuevo_valor = sucesor(actual, n, conectar_todos)
        if nuevo_valor is not None:
            nuevo = {'valor': nuevo_valor, 'siguiente': None}
            if ultimo is None:
                primero = nuevo
            else:
                ultimo['siguiente'] = nuevo
            ultimo = nuevo
    return visitados


def recorrido_completo(n, conectar_todos):
    """BFS de todos los componentes: cadena principal y vértices aislados.

    Recorre todos los índices efectivamente, sin generar asignaturas ni
    estructuras académicas, y retorna el número de nodos visitados.
    """
    total = recorrer_cadena(n, conectar_todos)
    if not conectar_todos:
        # Cada nodo aislado constituye otro componente y se visita por separado.
        for nodo in range(4, n, 5):
            primero = {'valor': nodo, 'siguiente': None}
            while primero is not None:
                total += 1
                primero = primero['siguiente']
    return total


def ejecutar(n, repeticiones=10, conectar_todos=True):
    if type(n) is not int or n < 1:
        raise ValueError('La cantidad debe ser un número entero positivo.')
    if type(repeticiones) is not int or repeticiones < 1:
        raise ValueError('Las repeticiones deben ser un número entero positivo.')
    if type(conectar_todos) is not bool:
        raise ValueError('La opción conectar_todos debe ser verdadera o falsa.')
    # Solo números: no se generan asignaturas ni se escriben planes o grafos.
    indices = {numero: numero for numero in range(n)}
    aislados = 0 if conectar_todos else n // 5
    visitados_bfs = n - aislados
    return {
        'n': n, 'repeticiones': repeticiones,
        'tipo': 'índices virtuales, sin asignaturas',
        'conectar_todos': conectar_todos,
        'nodos_aislados': aislados,
        'bfs_nodos_visitados': visitados_bfs,
        'recorrido_completo_nodos_visitados': n,
        'bfs_parcial': bool(aislados),
        'resultados': [
            {'metodo': 'lineal_lista', **medir(lambda: lineal(n), repeticiones)},
            {'metodo': 'indice_diccionario', **medir(lambda: indice(indices, n), repeticiones, 1000)},
            {'metodo': 'bfs_grafo_cola', **medir(lambda: recorrer_cadena(n, conectar_todos), repeticiones)},
            {'metodo': 'recorrido_total_grafo', **medir(lambda: recorrido_completo(n, conectar_todos), repeticiones)}
        ],
        'nota': ('Lineal y diccionario buscan el último índice. BFS comienza en 0 y solo alcanza su componente; '
                 'el recorrido completo visita todos los componentes, incluso vértices aislados. '
                 'Son operaciones distintas y no miden toda la aplicación. '
                 'La construcción del diccionario no se cronometra.')
    }
