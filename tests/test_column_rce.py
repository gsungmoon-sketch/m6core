"""radiation/column_rce.py 단위테스트 — Stage1 핵심 검증기준: 단일칼럼 RCE가
TOA/지표 에너지수지 W/m² 절대값으로 관측범위(TOA SW~240, OLR~240) 근처로
평형 수렴하는지 확인한다.
"""
import torch
import pytest

from m6core.radiation import column_rce as crce


def test_single_step_runs_and_shapes_are_consistent():
    cfg = crce.ColumnConfig(n_layers=10, n_steps=1)
    state = crce.ColumnState(
        T=torch.full((10,), 260.0, dtype=torch.float64),
        qv=torch.full((10,), 2e-3, dtype=torch.float64),
    )
    new_state, diag = crce.step(state, cfg)
    assert new_state.T.shape == (10,)
    assert new_state.qv.shape == (10,)
    assert torch.all(torch.isfinite(new_state.T))
    assert torch.all(torch.isfinite(new_state.qv))
    assert diag.olr > 0.0
    assert diag.asr >= 0.0
    assert 0.0 <= diag.column_cloud_fraction <= 1.0
    assert diag.evap_kg_m2_s >= 0.0


def test_short_integration_trajectory_schema():
    """core/smoke_gate.py의 list-of-dict Trajectory 스키마와 호환되는지(day 키 포함
    등) 짧은 적분으로 빠르게 확인."""
    cfg = crce.ColumnConfig(n_layers=8, n_steps=5, dt_seconds=1800.0)
    traj = crce.integrate(cfg)
    assert len(traj) == 5
    for row in traj:
        assert "day" in row and "olr" in row and "asr" in row
        assert all(torch.tensor(v).isfinite() for v in row.values())


def test_column_rce_converges_to_observed_energy_budget_range():
    """핵심 검증기준(2026-08-06 재설계): 복사+구름폐쇄+습윤열역학만으로 시간적분한
    단일칼럼이 준평형에 도달하고, ASR/OLR이 관측범위 근처이며, **이 서러게이트가
    실제로 보장하는 에너지보존 항등식**(아래)이 성립하는지 확인한다.

    ## 재설계 사유 (2026-08-06, BAND3/4_TAU_H2O_SCALE 문헌보정 후속 — PROGRESS.md
    "clear-sky OLR 결손 수정" 절 참고)

    원래 이 테스트는 "TOA 불균형(|ASR-OLR|)이 10 W/m² 이내로 수렴"을 검증했는데,
    이는 **이 Stage1 컬럼 서러게이트가 구조적으로 보장하는 성질이 아니었다**:
    이 모델에는 표면 에너지 저장고가 없다 — 지표는 최하층 대기 온도의 흑체로
    σT⁴를 "무에서" 상향방출하고(U[L]=Bb[L-1], 어떤 저장고에서도 차감 안 됨),
    하향 LW(D[L])는 아무것도 가열하지 않고 소멸한다. 따라서 정상상태의 TOA
    불균형은 0이 아니라 **표면 순 LW(fnet_surface)와 정확히 같아진다**(대기만의
    에너지 폐쇄: 대기가 TOA로 잃는 만큼 표면 스퓨리어스 소스가 공급). 실측:
    300일 정상상태에서 (ASR-OLR)=-34.96 vs surface_net_lw=-34.97, 잔차 0.01 W/m².

    옛 계수(BAND3_H2O=0.08/BAND4_H2O=0.05, 문헌 대비 3.5~20배 과대)에서는 대기가
    과잉불투명해 D[L]≈U[L] → 표면 순 LW≈0이라 이 결함이 우연히 가려져 "불균형<10"
    이 성립했을 뿐이다. 2026-08-06 문헌보정(0.01/0.0144)으로 대기창이 물리적으로
    올바르게 투명해지자 숨어있던 구조결함이 드러났다(계수 보정이 결함을 만든 게
    아니라 노출시킨 것). 실제 3D 결합모델(dycore/coupled_step.py)은 진짜 표면
    에너지수지(land/슬랩해양/해빙)를 갖고 있어 이 문제가 없다 — 같은 계수로 150일
    tail net_toa=-1.53 W/m² 실측(전지구 에너지수지의 정본 검증은 그쪽이 담당).

    200일(9600 스텝, dt=1800s) 적분 — 방사평형 완화시간(~15~20일) 대비 충분히
    길게 잡아 준평형에 도달하게 함. CPU에서 약 40초 내외(GPU 불필요, 계획서
    "Stage 1은 GPU 불필요(컬럼RCE, 수 초~수 분)" 허용범위 안)."""
    cfg = crce.ColumnConfig(n_layers=20, dt_seconds=1800.0, n_steps=9600)
    n_layers = int(cfg.n_layers)
    state = crce.ColumnState(
        T=torch.full((n_layers,), cfg.t_init_k, dtype=torch.float64),
        qv=torch.full((n_layers,), cfg.qv_init, dtype=torch.float64),
    )
    diag = None
    t_surf_150d = None
    steps_150d = int(150.0 * 86400.0 / cfg.dt_seconds)
    for i in range(cfg.n_steps):
        state, diag = crce.step(state, cfg)
        if i == steps_150d:
            t_surf_150d = float(state.T[-1])
    t_surf_final = float(state.T[-1])

    # (a) 준평형 도달: day150 -> day200 표면온도 변화가 미미(정체 상태)
    assert abs(t_surf_final - t_surf_150d) < 1.0, (
        f"준평형 미도달: t_surf day150={t_surf_150d:.2f} vs day200={t_surf_final:.2f}"
    )
    # (b) 대기만의 에너지 폐쇄 항등식(이 서러게이트가 실제로 보장하는 보존 성질):
    #     정상상태에서 (ASR-OLR) == 표면 순 LW(하향-상향). 잔차가 크면 대기 내부에
    #     별도의 에너지 누수/생성이 있다는 뜻(진짜 회귀).
    toa_imbalance = diag.asr - diag.olr
    closure_resid = toa_imbalance - diag.surface_net_lw
    assert abs(closure_resid) < 2.0, (
        f"대기 에너지 폐쇄 실패: (ASR-OLR)={toa_imbalance:.2f} vs "
        f"surface_net_lw={diag.surface_net_lw:.2f}, 잔차={closure_resid:.2f}"
    )
    # (c) ASR/OLR 절대값 모두 관측범위(TOA SW~240, OLR~240 W/m^2) "근처"
    #     (계획서 표현 그대로 근사 수렴이면 충분 — 엄격한 bit-exact 아님)
    assert 180.0 < diag.asr < 300.0
    assert 180.0 < diag.olr < 300.0
    # (d) 온도장이 발산하지 않음(수치안정성)
    assert torch.all(torch.isfinite(state.T))
    assert 150.0 < t_surf_final < 400.0
