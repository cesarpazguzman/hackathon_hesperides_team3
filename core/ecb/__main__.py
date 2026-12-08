"""La foto del día del BCE por consola, sin MCP ni agentes (para probar las fuentes y crear la semilla).

    uv run python -m core.ecb                                  imprime el JSON que verá el agente
    uv run python -m core.ecb --cache-dir data/ecb/seed        refresca y guarda la semilla del repositorio
    uv run python -m core.ecb --budget 60                      sin prisa (la primera vez del día tarda más)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from core.ecb.composition import build_daily_prediction, build_orchestrator
from core.ecb.interface.presenter import present


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache-dir", type=Path, help="carpeta de la caché (por defecto, ECB_CACHE_DIR o /tmp)")
    parser.add_argument("--budget", type=float, help="segundos máximos para refrescar las fuentes")
    args = parser.parse_args()
    outlook = build_orchestrator(cache_directory=args.cache_dir, budget_seconds=args.budget).build()
    prediction = build_daily_prediction(cache_directory=args.cache_dir).view()   # solo lee la guardada
    print(json.dumps(present(outlook, prediction), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
