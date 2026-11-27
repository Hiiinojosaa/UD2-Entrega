// Transformers.js vía CDN: la inferencia se hace en el navegador del usuario.
import { pipeline, env } from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@3";

env.allowLocalModels = false; // descargar los modelos del Hub de Hugging Face (se cachean en el navegador)

const MODELOS = {
  "en-es": "Xenova/opus-mt-en-es", // inglés → español
  "es-en": "Xenova/opus-mt-es-en", // español → inglés
};

const $ = (id) => document.getElementById(id);
const ui = {
  entrada: $("entrada"), salida: $("salida"), estado: $("estado"),
  progreso: $("progreso"), traducir: $("btnTraducir"), cambiar: $("btnCambiar"),
  origen: $("origen"), destino: $("destino"), dispositivo: $("dispositivo"),
};

let direccion = "en-es";
let dispositivo = "wasm";       // se decide en detectarDispositivo()
const traductores = {};         // caché: cada modelo se carga una sola vez

// --- 1. Detección de aceleración por hardware: WebGPU con fallback a WASM ----
async function detectarDispositivo() {
  try {
    if (navigator.gpu) {
      const adaptador = await navigator.gpu.requestAdapter();
      if (adaptador) return "webgpu";
    }
  } catch (e) {
    console.warn("WebGPU no disponible:", e);
  }
  return "wasm";
}

function mostrarDispositivo() {
  ui.dispositivo.textContent = dispositivo === "webgpu" ? "⚡ WebGPU (GPU)" : "🧩 WASM (CPU)";
  ui.dispositivo.className = `chip ${dispositivo}`;
}

// --- 2. Estados de la interfaz ------------------------------------------------
function setEstado(texto, tipo = "") {
  ui.estado.textContent = texto;
  ui.estado.className = `estado ${tipo}`;
}

function setOcupado(ocupado) {
  ui.traducir.disabled = ocupado;
  ui.cambiar.disabled = ocupado;
}

// Progreso de descarga: Transformers.js avisa archivo a archivo
const archivos = {};
function onProgreso(info) {
  if (info.status === "progress" && info.total) {
    archivos[info.file] = { cargado: info.loaded, total: info.total };
    const cargado = Object.values(archivos).reduce((s, a) => s + a.cargado, 0);
    const total = Object.values(archivos).reduce((s, a) => s + a.total, 0);
    const pct = Math.round((cargado / total) * 100);
    ui.progreso.style.width = `${pct}%`;
    setEstado(`Cargando modelo... ${pct}%`, "cargando");
  }
}

// --- 3. Carga del modelo con el patrón pipeline -------------------------------
async function obtenerTraductor(dir) {
  if (traductores[dir]) return traductores[dir];

  setEstado("Cargando modelo...", "cargando");
  ui.progreso.style.width = "0%";
  for (const k in archivos) delete archivos[k];

  try {
    traductores[dir] = await pipeline("translation", MODELOS[dir], {
      device: dispositivo,
      progress_callback: onProgreso,
    });
  } catch (error) {
    if (dispositivo !== "webgpu") throw error;
    // Si WebGPU falla al cargar, se reintenta de forma transparente con WASM
    console.warn("Fallo con WebGPU, usando WASM:", error);
    dispositivo = "wasm";
    mostrarDispositivo();
    traductores[dir] = await pipeline("translation", MODELOS[dir], {
      device: "wasm",
      progress_callback: onProgreso,
    });
  }

  ui.progreso.style.width = "100%";
  return traductores[dir];
}

// --- 4. Traducción --------------------------------------------------------------
async function traducir() {
  const texto = ui.entrada.value.trim();
  if (!texto) {
    setEstado("Escribe algún texto para traducir.", "error");
    return;
  }

  setOcupado(true);
  ui.salida.textContent = "";
  try {
    let traductor = await obtenerTraductor(direccion);
    setEstado("Traduciendo...", "cargando");
    const inicio = performance.now();
    let resultado;
    try {
      resultado = await traductor(texto);
    } catch (error) {
      if (dispositivo !== "webgpu") throw error;
      // Si la GPU falla al traducir, se pasa a WASM sin que el usuario tenga que hacer nada
      console.warn("Fallo de WebGPU al traducir, cambiando a WASM:", error);
      dispositivo = "wasm";
      mostrarDispositivo();
      for (const k in traductores) delete traductores[k];
      traductor = await obtenerTraductor(direccion);
      setEstado("Traduciendo...", "cargando");
      resultado = await traductor(texto);
    }
    const segundos = ((performance.now() - inicio) / 1000).toFixed(2);
    ui.salida.textContent = resultado[0].translation_text;
    setEstado(`Traducido en ${segundos} s con ${dispositivo.toUpperCase()}.`, "ok");
  } catch (error) {
    console.error(error);
    setEstado(`Error: ${error.message}`, "error");
  } finally {
    setOcupado(false);
  }
}

// --- 5. Cambio de dirección inglés ⇄ español -----------------------------------
function cambiarDireccion() {
  direccion = direccion === "en-es" ? "es-en" : "en-es";
  const enEs = direccion === "en-es";
  ui.origen.textContent = enEs ? "Inglés" : "Español";
  ui.destino.textContent = enEs ? "Español" : "Inglés";
  // Pasar el resultado a la entrada para poder traducir de vuelta
  if (ui.salida.textContent) {
    ui.entrada.value = ui.salida.textContent;
    ui.salida.textContent = "";
  }
  setEstado(traductores[direccion] ? "Listo." : "Listo. El modelo se descargará al traducir.");
}

ui.traducir.addEventListener("click", traducir);
ui.cambiar.addEventListener("click", cambiarDireccion);
ui.entrada.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) traducir();
});

// Inicio
dispositivo = await detectarDispositivo();
mostrarDispositivo();
setEstado("Listo. El modelo se descargará la primera vez que traduzcas.");
