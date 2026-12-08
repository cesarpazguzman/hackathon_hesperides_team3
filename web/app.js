// La página solo pinta lo que le llega de la API. Ninguna cuenta aquí: las hace Python.

const EJEMPLOS = [
  "¿Qué día es hoy?",
  "¿Cuánto ha cambiado la cifra A respecto a la B, en %?",
];

const $ = (id) => document.getElementById(id);
const numero = (v) => new Intl.NumberFormat("es-ES", { maximumFractionDigits: 2 }).format(v);

async function cargarPanel() {
  try {
    const r = await fetch("/api/panel");
    const panel = await r.json();
    $("titulo").textContent = panel.titulo;
    $("subtitulo").textContent = panel.subtitulo || "";
    $("generado").textContent = `Calculado el ${panel.generado}.`;
    $("cifras").replaceChildren(...panel.cifras.map((c) => {
      const div = document.createElement("div");
      div.className = "cifra";
      div.innerHTML = `<span class="nombre"></span><strong></strong><span class="suave"></span>`;
      div.children[0].textContent = c.nombre;
      div.children[1].textContent = `${numero(c.valor)} ${c.unidad}`;
      div.children[2].textContent = `${c.fecha} · ${c.fuente}`;
      return div;
    }));
  } catch (e) {
    $("titulo").textContent = "No se ha podido cargar el panel";
  }
}

function pintarTraza(r) {
  const herramientas = r.pasos.filter((p) => p.tipo === "herramienta");
  $("resumen-traza").textContent =
    `${herramientas.length} herramientas · ${r.tokens.entrada + r.tokens.salida} tokens · ${r.segundos} s · ${r.modelo || "—"}`;
  $("traza").replaceChildren(...r.pasos.map((p) => {
    const li = document.createElement("li");
    if (p.tipo === "herramienta") li.textContent = `${p.nombre}(${JSON.stringify(p.argumentos)}) → ${p.salida}`;
    else if (p.tipo === "aviso") li.textContent = `Aviso del arnés: ${p.texto}`;
    else li.textContent = `Respuesta${p.cifras_sin_respaldo.length ? " con cifras sin respaldo: " + p.cifras_sin_respaldo.join(", ") : " comprobada"}`;
    return li;
  }));
}

async function preguntar(evento) {
  evento.preventDefault();
  const boton = evento.submitter || document.querySelector("button");
  boton.disabled = true;
  $("respuesta").hidden = false;
  $("sello").className = "";
  $("sello").textContent = "Pensando…";
  $("texto").textContent = "";
  $("traza").replaceChildren();
  $("resumen-traza").textContent = "";
  try {
    const r = await fetch("/api/preguntar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pregunta: $("pregunta").value }),
    });
    const datos = await r.json();
    if (!r.ok) throw new Error(datos.error || `Error ${r.status}`);
    $("sello").className = datos.verificada ? "ok" : "aviso";
    $("sello").textContent = datos.verificada
      ? "✓ Cada cifra sale de una herramienta"
      : `⚠ Sin verificar${datos.cifras_sin_respaldo.length ? ": " + datos.cifras_sin_respaldo.join(", ") : ""}`;
    $("texto").textContent = datos.respuesta;
    pintarTraza(datos);
  } catch (e) {
    $("sello").className = "aviso";
    $("sello").textContent = e.message;
  } finally {
    boton.disabled = false;
  }
}

$("ejemplos").replaceChildren(...EJEMPLOS.map((t) => {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "ejemplo";
  b.textContent = t;
  b.onclick = () => { $("pregunta").value = t; };
  return b;
}));
$("formulario").addEventListener("submit", preguntar);
cargarPanel();
