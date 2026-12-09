// La página solo pinta lo que le llega de la API. Ninguna cuenta aquí: las hace Python.
//   /api/compare  las tres opciones para un importe (core/overview.py)
//   /api/ecb      el BCE en una tarjeta (core/overview.py)
//   /api/panel    las fuentes de los datos (data/panel.json)
//   /api/ask      el analista y el revisor (core/agent.py)

const EXAMPLES = [
  ["Depósito al 3 %", "Mi banco me ofrece un depósito al 3 % a un año: ¿me queda más que en Letras después de impuestos?"],
  ["Efecto de la inflación", "Con 5.000 € en Letras a 12 meses, ¿gano o pierdo poder de compra con la inflación actual?"],
  ["La próxima reunión del BCE", "¿Qué se espera que haga el BCE en la próxima reunión?"],
];
const SAMPLE_QUESTION = "¿Cuánto deja cada opción con 10.000 € a un año?";

const $ = (id) => document.getElementById(id);
const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
};
const formatNumber = (v, digits = 2) => new Intl.NumberFormat("es-ES", { maximumFractionDigits: digits, useGrouping: "always" }).format(v);
const formatEur = (v) => new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR", useGrouping: "always" }).format(v);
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

// ---------- Comparador ----------
const OPTION_LABELS = {
  treasury_bill_12m: "Letras del Tesoro",
  deposit_12m: "Depósito a un año",
  current_account: "Cuenta remunerada",
};

function sourceLink(url, text) {
  const link = el("a", "", text);
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener";
  return link;
}

