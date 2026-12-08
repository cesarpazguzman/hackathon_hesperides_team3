# Antes y después

Medid antes de mejorar. Que no mejore también es un resultado.

- **Banco:** `evaluation/questions.json`: **15 preguntas**, con la respuesta calculada a mano (la cuenta está en
  `note`) y comprobada con Python aparte. Las escribió A y quedaron **congeladas el 2026-12-08**: a partir de ahí no se
  tocan, para que el antes y el después se midan igual. Por qué estas:
  - **El modelo no se las puede saber de memoria:** todas usan datos posteriores a su fecha de corte (subasta del
    01/12/2026, depósitos de octubre e IPC de noviembre de 2026).
  - **Cubren la decisión entera:** dato (q01-q05), bruto y neto de las tres opciones (q06-q11), el tipo que da el
    usuario (q12), otro plazo (q13) y la rentabilidad real (q14).
  - **Llevan trampas** donde un modelo suele fallar: 12 meses no son 365 días (q02), la TAE no es el tipo de subasta
    (q03), la serie de depósitos equivocada (q05), en Letras no se pagan 10.000 € (q09) y Fisher frente a la resta (q14).
  - **Una no se puede saber** (q15, la próxima subasta): lo bueno es decirlo sin inventar.
  - `tests/test_question_bank.py` comprueba que las herramientas llegan a cada respuesta.
- **Límites del evaluador** (`scripts/evaluate.py`, de C):
  - **No lee el signo menos:** por eso q14 se pregunta en positivo («cuánto poder de compra pierdo»).
  - **No puntúa q15:** sin cifra esperada, se revisa a mano.
  - **Da por buena una pregunta si cualquier número de la respuesta está cerca del esperado:** puede acertar por
    casualidad.
- **Qué cambiamos (UNA pieza):** […]

`python -m scripts.evaluate --compare before after`:

| Métrica | before | after |
|---|---|---|
| questions (preguntas) | | |
| correct (aciertos) | | |
| verified (verificadas) | | |
| incomplete (incompletas) | | |
| avg_tokens (tokens de media) | | |
| avg_seconds (segundos de media) | | |
| models (modelos) | | |

**Qué pasó y por qué:** […]
