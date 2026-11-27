"""
Servicio de soporte técnico con Gemini.

Recibe la consulta de un cliente y devuelve un JSON estricto con:
  - categoria: "incidencia_envio" | "devolucion" | "consulta_producto" | "otro"
  - prioridad: "alta" | "media" | "baja"
  - respuesta_sugerida: borrador de respuesta cordial en español

Uso:
    python soporte.py "Mi pedido lleva 10 días sin llegar"
    python soporte.py            (modo interactivo)
"""

import json
import random
import sys
import time
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field

# --- 1. Configuración segura: la API key SOLO se lee del archivo .env ---------
# Se usa dotenv_values() y no os.getenv(): así la clave sale obligatoriamente del
# archivo .env del proyecto y nunca de variables del sistema puestas a mano.
RUTA_ENV = Path(__file__).resolve().parent.parent / ".env"

if not RUTA_ENV.is_file():
    sys.exit(f"Error: no existe {RUTA_ENV}. Copia .env.example como .env y pon tu clave.")

CONFIG = dotenv_values(RUTA_ENV)
API_KEY = (CONFIG.get("GEMINI_API_KEY") or "").strip()
MODELO = (CONFIG.get("GEMINI_MODEL") or "gemini-3.1-flash-lite").strip()

if not API_KEY or API_KEY == "tu_api_key_aqui":
    sys.exit("Error: GEMINI_API_KEY está vacía en el archivo .env.")

client = genai.Client(api_key=API_KEY)


# --- 2. JSON Schema: los enums obligan a Gemini a usar solo estos valores -----
class ClasificacionConsulta(BaseModel):
    categoria: Literal["incidencia_envio", "devolucion", "consulta_producto", "otro"]
    prioridad: Literal["alta", "media", "baja"]
    respuesta_sugerida: str = Field(
        description="Borrador de respuesta cordial y profesional en español para el cliente."
    )


INSTRUCCIONES = """Eres el asistente de atención al cliente de una empresa de comercio internacional.
Analiza la consulta del cliente (puede estar en español o en inglés) y:
1. Clasifícala en una categoría.
2. Asigna una prioridad:
   - alta: pedido perdido o dañado, cobro incorrecto, cliente muy molesto o urgencia.
   - media: devoluciones, retrasos moderados, problemas que necesitan gestión.
   - baja: dudas generales o información sobre productos.
3. Redacta un borrador de respuesta cordial, SIEMPRE en español, firmado como
   "El equipo de Atención al Cliente". No inventes datos (números de pedido, fechas, importes)."""


# --- 3. Errores temporales: retroceso exponencial con jitter -----------------
CODIGOS_REINTENTABLES = {429, 500, 502, 503, 504}
MAX_INTENTOS = 5
ESPERA_BASE = 1.0    # segundos
ESPERA_MAXIMA = 30.0  # segundos


ERRORES_DE_RED = {"ConnectionError", "TimeoutError", "TransportError", "ConnectError",
                   "TimeoutException", "ReadTimeout", "ConnectTimeout", "Timeout"}


def es_error_temporal(error: Exception) -> bool:
    """Se reintentan los errores pasajeros:
    - 429 (límite de cuota) y 5xx (fallo del servidor de Gemini).
    - Fallos de red (sin conexión, timeout), sea cual sea la librería HTTP del SDK.
    Los errores del cliente (400 clave inválida, 404 modelo...) NO se reintentan."""
    if isinstance(error, errors.APIError):
        return error.code in CODIGOS_REINTENTABLES
    nombres = {clase.__name__ for clase in type(error).__mro__}
    return bool(nombres & ERRORES_DE_RED)


def describir(error: Exception) -> str:
    return str(error.code) if isinstance(error, errors.APIError) else type(error).__name__


def calcular_espera(intento: int) -> float:
    """Exponencial: 1s, 2s, 4s, 8s... (con tope) + jitter aleatorio ("full jitter").
    El jitter evita que muchos clientes reintenten todos a la vez."""
    exponencial = min(ESPERA_MAXIMA, ESPERA_BASE * (2 ** intento))
    return random.uniform(0, exponencial)


def con_reintentos(funcion, *args, **kwargs):
    for intento in range(MAX_INTENTOS):
        try:
            return funcion(*args, **kwargs)
        except Exception as error:
            ultimo_intento = intento == MAX_INTENTOS - 1
            if not es_error_temporal(error) or ultimo_intento:
                raise
            espera = calcular_espera(intento)
            print(
                f"[aviso] Error temporal ({describir(error)}). Reintento {intento + 1}/{MAX_INTENTOS - 1} "
                f"en {espera:.2f}s...",
                file=sys.stderr,
            )
            time.sleep(espera)


# --- 4. Llamada a Gemini -------------------------------------------------------
def llamar_gemini(mensaje: str) -> str:
    respuesta = client.models.generate_content(
        model=MODELO,
        contents=f"Consulta del cliente:\n{mensaje}",
        config=types.GenerateContentConfig(
            system_instruction=INSTRUCCIONES,
            response_mime_type="application/json",   # fuerza JSON
            response_schema=ClasificacionConsulta,   # fuerza la estructura y los enums
            temperature=0.3,
        ),
    )
    return respuesta.text


def procesar_consulta(mensaje: str) -> dict:
    """Devuelve un dict validado con categoria, prioridad y respuesta_sugerida."""
    if not mensaje or not mensaje.strip():
        raise ValueError("La consulta está vacía.")

    texto_json = con_reintentos(llamar_gemini, mensaje.strip())
    # Segunda barrera: validamos con Pydantic por si llega algo fuera del schema
    resultado = ClasificacionConsulta.model_validate_json(texto_json)
    return resultado.model_dump()


# --- 5. Punto de entrada --------------------------------------------------------
def main():
    if len(sys.argv) > 1:
        consultas = [" ".join(sys.argv[1:])]
    else:
        print("Escribe la consulta del cliente (o 'salir'):")
        consultas = iter(lambda: input("> "), "salir")

    for consulta in consultas:
        try:
            resultado = procesar_consulta(consulta)
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
        except errors.APIError as error:
            print(f"Error de la API de Gemini ({error.code}): {error.message}", file=sys.stderr)
        except Exception as error:
            # El programa no se cae: informa del error y sigue con la siguiente consulta
            print(f"Error ({type(error).__name__}): {error}", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nHasta luego.")
