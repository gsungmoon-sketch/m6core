# Stage 0 — 초기 기초값 소싱 + 물리건강성 스모크 검증 체크리스트

출처: `~/.claude/plans/optimized-sniffing-llama.md` §Stage 0 표(그대로 이식) +
각 CANDIDATE 항목에 "다음 실행할 스모크 검증 계획" 열 추가(이번 라운드 신규,
Stage 1 이후 실제 GPU 스모크런에 쓸 체크리스트).

**절차(계획서 원문)**: 문헌값은 곧바로 "①채택확정"이 아니라 `status=CANDIDATE`로
시작한다.
1. 서브시스템별로 REGISTRY.md에서 문헌대조 이력이 있는 값을 `CANDIDATE` 태그로 나열.
2. 각 CANDIDATE에 대해 `core/smoke_gate.py`로 단기(100~300일) GPU 스모크런 실행 —
   SNOWBALL-FLAG(SSTpole 붕괴, SSTeq는 반드시 열대정상 유지 여부로 계절오탐과
   진짜붕괴 구분), 물수지, 에너지수지 게이트 통과 확인.
3. 통과하면 `status=ADOPTED`로 승격해 코드에 하드코딩. 실패하면 `status=REJECTED`로
   표시하고 ③자유변수 또는 ②비교대상으로 재분류 — "실패=구조버그"뿐 아니라
   "실패=이 문헌값이 이 모델 근사구조와 안 맞음"이라는 제3의 판정도 명시적으로 허용.

이번 라운드는 GPU 실행 없음(순수 파이썬 게이트 함수 + pytest 유닛테스트만 완료).
아래 "다음 스모크 검증 계획"은 Stage 1(컬럼RCE) / Stage 2(SI 동역학코어) 이후 실제
GPU런이 준비됐을 때 그대로 실행 순서로 쓸 체크리스트다.

| 서브시스템 | CANDIDATE(문헌, 스모크 검증 후 ADOPTED 여부 결정) | ③자유변수(EKI 대상, 검증 불필요) | 다음 스모크 검증 계획 |
|---|---|---|---|
| 동역학 마찰 | `TAU_FRIC`=Held&Suarez 1994(~1일) | `SIGMA_B` 경계층두께(②비교대상 우선) | Stage 2(SI 동역학코어) 확정 직후, N=21 저해상도 100~300일 스모크. 마찰 시간척도는 물수지/에너지수지에 직접 개입하지 않으므로 `judge_snowball` 1차 게이트 + 스핀업 안정성/제트형성 정성진단 병행. |
| 해빙 알베도 | `OCEAN_ALBEDO=0.06`(실측, 단독기여 명확) | `ICE_ALBEDO`(v1의 "실측" 분류 철회 — 3-노브 동시보정값, ②비교대상으로 재유도 필요) | Stage 3(land+계절+지표) 결합 직후 300일 스모크. `judge_snowball` + `judge_water_balance` 병행(알베도는 SW흡수 경로라 물수지에도 간접영향). |
| 해빙 임계선 | `ICE_EDGE_CRIT≈30°`(Budyko/Sellers/North 1975) | `ICE_EDGE_WARN` | Stage 4(해빙모듈 완성) 300일 스모크. `judge_snowball`을 1차 게이트로, 극지 빙하선 위도(phi) 궤적을 함께 판정 — 오늘 tau_dry 반례와 동일 절차(SSTeq 열대정상 + SSTpole 단조성 이중조건). |
| OHT | `qflux_oht_pw=2.0 PW`(Trenberth) | 형상함수 다중모드 계수(피크 15-20°/꼬리 55-62° 목표치만 참고, 함수형 자체는 ③) | Stage 4, 300일 스모크. OHT는 에너지수지 폐합에 직접 개입하므로 `judge_energy_balance`(dEtot/dt)를 1차 게이트로, `judge_snowball`을 2차 교차검증으로. |
| 복사 | Frierson(2006) 원논문 위도-습윤도 의존형(고정형 아닌 원형) — 오늘 tau_dry 스모크 실패 전례가 있으므로 dry/water 절대 스케일은 CANDIDATE일 뿐 채택 아님, 반드시 스모크 통과 후에만 ADOPTED | 밴드별 `tau_scale`/`kwv_scale` | Stage 1(컬럼RCE) 통과 후 Stage 2 결합 100~300일 스모크. `judge_snowball` 필수(오늘 tau_dry가 바로 이 항목의 반례였음, §0) + `judge_water_balance` 동시 확인(강수효율에 직결). |
| 대류 | `TAU_C=0.262`(≈2시간) | CAPE 트리거, `RH_SBM` | Stage 3(습윤+대류 결합) 100일 스모크. 대류가 강수 트리거라 `judge_water_balance`(P/E)를 1차 게이트로, `judge_snowball`은 보조. |
| 표면 플럭스 | 없음(②로 강등) | `C_D` SI 재유도는 ps0 확정 후 별도 검증 필요(REGISTRY 발굴#23, 직접치환 금지) — 그 전까진 ②비교대상 | 문헌후보 없음(스모크 대상 아님) — ps0(P0) 확정 후 SI 재유도 완료 시점에 별도로 Stage 0 표에 재등재하고 그때 다시 계획 수립. |
| 구름폐쇄 | 없음 | 전부(`rh_crit` 포함) | 문헌후보 없음 — 전부 EKI ③ 자유변수 대상이므로 Stage 0 스모크 대상이 아님(Stage 5 EKI 프레임워크에서 튜닝). |

## 참고

- SNOWBALL-FLAG 판별 로직(계절오탐 vs 진짜붕괴 구분)은 `core/smoke_gate.py::judge_snowball`에
  이미 함수화돼 있고, `wiki/AUDIT-LOG.md` 2026-07-27 "M5-INT 눈덩이가드 극야 오탐" +
  오늘(2026-08-05) HH-H tau_dry 스모크 실측(5210~5239행)을 그대로 승계했다.
- `judge_water_balance`/`judge_energy_balance`의 임계값(`PE_THRESHOLD_DEFAULT=0.05`,
  `DETOT_THRESHOLD_DEFAULT=1e-3`)은 `m5dev/const_table.py`의 `PE_TH`/`DETOT_TH` 주석을
  승계했다 — 단 `DETOT_TH`는 원본에도 "유도 미확인"으로 명시돼 있으므로 이 기본값은
  자리표시자이며, 실제 GPU 스모크런에서 실측 재보정이 필요하다(추측을 확정값처럼
  쓰지 않는다는 감사 규율 유지).
- 이 표의 모든 CANDIDATE가 ADOPTED 또는 명시적 REJECTED+재분류로 종결돼야
  계획서 §완료판정기준 4를 만족한다(미결 상태로 남은 CANDIDATE 없음).
