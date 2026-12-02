(() => {
  'use strict';

  const API_CHAT = 'http://127.0.0.1:5050/api/chat';
  const STORE_KEY = 'rutaAcademica.v3.local';
  const API_KEY_STORAGE = 'rutaAcademica.geminiKey';

  const history = [];
  let isOpen = false;
  let showKeyBar = false;
  let sending = false;

  // Inyectar interfaz flotante de forma autónoma
  const container = document.createElement('div');
  container.id = 'ra-chatbot-root';
  container.innerHTML = `
    <button type="button" class="ra-chat-fab" id="raChatFab" aria-label="Abrir asistente académico" title="Asistente Académico IA">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
      </svg>
    </button>
    <section class="ra-chat-panel" id="raChatPanel" aria-label="Asistente Académico">
      <header class="ra-chat-header">
        <div>
          <h3>Asistente Ruta Académica</h3>
          <small>Consulta libre sobre tu malla, notas y requisitos</small>
        </div>
        <div class="ra-chat-header-actions">
          <button type="button" class="ra-chat-icon-btn" id="raChatKeyToggle" title="Configurar API Key">🔑</button>
          <button type="button" class="ra-chat-icon-btn" id="raChatClose" title="Cerrar">✕</button>
        </div>
      </header>
      <div class="ra-chat-keybar" id="raChatKeyBar" hidden>
        <input type="password" id="raChatApiKey" placeholder="Pega tu Gemini API Key (opcional si está en el servidor)">
      </div>
      <div class="ra-chat-messages" id="raChatMessages" role="log" aria-live="polite">
        <div class="ra-chat-msg bot">Hola. Leo tu plan de estudios, materias aprobadas y prerrequisitos en tiempo real. Pregúntame lo que necesites sobre tu carrera.</div>
      </div>
      <form class="ra-chat-form" id="raChatForm">
        <input type="text" id="raChatInput" autocomplete="off" placeholder="Escribe tu pregunta libremente..." required>
        <button type="submit" class="ra-chat-send" id="raChatSend">Enviar</button>
      </form>
    </section>
  `;
  document.body.appendChild(container);

  const fab = document.getElementById('raChatFab');
  const panel = document.getElementById('raChatPanel');
  const closeBtn = document.getElementById('raChatClose');
  const keyToggle = document.getElementById('raChatKeyToggle');
  const keyBar = document.getElementById('raChatKeyBar');
  const keyInput = document.getElementById('raChatApiKey');
  const messagesBox = document.getElementById('raChatMessages');
  const form = document.getElementById('raChatForm');
  const input = document.getElementById('raChatInput');
  const sendBtn = document.getElementById('raChatSend');

  try {
    keyInput.value = localStorage.getItem(API_KEY_STORAGE) || '';
  } catch {}

  keyInput.addEventListener('input', () => {
    try { localStorage.setItem(API_KEY_STORAGE, keyInput.value.trim()); } catch {}
  });

  function togglePanel(force) {
    isOpen = typeof force === 'boolean' ? force : !isOpen;
    panel.classList.toggle('open', isOpen);
    if (isOpen) setTimeout(() => input.focus(), 100);
  }

  fab.addEventListener('click', () => togglePanel());
  closeBtn.addEventListener('click', () => togglePanel(false));
  keyToggle.addEventListener('click', () => {
    showKeyBar = !showKeyBar;
    keyBar.hidden = !showKeyBar;
    if (showKeyBar) keyInput.focus();
  });

  function appendMessage(text, sender, isTyping = false) {
    const div = document.createElement('div');
    div.className = `ra-chat-msg ${sender}${isTyping ? ' typing' : ''}`;
    div.textContent = text;
    messagesBox.appendChild(div);
    messagesBox.scrollTop = messagesBox.scrollHeight;
    return div;
  }

  function getLiveAcademicState() {
    // Prioriza el estado vivo en localStorage; si no existe usa el bootstrap del servidor
    try {
      const raw = localStorage.getItem(STORE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === 'object') return parsed;
      }
    } catch {}
    if (window.RutaBootstrapState && typeof window.RutaBootstrapState === 'object') {
      return window.RutaBootstrapState;
    }
    return null;
  }

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (sending) return;
    const text = input.value.trim();
    if (!text) return;

    input.value = '';
    appendMessage(text, 'user');
    const typingEl = appendMessage('Analizando tu malla académica...', 'bot', true);

    sending = true;
    sendBtn.disabled = true;

    try {
      const response = await fetch(API_CHAT, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          mensaje: text,
          historial: history,
          state: getLiveAcademicState(),
          apiKey: keyInput.value.trim()
        })
      });

      const data = await response.json();
      typingEl.remove();

      if (!response.ok || !data.ok) {
        appendMessage(data.error || 'Ocurrió un error al consultar el asistente.', 'bot');
        return;
      }

      const debeRecargar = Boolean(data.accion);
      if (data.state && typeof data.state === 'object') {
        try {
          localStorage.setItem(STORE_KEY, JSON.stringify(data.state));
          window.RutaBootstrapState = data.state;
        } catch {}
      }
      appendMessage(data.respuesta, 'bot');
      if (data.accion && data.accion.tipo === 'exportar_pdf') {
        if (typeof window.exportPlanPDF === 'function') {
          window.exportPlanPDF();
        } else {
          const pdfUrl = data.accion.url || 'http://127.0.0.1:5050/api/exportar-pdf';
          fetch(pdfUrl, { credentials: 'include' })
            .then((r) => r.ok ? r.blob() : Promise.reject(new Error('No se pudo generar el PDF')))
            .then((blob) => {
              const urlObj = URL.createObjectURL(blob);
              const a = document.createElement('a');
              a.href = urlObj;
              a.download = 'ruta-academica-reporte.pdf';
              document.body.appendChild(a);
              a.click();
              a.remove();
              setTimeout(() => URL.revokeObjectURL(urlObj), 2000);
            })
            .catch(() => {
              appendMessage('No pude descargar el PDF automáticamente. Revisa que hayas iniciado sesión.', 'bot');
            });
        }
      } else if (debeRecargar) {
        setTimeout(() => {
          window.location.reload();
        }, 700);
      }
      history.push({ role: 'user', text });
      history.push({ role: 'model', text: data.respuesta });
    } catch (err) {
      typingEl.remove();
      appendMessage('No se pudo conectar con servidor.py (puerto 5000). Verifica que el backend esté encendido y hayas iniciado sesión.', 'bot');
    } finally {
      sending = false;
      sendBtn.disabled = false;
      input.focus();
    }
  });
})();