"""La foto del día en JSON, tal como la verá un agente. Es el contrato de salida: si cambia su forma, se sube
`SCHEMA_VERSION` (el analista y el revisor dependen de ella).

Cada cifra lleva unidad, periodo, fuente, URL y estado («ok», «stale» o «missing»). Los valores se redondean aquí,
al presentar, nunca antes. Los textos del BCE van resumidos: el texto completo es para el predictor, no para el
analista (gastaría muchos tokens y cualquier número del texto pasaría por «verificado»).
"""

from __future__ import annotations

import math
from typing import Any

from core.ecb.application.daily_prediction import PredictionView
from core.ecb.application.orchestrator import SourceKey
from core.ecb.application.outlook import Outlook
from core.ecb.application.refresh import SourceResult
from core.ecb.domain.models import CentralBankText, InflationSwapCurve, Series, Status
from core.ecb.domain.prediction import Argument
from core.ecb.domain.reports import (
    GrowthMeasures, InflationExpectation, InflationMeasures, Measure, MeetingOdds, TaylorBand, UnemploymentMeasures,
)

SCHEMA_VERSION = "1.2"   # 1.1: «inflation_swaps». 1.2: forwards OIS frente a depósito/€STR, mercados por dirección,
#                          «prediction»
DECIMALS = 3
PREDICTION_NOTE = ("Opinión de un modelo (Kimi) con la foto de datos de «as_of»: no es una previsión oficial ni una "
                   "certeza, y sus probabilidades no están calibradas. Python comprobó sus rutas de evidencia y sus "
                   "cifras (ver «validation_notes» y «unverified_numbers»).")
EXCERPT_CHARS = 600


def _round(value: float | None, decimals: int = DECIMALS) -> float | None:
    return None if value is None else round(value, decimals)


def _rounded_shares(shares: dict[str, float], decimals: int = 2) -> dict[str, float]:
    """Redondea un reparto sin que cambie su suma (método de los restos mayores). Redondear cada parte por separado
    daba 0,94 + 0,06 + 0,01 = 1,01 con 0,94 / 0,055 / 0,005 de Kimi (09/12/2026). Si hay empate, gana la primera."""
    scale = 10 ** decimals
    scaled = {key: round(value * scale, 6) for key, value in shares.items()}   # 0,94 · 100 = 93,999… → 94
    units = {key: math.floor(value) for key, value in scaled.items()}
    missing = round(sum(scaled.values())) - sum(units.values())
    for key in sorted(scaled, key=lambda k: scaled[k] - units[k], reverse=True)[:missing]:
        units[key] += 1
    return {key: unit / scale for key, unit in units.items()}


def _origin(result: SourceResult | None) -> dict[str, Any]:
    """Fuente, URL y estado de la fuente de la que sale una cifra."""
    if result is None or result.value is None:
        return {"status": Status.MISSING.value}
    provenance = getattr(result.value, "provenance", None)
    origin = {"status": result.status.value}
    if provenance is not None:
        origin |= {"source": provenance.source, "url": provenance.url}
    return origin


def _measure(measure: Measure | None, result: SourceResult | None) -> dict[str, Any] | None:
    if measure is None:
        return None
    return {"value": _round(measure.value), "unit": measure.unit, "period": measure.period,
            "provisional": measure.provisional, **_origin(result)}


def _latest(series: Series | None, result: SourceResult | None) -> dict[str, Any] | None:
    if series is None:
        return None
    last = series.latest()
    return {"value": _round(last.value), "unit": series.unit, "period": last.period, "name": series.name,
            **_origin(result)}


def _inflation(m: InflationMeasures | None, annual: SourceResult | None, index: SourceResult | None):
    if m is None:
        return None
    return {"annual_rate": _measure(m.annual_rate, annual),
            "annual_rate_change_3m": _measure(m.annual_rate_change_3m, annual),
            "annual_rate_change_12m": _measure(m.annual_rate_change_12m, annual),
            "annualized_3m": _measure(m.annualized_3m, index),
            "annualized_3m_change": _measure(m.annualized_3m_change, index)}


def _unemployment(m: UnemploymentMeasures | None, result: SourceResult | None):
    if m is None:
        return None
    return {name: _measure(getattr(m, name), result) for name in (
        "latest_month", "quarter_average", "quarter_change", "quarter_change_year", "annual_average", "annual_change")}


