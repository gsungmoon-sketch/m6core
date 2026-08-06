"""tests/test_co2_forcing.py — CO2 농도 노브(co2_ppm 로그법칙, 2026-08-06) 검증.

PROGRESS.md "CO2 표현 적절성 검토"(2026-08-06) 후속 구현의 상시 게이트 2종:

  ① dry-gate byte-identical(PROBE-08 관례): co2_ppm=280(기본)이면 밴드 구성에
     가산 부동소수 연산이 아예 없고, step()/benchmark/column_rce 세 소비 경로
     전부가 종전 default_bands4() 하드코딩 시절과 bit 단위로 동일해야 한다.
  ② 강제력 보정: K_CO2_BAND3=0.43(allsky-cal, frozen 300일 실측 역산)이
     co2_ppm=560(2xCO2)에서 표준 순간강제력 3.7±0.2 W/m²(all-sky, Myhre 1998
     5.35·ln2)를 재현해야 한다 — frozen 방식 소형화(100일 런 tail day48-100)로
     단언. 상태의존 실측: day40-60 창 +3.33 / day48-100 창 +3.71 / 300일 tail
     보간 +3.73 / day84-100 창 +3.91 — 구름 스핀업이 안착한 day48-100 창이
     300일 tail 보간과 가장 정합해 이 창을 게이트로 채택(±0.2 안에 여유 포함).

주의: 마지막 테스트는 N=21/L=20 100일 결합런(cuda 가용 시 cuda, 아니면 cpu
float64)이라 단독 ~2-4분 소요 — frozen 재실측은 저비용(스텝당 재계산은 LW 패스
몇 회뿐)이지만 스핀업 자체가 지배 비용. 전체 스위트에 이 시간이 더해진다.
"""
import hashlib
import math

import pytest
import torch

from m6core.clouds import closure as _closure
from m6core.dycore import coupled_step as cs
from m6core.gates import benchmark as bm
from m6core.radiation import bands as _b
from m6core.radiation import column_rce as rce


# ---------------------------------------------------------------------------
# ① 노브 수학 + dry-gate byte-identical
# ---------------------------------------------------------------------------


def test_bands_ppm280_dry_gate_byte_identical():
    """co2_ppm 미지정 == 280.0 명시 == 정수 280 — 전부 같은 무연산 경로."""
    b0 = _b.default_bands4()
    assert b0 == _b.default_bands4(280.0) == _b.default_bands4(280)
    # BAND3 dry가 상수값 그대로(가산 연산 0회 경로 — repr 수준 동일)
    assert b0[2].tau_dry_scale == _b.BAND3_TAU_DRY_SCALE


def test_co2_log_law_exact_dtau():
    """Δτ₃ = k·ln(ppm/280) 정확 재현(양쪽 보정계수) + 타 밴드 완전 무변경 + 가드."""
    base3 = float(_b.BAND3_TAU_DRY_SCALE)
    for ppm in (560.0, 1120.0, 140.0):
        b = _b.default_bands4(ppm)
        assert b[2].tau_dry_scale == base3 + float(_b.K_CO2_BAND3) * math.log(ppm / 280.0)
    bc = _b.default_bands4(560.0, k_co2_band3=_b.K_CO2_BAND3_CLEAR)
    assert bc[2].tau_dry_scale == base3 + float(_b.K_CO2_BAND3_CLEAR) * math.log(2.0)

    b0, b560 = _b.default_bands4(), _b.default_bands4(560.0)
    for i in (0, 1, 3):  # BAND3 외 3밴드는 어떤 ppm에서도 무변경
        assert b560[i] == b0[i]
    assert b560[2].tau_h2o_scale == b0[2].tau_h2o_scale  # h2o 겹침(마스킹)도 무변경
    assert b560[2].frac == b0[2].frac

    with pytest.raises(ValueError):
        _b.default_bands4(0.0)  # 비양수 ppm
    with pytest.raises(ValueError):
        _b.default_bands4(1.0)  # 로그 가산이 BAND3 dry를 음수로 끌어내리는 극한


def _state_hash(st: "cs.Stage3State") -> str:
    h = hashlib.sha256()
    for t in (st.d.zeta, st.d.delta, st.d.T, st.d.q, st.qv, st.Ts, st.T_sub, st.h_ice):
        h.update(t.detach().cpu().numpy().tobytes())
    return h.hexdigest()


