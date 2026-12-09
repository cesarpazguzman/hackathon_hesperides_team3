"""Medid antes de mejorar (sesión 9). La tabla de antes y después sale de aquí.

    python -m scripts.evaluate --label before          corre evaluation/questions.json y guarda evaluation/results/before.json
    (cambiáis UNA pieza: el prompt, una herramienta, el modelo...)
    python -m scripts.evaluate --label after
    python -m scripts.evaluate --compare before after  imprime la tabla en Markdown para docs/medicion.md
    python -m scripts.evaluate --label before --serve  levanta la app aquí y el analista usa MCP (y A2A) de verdad,
                                                       como en Vercel; sin --serve, las herramientas van por dentro

Buenas preguntas: con respuesta conocida y calculada por Python, y que el modelo NO pueda saberse de memoria
(posteriores a su fecha de corte). Si todas salen bien antes de mejorar nada, son demasiado fáciles.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from core import agent, verify

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = ROOT / "evaluation" / "questions.json"
RESULTS = ROOT / "evaluation" / "results"


def is_correct(answer: str, expected: float | None, tolerance: float) -> bool | None:
    """¿Aparece en la respuesta algún número a menos de `tolerance` del esperado? None si no hay esperado."""
    if expected is None:
        return None
    return any(abs(float(n.replace(",", ".")) - expected) <= tolerance for n in verify.extract_numbers(answer, spanish=True))


def run(label: str) -> dict:
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    rows = []
    for q in questions:
        try:
            r = agent.run(q["question"])
        except RuntimeError as e:
            r = {"answer": f"ERROR: {e}", "verified": False, "steps": [], "tokens": {"input": 0, "output": 0},
                 "seconds": 0, "incomplete": True, "model": None}
        timing = r.get("timing") or {}
        row = {"id": q["id"], "correct": is_correct(r["answer"], q.get("expected"), q.get("tolerance", 0.01)),
               "verified": r["verified"], "incomplete": r.get("incomplete", False),
               "tool_calls": sum(1 for s in r["steps"] if s["type"] == "tool"),
               "tokens": r["tokens"]["input"] + r["tokens"]["output"], "seconds": r["seconds"],
               "model_seconds": timing.get("model_seconds", 0), "transport_seconds": timing.get("transport_seconds", 0),
               "protocols": sorted({d["protocol"] for d in r.get("dialogue", [])}),
               "model": r.get("model"), "answer": r["answer"]}
        rows.append(row)
        print(f"{q['id']}: correct={row['correct']} verified={row['verified']} "
              f"tokens={row['tokens']} {row['seconds']}s")
        # Sin ráfagas: los gratuitos cortan con 429 (Groq, unos 8.000 tokens por minuto). En la GitHub Action, más.
        time.sleep(float(os.environ.get("EVAL_PAUSE_SECONDS", "1")))
    summary = summarize(rows)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{label}.json").write_text(
        json.dumps({"label": label, "summary": summary, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def summarize(rows: list[dict]) -> dict:
    with_expected = [r for r in rows if r["correct"] is not None]
    n = len(rows) or 1
    return {
        "questions": len(rows),
        "correct": f"{sum(r['correct'] for r in with_expected)}/{len(with_expected)}",
        "verified": f"{sum(r['verified'] for r in rows)}/{len(rows)}",
        "incomplete": sum(r["incomplete"] for r in rows),
        "avg_tokens": round(sum(r["tokens"] for r in rows) / n),
        "avg_seconds": round(sum(r["seconds"] for r in rows) / n, 1),
        "avg_model_seconds": round(sum(r.get("model_seconds", 0) for r in rows) / n, 2),
        "avg_transport_seconds": round(sum(r.get("transport_seconds", 0) for r in rows) / n, 3),
        "models": sorted({r["model"] for r in rows if r["model"]}),
    }


def compare(before: str, after: str) -> str:
    a = json.loads((RESULTS / f"{before}.json").read_text(encoding="utf-8"))["summary"]
    b = json.loads((RESULTS / f"{after}.json").read_text(encoding="utf-8"))["summary"]
    lines = [f"| Métrica | {before} | {after} |", "|---|---|---|"]
    lines += [f"| {k} | {a.get(k, '—')} | {b.get(k, '—')} |" for k in dict.fromkeys([*a, *b])]
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--label", help="nombre de esta medición, p. ej. before o v2-prompt")
    parser.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"))
    parser.add_argument("--serve", action="store_true", help="levanta la app aquí y usa MCP y A2A de verdad")
    args = parser.parse_args()
    if args.serve and args.label:
        from scripts.benchmark import start_local_app
        os.environ["SELF_URL"] = start_local_app()   # también pone un A2A_TOKEN de un solo uso
    if args.compare:
        print(compare(*args.compare))
    elif args.label:
        run(args.label)
    else:
        parser.print_help()