def _growth(m: GrowthMeasures | None, result: SourceResult | None):
    if m is None:
        return None
    return {name: _measure(getattr(m, name), result) for name in ("quarter_on_quarter", "annualized", "gap_to_trend")}


def _band(band: TaylorBand) -> dict[str, Any]:
    return {"inflation_measure": band.inflation_measure, "inflation_horizon": band.inflation_horizon,
            "inflation_pct": _round(band.inflation.value), "inflation_period": band.inflation.period,
            "growth_pct": _round(band.growth.value), "growth_period": band.growth.period,
            "rate_low_pct": _round(band.low), "rate_central_pct": _round(band.central),
            "rate_high_pct": _round(band.high),
            "central_minus_deposit_rate_pp": _round(band.distance_to_policy_rate)}


def _inflation_swaps(curve: InflationSwapCurve | None, expectations: tuple[InflationExpectation, ...],
                     target_pct: float, result: SourceResult | None) -> dict[str, Any] | None:
    if curve is None:
        return None
    levels = {p.tenor: p for p in curve.points}
    return {
        "curve_id": curve.curve_id, "value_date": curve.value_date.isoformat(),
        "base_index": {"period": f"{curve.base_month:%Y-%m}", "value": curve.base_level},
        "convention": "π = ln(I_T / I_0) / τ, capitalización continua; τ en años exactos de meses del índice",
        "inflation_target_pct": target_pct,
        "tenors": [{"tenor": e.tenor, "years": e.years, "maturity": levels[e.tenor].maturity.isoformat(),
                    "index_level": _round(levels[e.tenor].index_level, 4),
                    "implied_inflation": _measure(e.implied, result),
                    "gap_to_target": _measure(e.gap_to_target, result),
                    "quadratic_loss": _measure(e.loss, result)} for e in expectations],
        **_origin(result)}


def _odds(odds: MeetingOdds) -> dict[str, Any]:
    return {"venue": odds.venue, "meeting_date": odds.meeting_date.isoformat(), "url": odds.url, "normalized": True,
            "direction_probability_pct": {d.value: _round(p * 100, 1) for d, p in odds.by_direction().items()},
            "outcomes": [{"outcome": p.outcome.value, "probability_pct": _round(p.probability * 100, 1),
                          "price": _round(p.price, 4), "bid": _round(p.bid, 4), "ask": _round(p.ask, 4),
                          "volume": _round(p.volume, 0)} for p in odds.probabilities]}


def _excerpt(text: str) -> str:
    if len(text) <= EXCERPT_CHARS:
        return text
    cut = text[:EXCERPT_CHARS]
    return cut[:cut.rfind(". ") + 1] or cut


def _text(text: CentralBankText | None, result: SourceResult | None) -> dict[str, Any] | None:
    if text is None:
        return None
    return {"title": text.title, "published": text.published.isoformat(), "meeting": text.meeting, "url": text.url,
            "excerpt": _excerpt(text.text), "status": result.status.value if result else Status.MISSING.value}


def _arguments(arguments: tuple[Argument, ...]) -> list[dict[str, Any]]:
    return [{"explanation": a.explanation, "evidence": list(a.evidence)} for a in arguments]


def prediction_section(view: PredictionView) -> dict[str, Any]:
    section: dict[str, Any] = {"status": view.status.value, "warnings": list(view.warnings), "note": PREDICTION_NOTE}
    p = view.prediction
    if p is None:
        return section
    probabilities = p.probabilities
    return section | {
        "as_of": p.as_of.isoformat(), "model": p.model,
        "made_at": view.fetched_at.isoformat() if view.fetched_at else None,
        "meeting_date": p.meeting_date.isoformat() if p.meeting_date else None,
        "direction": p.direction.value, "confidence": _round(p.confidence, 2),
        "probabilities": None if probabilities is None else _rounded_shares(
            {"hike": probabilities.hike, "hold": probabilities.hold, "cut": probabilities.cut}),
        "summary": p.summary, "drivers": _arguments(p.drivers), "counterarguments": _arguments(p.counterarguments),
        "market_comparison": p.market_comparison, "uncertainties": list(p.uncertainties),
        "documents_summary": p.documents_summary or None, "rationale": p.rationale or None,
        "validation_notes": list(p.validation_notes), "unverified_numbers": list(p.unverified_numbers)}


