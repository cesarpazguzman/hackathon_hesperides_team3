// La página solo pinta lo que le llega de la API. Ninguna cuenta aquí: las hace Python.
//   /api/compare  las tres opciones para un importe (core/overview.py)
//   /api/ecb      el BCE en una tarjeta (core/overview.py)
//   /api/panel    las fuentes de los datos (data/panel.json)
//   /api/ask      el analista y el revisor (core/agent.py)

// Preguntas del problema, distintas de las del banco (evaluation/questions.json) para no tocar la medición.
const EXAMPLES = [
  "Mi banco me ofrece un depósito al 3 % a un año: ¿me queda más que en Letras después de impuestos?",
  "Con 5.000 € en Letras a 12 meses, ¿gano o pierdo poder de compra con la inflación actual?",
  "¿Qué se espera que haga el BCE en la próxima reunión?",
];

const $ = (id) => document.getElementById(id);
const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
};
const formatNumber = (v, digits = 2) => new Intl.NumberFormat("es-ES", { maximumFractionDigits: digits }).format(v);
const formatEur = (v) => new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" }).format(v);
const formatPct = (v) => `${formatNumber(v)} %`;
const MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
  "noviembre", "diciembre"];
// "2026-12-01" -> "1 de diciembre de 2026"; "2026-10" -> "octubre de 2026". Solo cambia cómo se escribe la fecha.
function formatDate(iso) {
  if (!iso) return "";
  const [year, month, day] = iso.split("-");
  const name = MONTHS[Number(month) - 1];
  return day ? `${Number(day)} de ${name} de ${year}` : `${name} de ${year}`;
}

// ---------- 1. Las tres opciones ----------

