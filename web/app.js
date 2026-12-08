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
  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: $("question").value }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || `Error ${response.status}`);
    $("badge").className = result.verified ? "ok" : "warning";
    $("badge").textContent = result.verified
      ? "✓ Cada cifra sale de una herramienta"
      : `⚠ Sin verificar${result.unsupported_numbers.length ? ": " + result.unsupported_numbers.join(", ") : ""}`;
    $("answer-text").textContent = result.answer;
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
