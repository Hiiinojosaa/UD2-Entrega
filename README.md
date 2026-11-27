# Traductor offline + Soporte técnico con Gemini

Prueba de concepto para el panel de administración de una empresa de comercio internacional.

## 1. Frontend: traductor offline (`frontend/`)

Traduce inglés ⇄ español **en el navegador**, sin coste de API ni carga en el servidor.

- `@huggingface/transformers` cargado por CDN.
- Modelos `Xenova/opus-mt-en-es` y `Xenova/opus-mt-es-en` con el patrón `pipeline("translation", ...)`.
- Detecta WebGPU (`navigator.gpu.requestAdapter()`) y, si no hay o falla al cargar, usa WASM.
- Estados: "Cargando modelo... X%", "Traduciendo...", resultado y errores.

**Cómo probarlo:** los módulos ES necesitan un servidor local (no vale abrir el HTML con doble clic):

```bash
cd frontend
python -m http.server 8000
```

Abre http://localhost:8000. La primera traducción descarga el modelo (puede tardar un poco) y queda en caché del navegador.

## 2. Backend: servicio de soporte (`backend/soporte.py`)

Analiza la consulta de un cliente con Gemini y devuelve **JSON estricto**:

```json
{
  "categoria": "incidencia_envio | devolucion | consulta_producto | otro",
  "prioridad": "alta | media | baja",
  "respuesta_sugerida": "Borrador cordial en español"
}
```

- Librería oficial `google-genai`, modelo ligero `gemini-3.1-flash-lite`.
- Salida forzada con `response_mime_type="application/json"` y `response_schema` (modelo Pydantic con `Literal`, que se convierte en enums del JSON Schema). Después se valida otra vez con Pydantic.
- Errores temporales (429, 500, 502, 503, 504): reintentos con **retroceso exponencial + jitter** (máximo 5 intentos y tope de 30 s). Los errores no temporales (por ejemplo, 400) no se reintentan.

**Cómo ejecutarlo:**

```bash
pip install -r requirements.txt
cp .env.example .env        # y pon tu clave en GEMINI_API_KEY
cd backend
python soporte.py "My order arrived broken and I want a refund"
python soporte.py           # modo interactivo
```

## Seguridad

- La API key se lee **solo** desde `.env` con `python-dotenv`. Nunca aparece en el código ni en el cliente.
- `.env` está en `.gitignore`. Se incluye `.env.example` como plantilla.
