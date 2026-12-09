"""La predicción del día con Kimi: refresca la foto, la manda al modelo, valida la respuesta y la guarda.

    uv run python -m core.ecb.predict                         como mucho una llamada al día (si ya hay, la enseña)
    uv run python -m core.ecb.predict --force                 vuelve a llamar aunque ya haya una de hoy
    uv run python -m core.ecb.predict --cache-dir data/ecb/seed --budget 120    y la guarda en la semilla

Se lanza aparte (a mano o con una tarea diaria), nunca mientras el usuario pregunta. Los errores van a stderr.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from core.ecb.composition import build_daily_prediction, build_orchestrator
from core.ecb.interface.predictor_package import predictor_documents, predictor_package
from core.ecb.interface.presenter import present


def _load_env() -> None:
    from core.llm import load_dotenv   # el .env de la raíz, el mismo que usa el resto del producto
    load_dotenv()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache-dir", type=Path, help="carpeta de la caché (por defecto, ECB_CACHE_DIR o /tmp)")
    parser.add_argument("--budget", type=float, help="segundos máximos para refrescar las fuentes")
    parser.add_argument("--force", action="store_true", help="llamar al modelo aunque ya haya predicción de hoy")
    args = parser.parse_args()
    _load_env()

    outlook = build_orchestrator(cache_directory=args.cache_dir, budget_seconds=args.budget).build()
    daily = build_daily_prediction(cache_directory=args.cache_dir)
    try:
        daily.run(predictor_package(outlook), predictor_documents(outlook), outlook.generated_at.date(),
                  outlook.generated_at, force=args.force)
    except Exception as error:  # noqa: BLE001 - frontera con el exterior: se cuenta y la copia anterior sigue
        print(f"[ecb] predicción fallida: {type(error).__name__}: {error}", file=sys.stderr, flush=True)
    print(json.dumps(present(outlook, daily.view())["prediction"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