def _run20(cfg: "cs.Stage3Config"):
    st = cs.init_state(cfg)
    diag = None
    for i in range(20):
        st, diag = cs.step(st, cfg, sync_diag=(i == 19), compute_clear_sky=(i == 19))
    return _state_hash(st), diag


def test_step_ppm280_byte_identical_including_legacy_tuple():
    """step() 20스텝: 기본 cfg vs co2_ppm=280 명시 vs 종전 하드코딩 구성 그대로의
    수동 튜플 주입(cfg.bands4) — 프로그노스틱 전 텐서 해시 + diag bit 일치."""
    base = dict(N=8, L=4, dt_seconds=1800.0, dev="cpu", dtype=torch.float64)
    h_def, d_def = _run20(cs.Stage3Config(**base))
    h_280, d_280 = _run20(cs.Stage3Config(**base, co2_ppm=280.0))
    legacy = (  # 종전 default_bands4() 본문 구성의 문자 그대로 복제(하드코딩 시절 재현)
        _b.Band("h2o_far_ir", _b.BAND_FRACS[0], _b.BAND1_TAU_DRY_SCALE, _b.BAND1_TAU_H2O_SCALE),
        _b.Band("h2o_vib_rot", _b.BAND_FRACS[1], _b.BAND2_TAU_DRY_SCALE, _b.BAND2_TAU_H2O_SCALE),
        _b.Band("co2_15um", _b.BAND_FRACS[2], _b.BAND3_TAU_DRY_SCALE, _b.BAND3_TAU_H2O_SCALE),
        _b.Band("window_8_12um", _b.BAND_FRACS[3], _b.BAND4_TAU_DRY_SCALE, _b.BAND4_TAU_H2O_SCALE),
    )
    h_leg, d_leg = _run20(cs.Stage3Config(**base, bands4=legacy))
    assert h_def == h_280 == h_leg
    assert d_def.olr == d_280.olr == d_leg.olr
    assert d_def.olr_clear == d_280.olr_clear == d_leg.olr_clear


def test_benchmark_and_column_rce_ppm280_identical_and_560_effective():
    """나머지 두 소비 경로(gates/benchmark, radiation/column_rce)의 dry-gate +
    560 ppm이 실제로 효과를 내는지(무배선 침묵 no-op 방지)."""
    base = dict(N=8, L=4, dt_seconds=1800.0, dev="cpu", dtype=torch.float64)
    cfg0 = cs.Stage3Config(**base)
    st = cs.init_state(cfg0)
    for _ in range(5):
        st, _d = cs.step(st, cfg0, sync_diag=False)
    r0 = bm.radiative_diagnostics_from_state(st, cfg0)
    r280 = bm.radiative_diagnostics_from_state(st, cs.Stage3Config(**base, co2_ppm=280.0))
    assert r0 == r280  # frozen dataclass 전 필드 bit 일치
    r560 = bm.radiative_diagnostics_from_state(st, cs.Stage3Config(**base, co2_ppm=560.0))
    assert r560.olr_clear < r0.olr_clear  # CO2 증가 → OLR 감소(온실 방향)

    rows0 = rce.integrate(rce.ColumnConfig(n_steps=30))
    rows280 = rce.integrate(rce.ColumnConfig(n_steps=30, co2_ppm=280.0))
    assert rows0[-1] == rows280[-1]
    rows560 = rce.integrate(rce.ColumnConfig(n_steps=30, co2_ppm=560.0))
    assert rows560[-1]["olr"] != rows0[-1]["olr"]  # 노브가 RCE 대리 경로에도 실배선


# ---------------------------------------------------------------------------
# ② 2xCO2 순간강제력 3.7±0.2 W/m² (frozen 방식 소형화, ~2-4분)
# ---------------------------------------------------------------------------


