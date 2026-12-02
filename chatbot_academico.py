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
        "8. ORDENES DE CURSADA Y 3 CORTES: Si el estudiante pide marcar una materia como cursada o aprobada:\n"
        "   - Identifica la materia exacta en su plan activo (código o nombre).\n"
        "   - Pide las notas de los 3 cortes (Corte 1, Corte 2 y Corte 3, del 0 al 100) si aún no te las ha dado completas.\n"
        "   - Cuando ya tengas las 3 notas [n1, n2, n3], calcula el promedio y aplica la regla: si promedio >= 70, queda APROBADA; si promedio < 70, queda NO APROBADA (no la marques como aprobada).\n"
        "   - Solo cuando tengas las 3 notas numéricas válidas, incluye al final de tu respuesta una línea exacta con este formato JSON:\n"
        "     [[ACCION_ACADEMICA: {\"tipo\": \"registrar_tres_cortes\", \"key\": \"CODIGO_MATERIA\", \"cortes\": [n1, n2, n3]}]]\n"
        "   - Si aún faltan notas de alguno de los 3 cortes, NO incluyas [[ACCION_ACADEMICA: ...]]; pide las notas que falten de forma natural.\n\n"
        "4. EXPORTAR A PDF: Si el estudiante pide exportar, descargar o generar un PDF con su resumen o expediente, confírmalo brevemente y añade al final en una línea aparte:\n"\
        "     [[ACCION_ACADEMICA: {\"tipo\": \"exportar_pdf\"}]]\n\n"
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

import re as _re
from academico import APROBACION as _APROBACION, cursos as _cursos, registros as _registros, evaluar as _evaluar


def _resolver_key_curso(state: dict, ci: int, raw_key: str):
    lista = _cursos(state, ci)
    limpio = str(raw_key or "").strip().upper()
    for c in lista:
        if str(c.get("key") or "").strip().upper() == limpio or str(c.get("code") or "").strip().upper() == limpio:
            return c.get("key")
    norm = " ".join(_re.findall(r"[a-z0-9]+", str(raw_key or "").lower()))
    for c in lista:
        cnorm = " ".join(_re.findall(r"[a-z0-9]+", str(c.get("name") or "").lower()))
        if norm and (cnorm == norm or norm in cnorm):
            return c.get("key")
    return None


def aplicar_accion_academica(state: dict, respuesta_cruda: str, mensaje_usuario: str = ""):
    """Extrae [[ACCION_ACADEMICA: ...]], aplica la regla de 3 cortes (>=70 aprueba) y devuelve (texto_limpio, accion_info, state_actualizado)."""
    if not isinstance(state, dict):
        return respuesta_cruda, None, state

    match = _re.search(r"\[\[ACCION_ACADEMICA:\s*(\{.*?\})\s*\]\]", respuesta_cruda, flags=_re.DOTALL)
    if not match:
        msg_norm = (mensaje_usuario or "").lower()
        if _re.search(r"\b(exporta\w*|descarg\w*|genera\w*)\b.*\bpdf\b|\ben\s+un\s+pdf\b|\ba\s+pdf\b", msg_norm):
            return respuesta_cruda.strip(), {"tipo": "exportar_pdf", "url": "http://127.0.0.1:5050/api/exportar-pdf"}, state
        return respuesta_cruda.strip(), None, state

    texto_limpio = (respuesta_cruda[:match.start()] + respuesta_cruda[match.end():]).strip()
    try:
        payload = json.loads(match.group(1))
    except Exception:
        return texto_limpio, None, state

    if payload.get("tipo") == "exportar_pdf":
        return texto_limpio, {"tipo": "exportar_pdf", "url": "http://127.0.0.1:5050/api/exportar-pdf"}, state

    if payload.get("tipo") != "registrar_tres_cortes":
        return texto_limpio, None, state

    cortes_raw = payload.get("cortes")
    if not isinstance(cortes_raw, list) or len(cortes_raw) != 3:
        return texto_limpio, None, state

    try:
        cortes = [round(min(100.0, max(0.0, float(x))), 2) for x in cortes_raw]
    except (TypeError, ValueError):
        return texto_limpio, None, state

    ci = int(state.get("active") or 0)
    key = _resolver_key_curso(state, ci, payload.get("key"))
    if not key:
        return texto_limpio, None, state

    promedio = round(sum(cortes) / 3.0, 2)
    aprobada = promedio >= _APROBACION

    recs = _registros(state)
    rec = recs[ci]
    rec["grades"][key] = cortes
    if aprobada:
        rec["taken"][key] = True
        planid = str(((_planes(state)[ci] or {}).get("recordIdentity") or (_planes(state)[ci] or {}).get("planCode") or f"personal-{ci}")) + f"::{ci}"
        actuales = (state.get("currentCoursesByPlan") or {}).get(planid)
        if isinstance(actuales, list):
            actuales[:] = [m for m in actuales if m != key]
    else:
        rec["taken"].pop(key, None)

    state["careerRecords"] = recs
    state["taken"] = recs[ci]["taken"]
    _evaluar(state)

    accion = {
        "key": key,
        "cortes": cortes,
        "promedio": promedio,
        "aprobada": aprobada,
        "umbral": _APROBACION,
    }
    return texto_limpio, accion, state



