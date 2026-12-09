#!/usr/bin/env bash
# Hook Stop (sesión 3): cuando el agente da el trabajo por terminado, pasa los tests.
# Si fallan, sale con 2: Claude Code no le deja parar y le devuelve la salida para que corrija.
cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}" || exit 0
# .venv/bin en Mac y Linux, .venv/Scripts en Windows; si no hay entorno virtual, el Python del sistema
PY=.venv/bin/python; [ -x "$PY" ] || PY=.venv/Scripts/python.exe; [ -x "$PY" ] || PY=python3
# --basetemp: la carpeta temporal de pytest dentro del proyecto (ignorada por Git). En algunos Windows la de
# siempre (Temp/pytest-of-usuario) da «Acceso denegado» y los tests con tmp_path fallan sin culpa del código.
salida=$("$PY" -m pytest -q --basetemp=.pytest_cache/tmp 2>&1)
if [ $? -ne 0 ]; then
  echo "Los tests fallan. Corrige el código (no los tests) antes de terminar:" >&2
  echo "$salida" | tail -40 >&2
  exit 2
fi
exit 0
