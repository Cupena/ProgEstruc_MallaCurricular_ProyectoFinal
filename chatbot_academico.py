"""Módulo de Chatbot Académico con Context Injection dinámico (sin dependencias externas)."""
import json
import os
import urllib.request
import urllib.error
from academico import evaluar, cursada, registros, cursos, _planes
from grafo_requisitos import crear_grafo, requisitos_pendientes, ruta_requisitos, dependientes_directas

# Configura tu API Key como variable de entorno: export GEMINI_API_KEY="tu_clave"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = "gemini-3.5-flash-lite"


def construir_contexto_academico(usuario: dict, perfil: dict, state: dict) -> str:
    """Construye una fotografía textual exacta del estado académico actual del estudiante."""
    if not isinstance(state, dict):
        state = {}

    eval_data = evaluar(state)
    records = registros(state)
    planes = _planes(state)
    active_idx = int(state.get("active") or 0)
    current_by_plan = state.get("currentCoursesByPlan") or {}

    lineas = [
        "=== DATOS DEL ESTUDIANTE ===",
        f"Nombre: {perfil.get('name') or usuario.get('nombre') or 'Estudiante'}",
        f"Correo: {usuario.get('correo') or 'No especificado'}",
        f"Semestre declarado en perfil: {perfil.get('semester') or 'No especificado'}",
        f"Estado académico: {perfil.get('status') or 'No especificado'}",
        f"Carrera activa en pantalla: Espacio {active_idx + 1}",
        ""
    ]

    planes_cargados = 0
    for ci, plan in enumerate(planes):
        if not plan:
            continue
        planes_cargados += 1
        nombre_carrera = plan.get("name") or f"Carrera {ci + 1}"
        plan_code = plan.get("planCode") or "Sin código"
        lista_cursos = cursos(state, ci)
        grafo = crear_grafo(lista_cursos)
        stats = eval_data["statistics"].get(str(ci), {})
        statuses = eval_data["statuses"].get(str(ci), {})
        grades = eval_data["grades"].get(str(ci), {})

        aprobadas_set = {c["key"] for c in lista_cursos if c.get("key") and cursada(state, records, c["key"], ci)}

        # Detectar materias marcadas como "Cursando"
        cursando_keys = set()
        for k_plan, lista_k in current_by_plan.items():
            if k_plan.endswith(f"::{ci}") and isinstance(lista_k, list):
                cursando_keys.update(lista_k)

        lineas.append(f"=== PLAN {ci + 1}: {nombre_carrera} (Código: {plan_code}) ===")
        lineas.append(
            f"Resumen: {stats.get('taken', 0)}/{stats.get('total', 0)} aprobadas "
            f"({round(stats.get('pct', 0) * 100, 1)}%), "
            f"{stats.get('available', 0)} disponibles, {stats.get('blocked', 0)} bloqueadas. "
            f"Créditos: {stats.get('creditsTaken', 0)}/{stats.get('credits', 0)}."
        )
        lineas.append("Detalle de asignaturas (Semestre | Código | Nombre | Estado | Nota | Requisitos | Abre a):")

        for c in sorted(lista_cursos, key=lambda x: (int(x.get("semester") or 1), str(x.get("code") or ""))):
            key = c.get("key", "")
            code = c.get("code", key)
            name = c.get("name", "Sin nombre")
            sem = c.get("semester", 1)
            cr = c.get("credits", 0)
            st = statuses.get(key, "blocked")

            if key in cursando_keys and st != "taken":
                estado_txt = "CURSANDO ACTUALMENTE"
            elif st == "taken":
                estado_txt = "APROBADA"
            elif st == "available":
                estado_txt = "DISPONIBLE (puede inscribirla)"
            else:
                pend = requisitos_pendientes(grafo, key, aprobadas_set)
                estado_txt = f"BLOQUEADA (faltan: {', '.join(pend)})"

            g_info = grades.get(key)
            nota_txt = f"{g_info['avg']}% ({g_info['status']})" if g_info and g_info.get("avg") is not None else "Sin nota"

            reqs = c.get("prereqs") or []
            reqs_txt = ", ".join(reqs) if reqs else "Ninguno"

            desbloquea = dependientes_directas(grafo, key)
            desb_txt = ", ".join(desbloquea) if desbloquea else "Ninguna"

            lineas.append(
                f"- Sem {sem} | {code} ({key}): {name} [{cr} cr] -> {estado_txt} | Nota: {nota_txt} | Req: [{reqs_txt}] | Abre: [{desb_txt}]"
            )
        lineas.append("")

    if planes_cargados == 0:
        lineas.append("AVISO: El estudiante aún no tiene ninguna malla curricular cargada en el sistema.")

    return "\n".join(lineas)