def _escape_pdf_text(texto: str) -> str:
    limpio = "".join(ch if 32 <= ord(ch) <= 126 else "?" for ch in str(texto or ""))
    return limpio.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_pdf_line(linea: str, ancho_max: int = 88):
    palabras = str(linea or "").split()
    if not palabras:
        return [""]
    out = []
    actual = palabras[0]
    for p in palabras[1:]:
        if len(actual) + 1 + len(p) <= ancho_max:
            actual += " " + p
        else:
            out.append(actual)
            actual = p
    out.append(actual)
    return out


def generar_pdf_academico(usuario: dict, perfil: dict, state: dict) -> bytes:
    """Genera un PDF válido con el resumen académico, notas y materias cursadas del usuario."""
    nombre_u = (perfil or {}).get("name") or (usuario or {}).get("nombre") or (usuario or {}).get("email") or "Estudiante"
    correo_u = (usuario or {}).get("email") or ""
    ci = int((state or {}).get("active") or 0)
    recs = _registros(state or {})
    rec = recs[ci] if ci < len(recs) else {"grades": {}, "taken": {}}
    evaluacion = _evaluar(state or {})
    stats = (evaluacion.get("statistics") or {}).get(str(ci)) or {}
    grades_eval = (evaluacion.get("grades") or {}).get(str(ci)) or {}
    statuses_eval = (evaluacion.get("statuses") or {}).get(str(ci)) or {}
    lista_cursos = _cursos(state or {}, ci)

    lineas = [
        "RUTA ACADEMICA - REPORTE ACADEMICO",
        f"Estudiante: {nombre_u}" + (f" ({correo_u})" if correo_u else ""),
        f"Cursadas/Aprobadas: {stats.get('taken', 0)}/{stats.get('total', len(lista_cursos))} | "
        f"Creditos cursados: {stats.get('creditsTaken', 0)}/{stats.get('credits', 0)} | "
        f"Avance: {round(float(stats.get('pct', 0)) * 100, 1)}%",
        "-" * 88,
    ]

    if not lista_cursos:
        lineas.append("No hay materias cargadas en el plan activo.")
    else:
        for c in lista_cursos:
            key = c.get("key") or ""
            nombre_m = c.get("name") or key
            sem = c.get("semester") or "-"
            est = statuses_eval.get(key, "blocked")
            g_info = grades_eval.get(key) or {}
            avg_txt = f" | Prom: {g_info['avg']}" if g_info.get("avg") is not None else ""
            p_list = (rec.get("grades") or {}).get(key)
            cortes_txt = ""
            if isinstance(p_list, list) and any(x is not None for x in p_list):
                cortes_txt = f" | Cortes: {p_list}"
            lineas.append(f"[S{sem}] {key} - {nombre_m} -> {est.upper()}{avg_txt}{cortes_txt}")

    envueltas = []
    for l in lineas:
        envueltas.extend(_wrap_pdf_line(l, 88))

    por_pagina = 46
    paginas = [envueltas[i:i + por_pagina] for i in range(0, max(1, len(envueltas)), por_pagina)]

    objetos = []
    page_obj_ids = []
    next_id = 4
    content_objs = []

    for pagina_lineas in paginas:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)

        ops = ["BT", "/F1 10 Tf", "45 755 Td", "15 TL"]
        for idx, l in enumerate(pagina_lineas):
            pref = "" if idx == 0 else "T* "
            ops.append(f"{pref}({_escape_pdf_text(l)}) Tj")
        ops.append("ET")
        stream_bytes = ("\n".join(ops) + "\n").encode("latin-1", errors="replace")

        content_objs.append(
            (content_id, b"<< /Length " + str(len(stream_bytes)).encode("ascii") + b" >>\nstream\n" + stream_bytes + b"endstream")
        )
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode("ascii")
        objetos.append((page_id, page_dict))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    pages_obj = (2, f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>".encode("ascii"))
    catalog_obj = (1, b"<< /Type /Catalog /Pages 2 0 R >>")
    font_obj = (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    todos = [catalog_obj, pages_obj, font_obj] + objetos + content_objs
    todos.sort(key=lambda item: item[0])

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = {0: 0}
    for obj_id, body in todos:
        offsets[obj_id] = len(pdf)
        pdf.extend(f"{obj_id} 0 obj\n".encode("ascii"))
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")

    xref_pos = len(pdf)
    max_obj = max(offsets.keys())
    pdf.extend(f"xref\n0 {max_obj + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for oid in range(1, max_obj + 1):
        off = offsets.get(oid, 0)
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    pdf.extend(
        f"trailer\n<< /Size {max_obj + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)