async function loadOptions(amount) {
  const button = $("amount-form").querySelector("button");
  button.disabled = true;
  try {
    const response = await fetch(`/api/compare?amount=${encodeURIComponent(amount)}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `Error ${response.status}`);
    $("headline").textContent = data.headline;
    $("options").replaceChildren(...data.options.map((option) => renderOption(option, option.key === data.best)));
    $("options-note").textContent =
      `Neto: después del ${data.tax_pct} % de IRPF del ahorro. Al año: el neto llevado a 12 meses, para comparar plazos ` +
      `distintos. Real: después de la inflación (IPC ${formatPct(data.inflation.value)}, ${formatDate(data.inflation.date)}, ` +
      `${data.inflation.source}). Los tipos son medias oficiales, no la mejor oferta del mercado.`;
  } catch (e) {
    $("headline").textContent = `No se ha podido comparar: ${e.message}`;
    $("options").replaceChildren();
  } finally {
    button.disabled = false;
  }
}

function renderOption(option, best) {
  const card = el("article", `card option${best ? " best" : ""}`);
  if (best) card.append(el("span", "ribbon", "Te deja más"));
  card.append(el("h3", "", option.name));
  const rate = option.tae_pct
    ? `${formatNumber(option.rate_pct, 3)} % (subasta) · TAE ${formatPct(option.tae_pct)}`
    : `${formatNumber(option.rate_pct, 3)} ${option.rate_unit}`;
  card.append(el("span", "rate", `${rate} · ${option.days} días`));
  card.append(el("span", "net", formatEur(option.net_eur)));
  card.append(el("span", "net-label", "te quedan netos al vencimiento"));

  const list = el("dl");
  const row = (label, value, negative = false) => {
    list.append(el("dt", "", label), el("dd", negative ? "negative" : "", value));
  };
  row("Bruto", formatEur(option.gross_eur));
  row("Impuesto", `−${formatEur(option.tax_eur)}`);
  row("Neto al año", formatPct(option.annual_net_pct));
  row("Real (tras inflación)", formatPct(option.real_pct), option.loses_purchasing_power);
  card.append(list);

  card.append(el("p", "note", option.note));
  const source = el("span", "source");
  const link = el("a", "", option.source);
  link.href = option.url;
  link.target = "_blank";
  link.rel = "noopener";
  source.append(`Dato de ${formatDate(option.date)} · `, link);
  card.append(source);
  return card;
}

// ---------- 2. El BCE ----------

async function loadEcb() {
  try {
    const response = await fetch("/api/ecb");
    const ecb = await response.json();
    if (!response.ok || !ecb.available) return;
    $("ecb-rate").textContent = formatPct(ecb.deposit_rate.value);
    $("ecb-rate-source").textContent = `${formatDate(ecb.deposit_rate.date)} · BCE`;
    $("ecb-meeting").textContent = formatDate(ecb.next_meeting);
    const prediction = ecb.prediction;
    if (prediction) {
      $("ecb-probabilities").replaceChildren(...prediction.probabilities_pct.map((p) => {
        const item = el("li", p.key);
        const bar = el("span", "bar");
        const fill = el("span");
        fill.style.width = `${p.pct}%`;   // el porcentaje llega hecho de Python
        bar.append(fill);
        item.append(el("span", "", p.label), bar, el("span", "value", `${p.pct} %`));
        return item;
      }));
      $("ecb-headline").textContent = prediction.headline;
      $("ecb-rationale").replaceChildren(...prediction.rationale.map((line) => el("li", "", line)));
      $("ecb-note").textContent =
        `Lo escribió un modelo (${prediction.model}) con los datos del ${formatDate(prediction.as_of)}. ` +
        "Sus probabilidades no están calibradas: es una opinión, no una previsión oficial.";
    }
    $("ecb").hidden = false;
  } catch (e) {
    // Sin BCE la página sigue sirviendo: la tarjeta no se enseña.
  }
}

// ---------- Fuentes ----------

async function loadSources() {
  try {
    const panel = await (await fetch("/api/panel")).json();
    $("data-date").textContent = `datos oficiales actualizados el ${formatDate(panel.generated)}`;
    $("sources").replaceChildren(...panel.metrics.map((m) => {
      const item = el("li");
      const link = el("a", "", m.source);
      link.href = m.url;
      link.target = "_blank";
      link.rel = "noopener";
      item.append(`${m.name}: `, link, ` (${formatDate(m.date)})`);
      return item;
    }));
  } catch (e) {
    // Las tarjetas ya llevan su fuente; la lista del pie es un extra.
  }
}

// ---------- 3. La pregunta ----------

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
    const item = el("li", `message from-${message.from}`);
    const protocol = String(message.protocol).split(" ")[0];
    item.append(
      el("span", "route", `${ACTORS[message.from] || message.from} → ${ACTORS[message.to] || message.to}`),
      el("span", `protocol ${protocol}`, `${message.protocol} · ${message.method}`),
      el("span", "summary", message.summary),
      el("span", "seconds", message.model_seconds
        ? `${formatNumber(message.seconds)} s (su modelo: ${formatNumber(message.model_seconds)} s)`
        : message.method === "result" ? "" : `${formatNumber(message.seconds)} s`),
    );
    return item;
  }));
}

function renderTiming(timing) {
  $("timing-total").textContent = `${formatNumber(timing.total_seconds)} s en total`;
  $("timing-bar").setAttribute("aria-label", TIME_PARTS
    .map(([key, , label]) => `${label}: ${formatNumber(timing.shares_pct[key])} %`).join("; "));
  $("timing-bar").replaceChildren(...TIME_PARTS.map(([key]) => {
    const segment = el("span", `segment ${key}`);
    segment.style.width = `${timing.shares_pct[key]}%`;
    return segment;
  }));
  $("timing-legend").replaceChildren(...TIME_PARTS.map(([key, seconds, label]) => {
    const item = el("li");
    item.append(el("span", `swatch ${key}`),
      el("span", "", `${label}: ${formatNumber(timing[seconds])} s (${formatNumber(timing.shares_pct[key])} %)`));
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

function renderReview(review) {
  const badge = $("review-badge");
  if (!review || !review.verdict) {
    badge.hidden = true;
    return;
  }
  badge.hidden = false;
  const who = `Revisor${review.model ? ` (${review.model})` : ""}`;
  if (review.verdict === "approved") {
    badge.className = "ok";
    badge.textContent = review.corrected ? `✓ ${who}: corregida tras sus objeciones` : `✓ ${who}: aprobada`;
  } else {
    badge.className = "warning";
    badge.textContent = review.corrected
      ? `${who}: puso ${review.objections.length} objeciones y el analista corrigió`
      : `⚠ ${who}: ${review.objections.length} objeciones`;
  }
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
  const button = $("ask-form").querySelector("button");
  button.disabled = true;
  $("answer").hidden = false;
  $("badge").className = "thinking";
  $("badge").textContent = "El analista está trabajando…";
  $("review-badge").hidden = true;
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
    renderReview(result.review);
    renderConversation(result);
    renderTrace(result);
  } catch (e) {
    $("badge").className = "warning";
    $("badge").textContent = e.message;
  } finally {
    button.disabled = false;
  }
}

// ---------- Arranque ----------

$("examples").replaceChildren(...EXAMPLES.map((text) => {
  const chip = el("button", "example", text);
  chip.type = "button";
  chip.onclick = () => {
    $("question").value = text;
    $("question").focus();
  };
  return chip;
}));
$("ask-form").addEventListener("submit", ask);
$("amount-form").addEventListener("submit", (event) => {
  event.preventDefault();
  loadOptions($("amount").value);
});
loadOptions($("amount").value);
loadEcb();
if (SAMPLE) {   // para revisar la pantalla sin gastar tokens: pinta la respuesta de mentira al abrir
  $("question").value = EXAMPLES[0];
  $("ask-form").requestSubmit();
}
loadSources();
