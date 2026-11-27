# Traductor offline + Soporte técnico con Gemini

Prueba de concepto para el panel de administración de una empresa de comercio internacional.

## 1. Frontend: traductor offline (`frontend/`)

Traduce inglés ⇄ español **en el navegador**, sin coste de API ni carga en el servidor.

- `@huggingface/transformers` cargado por CDN.
- Modelos `Xenova/opus-mt-en-es` y `Xenova/opus-mt-es-en` con el patrón `pipeline("translation", ...)`.
- Detecta WebGPU (`navigator.gpu.requestAdapter()`) y lo usa si está disponible. Si no hay WebGPU, o si falla al cargar el modelo o al traducir, cambia a WASM automáticamente (el indicador de la cabecera muestra cuál se está usando).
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
- Errores temporales (429, 500, 502, 503, 504 y fallos de red o timeout): reintentos con **retroceso exponencial + jitter** ("full jitter": espera aleatoria entre 0 y 1, 2, 4, 8 s…, con tope de 30 s y máximo 5 intentos). Los errores no temporales (por ejemplo, 400 o 404) no se reintentan.

**Cómo ejecutarlo:**

```bash
pip install -r requirements.txt
cp .env.example .env        # y pon tu clave en GEMINI_API_KEY
cd backend
python soporte.py "My order arrived broken and I want a refund"
python soporte.py           # modo interactivo
```

## Seguridad

- La API key se lee **obligatoriamente** del archivo `.env` de la raíz del proyecto con `python-dotenv` (`dotenv_values`), no de variables del sistema. Si falta el `.env` o la clave, el programa se detiene con un aviso.
- La clave nunca aparece en el código ni en el frontend: el traductor no usa ninguna API externa.
- `.env` está en `.gitignore`. Se incluye `.env.example` como plantilla.

## Rúbrica: dónde se cumple cada punto

| Criterio | Dónde está |
|---|---|
| Transformers.js vía CDN | `frontend/app.js`, línea 2 (`import ... from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@3"`) |
| Modelos en-es y es-en con `pipeline` | `frontend/app.js`: `MODELOS` y `obtenerTraductor()` |
| WebGPU con fallback a WASM | `frontend/app.js`: `detectarDispositivo()` y los `catch` de `obtenerTraductor()` y `traducir()` |
| Estados de carga/progreso | `frontend/app.js`: `onProgreso()` ("Cargando modelo... X%") y `traducir()` ("Traduciendo...") |
| Botón para cambiar idioma, campo de texto, botón de traducir, caja de resultado | `frontend/index.html` |
| Librería oficial `google-genai` y modelo ligero | `backend/soporte.py`: `genai.Client` y `GEMINI_MODEL=gemini-3.1-flash-lite` |
| JSON estricto con JSON Schema y enums exactos | `backend/soporte.py`: clase `ClasificacionConsulta` + `response_mime_type` + `response_schema`, y validación final con Pydantic |
| Retroceso exponencial con jitter | `backend/soporte.py`: `calcular_espera()` y `con_reintentos()` |
| API key desde `.env` con python-dotenv | `backend/soporte.py`: bloque 1 (`dotenv_values`) |
| `.env` fuera del repositorio y `.env.example` incluido | `.gitignore` y `.env.example` |
