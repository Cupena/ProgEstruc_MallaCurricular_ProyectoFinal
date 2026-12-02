"""Autenticación con archivos JSON por usuario, sin SQL ni clases propias."""
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import time
from http.cookies import SimpleCookie
from pathlib import Path
from threading import RLock

BASE = Path(__file__).resolve().parent
STORAGE = Path.home() / '.ruta_academica_datos'
DATOS = STORAGE / 'datos'
USUARIOS = STORAGE / 'datos_usuarios'
INDICE = DATOS / 'indice_usuarios.json'
SESSION_SECONDS = 7 * 24 * 3600
ITERATIONS = 310_000
LOCK = RLock()
MAX_EVENTOS_LOGIN = 100
PILA_LOGIN = {'cima': None, 'tamano': 0}


def preparar_archivos():
    for folder in (DATOS, USUARIOS):
        folder.mkdir(parents=True, exist_ok=True)
        try:
            folder.chmod(0o700)
        except OSError:
            pass
    if not INDICE.exists():
        guardar_json(INDICE, {'correos': {}, 'version': 1})


def leer_json(path, default=None):
    try:
        with Path(path).open('r', encoding='utf-8') as file:
            return json.load(file)
    except FileNotFoundError:
        return default


def guardar_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix='.tmp-', suffix='.json', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as file:
            json.dump(value, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(temp_name, 0o600)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def ruta_usuario(usuario_id):
    if not isinstance(usuario_id, str) or not re.fullmatch(r'[a-f0-9]{32}', usuario_id):
        raise ValueError('Identificador de usuario inválido')
    return USUARIOS / (usuario_id + '.json')


def usuario_archivo(usuario_id):
    return leer_json(ruta_usuario(usuario_id))


def apilar_login(pila, evento):
    pila['cima'] = {'valor': evento, 'siguiente': pila['cima']}
    pila['tamano'] += 1
    return pila['tamano']


def desapilar_login(pila):
    if pila['cima'] is None:
        raise IndexError('Pila vacía')
    nodo = pila['cima']
    pila['cima'] = nodo['siguiente']
    pila['tamano'] -= 1
    return nodo['valor']


def cima_login(pila):
    return pila['cima']['valor'] if pila['cima'] else None


def listar_login(pila, limite=10, usuario_id=None):
    actual = pila['cima']
    salida = []
    while actual and len(salida) < limite:
        if usuario_id is None or actual['valor']['usuario_id'] == usuario_id:
            salida.append(dict(actual['valor']))
        actual = actual['siguiente']
    return salida


def registrar_evento_login(usuario_id, accion, exitoso):
    evento = {'usuario_id': usuario_id, 'accion': accion, 'exitoso': bool(exitoso), 'fecha': int(time.time())}
    with LOCK:
        apilar_login(PILA_LOGIN, evento)
        if PILA_LOGIN['tamano'] > MAX_EVENTOS_LOGIN:
            actual = PILA_LOGIN['cima']
            for _ in range(MAX_EVENTOS_LOGIN - 1):
                actual = actual['siguiente']
            actual['siguiente'] = None
            PILA_LOGIN['tamano'] = MAX_EVENTOS_LOGIN
    return evento


def historial_login_usuario(usuario_id, limite=10):
    with LOCK:
        return listar_login(PILA_LOGIN, max(1, min(int(limite), 30)), usuario_id)


def validar_registro(nombre, correo, clave):
    nombre = str(nombre or '').strip()
    correo = str(correo or '').strip().lower()
    if not 2 <= len(nombre) <= 80:
        raise ValueError('El nombre debe tener entre 2 y 80 caracteres.')
    if len(correo) > 254 or not re.fullmatch(r'[^\s@]+@uamv\.edu\.ni', correo):
        raise ValueError('Utilizá un correo institucional @uamv.edu.ni válido.')
    if not isinstance(clave, str) or not 10 <= len(clave) <= 128:
        raise ValueError('La contraseña debe tener entre 10 y 128 caracteres.')
    return nombre, correo


def derivar_clave(clave, sal):
    return hashlib.pbkdf2_hmac('sha256', clave.encode('utf-8'), sal, ITERATIONS)


def publico(usuario):
    return {'id': usuario['id'], 'nombre': usuario['nombre'], 'correo': usuario['correo']}


def registrar(nombre, correo, clave):
    nombre, correo = validar_registro(nombre, correo, clave)
    with LOCK:
        indice = leer_json(INDICE, {'correos': {}})
        if correo in indice['correos']:
            raise ValueError('Ya existe una cuenta con ese correo.')
        usuario_id = secrets.token_hex(16)
        sal = secrets.token_bytes(16)
        usuario = {
            'id': usuario_id, 'nombre': nombre, 'correo': correo,
            'seguridad': {'sal': sal.hex(), 'clave_hash': derivar_clave(clave, sal).hex(), 'iteraciones': ITERATIONS},
            'creado': int(time.time()), 'sesiones': [],
            'perfil': {'name': nombre, 'subtitle': 'Estudiante universitario', 'career': '',
                       'semester': '', 'status': '', 'bio': '', 'avatarStyle': 'rounded'},
            'estado_academico': None
        }
        guardar_json(ruta_usuario(usuario_id), usuario)
        indice['correos'][correo] = usuario_id
        guardar_json(INDICE, indice)
    return publico(usuario)


def autenticar(correo, clave):
    correo = str(correo or '').strip().lower()
    if not re.fullmatch(r'[^\s@]+@uamv\.edu\.ni', correo):
        raise ValueError('Utilizá tu correo institucional @uamv.edu.ni.')
    with LOCK:
        indice = leer_json(INDICE, {'correos': {}})
        usuario_id = indice['correos'].get(correo)
        usuario = usuario_archivo(usuario_id) if usuario_id else None
        sec = usuario.get('seguridad', {}) if usuario else {}
        valido = False
        if usuario and isinstance(clave, str):
            try:
                sal = bytes.fromhex(sec['sal'])
                actual = derivar_clave(clave, sal) if sec.get('iteraciones') == ITERATIONS else hashlib.pbkdf2_hmac('sha256', clave.encode(), sal, sec['iteraciones'])
                valido = hmac.compare_digest(actual, bytes.fromhex(sec['clave_hash']))
            except (KeyError, ValueError, TypeError):
                pass
        if not valido:
            registrar_evento_login(None, 'intento_fallido', False)
            raise ValueError('Correo o contraseña incorrectos.')
        registrar_evento_login(usuario['id'], 'inicio_sesion', True)
        return publico(usuario)


def crear_sesion(usuario_id):
    token = secrets.token_urlsafe(32)
    with LOCK:
        usuario = usuario_archivo(usuario_id)
        if not usuario:
            raise ValueError('Usuario no encontrado')
        ahora = int(time.time())
        sesiones = [x for x in usuario.get('sesiones', []) if x.get('vence', 0) > ahora]
        sesiones.append({'token_hash': hashlib.sha256(token.encode()).hexdigest(), 'vence': ahora + SESSION_SECONDS})
        usuario['sesiones'] = sesiones[-20:]
        guardar_json(ruta_usuario(usuario_id), usuario)
    return token


def leer_cookie(environ):
    cookie = SimpleCookie()
    try:
        cookie.load(environ.get('HTTP_COOKIE', ''))
        return cookie['ra_sesion'].value if 'ra_sesion' in cookie else None
    except Exception:
        return None


def usuario_actual(environ):
    token = leer_cookie(environ)
    if not token:
        return None
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with LOCK:
        # Índice auxiliar de sesiones, reconstruido en memoria a partir de los JSON.
        # En una app local con pocos usuarios, este recorrido es suficiente.
        for path in USUARIOS.glob('*.json'):
            usuario = leer_json(path)
            if usuario and any(hmac.compare_digest(x.get('token_hash', ''), token_hash) and x.get('vence', 0) > time.time() for x in usuario.get('sesiones', [])):
                return publico(usuario)
    return None


def cerrar_sesion(environ):
    usuario = usuario_actual(environ)
    token = leer_cookie(environ)
    if usuario and token:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with LOCK:
            data = usuario_archivo(usuario['id'])
            data['sesiones'] = [x for x in data.get('sesiones', []) if not hmac.compare_digest(x.get('token_hash', ''), token_hash)]
            guardar_json(ruta_usuario(usuario['id']), data)
        registrar_evento_login(usuario['id'], 'cierre_sesion', True)


def leer_estado(usuario_id):
    with LOCK:
        data = usuario_archivo(usuario_id)
        return data.get('estado_academico') if data else None


def guardar_estado(usuario_id, state):
    if not isinstance(state, dict):
        raise ValueError('Estado académico inválido')
    with LOCK:
        data = usuario_archivo(usuario_id)
        if not data:
            raise ValueError('Usuario no encontrado')
        # No modificar el archivo si no hubo cambios reales.
        # Evita recargas de Live Server y escrituras redundantes.
        if data.get('estado_academico') == state:
            return
        data['estado_academico'] = state
        data['actualizado'] = int(time.time())
        guardar_json(ruta_usuario(usuario_id), data)


def leer_perfil(usuario_id):
    with LOCK:
        data = usuario_archivo(usuario_id)
        return data.get('perfil') or {} if data else {}


def guardar_perfil(usuario_id, changes):
    if not isinstance(changes, dict):
        raise ValueError('Perfil inválido')
    allowed = {'name': 80, 'subtitle': 100, 'career': 100, 'semester': 12,
               'status': 28, 'bio': 160, 'avatarStyle': 12}
    with LOCK:
        data = usuario_archivo(usuario_id)
        if not data:
            raise ValueError('Usuario no encontrado')
        profile = data.get('perfil') or {}
        for key, limit in allowed.items():
            if key in changes:
                profile[key] = str(changes[key] or '')[:limit]
        if 'foto_base64' in changes:
            foto = changes['foto_base64']
            if foto is not None and (not isinstance(foto, str) or len(foto) > 11_200_000 or not re.fullmatch(r'data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=]+', foto)):
                raise ValueError('Imagen de perfil no válida o demasiado grande')
            profile['foto_base64'] = foto
        data['perfil'] = profile
        guardar_json(ruta_usuario(usuario_id), data)
        return profile


def cookie_sesion(token, environ):
    secure = '; Secure' if environ.get('wsgi.url_scheme') == 'https' else ''
    return f'ra_sesion={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age={SESSION_SECONDS}{secure}'


def cookie_borrada():
    return 'ra_sesion=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0'
