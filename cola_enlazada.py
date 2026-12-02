"""Cola enlazada FIFO para procesar materias disponibles en orden."""
from __future__ import annotations

class Nodo:
    def __init__(self, valor):
        self.valor = valor
        self.siguiente = None

class ColaEnlazada:
    def __init__(self):
        self.frente = self.final = None
        self._tamano = 0
    def esta_vacia(self):
        return self.frente is None
    def encolar(self, valor):
        nodo = Nodo(valor)
        if self.final is None:
            self.frente = self.final = nodo
        else:
            self.final.siguiente = nodo
            self.final = nodo
        self._tamano += 1
    def desencolar(self):
        if self.frente is None:
            return None
        valor = self.frente.valor
        self.frente = self.frente.siguiente
        if self.frente is None:
            self.final = None
        self._tamano -= 1
        return valor
    def __len__(self):
        return self._tamano

def ordenar_disponibles(grafo, claves):
    cola, vistos, resultado = ColaEnlazada(), set(), []
    for clave in claves or []:
        if clave and clave not in vistos:
            vistos.add(clave)
            cola.encolar(clave)
    while not cola.esta_vacia():
        resultado.append(cola.desencolar())
    return resultado


def recorrido_bfs(grafo, inicio):
    """Recorre en anchura (BFS) las materias dependientes desde inicio."""
    ady = (grafo or {}).get("adyacencia") or {}
    if not inicio:
        return []
    cola, visitados, orden = ColaEnlazada(), {inicio}, []
    cola.encolar(inicio)
    while not cola.esta_vacia():
        actual = cola.desencolar()
        for vecino in ady.get(actual, ()):
            if vecino not in visitados:
                visitados.add(vecino)
                orden.append(vecino)
                cola.encolar(vecino)
    return orden
