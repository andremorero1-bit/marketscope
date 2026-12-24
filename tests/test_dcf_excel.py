import pytest

from marketscope.risk import dcf_value


def test_dcf_matches_independent_excel_model():
    # AAPL inputs and expected values come from MarketScope_DCF.xlsx
    out = dcf_value(136.06, 0.08, 0.09, 0.025, 94.48, 56.72, 14.532)
    assert out["pv_flows"] == pytest.approx(661.8036146, abs=1e-3)
    assert out["pv_terminal"] == pytest.approx(2048.930669, abs=1e-3)
    assert out["ev"] == pytest.approx(2710.734283, abs=1e-3)
    assert out["per_share"] == pytest.approx(183.9371, abs=1e-3)


def test_dcf_matches_excel_sensitivity_corner():
    # WACC 7%, terminal growth 1.5%: the sensitivity table shows 226.56
    out = dcf_value(136.06, 0.08, 0.07, 0.015, 94.48, 56.72, 14.532)
    assert out["per_share"] == pytest.approx(226.56, abs=0.01)