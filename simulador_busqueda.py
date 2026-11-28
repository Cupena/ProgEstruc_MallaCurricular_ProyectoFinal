"""Simulador CLI con índices virtuales, sin generar asignaturas.

Ejemplos:
 python3 simulador_busqueda.py --n 10000 --repeticiones 10
 python3 simulador_busqueda.py --n 500000 --repeticiones 10
"""
import argparse
import csv
from simulador_rendimiento import ejecutar


def main():
    parser = argparse.ArgumentParser(description='Prueba operaciones sobre posiciones virtuales sin materias')
    parser.add_argument('--n', type=int, default=10000)
    parser.add_argument('--repeticiones', type=int, default=10)
    parser.add_argument('--csv', default='resultados_busqueda.csv')
    args = parser.parse_args()
    try:
        data = ejecutar(args.n, args.repeticiones)
    except ValueError as err:
        parser.error(str(err))
    print('ANÁLISIS A POSTERIORI — ÍNDICES VIRTUALES, SIN ASIGNATURAS')
    print(f"Posiciones: {args.n:,} | Repeticiones: {args.repeticiones} | Nodos BFS explorados: {data['bfs_nodos_visitados']:,}")
    print(f"{'Método':<24} {'Mediana (ms)':>14} {'Media (ms)':>14}")
    for row in data['resultados']:
        print(f"{row['metodo']:<24} {row['mediana_ms']:>14.6f} {row['media_ms']:>14.6f}")
    with open(args.csv, 'w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=['n','metodo','repeticiones','bfs_nodos_visitados','mediana_ms','media_ms','min_ms','max_ms'])
        writer.writeheader()
        for row in data['resultados']:
            writer.writerow({'n':args.n,'repeticiones':args.repeticiones,'bfs_nodos_visitados':data['bfs_nodos_visitados'],**row})
    print(data['nota'])
    print('Resultados exportados a:', args.csv)


if __name__ == '__main__':
    main()
