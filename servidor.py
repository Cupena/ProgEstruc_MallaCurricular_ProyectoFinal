"""API local Ruta Académica: almacenamiento exclusivo en JSON, sin SQL."""
import json
from pathlib import Path
from wsgiref.simple_server import make_server
from academico import evaluar, alternar_cursada
from grafo_requisitos import crear_grafo, ruta_requisitos
from cola_enlazada import recorrido_bfs
from simulador_rendimiento import ejecutar
from chatbot_academico import consultar_chatbot, aplicar_accion_academica, generar_pdf_academico
from autenticacion import (preparar_archivos, registrar, autenticar, crear_sesion,
                           usuario_actual, cerrar_sesion, cookie_sesion, cookie_borrada,
                           leer_estado, guardar_estado, leer_perfil, guardar_perfil)

BASE = Path(__file__).resolve().parent
MAX_BYTES = 18 * 1024 * 1024
ALLOWED_ORIGINS = {'http://127.0.0.1:5500', 'http://localhost:5500',
                   'http://127.0.0.1:5501', 'http://localhost:5501',
                   'http://127.0.0.1:5050', 'http://localhost:5050'}


def responder(start_response, status, payload, origin=None, cookie=None):
    contenido = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    headers = [('Content-Type', 'application/json; charset=utf-8'),
               ('Content-Length', str(len(contenido))), ('Cache-Control', 'no-store'),
               ('X-Content-Type-Options', 'nosniff')]
    if origin in ALLOWED_ORIGINS:
        headers += [('Access-Control-Allow-Origin', origin), ('Vary', 'Origin'),
                    ('Access-Control-Allow-Credentials', 'true'),
                    ('Access-Control-Allow-Methods', 'GET, POST, OPTIONS'),
                    ('Access-Control-Allow-Headers', 'Content-Type')]
    if cookie:
        headers.append(('Set-Cookie', cookie))
    start_response(status, headers)
    return [contenido]


def recibir_json(environ):
    try:
        size = int(environ.get('CONTENT_LENGTH') or '0')
    except ValueError:
        raise ValueError('Tamaño de solicitud inválido') from None
    if not 0 < size <= MAX_BYTES:
        raise ValueError('Se requiere un JSON válido de tamaño permitido.')
    data = json.loads(environ['wsgi.input'].read(size))
    if not isinstance(data, dict):
        raise ValueError('Se requiere un objeto JSON.')
    return data