async function loadOptions(amount) {
  const button = $("amount-form").querySelector("button");
  const options = $("options");
  button.disabled = true;
  button.textContent = "Comparando…";
  $("headline").classList.remove("error");
  $("headline").textContent = "Actualizando la comparación…";
  options.setAttribute("aria-busy", "true");
  try {
    const response = await fetch(`/api/compare?amount=${encodeURIComponent(amount)}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "La comparación no está disponible.");
    const topNet = data.options.reduce((best, option) => option.net_eur > best.net_eur ? option : best);
    const topReal = data.options.reduce((best, option) => option.real_pct > best.real_pct ? option : best);
    const tiedNet = data.options.filter((option) => option.net_eur === topNet.net_eur).length > 1;
    const tiedReal = data.options.filter((option) => option.real_pct === topReal.real_pct).length > 1;
    $("headline").replaceChildren(
      el("strong", "", `Con ${formatEur(data.amount)}`),
      tiedNet ? " · Hay un empate en el mayor neto." : ` · Mayor neto con ${topNet.phrase}.`,
    );
    options.replaceChildren(...data.options.map((option) =>
      renderOption(option, !tiedNet && option === topNet, !tiedReal && option === topReal)));
    $("options-note").textContent =
      `Simulación con un ${formatPct(data.tax_pct)} de IRPF. En Letras se estima el rendimiento sobre todo el importe. ` +
      "La compra efectiva va en múltiplos de 1.000 € de nominal. Los tipos bancarios son medias de mercado.";
    $("options-note").hidden = false;
    renderInflation(data);
  } catch (error) {
    $("headline").textContent = error.message;
    $("headline").classList.add("error");
    options.replaceChildren();
    $("options-note").hidden = true;
    $("inflation").hidden = true;
  } finally {
    button.disabled = false;
    button.textContent = "Comparar";
    options.setAttribute("aria-busy", "false");
  }
}

function renderOption(option, topNet, topReal) {
  const card = el("article", `card option${topNet ? " best" : ""}`);
  const heading = el("div", "option-heading");
  heading.append(
    el("h3", "", OPTION_LABELS[option.key] || option.name),
    el("span", "option-tag", topNet ? "Mayor neto" : `${option.days} días`),
  );
  const rate = option.tae_pct != null
    ? `${formatPct(option.tae_pct)} TAE · ${formatNumber(option.rate_pct, 3)} % subasta · ${option.days} días`
    : `${formatNumber(option.rate_pct, 3)} ${option.rate_unit} · tipo medio`;
  card.append(heading, el("p", "rate", rate),
    el("p", "net", formatEur(option.net_eur)), el("p", "net-label", "Interés neto del plazo"));

  const list = el("dl", "option-metrics");
  const row = (label, value, className = "", hint = "") => {
    const term = el("dt", "", label);
    if (hint) term.append(el("small", "metric-hint", hint));
    list.append(term, el("dd", className, value));
  };
  row("Interés bruto", formatEur(option.gross_eur));
  row("IRPF estimado", formatEur(option.tax_eur));
  row("Neto anualizado", formatPct(option.annual_net_pct));
  row("Rentabilidad real", formatPct(option.real_pct), option.loses_purchasing_power ? "negative" : "",
    topReal ? (option.loses_purchasing_power ? "Menor pérdida de poder de compra" : "Mejor resultado real") : "");
  card.append(list);

  const notes = {
    treasury_bill_12m: "Se compran al descuento. El impuesto se liquida en la declaración.",
    deposit_12m: "El dinero queda a plazo. Consulta las condiciones de cancelación anticipada.",
    current_account: "El dinero sigue disponible. El banco puede cambiar su remuneración.",
  };
  const footer = el("div", "option-footer");
  footer.append(el("p", "note", notes[option.key] || option.note));
  const source = el("p", "source");
  const shortSource = option.key === "treasury_bill_12m" ? "Tesoro Público" : "Banco de España";
  if (option.url) source.append(sourceLink(option.url, shortSource));
  else source.append(shortSource);
  source.append(` · ${formatDate(option.date)}`);
  footer.append(source);
  card.append(footer);
  return card;
}

// La escala compartida solo dimensiona las barras. Importes y porcentajes vienen de /api/compare.
function renderInflation({ amount, options, inflation }) {
  const scale = Math.max(...options.flatMap(({ annual_net_pct, real_pct }) =>
    [Math.abs(annual_net_pct), Math.abs(real_pct)])) || 1;
  $("chart-title").textContent = `Rendimiento de ${formatEur(amount)}`;
  $("inflation-value").textContent = formatPct(inflation.value);
  $("inflation-source").replaceChildren(sourceLink(inflation.url, "INE"), ` · ${formatDate(inflation.date)}`);
  $("inflation-chart").style.setProperty("--chart-scale", scale);
  $("inflation-chart").replaceChildren(...options.map((option) => {
    const row = el("li", "chart-row");
    const header = el("div", "chart-row-header");
    header.append(el("strong", "", OPTION_LABELS[option.key]), el("span", "", `${formatEur(option.net_eur)} netos`));
    row.append(header);
    for (const [type, label, value] of [
      ["nominal", "Neto anualizado", option.annual_net_pct],
      ["real", "Real tras inflación", option.real_pct],
    ]) {
      const line = el("div", `chart-series ${type}`);
      const number = el("span", value < 0 ? "negative" : "", formatPct(value));
      number.prepend(el("span", "visually-hidden", `${label}: `));
      const track = el("span", "chart-track");
      track.setAttribute("aria-hidden", "true");
      const bar = el("span", value < 0 ? "left" : "right");
      bar.style.setProperty("--chart-value", Math.abs(value));
      track.append(bar);
      line.append(number, track);
      row.append(line);
    }
    return row;
  }));
  $("inflation").hidden = false;
}

// ---------- BCE ----------
async function loadEcb() {
  const status = $("ecb-status");
  try {
    const response = await fetch("/api/ecb");
    const ecb = await response.json();
    if (!response.ok || !ecb.available) throw new Error();
    const rate = ecb.deposit_rate;
    $("ecb-rate").textContent = rate.value == null ? "—" : formatPct(rate.value);
    $("ecb-rate-source").textContent = rate.date ? formatDate(rate.date) : "Fecha no disponible";
    if (rate.url) $("ecb-rate-source").append(" · ", sourceLink(rate.url, "BCE"));
    $("ecb-meeting").textContent = formatDate(ecb.next_meeting) || "Fecha no disponible";
    $("ecb-documents").replaceChildren(...ecb.documents.map((doc) => {
      const row = el("li");
      row.append(sourceLink(doc.url, doc.title), ` · ${formatDate(doc.published)}`);
      return row;
    }));
    if (ecb.prediction) renderPrediction(ecb.prediction);
    $("ecb-markets").addEventListener("toggle", () => {
      if ($("ecb-markets").open && !$("market-status").textContent) loadMarkets(ecb.next_meeting);
    });
    status.hidden = true;
    $("ecb-briefing").hidden = false;
  } catch {
    status.textContent = "El contexto del BCE no está disponible en este momento.";
  }
}

function renderPrediction(prediction) {
  $("ecb-direction").textContent = prediction.direction;
  $("ecb-model-date").textContent =
    `Datos a ${formatDate(prediction.as_of)} · ${prediction.model} · Reunión del ${formatDate(prediction.meeting_date)}`;
  $("ecb-probabilities").replaceChildren(...prediction.probabilities_pct.map(({ key, label, pct }) => {
    const item = el("li", key);
    const track = el("span", "probability-track");
    track.setAttribute("aria-hidden", "true");
    const fill = el("span");
    fill.style.width = `${pct}%`;
    track.append(fill);
    item.append(el("span", "probability-label", label), el("strong", "value number", formatPct(pct)), track);
    return item;
  }));
  $("ecb-headline").textContent = prediction.headline;
  $("ecb-rationale").replaceChildren(...prediction.rationale.map((line) => el("li", "", line)));
  $("ecb-rationale-details").hidden = !prediction.headline && !prediction.rationale.length;
  $("ecb-estimate-missing").hidden = true;
  $("ecb-prediction").hidden = false;
}

async function loadMarkets(meeting) {
  const status = $("market-status");
  status.textContent = "Cargando los precios de mercado…";
  try {
    const response = await fetch("/mcp", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json, text/event-stream" },
      body: JSON.stringify({
        jsonrpc: "2.0", id: 1, method: "tools/call",
        params: { name: "ecb_outlook", arguments: { section: "prediction_markets" } },
      }),
    });
    if (!response.ok) throw new Error();
    const { result } = await response.json();
    const data = JSON.parse(result.content[0].text);
    const markets = data.prediction_markets.filter((market) => market.meeting_date === meeting);
    if (!markets.length) {
      status.textContent = "La foto actual no contiene precios de mercado para la próxima reunión.";
      return;
    }
    $("market-caption").textContent = `Probabilidades implícitas · Foto del ${formatDate(data.generated_at.slice(0, 10))}`;
    $("market-rows").replaceChildren(...markets.map((market) => {
      const row = el("tr");
      const venue = el("th", "");
      venue.scope = "row";
      const names = { kalshi: "Kalshi", polymarket: "Polymarket" };
      venue.append(sourceLink(market.url, names[market.venue] || market.venue));
      row.append(venue, ...["hike", "hold", "cut"].map((direction) =>
        el("td", "number", formatPct(market.direction_probability_pct[direction]))));
      return row;
    }));
    $("market-table").hidden = false;
    status.textContent = "Precios normalizados para la reunión del " + formatDate(meeting) + ".";
  } catch {
    status.textContent = "Los precios de mercado no están disponibles en esta vista. Puedes consultarlos con el analista.";
  }
}

async function loadPortrait() {
  const portrait = $("draghi-portrait");
  const status = $("draghi-status");
  if (!$("draghi").open || portrait.textContent || status.textContent) return;
  status.textContent = "Cargando el retrato…";
  try {
    const response = await fetch("draghi.txt");
    if (!response.ok) throw new Error();
    portrait.textContent = await response.text();
    portrait.hidden = false;
    status.textContent = "";
  } catch {
    status.textContent = "El retrato en ASCII no está disponible.";
  }
}

// ---------- Fuentes ----------

async function loadSources() {
  try {
    const panel = await (await fetch("/api/panel")).json();
    $("data-date").textContent = `Datos a ${formatDate(panel.generated)}`;
    $("sources").replaceChildren(...panel.metrics.map((m) => {
      const item = el("li");
      const link = sourceLink(m.url, m.source);
      item.append(el("strong", "", OPTION_LABELS[m.key] || "Inflación (IPC)"), link, ` · ${formatDate(m.date)}`);
      return item;
    }));
  } catch (e) {
    // Las tarjetas ya llevan su fuente; la lista del pie es un extra.
  }
}

// ---------- Inspector ----------
const ACTORS = { analyst: "Analista", tools: "Herramientas", reviewer: "Revisor" };
const TIME_PARTS = [
  ["model", "model_seconds", "Modelos"],
  ["transport", "transport_seconds", "Transporte"],
  ["harness", "harness_seconds", "Código Python"],
];

function formatPayload(output) {
  try {
    return JSON.stringify(JSON.parse(output), null, 2);
  } catch {
    return output;
  }
}

function renderTrace(result) {
  $("trace-summary").textContent = `${result.steps.length} pasos`;
  $("trace").replaceChildren(...result.steps.map((step) => {
    const item = el("li");
    if (step.type === "tool") {
      const details = el("details");
      const summary = el("summary", "trace-tool");
      const meta = `${step.protocol} · ${formatNumber(step.seconds, 3)} s`;
      summary.append(el("code", "", step.name), el("span", "", meta));
      const payload = el("pre");
      payload.append(el("code", "", `${JSON.stringify(step.arguments, null, 2)}\n→ ${formatPayload(step.output)}`));
      details.append(summary, payload);
      item.append(details);
    } else if (step.type === "warning") {
      item.textContent = step.text;
    } else if (step.type === "review") {
      item.textContent = step.verdict === "approved" ? "Revisión aprobada" : "El revisor devolvió objeciones";
    } else {
      const unsupported = step.unsupported_numbers || [];
      item.textContent = unsupported.length
        ? `Borrador con cifras sin respaldo · ${unsupported.join(", ")}` : "Borrador comprobado";
    }
    return item;
  }));
}

function renderDialogue(dialogue) {
  $("dialogue").replaceChildren(...dialogue.map((message) => {
    const item = el("li", "message");
    const route = el("div", "message-route");
    route.append(
      el("span", "", `${ACTORS[message.from] || message.from} → ${ACTORS[message.to] || message.to}`),
      el("code", "protocol-tag", message.protocol),
    );
    item.append(
      route,
      el("code", "message-method", message.method),
      el("span", "message-summary", message.summary),
      el("span", "message-time", message.model_seconds
        ? `${formatNumber(message.seconds, 3)} s · modelo ${formatNumber(message.model_seconds, 3)} s`
        : message.method === "result" ? "" : `${formatNumber(message.seconds, 3)} s`),
    );
    return item;
  }));
}

function renderTiming(timing) {
  $("timing-total").textContent = `${formatNumber(timing.total_seconds, 3)} s en total`;
  $("timing-bar").setAttribute("aria-label", TIME_PARTS
    .map(([key, , label]) => `${label}: ${formatPct(timing.shares_pct[key])}`).join("; "));
  $("timing-bar").replaceChildren(...TIME_PARTS.map(([key]) => {
    const segment = el("span", `segment ${key}`);
    segment.style.width = `${timing.shares_pct[key]}%`;
    return segment;
  }));
  $("timing-legend").replaceChildren(...TIME_PARTS.map(([key, seconds, label]) => {
    const item = el("li");
    item.append(el("span", `swatch ${key}`),
      el("span", "", `${label} · ${formatNumber(timing[seconds], 3)} s · ${formatPct(timing.shares_pct[key])}`));
    return item;
  }));
}

function renderReview(review, sample) {
  const badge = $("review-badge");
  badge.hidden = !review?.verdict;
  if (!review?.verdict) return;
  badge.className = review.verdict === "approved" ? "ok" : "warning";
  badge.textContent = sample ? "Revisión simulada" : review.verdict === "approved"
    ? (review.checked_by?.includes("llm") ? "Revisión aprobada" : "Revisión por código")
    : "El revisor planteó objeciones";
}

function renderInspector(result) {
  const toolCalls = result.steps.filter((step) => step.type === "tool").length;
  $("inspector-summary").textContent = `${toolCalls} llamadas a herramientas · ${formatNumber(result.seconds)} s`;
  $("run-facts").replaceChildren(...[
    ["Analista", result.model || "Modelo sin identificar"],
    ["Revisor", result.review?.model || (result.review ? "Comprobación por código" : "Sin revisión")],
    ["Tokens de entrada", formatNumber(result.tokens.input, 0)],
    ["Tokens de salida", formatNumber(result.tokens.output, 0)],
  ].flatMap(([label, value]) => [el("dt", "", label), el("dd", "number", value)]));

  const unsupported = result.unsupported_numbers;
  $("run-validation").textContent = unsupported.length
    ? `Cifras sin respaldo · ${unsupported.join(", ")}`
    : result.verified ? "Comprobación numérica superada." : "Comprobación numérica sin confirmar.";
  const review = result.review;
  $("run-review").hidden = !review;
  if (review) {
    const status = review.verdict === "approved" ? "aprobada" : review.verdict === "objections" ? "con objeciones" : "sin veredicto";
    const by = (review.checked_by || []).map((checker) => checker === "llm" ? "modelo" : "código");
    $("run-review").textContent = ["Revisión " + status, review.protocol, by.join(" + ")].filter(Boolean).join(" · ");
  }
  const objections = review?.objections || [];
  $("run-objections").hidden = !objections.length;
  $("run-objections").replaceChildren(...objections.map(({ claim, reason }) => {
    const row = el("li");
    row.append(el("q", "", claim), el("p", "", reason));
    return row;
  }));
  $("conversation").hidden = !result.dialogue?.length;
  if (result.dialogue?.length) renderDialogue(result.dialogue);
  $("timing-panel").hidden = !result.timing?.shares_pct;
  if (result.timing?.shares_pct) renderTiming(result.timing);
  renderTrace(result);
  $("inspector-empty").hidden = true;
  $("inspector-run").hidden = false;
}

// ?sample abre el JSON estático y evita la consulta al modelo.
const SAMPLE = new URLSearchParams(location.search).has("sample");

async function fetchAnswer(question) {
  if (SAMPLE) return fetch("sample-answer.json", { cache: "no-store" });
  return fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}

function renderAnswerText(answer) {
  const body = $("answer-text");
  body.replaceChildren();
  let list;
  for (const line of answer.split("\n")) {
    if (/^[-•]\s/.test(line)) {
      if (!list) {
        list = el("ul");
        body.append(list);
      }
      list.append(el("li", "", line.slice(2)));
    } else {
      list = null;
      if (line.trim()) body.append(el("p", "", line));
    }
  }
}

async function ask(event) {
  event.preventDefault();
  const question = $("question").value.trim();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  const status = $("ask-status");
  if (button.disabled) return;
  if (!question) {
    status.textContent = "Escribe una pregunta antes de enviar.";
    status.className = "ask-status error";
    $("question").focus();
    return;
  }
  button.disabled = true;
  form.setAttribute("aria-busy", "true");
  status.className = "ask-status thinking";
  status.textContent = SAMPLE ? "Abriendo la respuesta de muestra…" : "Consultando los datos y preparando el análisis…";
  $("answer").hidden = true;
  $("inspector-run").hidden = true;
  $("inspector-empty").hidden = false;
  $("inspector-summary").textContent = "Arquitectura y trazas de los agentes";
  try {
    const response = await fetchAnswer(question);
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "La consulta no se pudo completar. Vuelve a intentarlo.");
    $("response-label").textContent = result.sample ? "Respuesta de muestra" : "Análisis";
    $("answer-question").textContent = result.sample ? SAMPLE_QUESTION : question;
    $("badge").className = result.verified ? "ok" : "warning";
    $("badge").textContent = result.incomplete ? "Análisis incompleto"
      : !result.verified ? "Cifras sin verificar"
      : result.sample ? "Verificación simulada" : "Cifras con respaldo";
    renderAnswerText(result.answer);
    renderReview(result.review, result.sample);
    renderInspector(result);
    status.className = "ask-status visually-hidden";
    status.textContent = "Respuesta disponible.";
    $("answer").hidden = false;
  } catch (error) {
    status.className = "ask-status error";
    status.textContent = error instanceof TypeError ? "No se pudo conectar con el analista. Inténtalo de nuevo." : error.message;
  } finally {
    button.disabled = false;
    form.setAttribute("aria-busy", "false");
  }
}

// ---------- Arranque ----------
function fillQuestion(question) {
  $("question").value = question;
  $("question").focus();
}

$("examples").replaceChildren(...EXAMPLES.map(([label, question]) => {
  const choice = el("button", "example", label);
  choice.type = "button";
  choice.onclick = () => fillQuestion(question);
  return choice;
}));
$("ask-form").addEventListener("submit", ask);
$("ask-ecb").addEventListener("click", () => fillQuestion(EXAMPLES[2][1]));
$("draghi").addEventListener("toggle", loadPortrait);
$("amount-form").addEventListener("submit", (event) => {
  event.preventDefault();
  loadOptions($("amount").value);
});
loadOptions($("amount").value);
loadEcb();
loadSources();
if (SAMPLE) {
  $("sample-mode").hidden = false;
  $("question").value = SAMPLE_QUESTION;
  $("ask-form").requestSubmit();
}
