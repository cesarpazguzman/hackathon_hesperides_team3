"""El BCE para el analista, de antemano y una vez al día: data/ecb/analyst.json (lo lee la herramienta `ecb_outlook`).

    python -m scripts.precompute_ecb                  refresca las fuentes, llama a Kimi si hoy no se ha hecho y escribe
    python -m scripts.precompute_ecb --force-kimi     vuelve a llamar a Kimi aunque ya haya predicción de hoy
    python -m scripts.precompute_ecb --no-kimi        solo los datos (con la última predicción guardada)

1. Refresca la foto del BCE (core/ecb) y la guarda en la semilla del repositorio (data/ecb/seed).
2. Kimi (KIMI_API_KEY en .env) predice la próxima reunión y resume el comunicado y las actas. Tarda minutos: por
   eso se hace aquí y nunca mientras alguien pregunta. Si falla, se usa la predicción anterior con su estado.
3. Python monta el documento del analista (core/ecb/interface/analyst_view.py): los datos tal cual, los textos del
   BCE resumidos y la predicción con sus razones. Después: commit de data/ecb, y Vercel lo sirve tal cual.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from core import llm  # noqa: F401 - carga el .env de la raíz (KIMI_API_KEY)
from core.ecb.composition import SEED_DIRECTORY, build_daily_prediction, build_orchestrator
from core.ecb.interface.analyst_view import analyst_document
from core.ecb.interface.predictor_package import predictor_documents, predictor_package

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "data" / "ecb" / "analyst.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force-kimi", action="store_true", help="llamar a Kimi aunque ya haya predicción de hoy")
    parser.add_argument("--no-kimi", action="store_true", help="no llamar a Kimi")
    parser.add_argument("--budget", type=float, default=120, help="segundos máximos para refrescar las fuentes")
    args = parser.parse_args()

    outlook = build_orchestrator(cache_directory=SEED_DIRECTORY, budget_seconds=args.budget).build()
    daily = build_daily_prediction(cache_directory=SEED_DIRECTORY)
    if not args.no_kimi:
        try:
            daily.run(predictor_package(outlook), predictor_documents(outlook), outlook.generated_at.date(),
                      outlook.generated_at, force=args.force_kimi)
        except Exception as error:  # noqa: BLE001 - frontera con el exterior: se cuenta y la copia anterior sigue
            print(f"[ecb] predicción fallida: {type(error).__name__}: {error}", file=sys.stderr, flush=True)

    document = analyst_document(outlook, daily.view())
    content = json.dumps(document, ensure_ascii=False, indent=1) + "\n"
    OUTPUT.write_text(content, encoding="utf-8")
    prediction = document["prediction"]
    print(f"{OUTPUT.relative_to(ROOT)}: {len(content):,} caracteres. Predicción: {prediction['status']}, "
          f"{prediction.get('direction')} para el {prediction.get('meeting_date')} (datos del {prediction.get('as_of')}).")
    for warning in [*document["warnings"], *prediction["warnings"]]:
        print(f"  aviso: {warning}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