def aplicacion(environ, start_response):
    ruta = environ.get('PATH_INFO', '')
    metodo = environ.get('REQUEST_METHOD', 'GET')
    origin = environ.get('HTTP_ORIGIN')
    if metodo == 'OPTIONS':
        if origin not in ALLOWED_ORIGINS:
            return responder(start_response, '403 Forbidden', {'error': 'Origen no permitido'})
        return responder(start_response, '200 OK', {}, origin)
    if origin and origin not in ALLOWED_ORIGINS:
        return responder(start_response, '403 Forbidden', {'error': 'Origen no permitido'})
    if metodo == 'GET' and ruta == '/api/salud':
        return responder(start_response, '200 OK', {'ok': True, 'almacenamiento': 'JSON', 'sin_sql': True}, origin)
    try:
        if metodo == 'POST' and ruta in ('/api/auth/registro', '/api/auth/login'):
            datos = recibir_json(environ)
            if ruta.endswith('registro'):
                usuario = registrar(datos.get('nombre'), datos.get('correo'), datos.get('clave'))
            else:
                usuario = autenticar(datos.get('correo'), datos.get('clave'))
            token = crear_sesion(usuario['id'])
            return responder(start_response, '200 OK', {'ok': True, 'usuario': usuario}, origin, cookie_sesion(token, environ))
        usuario = usuario_actual(environ)
        if not usuario:
            return responder(start_response, '401 Unauthorized', {'error': 'Iniciá sesión para continuar.'}, origin)
        uid = usuario['id']
        if metodo == 'GET' and ruta == '/api/auth/me':
            return responder(start_response, '200 OK', {'usuario': usuario}, origin)
        if metodo == 'POST' and ruta == '/api/auth/logout':
            cerrar_sesion(environ)
            return responder(start_response, '200 OK', {'ok': True}, origin, cookie_borrada())
        if metodo == 'GET' and ruta == '/api/bootstrap':
            return responder(start_response, '200 OK', {'usuario': usuario, 'state': leer_estado(uid), 'perfil': leer_perfil(uid)}, origin)
        if metodo == 'GET' and ruta == '/api/estado':
            return responder(start_response, '200 OK', {'state': leer_estado(uid)}, origin)
        if metodo == 'GET' and ruta == '/api/exportar-pdf':
            pdf_bytes = generar_pdf_academico(usuario, leer_perfil(uid), leer_estado(uid))
            headers = [
                ('Content-Type', 'application/pdf'),
                ('Content-Disposition', 'attachment; filename="ruta-academica-reporte.pdf"'),
                ('Content-Length', str(len(pdf_bytes))),
                ('X-Content-Type-Options', 'nosniff'),
            ]
            if origin in ALLOWED_ORIGINS:
                headers.append(('Access-Control-Allow-Origin', origin))
                headers.append(('Access-Control-Allow-Credentials', 'true'))
                headers.append(('Vary', 'Origin'))
            start_response('200 OK', headers)
            return [pdf_bytes]
        if metodo == 'GET' and ruta == '/api/perfil':
            return responder(start_response, '200 OK', {'perfil': leer_perfil(uid)}, origin)
        if metodo != 'POST' or ruta not in ('/api/perfil', '/api/simulacion', '/api/sincronizar', '/api/evaluar', '/api/alternar-materia', '/api/grafo', '/api/chat'):
            return responder(start_response, '404 Not Found', {'error': 'Ruta no encontrada'}, origin)
        datos = recibir_json(environ)
        if ruta == '/api/chat':
            estado_actual = leer_estado(uid) or (datos.get('state') if isinstance(datos.get('state'), dict) else {})
            perfil_actual = leer_perfil(uid)
            respuesta_raw = consultar_chatbot(
                mensaje_usuario=datos.get('mensaje'),
                historial=datos.get('historial'),
                usuario=usuario,
                perfil=perfil_actual,
                state=estado_actual,
                api_key=datos.get('apiKey', '')
            )
            respuesta_limpia, accion, estado_actualizado = aplicar_accion_academica(estado_actual, respuesta_raw, datos.get('mensaje', ''))
            if accion is not None:
                guardar_estado(uid, estado_actualizado)
            result = {'ok': True, 'respuesta': respuesta_limpia, 'accion': accion, 'state': estado_actualizado if accion is not None else None}
        elif ruta == '/api/perfil':
            result = {'perfil': guardar_perfil(uid, datos.get('perfil'))}
        elif ruta == '/api/simulacion':
            result = ejecutar(datos.get('cantidad'), datos.get('repeticiones', 10), datos.get('conectar_todos', True))
        elif ruta == '/api/alternar-materia':
            state, key = datos.get('state'), datos.get('key')
            ci = int(datos.get('career', 0))
            if not isinstance(state, dict) or not isinstance(key, str) or ci not in (0, 1):
                raise ValueError('Estado, materia o carrera inválidos.')
            updated = alternar_cursada(state, key, ci, datos.get('value'))
            guardar_estado(uid, updated)
            result = {'state': updated, 'evaluation': evaluar(updated)}
        elif ruta == '/api/grafo':
            state, ci = datos.get('state') or datos, int(datos.get('career', 0))
            if ci not in (0, 1):
                raise ValueError('Carrera inválida.')
            careers = state.get('careers') or []
            courses = ((careers[ci] or {}).get('courses') or []) if ci < len(careers) else []
            grafo = crear_grafo(courses)
            key = str(datos.get('key') or '')
            result = {'vertices': list(grafo['materias']), 'adyacencia': grafo['adyacencia'], 'requisitos': grafo['requisitos']}
            if key:
                result['cadena_requisitos'] = ruta_requisitos(grafo, key)
                result['dependientes_bfs'] = recorrido_bfs(grafo, key)
        else:
            result = evaluar(datos)
            if ruta == '/api/sincronizar':
                guardar_estado(uid, datos)
        return responder(start_response, '200 OK', result, origin)
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        return responder(start_response, '400 Bad Request', {'error': str(exc)}, origin)
    except RuntimeError as exc:
        return responder(start_response, '502 Bad Gateway', {'error': str(exc)}, origin)


def iniciar():
    preparar_archivos()
    with make_server('127.0.0.1', 5050, aplicacion) as server:
        print('Ruta Académica con JSON: http://127.0.0.1:5050/api/salud', flush=True)
        print('Abrí login.html con Go Live (puerto 5500).', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print('Servidor detenido.')


if __name__ == '__main__':
    iniciar()