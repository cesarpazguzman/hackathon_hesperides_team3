// La página solo pinta lo que le llega de la API. Ninguna cuenta aquí: las hace Python.

// Preguntas del problema, distintas de las del banco (evaluation/questions.json) para no tocar la medición.
const EXAMPLES = [
  "Tengo 15.000 € para un año: ¿cuánto me queda neto en Letras, en un depósito y en la cuenta?",
  "Mi banco me ofrece un depósito al 3 % a un año: ¿me queda más que en Letras después de impuestos?",
  "Con 5.000 € en Letras a 12 meses, ¿gano o pierdo poder de compra con la inflación actual?",
];

const $ = (id) => document.getElementById(id);
const formatNumber = (v) => new Intl.NumberFormat("es-ES", { maximumFractionDigits: 2 }).format(v);

async function loadPanel() {
  try {
    const response = await fetch("/api/panel");
    const panel = await response.json();
    $("title").textContent = panel.title;
    $("subtitle").textContent = panel.subtitle || "";
    $("generated").textContent = `Calculado el ${panel.generated}.`;
    $("metrics").replaceChildren(...panel.metrics.map((m) => {
      const card = document.createElement("div");
      card.className = "metric";
      card.innerHTML = `<span class="name"></span><strong></strong><span class="muted"></span>`;
      card.children[0].textContent = m.name;
      card.children[1].textContent = `${formatNumber(m.value)} ${m.unit}`;
      card.children[2].textContent = `${m.date} · ${m.source}`;
      if (m.detail) {  // texto ya escrito por Python (scripts/precompute.py); aquí solo se pinta
        const detail = document.createElement("span");
        detail.className = "detail";
        detail.textContent = m.detail;
        card.children[1].after(detail);
      }
      return card;
    }));
  } catch (e) {
    $("title").textContent = "No se ha podido cargar el panel";
  }
}

function renderTrace(result) {
  const toolSteps = result.steps.filter((s) => s.type === "tool");
  $("trace-summary").textContent =
    `${toolSteps.length} herramientas · ${result.tokens.input + result.tokens.output} tokens · ${result.seconds} s · ${result.model || "—"}`;
  $("trace").replaceChildren(...result.steps.map((step) => {
    const item = document.createElement("li");
    if (step.type === "tool") item.textContent = `${step.name}(${JSON.stringify(step.arguments)}) → ${step.output}`;
    else if (step.type === "warning") item.textContent = `Aviso del arnés: ${step.text}`;
    else if (step.type === "review") item.textContent = step.verdict === "approved"
      ? "Revisor (A2A): aprobada"
      : `Revisor (A2A): ${step.objections.map((o) => `${o.claim} → ${o.reason}`).join("; ") || "sin veredicto"}`;
    else item.textContent = `Respuesta${step.unsupported_numbers.length ? " con cifras sin respaldo: " + step.unsupported_numbers.join(", ") : " comprobada"}`;
    return item;
  }));
}

// Quién habla con quién. Los segundos y los porcentajes llegan hechos de Python (core/agent.py): aquí solo se pintan.
const ACTORS = { analyst: "Analista", tools: "Herramientas", reviewer: "Revisor" };
const TIME_PARTS = [
  ["model", "model_seconds", "Modelo (analista y revisor)"],
  ["transport", "transport_seconds", "Mensajes MCP y A2A"],
  ["harness", "harness_seconds", "Resto (Python: verificar y preparar)"],
];
// ?sample en la URL: pinta web/sample-answer.json (de mentira) sin llamar a ningún modelo.
const SAMPLE = new URLSearchParams(location.search).has("sample");

function renderDialogue(dialogue) {
  $("dialogue").replaceChildren(...dialogue.map((message) => {
    const item = document.createElement("li");
    item.className = `message from-${message.from}`;
    item.innerHTML = `<span class="route"></span><span class="protocol"></span><span class="summary"></span><span class="seconds"></span>`;
    item.children[0].textContent = `${ACTORS[message.from] || message.from} → ${ACTORS[message.to] || message.to}`;
    item.children[1].textContent = `${message.protocol} · ${message.method}`;
    item.children[2].textContent = message.summary;
    item.children[3].textContent = message.model_seconds
      ? `${formatNumber(message.seconds)} s (su modelo: ${formatNumber(message.model_seconds)} s)`
      : message.method === "result" ? "" : `${formatNumber(message.seconds)} s`;
    return item;
  }));
}

function renderTiming(timing) {
  $("timing-total").textContent = `${formatNumber(timing.total_seconds)} s en total`;
  $("timing-bar").setAttribute("aria-label", TIME_PARTS
    .map(([key, , label]) => `${label}: ${formatNumber(timing.shares_pct[key])} %`).join("; "));
  $("timing-bar").replaceChildren(...TIME_PARTS.map(([key]) => {
    const segment = document.createElement("span");
    segment.className = `segment ${key}`;
    segment.style.width = `${timing.shares_pct[key]}%`;
    return segment;
  }));
  $("timing-legend").replaceChildren(...TIME_PARTS.map(([key, seconds, label]) => {
    const item = document.createElement("li");
    item.innerHTML = `<span class="swatch ${key}"></span><span></span>`;
    item.children[1].textContent =
      `${label}: ${formatNumber(timing[seconds])} s (${formatNumber(timing.shares_pct[key])} %)`;
    return item;
  }));
}

function renderConversation(result) {
  const show = Boolean(result.dialogue && result.dialogue.length && result.timing && result.timing.shares_pct);
  $("conversation").hidden = !show;
  if (!show) return;
  renderDialogue(result.dialogue);
  renderTiming(result.timing);
}

async function fetchAnswer(question) {
  if (SAMPLE) return fetch("sample-answer.json", { cache: "no-store" });
  return fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}

async function ask(event) {
  event.preventDefault();
  const button = event.submitter || document.querySelector("button");
  button.disabled = true;
  $("answer").hidden = false;
  $("badge").className = "";
  $("badge").textContent = "Pensando…";
  $("answer-text").textContent = "";
  $("trace").replaceChildren();
  $("trace-summary").textContent = "";
  $("conversation").hidden = true;
  try {
    const response = await fetchAnswer($("question").value);
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || `Error ${response.status}`);
    $("badge").className = result.sample ? "warning" : result.verified ? "ok" : "warning";
    $("badge").textContent = result.sample
      ? "Respuesta de MENTIRA para probar la pantalla: no la ha escrito ningún modelo"
      : result.verified
        ? "✓ Cada cifra sale de una herramienta"
        : `⚠ Sin verificar${result.unsupported_numbers.length ? ": " + result.unsupported_numbers.join(", ") : ""}`;
    $("answer-text").textContent = result.answer;
    renderConversation(result);
    renderTrace(result);
  } catch (e) {
    $("badge").className = "warning";
    $("badge").textContent = e.message;
  } finally {
    button.disabled = false;
  }
}

$("examples").replaceChildren(...EXAMPLES.map((text) => {
  const chip = document.createElement("button");
  chip.type = "button";
  chip.className = "example";
  chip.textContent = text;
  chip.onclick = () => { $("question").value = text; };
  return chip;
}));
$("ask-form").addEventListener("submit", ask);
loadPanel();
