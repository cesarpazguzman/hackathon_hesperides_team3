"""La app en tu ordenador: python servir.py  ->  http://127.0.0.1:8000  (se recarga al guardar un .py)."""

import threading
import webbrowser

import uvicorn

DIRECCION = "http://127.0.0.1:8000"

if __name__ == "__main__":
    threading.Timer(1.5, webbrowser.open, [DIRECCION]).start()
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
