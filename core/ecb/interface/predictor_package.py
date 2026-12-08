"""Lo que recibe el predictor: la misma foto que ve el analista, sin lo que no debe ver.

- Sin la sección «prediction»: el modelo no puede leer su propia predicción anterior (ni nada derivado de ella).
  Se garantiza construyendo el paquete con `present(outlook)` SIN predicción; hay un test que lo comprueba.
- Sin los extractos de los textos del BCE: los textos completos van aparte, con su fecha de publicación.
- Sin tiempos de descarga: no aportan nada y gastan tokens.
"""

from __future__ import annotations

from typing import Any

from core.ecb.application.outlook import Outlook
from core.ecb.domain.models import CentralBankText
from core.ecb.interface.presenter import present


def predictor_package(outlook: Outlook) -> dict[str, Any]:
    package = present(outlook)   # sin `prediction`: nunca se le pasa aquí
    package.pop("refresh_seconds", None)
    for source in package["sources"]:
        source.pop("seconds", None)
    for text in package["central_bank_texts"].values():
        if text is not None:
            text.pop("excerpt", None)
    return package


def predictor_documents(outlook: Outlook) -> tuple[CentralBankText, ...]:
    return tuple(text for text in (outlook.statement, outlook.account) if text is not None)