def present(outlook: Outlook, prediction: PredictionView | None = None) -> dict[str, Any]:
    """La foto del día. Con `prediction`, añade la de Kimi (el paquete que RECIBE Kimi se hace sin ella)."""
    src = outlook.source
    rule = outlook.taylor_rule
    curve = outlook.ois_curve
    spreads = {s.period: s for s in outlook.ois_spreads}
    view = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": outlook.generated_at.isoformat(),
        "notes": list(outlook.notes),
        "warnings": list(outlook.warnings()),
        "policy": {
            "deposit_facility_rate": _latest(outlook.deposit_facility_rate, src(SourceKey.DEPOSIT_RATE)),
            "estr": _latest(outlook.estr, src(SourceKey.ESTR)),
            "next_meetings": [d.isoformat() for d in outlook.next_meetings],
        },
        "ois_curve": None if curve is None else {
            "curve_id": curve.curve_id, "value_date": curve.value_date.isoformat(),
            "convention": "tipo cero, capitalización continua, base ACT/360",
            "points": [{"tenor": p.tenor, "maturity": p.maturity.isoformat(), "days": p.days,
                        "zero_rate_pct": _round(p.zero_rate_pct, 4)} for p in curve.points],
            "forward_convention": ("forward_rate_pct = ln(DF(t1) / DF(t2)) / ((t2 - t1) / 360), continuo, ACT/360: "
                                   "el tipo a un día medio que descuenta el mercado en cada tramo (incluye primas a "
                                   "plazo). minus_deposit_rate_pp y minus_estr_pp: forward menos el tipo de hoy, en pp; "
                                   "positivo = descuenta tipos más altos (aproximación: continuo frente a simple, "
                                   "décimas de punto básico)."),
            "forwards": [{"period": f.period, "start": f.start.isoformat(), "end": f.end.isoformat(),
                          "days": f.end_days - f.start_days, "forward_rate_pct": _round(f.forward_rate_pct, 4),
                          "minus_deposit_rate_pp": _round(spreads[f.period].minus_deposit_rate, 4)
                          if f.period in spreads else None,
                          "minus_estr_pp": _round(spreads[f.period].minus_estr, 4) if f.period in spreads else None}
                         for f in curve.forwards],
            **_origin(src(SourceKey.OIS_CURVE))},
        "inflation_swaps": _inflation_swaps(outlook.inflation_swaps, outlook.inflation_expectations,
                                            rule.inflation_target, src(SourceKey.INFLATION_SWAPS)),
        "inflation": {
            "headline": _inflation(outlook.inflation.headline, src(SourceKey.HEADLINE_ANNUAL),
                                   src(SourceKey.HEADLINE_INDEX)),
            "core": _inflation(outlook.inflation.core, src(SourceKey.CORE_ANNUAL), src(SourceKey.CORE_INDEX))},
        "unemployment": _unemployment(outlook.unemployment, src(SourceKey.UNEMPLOYMENT)),
        "growth": _growth(outlook.growth, src(SourceKey.REAL_GDP)),
        "taylor": {
            "r_star_pct": {"low": rule.r_star_low, "central": rule.r_star_central, "high": rule.r_star_high},
            "inflation_target_pct": rule.inflation_target, "trend_growth_pct": rule.trend_growth,
            "bands": [_band(b) for b in outlook.taylor_bands]},
        "prediction_markets": [_odds(o) for o in outlook.market_odds],
        "central_bank_texts": {
            "statement": _text(outlook.statement, src(SourceKey.STATEMENT)),
            "account": _text(outlook.account, src(SourceKey.ACCOUNT))},
        "sources": [{"key": s.key, "label": s.label, "status": s.status.value, "from_cache": s.from_cache,
                     "fetched_at": s.fetched_at.isoformat() if s.fetched_at else None,
                     "seconds": _round(s.seconds)} for s in outlook.sources],
        "refresh_seconds": _round(outlook.refresh_seconds),
    }
    if prediction is not None:
        view["prediction"] = prediction_section(prediction)
    return view