def test_co2_560_instantaneous_forcing_allsky_3p7():
    """frozen 오버레이 소형화(원본: PROGRESS 'CO2 표현 적절성 검토' §2의 300일
    실측, 승계 스크립트 co2_ppm_forcing_check.py): 100일 결합런(N=21/L=20/
    dt=1800/f64) tail day48-100 로깅스텝마다 고정 상태에서 default_bands4(ppm)
    밴드로 OLR을 재계산, F = OLR(280) − OLR(ppm).

    단언: (a) 오버레이 항등성 maxdiff 0.0(진단에 실런 파라미터 주입 — C4a 계기
    결함 재발 방지) (b) 280 ppm은 F가 정확히 0.0(byte-identical의 강제력 표현)
    (c) 560 ppm all-sky F = 3.7±0.2(K_CO2_BAND3=0.43 allsky-cal의 보정 목표)
    (d) 1120 ppm은 560보다 크되 2배 미만(로그법칙 + 배증당 −12% 포화 실측과 정합).
    """
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    cases = {
        "560": _b.default_bands4(560.0),
        "1120": _b.default_bands4(1120.0),
        "280": _b.default_bands4(280.0),
    }

    orig_cf = _closure.cloud_fraction
    orig_lw = cs._lw_olr_pass
    cur = {"flag": False, "cf": None}
    recs = []
    sp_box = [None]

    def patched_cf(*args, **kwargs):
        r = orig_cf(*args, **kwargs)
        if cur["flag"]:
            cur["cf"] = r.cf
        return r

    def patched_lw(cf_field, dry_shape, h2o_shape, bands4, B_layer, Ts_clamped):
        # step():clear-sky 패스(cf_field=0)에서만 호출됨(compute_clear_sky=True)
        result = orig_lw(cf_field, dry_shape, h2o_shape, bands4, B_layer, Ts_clamped)
        if cur["flag"] and cur["cf"] is not None:
            gm = sp_box[0].global_mean
            cf = cur["cf"]
            oc0 = float(gm(result))
            oa0 = float(gm(orig_lw(cf, dry_shape, h2o_shape, bands4, B_layer, Ts_clamped)))
            row = dict(olr_clear_base=oc0, olr_allsky_base=oa0, cand={})
            for name, bp in cases.items():
                oc = float(gm(orig_lw(cf_field, dry_shape, h2o_shape, bp, B_layer, Ts_clamped)))
                oa = float(gm(orig_lw(cf, dry_shape, h2o_shape, bp, B_layer, Ts_clamped)))
                row["cand"][name] = (oc0 - oc, oa0 - oa)  # (f_clear, f_allsky)
            recs.append(row)
        return result

    ident = 0.0
    try:
        _closure.cloud_fraction = patched_cf
        cs._lw_olr_pass = patched_lw
        cfg = cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev=dev, dtype=torch.float64)
        state = cs.init_state(cfg)
        sp_box[0] = state.d.sp
        n_days, tail_from, log_every = 100, 48, 48
        n_steps = int(n_days * 86400.0 / cfg.dt_seconds)
        for i in range(1, n_steps + 1):
            is_log = i % log_every == 0
            pre_day = state.t_seconds / 86400.0
            cur["flag"] = bool(is_log and pre_day >= tail_from - 0.6)
            cur["cf"] = None
            state, diag = cs.step(state, cfg, sync_diag=is_log, compute_clear_sky=is_log)
            if is_log and recs:
                # (a) 오버레이 항등성: 교란=0 재계산이 실제 diag와 완전 일치해야
                ident = max(ident, abs(recs[-1]["olr_clear_base"] - diag.olr_clear))
                ident = max(ident, abs(recs[-1]["olr_allsky_base"] - diag.olr))
        assert torch.isfinite(state.d.T).all() and torch.isfinite(state.qv).all()
    finally:
        _closure.cloud_fraction = orig_cf
        cs._lw_olr_pass = orig_lw

    n = len(recs)
    assert n >= 40  # day48-100 일일 로깅
    assert ident == 0.0, f"frozen 오버레이 항등성 위반: maxdiff={ident:.3e}"

    def mean_f(name, idx):
        return sum(r["cand"][name][idx] for r in recs) / n

    # (b) 280 항등: 강제력이 정확히 0.0 (모든 기록에서, 평균 아님)
    for r in recs:
        assert r["cand"]["280"] == (0.0, 0.0)

    f560_clear, f560_allsky = mean_f("560", 0), mean_f("560", 1)
    f1120_allsky = mean_f("1120", 1)
    # (c) 2xCO2 표준 순간강제력(allsky-cal 보정 목표): 3.7±0.2 W/m²
    assert abs(f560_allsky - 3.7) <= 0.2, (
        f"F_allsky(560ppm)={f560_allsky:+.3f} W/m² — 3.7±0.2 밖 "
        f"(참고 F_clear={f560_clear:+.3f})"
    )
    # (d) 4xCO2 단조 + 로그 포화(배증당 감쇠 — 2배 미만)
    assert f560_allsky < f1120_allsky < 2.0 * f560_allsky