def consultar_chatbot(mensaje_usuario: str, historial: list, usuario: dict, perfil: dict, state: dict, api_key: str = "") -> str:
    """Envía la pregunta libre del usuario junto con el contexto académico real a Gemini."""
    clave = (api_key or GEMINI_API_KEY).strip()
    if not clave:
        raise ValueError("Falta configurar GEMINI_API_KEY en el servidor (o enviarla en la configuración).")

    mensaje = str(mensaje_usuario or "").strip()
    if not mensaje:
        raise ValueError("El mensaje no puede estar vacío.")

    contexto_academico = construir_contexto_academico(usuario, perfil, state)

    system_instruction = (
        "Eres el Asesor Académico Inteligente integrado en 'Ruta Académica' (Universidad Americana - UAM). "
        "Tu función es responder cualquier consulta abierta del estudiante basándote ESTRICTAMENTE en los datos reales "
        "de su expediente y malla curricular que se te proporcionan a continuación.\n\n"
        "REGLAS ESTRICTAS:\n"
        "1. Nunca inventes materias, códigos, notas ni prerrequisitos que no estén en el contexto.\n"
        "2. Si el estudiante pregunta qué materias puede llevar, revisa las marcadas como 'DISPONIBLE' y considera el ciclo (par/impar) si lo menciona.\n"
        "3. Si pregunta qué requisitos tiene una clase o qué abre una materia, usa exactamente los campos 'Req' y 'Abre' del contexto.\n"
        "4. Si aún no ha cargado una malla curricular, indícale amablemente que suba su PDF o elija una malla en la pestaña 'Inicio'.\n"
        "5. Habla en español de forma natural, cercana y conversacional, como un asesor universitario real.\n"
        "6. NO uses formato Markdown (nada de asteriscos **, *, #, guiones de lista ni corchetes). Escribe en párrafos cortos y fluidos; si enumeras varias materias, sepáralas con comas o saltos de línea simples.\n"
        "7. Evita sonar como ficha técnica: no repitas estados en mayúsculas (di 'ya la tienes disponible' en vez de 'en estado DISPONIBLE') y responde directo a lo que te preguntan sin relleno innecesario.\n\n"
        f"{contexto_academico}"
    )

    # Construir historial conversacional para mantener contexto de seguimiento
    contents = []
    for turno in (historial or [])[-10:]:
        rol = "user" if turno.get("role") == "user" else "model"
        texto = str(turno.get("text") or "").strip()
        if texto:
            contents.append({"role": rol, "parts": [{"text": texto}]})

    contents.append({"role": "user", "parts": [{"text": mensaje}]})

    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.5,
            "maxOutputTokens": 1024
        }
    }

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={clave}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            candidatos = body.get("candidates") or []
            if not candidatos:
                raise RuntimeError("El modelo no devolvió una respuesta válida.")
            partes = candidatos[0].get("content", {}).get("parts") or []
            return "".join(p.get("text", "") for p in partes).strip()
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Error de API ({e.code}): {detalle[:200]}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"No se pudo conectar con el servicio de IA: {e.reason}") from e