# m6core 참고문헌·상수 출처 대장 (REFERENCES.md)

작성: 2026-08-06 (fable 에이전트, 감독 지시 — 문헌조사·상수 출처 종합 정리).
정본 규칙: **상수 값은 이 문서가 아니라 코드가 정본**이다. 이 문서의 모든 값은
2026-08-06 시점 코드에서 `core/tags.py` 전역 레지스트리를 실제 임포트·덤프해
추출한 실값(102개 전수)이며, 문서-코드 불일치 발견 시 코드 값을 기재하고 불일치를
명시한다. wiki(`~/forth-weather-gpu/wiki/`)는 기록관 소관의 감사추적이므로 여기서는
참조만 한다(수정 금지).

---

## 1. 서론 — 목적과 분류체계

### 1.1 목적

m6core 개발 과정의 문헌조사(h2o 밴드, clear-sky 복사수지, 외부 표준기법 대조조사
등)는 PROGRESS.md 곳곳과 코드 독스트링에 흩어져 있다. 이 문서는 **실제 채택한
방법·상수를 중심으로** 그 출처를 한 곳에 모은 대장이다. 목표는 두 가지:

1. 채택된 모든 상수에 출처(또는 "출처 없음"이라는 정직한 표시)를 기재해 신뢰성 확보.
2. "출처 불완전" 상수 목록을 명시해 다음 보강 과제로 만든다 (§6).

### 1.2 분류체계 (core/tags.py `ConstSource`)

모든 모듈 최상위 수치 상수는 `@const(source=..., ref=...)` 데코레이터 없이는
임포트가 실패한다(`verify_all_tagged`). 분류는 3종:

| 분류 | 의미 | 상태(status) |
|---|---|---|
| **LIT** | ①문헌 기초값. "문헌값=안전"으로 가정하지 않음 | CANDIDATE → (스모크 게이트 통과 시) ADOPTED / (실패 시) REJECTED |
| **OBS** | ②관측앵커 또는 SI/지구물리 표준 정의값(단독 기여 명확) | 없음(즉시 사용 가능) |
| **FREE** | ③자유변수(EKI 튜닝 대상). 문헌 대조 자체가 불성립 | 없음 |

2026-08-06 현재 전수: **총 102개 = FREE 49 / OBS 39 / LIT 14**
(LIT 내역: CANDIDATE 13, ADOPTED 1 — `OHT_PEAK_PW_DEFAULT`뿐이며 그마저 재판정
부기가 붙어 있다, §2.6 참고).

### 1.3 CANDIDATE→ADOPTED 승격 절차 (core/smoke_gate.py)

LIT 상수는 물리건강성 3게이트 **전부** 통과 시에만 ADOPTED로 승격한다:

1. **SNOWBALL** — SSTpole 절대임계 240 K(+계절반등 5 K/10일 인지), SSTeq ≥ 290 K.
2. **물수지** — |P/E − 1| < 0.05 (tail-window 마지막 10%, 스핀업 배제).
3. **에너지수지** — tail-window(마지막 1/3) 평균 |net TOA| < 1.5 W/m²
   (2026-08-06 재설계: CERES 관측잔여 불균형 ~0.6–0.85 W/m² [Trenberth & Fasullo
   2008; Loeb et al. 2012] + tail 표본 표준오차 2σ 여유 → 1.5로 반올림).

실패는 "구조버그"뿐 아니라 "이 문헌값이 이 모델 근사구조와 안 맞음"이라는 제3의
판정도 허용된다(그 경우 REJECTED 후 OBS/FREE로 재분류). 실제 전례: `ICE_ALBEDO`가
2026-08-05 ADOPTED 승격 후 2026-08-06 절차위반 발견(3게이트 중 SNOWBALL만 배선)으로
CANDIDATE로 되돌려졌다(§2.6).

### 1.4 표 읽는 법

각 행: 상수명(코드 위치) / 채택값(코드 실값) / 분류[상태] / 출처 / 검증·재보정 이력.
- 출처 표기 뒤 **[미수집]** = 문헌명은 코드/문서에 명시돼 있으나 원문을 이번
  조사에서 수집·대조하지 못함(서지는 §7에 통상 인용으로 기재하되 동일 표시).
- **⚠️출처 불완전** = 문헌명 자체가 없거나("교과서 관행값" 등) 내부 문서만 인용 —
  §6 보강 목록에 집계.
- FREE 상수의 "출처" 칸은 설계 근거·초기값 유래만 적는다(문헌 채택 아님).

---

## 2. 서브시스템별 상수 표

### 2.1 기초 물리·지구물리 상수 (`core/units.py`, `moist/thermo.py`)

| 상수 | 값 | 분류 | 출처 |
|---|---|---|---|
| `G` (units) | 9.80665 | OBS | CODATA/ISO 80000-3 정의값(exact) |
| `R_D` (units) | 287.05 | OBS | CODATA R*=8.31446 + US Standard Atmosphere 1976 M_d=28.9647e-3에서 유도 (AMS Glossary / Emanuel 1994 Table 2.1 [미수집]) |
| `CP_D` (units) | 1004.64 | OBS | AMS Glossary / Emanuel 1994 Table 2.1 [미수집] |
| `KAPPA` (units) | 0.2857242… | OBS | 파생량 R_D/CP_D — m5dev 레거시 2/7 근사와의 일치가 회귀앵커(코드 assert) |
| `LV` (units) | 2.501e6 | OBS | 0°C 증발잠열 표준값 (AMS Glossary / Emanuel 1994 [미수집]) |
| `LS` (units) | 2.834e6 | OBS | 0°C 승화잠열 표준값 — LV+LF≈LS 항등 정합성 체크 포함 |
| `P0` (units) | 1e5 Pa | OBS | 기상학 표준 기준기압(AMS Glossary, 온위 정의 관행) |
| `SIGMA_SB_PHYS` (units) | 5.67e-8 | OBS | CODATA 2018 (SI 기본상수 유도 exact) |
| `S0_TOA` (units) | 1361.0 | OBS | TSI 컨센서스 ~1361 W/m² (Kopp & Lean 2011 [미수집]; IPCC AR5/AR6 관행값) |
| `OMEGA` (units) | 7.292e-5 | OBS | 항성일 86164.09 s 기준 2π/T (Held & Suarez 1994 등 GCM 벤치마크 관행과 일치) |
| `ARAD` (units) | 6.371e6 | OBS | IUGG 지구 평균반경 관행값 |
| `T0` (units) | 300.0 | FREE | 무차원화 기준온도 앵커 — 설계 선택(관측 288 K 아님을 명시) |
| `R_V` (thermo) | 461.52 | OBS | CODATA R* + 물 분자량 18.015e-3에서 유도(AMS Glossary) |
| `T_TRIPLE` (thermo) | 273.16 | OBS | ITS-90 정의 앵커(exact) — 물/얼음 포화곡선 공통 적분기준점 |
| `ES_TRIPLE` (thermo) | 611.657 | OBS | CIPM/ITS-90 표준값 (Wexler 1976 / Goff-Gratch 계열 공유 앵커 [미수집]) |
| `T_FREEZE` (thermo) | 273.15 | OBS | 0°C 표준대기압 결빙점 관행값 |
| `T_ICE_MIXED_MIN` (thermo) | 233.15 | OBS | WMO/CIMO Guide 및 GCM 미소물리(Morrison 2 등) −40°C 혼합상 하한 관행 [미수집] |

### 2.2 복사 (`radiation/bands.py`, `radiation/column_rce.py`)

4-밴드 picket-fence 회색복사. 밴드 분해 자체(`BAND_FRACS`=(0.4,0.25,0.25,0.1))는
문헌 스펙트럼 분해가 아닌 설계 선택(FREE)이다.

| 상수 | 값 | 분류 | 출처 / 이력 |
|---|---|---|---|
| `BAND1_TAU_DRY_SCALE` | 0.15 | FREE | 밴드별 tau_scale은 계획서 Stage0가 ③자유변수로 명시. 2026-08-05 tau_dry=3.5 완전포화 반례 이후 sub-saturated 시작값 |
| `BAND1_TAU_H2O_SCALE` | 1.0 | FREE | ③자유변수 (EKI 대상) |
| `BAND2_TAU_DRY_SCALE` | 0.1 | FREE | ③자유변수 |
| `BAND2_TAU_H2O_SCALE` | 0.55 | FREE | ③자유변수 |
| `BAND3_TAU_DRY_SCALE` | 0.55 | FREE | ③자유변수 (well-mixed CO2 주력 밴드) |
| `BAND3_TAU_H2O_SCALE` | **0.01** | FREE | **2026-08-06 문헌보정** 0.08→0.01: HITRAN2016+MT_CKD 3.2 연속체 κ_cnt,1=0.004 m²/kg (arXiv:2508.09353 Table 1, T=260 K/p=500 hPa/RH=100% 기준 — 저자표기 혼선은 §7 주1) 문헌조사와 코드조사(dry_shape 무차원 [0,1] vs h2o_shape 물경로 kg/m² 차원결함, 6.6~64배 인플레; 기존 0.08은 문헌 대비 ~20배 과대)가 독립 확인. 문헌범위 0.004~0.01 상단(최소축소=보수적) 채택, GPU 150일 결합런 실측. PROGRESS.md 4041–4230, 4594–4698행 |
| `BAND4_TAU_DRY_SCALE` | 0.03 | FREE | ③자유변수 (대기창 8–12 µm, 정의상 거의 투명) |
| `BAND4_TAU_H2O_SCALE` | **0.0144** | FREE | **2026-08-06 문헌보정** 0.05→0.0144: **Isca GEEN 스킴 window 계수 b_win=147.11의 kappa 환산** — dτ/dm=b·q·g/p0 → 147.11×9.8/1e5=**0.0144 m²/kg** (Isca 공식문서 two_stream_gray_rad 원문 확인, PROGRESS.md 4072–4107행; "실제 GCM 재보정치 anchor라 HITRAN 순수값 0.004보다 신뢰도 근소우위" 판정). frozen-state 12조합 전수 그리드 중 목표(OLR_clear 264.5) 초과폭 최소 조합 → 실제 프로그노스틱 150일 재검증(OLR_clear 245.96→262.85, 잔차 −1.65). ⚠️wiki §M-1: frozen 근사 +4.06 W/m² 계통 과대편향 미해결 등재, §M-5: 과습 상태 적합(convect.py 물주입 수리 후 재선택 요망) — 채택 유지하되 확정 아님 |
| `BAND_FRACS` | (0.4,0.25,0.25,0.1) | FREE | picket-fence 설계 선택 — spectral_band.py 원 설계(50/30/20 3밴드)의 4밴드 재분해 |
| `SATURATION_TR_FLOOR` | 1e-3 | FREE | check_band_saturation() 진단 임계(방법론 선택) |
| `C_E` (column_rce, land 사본 동기) | 1.3e-3 | LIT[CANDIDATE] | 벌크 증발 교환계수 해양 관행값 — Large & Pond 1982 계열 [미수집]. 2026-08-05 감사 정정 2건: '1981'은 운동량(C_D) 논문 오귀인→1982로, source=OBS는 '미검증' 자체판단과 모순→LIT/CANDIDATE로 재분류 |
| `RHO_AIR_SURF` (column_rce=land) | 1.2 | OBS | ISA 15°C, 1013.25 hPa 해면 공기밀도 관행값 |
| `TAU_EXP_DEFAULT` (column_rce=coupled_step) | 2.0 | FREE | ⚠️**오귀인 정정 사례**: 'Frierson(2006) σ² 관행' 인용이 2026-08-05 감사에서 오귀인 판정(원논문 실제식은 선형+4차 혼합·위도의존형) — 인용 제거, LIT→FREE 재분류. 근거 없는 설계값임을 명시 |
| `WIND_SPEED_REF` (column_rce) | 5.0 | FREE | 컬럼모델에 동역학 없음 → 대표풍속 자유설계(EKI 후보) |
| `MAX_DT_PER_STEP_K` (column_rce) | 3.0 | FREE | explicit Euler 수치안정화 클램프(물리상수 아님) — EKI 제외목록(§2.9) |
| `N_LAYERS_DEFAULT` (column_rce) | 20 | FREE | 연직 이산화 설계 선택 |

### 2.3 구름 (`clouds/closure.py`, `clouds/coupling.py`)

계획서 Stage0가 구름폐쇄 전체를 ③FREE(EKI 대상)로 분류 — 문헌 채택값이 아니라
관측목표(SW_CRE/LW_CRE, §4)에 대한 적합값이다.

| 상수 | 값 | 분류 | 출처 / 이력 |
|---|---|---|---|
| `RH_CRIT_DEFAULT` | 0.7 | FREE | m5dev 관행값 초기승계(문헌 채택 아님), EKI 대상 |
| `OMEGA_RHCRIT_SHIFT_MAX` | 0.15 | FREE | 설계 노브(< 0.3×RH_CRIT 제약) |
| `OMEGA_SCALE` | 0.1 Pa/s | FREE | 종관 상승기류 전형치 근방 설계값 |
| `QC_FLOOR` | 2e-5 | FREE | 응축수 보정 임계(설계 노브) |
| `QC_RAMP_SCALE` | 1e-6 | FREE | 시그모이드 폭 — qc=0 기준선에서 순수 RH-PDF 식과 일치하도록 비율 설계 |
| `CLOUD_ALBEDO_DEFAULT` (a_cloud) | **0.4696** | FREE | 3차 재보정(2026-08-06): 1차 cpdf_maineki 승계 0.2329 → 2차 60일 진단 역산 0.3433 → 옵션C(대류 재설계)로 구름장 stale → 3차 150일 tail(day≥100) 기준 재탐색+뉴턴보정 1회. 최종 실측 SW_CRE=−46.08(목표 −45.5). 60일 진단은 옵션C 이후 구름장에서 신뢰불가 판명(전이상태). 모델 결정론 재현성 검증 완료(RNG 전무). ⚠️wiki §M-2/M-5: 시점 미확인+과습 상태 적합 2건으로 「채택 확정 금지」 유보 등재 |
| `EPSILON_C_DEFAULT` (coupled_step=column_rce 사본 동기) | **0.3719** | FREE | a_cloud와 동일 3차 재보정 이력. 최종 실측 LW_CRE=26.39(목표 27.0). 두 사본 비동기화 재발 방지 원칙으로 동시 갱신. ⚠️동일 유보 |
| `SURFACE_ALBEDO_OCEAN` | 0.06 | OBS | 해양 지표알베도 실측 관행값 — STAGE0_BASELINE.md/REGISTRY.md §L-1 대조완료 항목 승계 |

### 2.4 습윤·대류 (`moist/convect.py`, `moist/transport.py`)

| 상수 | 값 | 분류 | 출처 / 이력 |
|---|---|---|---|
| `TAU_C_S` | 7200 s | LIT[CANDIDATE] | Betts & Miller (1986) 계열 관행 대류이완 시간척도(~2 h) [미수집] — STAGE0_BASELINE '대류' 행 TAU_C=0.262(무차원)의 SI 재표현. 3D 결합 장기검증 전이라 CANDIDATE 유지 |
| `CAPE_MIN` | 5e-4 | FREE | 발동 크기임계(미세오발동 방지) — m5dev spectral_convect.py 동일 관행값 |
| `RH_SBM` | 0.7 | FREE | 대류 목표 상대습도 — m5dev 관행값 승계, ③자유변수 |
| `SIG_CB` | 0.9 | FREE | 구름기저 σ 하한 — m5dev 승계 |
| `TRACER_TAU_DIFF_DEFAULT_S` (transport) | 21600 s | FREE | 트레이서 하이퍼확산 e-folding — si_solver와 같은 관행범위, 독립 노브 |

방법(값 아닌 구조)의 문헌근거는 §3.3 참고: SBM(Betts-Miller), 옵션C Isca
`qe_moist_convection` deep/shallow 동형, Frierson 2007 무강수 얕은대류 β 재정규화.

### 2.5 지표 (`surface/land.py`, `surface/seasonal.py`, `surface/diurnal.py`)

| 상수 | 값 | 분류 | 출처 / 이력 |
|---|---|---|---|
| `CP_WATER` | 4186 | OBS | AMS Glossary 표준값 |
| `RHO_WATER` | 1000 | OBS | ISO/기상학 관행(4°C 근사) |
| `CP_SOIL` | 800 | OBS | ⚠️출처 불완전 — "토양물리학 교과서 관행범위 700~900 중간값"(문헌명 없음) |
| `RHO_SOIL` | 1600 | OBS | ⚠️출처 불완전 — "교과서 관행범위 1200~1800 중간값"(문헌명 없음) |
| `SOIL_THERMAL_CONDUCTIVITY_W_M_K` | 0.65 | OBS | ⚠️출처 불완전 — "교과서 관행범위(건조사질토 ~0.3 ~ 습윤토 ~1.0) 중간값"(문헌명 없음) |
| `C_H` | 1.3e-3 | OBS | ⚠️출처 불완전 — "해양 중립성층 관행값"(C_E와 같은 범위라는 진술만, 문헌명 없음. C_E가 LIT/CANDIDATE로 재분류된 것과 달리 이 사본은 OBS 유지 — 분류 일관성 재검토 여지) |
| `C_E` (land 사본) | 1.3e-3 | LIT[CANDIDATE] | §2.2 C_E와 동일(2026-08-05 Stage4 감사에서 사본 동기화) |
| `LAND_ALBEDO` | 0.25 | FREE | 균일 육지 대표값 — IPCC/CERES 관행범위 0.15~0.35 중간값(5-biome 세분류 의도적 생략). 2026-08-06 0.30→0.25 정정: 구값이 근거문(중간값)과 자기모순, 청천 알베도 결손 교정의 일부(PROGRESS 참고) |
| `LAND_EVAP_BETA` | 0.3 | FREE | 프로그노스틱 토양수분 부재의 대리 노브(반건조~중습윤 대표), EKI 대상 |
| `LAND_SKIN_DEPTH_M` | 0.075 | FREE | m5dev SKIN_DEPTH_M 바이옴표(0.05~0.10, force-restore 관행범위) 중간값 — 2026-08-06 2층 구조 도입 시 신규 |
| `LAND_SUBSTRATE_DEPTH_M` | 0.5 | FREE | 구 LAND_SKIN_DEPTH_M(0.5 m) 재검증 후 재명명 — m5dev 5-biome substrate 등가깊이 역산(0.43~1.05 m) 범위 내부임을 직접 계산 확인 |
| `OCEAN_MIXED_LAYER_DEPTH_M` | 50.0 | FREE | idealized slab-ocean 관행범위(Frierson 2006 계열 1~50 m) 중 계절실험용 상단. ⚠️**미해소 divergence**(코드 자체 기록): wiki REGISTRY §L-1은 동일 물리량 c_ml=25 m·①확정(APE/Neale & Hoskins 2000 [미수집])으로 명시 — 2배 차이+분류 강등. 뗏목 원칙으로 50 m 유지 채 기록, 계절순환 스모크런 비교 후 결정 예정(`check_lineage('c_ml')` 플래그로 기계 추적) |
| `MAX_DT_PER_STEP_K_SURFACE` | 5.0 | FREE | 수치안정화 클램프 — EKI 제외 |
| `RHO_AIR_SURF` | 1.2 | OBS | §2.2와 동일 |
| `OBLIQUITY_DEG` (seasonal) | 23.44 | OBS | IAU/Astronomical Almanac 관행값 |
| `T_YEAR_S` (seasonal) | 31557600 | OBS | 회귀년 365.25 solar day (Astronomical Almanac 관행) |
| `T_DAY_S` (diurnal) | 86400 | OBS | 평균 태양일 — SI 초 정의 유래 exact |

### 2.6 해빙·해양 (`ocean_ice/seaice.py`, `ocean_ice/oht.py`)

해빙은 Semtner(1976) 0층 열역학의 SI 재유도(§3.4). OHT는 규정 Q-flux 수렴장
(위도 형상 = cos^n 2-모드 합성, 함수형 자체가 ③FREE).

| 상수 | 값 | 분류 | 출처 / 이력 |
|---|---|---|---|
| `RHO_ICE_SI` | 917 | OBS | Semtner (1976) Table 1 [미수집] |
| `K_ICE_SI` | 2.03 | OBS | Semtner (1976) 해빙 열전도율 [미수집] |
| `CP_ICE_SI` | 2100 | OBS | ⚠️출처 불완전 — "0°C 부근 얼음 비열 교과서 관행값"(문헌명 없음) |
| `LF_SI` | 3.34e5 | OBS | 융해잠열 표준값(AMS Glossary/Emanuel 1994 [미수집]; units.LS=LV+LF 항등 정합) |
| `T_FREEZE_SEAWATER` | 271.35 | OBS | ⚠️출처 불완전 — 염분 ~34 psu 해수 결빙점 −1.8°C, 인용이 내부 문서(m5dev DESIGN_earthlike.md Sec.3)뿐 |
| `T_MELT_ICE` | 273.15 | OBS | 순수얼음 융점 표준값(0°C) |
| `ICE_ALBEDO` | 0.55 | LIT[**CANDIDATE**] | m5dev M1cal-v1(2026-07-28) 3-노브 동시보정값 — 개별기여 분리불가(계획서 §0이 ①→② 강등한 값). **승격 이력**: 2026-08-05 ADOPTED(300일 T21 스모크 SNOWBALL NORMAL) → 2026-08-06 절차위반 발견(물수지·에너지수지 게이트 미배선)으로 CANDIDATE 회귀. 재판정 3단계 완료: 임계 재설계(DETOT 1e-3→1.5 W/m²), ice_only/oht_only 개별 어블레이션(200일 GPU), 3게이트 재적용 — 에너지수지 FAIL(43.84 W/m²)이나 되먹임을 완전히 꺼도 32.39 W/m² FAIL 잔존 → Stage4 기준선 자체의 공유 원인으로 판정, REJECTED 확정도 보류 **2026-08-06 재유도 0.70→0.55**: 청천 알베도 결손(ASR_clear 268 vs 관측 ~287) 분해에서 해빙 초과반사 25.2 W/m² 귀속 — 눈 모델 부재이므로 나맨빙 대표값(Perovich 2002 SHEBA 0.4~0.5, CICE ~0.51, Brandt 2005) 보수측 0.55 채택, seaice.py ref 참고 |

| `ICE_ALBEDO_PHYS_MIN` | 0.45 | OBS | Curry et al. 1995; Perovich & Polashenski 2012 관행범위 하한 [미수집] — self-check 전용(클램프 아님) |
| `ICE_ALBEDO_PHYS_MAX` | 0.85 | OBS | Curry et al. 1995/Perovich 관행값(습설 ~0.85) [미수집] |
| `H_ICE_REALISTIC_MAX_M` | 10.0 | OBS | ⚠️출처 불완전 — "다년빙 관측 2~5 m, 리징 ~10 m(CICE/관측 관행)" 문헌명 없음. 진단 전용 |
| `H_ICE_MAX` | 27.3 | FREE | 순수 수치안전판(다년빙 캡 아님) — 구 10 m 캡이 실제 바인딩되어 0.33 W/m² 에너지 누출 유발(m5dev L0-1 대장#1, 2026-08-04)한 교훈의 산물 |
| `H_ICE_MIN` | 0.05 | FREE | 전도항 분모 발산 방지 바닥값(CICE minimum new-ice thickness와 같은 취지) |
| `C_ICE_SKIN_DEPTH_M` | 0.1 | FREE | Semtner 0층 가정을 explicit Euler로 적분하기 위한 수치정칙화 |
| `H_ICE_ALBEDO_RAMP_M` | 0.5 | FREE | 계단불연속 평활화(m5dev H_ICE_REF 동일 근거). 2026-08-06 0.1→0.5: 박빙 알베도 포화두께 ~0.5m(Maykut 1982, CICE 관행)로 스케일 정합 |
| `BETA_ICE` | 0.10 | FREE | 해빙 증발효율 — m5dev 동일값(DESIGN_earthlike.md, 단독기여 분리불가) |
| `MAX_DT_PER_STEP_K_ICE` | 5.0 | FREE | 수치안정화 클램프 — EKI 제외 |
| `OHT_PEAK_PW_DEFAULT` | 2.0 PW | LIT[**ADOPTED**] | Trenberth & Caron 2001 (J. Climate 14) / Trenberth & Fasullo 2008 (J. Climate 21) 관측 재구성 피크 ~1.5–2.5 PW [미수집]. 2026-08-05 ADOPTED(300일 스모크 SNOWBALL NORMAL — 단 ICE_ALBEDO와 동시 검증). ⚠️재판정 부기(2026-08-06): oht_only 어블레이션에서도 에너지수지 FAIL(32.39 W/m²) — 테스트 계약(test_gates_registry)이 ADOPTED를 고정하고 있어 status는 유지하되, 이 상수도 3게이트 전부 통과한 적은 없다는 부기가 코드에 명시됨. 차기 취급자는 CANDIDATE 재조정 검토 근거로 참고할 것 |
| `N_TROP_DEFAULT` | 15 | FREE | 2026-08-06 wiki PROBLEMS 'OHT-1' 재적합 반영: wiki 원적합 n1=11.04(관측 피크 2.0 PW@15–20° + 60°N OMET 0.46 PW/OSNAP 0.45±0.07 앵커)를 N_TAIL≥2 제약 하 그리드서치로 재탐색 |
| `N_TAIL_DEFAULT` | 2 | FREE | wiki 재적합 희망치 n2=0.20은 닫힌형식 cos^(n−2) 항이 극점 발산(이 파라미터화의 실제 하한=2, 대수적 확인) — 함수형이 지원하는 최완만값 채택 |
| `W_TROP_DEFAULT` | 0.665 | FREE | (구 0.75) 관측 꼬리비(55–62° ≈23%, Liu et al. 2020 재분석 4종/OSNAP 교차) 재만족 그리드서치 |
| `W_TAIL_DEFAULT` | 0.335 | FREE | (구 0.25) 상동 — 55–62° 대역 min/mean/max=19.3/23.0/26.8%, mean 오차 <0.1%p |
| `PW_TO_W` | 1e15 | OBS | SI 접두어 정의(exact) |
| `R_EARTH_M` | 6.371e6 | OBS | IUGG — units.ARAD와 같은 값이나 지오메트리 용도로 의도적 독립 태깅 |

### 2.7 동역학 (`dycore/si_solver.py`, `dycore/coupled_step.py`)

| 상수 | 값 | 분류 | 출처 / 이력 |
|---|---|---|---|
| `HS_T_SURF_EQ_K` | 315 | LIT[CANDIDATE] | Held & Suarez (1994) Table 1 [미수집] |
| `HS_DELTA_Y_K` | 60 | LIT[CANDIDATE] | Held & Suarez (1994) Table 1: Δ_y |
| `HS_DELTA_Z_K` | 10 | LIT[CANDIDATE] | Held & Suarez (1994) Table 1: Δθ_z |
| `HS_T_STRAT_FLOOR_K` | 200 | LIT[CANDIDATE] | Held & Suarez (1994) Table 1 |
| `HS_SIGMA_B` | 0.7 | LIT[CANDIDATE] | Held & Suarez (1994) Table 1: σ_b |
| `HS_TAU_EQ_DAYS` | 4 | LIT[CANDIDATE] | Held & Suarez (1994): τ_s |
| `HS_TAU_STRAT_DAYS` | 40 | LIT[CANDIDATE] | Held & Suarez (1994): τ_a |
| `HS_TAU_FRIC_DAYS` | 1 | LIT[CANDIDATE] | Held & Suarez (1994): τ_f |
| `BL_FRICTION_TAU_DAYS` (coupled_step) | 1.0 | LIT[CANDIDATE] | HS_TAU_FRIC_DAYS와 동일 문헌근거(모듈 재사용) — 지표항력의 단순화 대리 |
| `RA_FILTER_DEFAULT` | 0.05 | FREE | Robert 1966 / Asselin 1972 필터계수 표준 관행범위(0.03~0.2) [미수집] — 값 자체는 범위 내 설계 선택이라 FREE |
| `DT_DEFAULT_S` | 1800 s | FREE | T21(~625 km) 기준 시간스텝 — CFL 여유보다 보수적, S-rest 게이트 실측 재확인 |
| `TAU_DIFF_DEFAULT_S` | 21600 s | FREE | 하이퍼확산 e-folding — T21급 스펙트럴 GCM 관행범위(수시간)에서 선택(원본 무차원 0.5는 직접 환산 불가) |
| `CFL_SAFETY_DEFAULT` | 0.35 | FREE | 진단 헬퍼 전용 안전계수 |
| `TAU_EXP_DEFAULT` (coupled_step) | 2.0 | FREE | §2.2 참고(오귀인 정정, 사본 동기화 이력 포함) |
| `EPSILON_C_DEFAULT` (coupled_step) | 0.3719 | FREE | §2.3 참고 |
| `MAX_DT_PER_STEP_K_3D` | 3.0 | FREE | 수치안정화 클램프 — EKI 제외 |

### 2.8 게이트 임계·모듈수준 상수 (`core/smoke_gate.py` — @const 대상 아님, 판정용)

이 값들은 물리상수가 아니라 인증·판정 임계다(wiki REGISTRY §G와 같은 성격).
모듈수준 소문자 규약이 아닌 별도 상수로, 각자 유도근거가 독스트링에 의무기록돼 있다.

| 임계 | 값 | 유도근거 |
|---|---|---|
| `SNOWBALL_K` | 240 K | wiki AUDIT-LOG 2026-07-27 "M5-INT 눈덩이가드 극야 오탐" 계승 원 정의 유지(판정 로직만 계절 인지형으로 재설계) |
| `TROPICAL_HEALTHY_MIN` | 290 K | 계획서 §Stage0 원문("SSTeq 290 K 이상") — HH-H 실측(296.6~298.2 K)보다 보수적 |
| `REBOUND_MIN_K` / `REBOUND_MIN_DAYS` | 5 K / 10일 | HH-H 로그의 계절오탐(진폭 ~30 K) vs 진짜붕괴(반등 0 K) 간극에서 보수적 문턱 — GPU 재보정 전 CANDIDATE 성격 명시 |
| `PE_THRESHOLD_DEFAULT` | 0.05 | m5dev const_table.py "gate1 \|P/E−1\|<0.05" 승계 |
| `WATER_TAIL_FRACTION_DEFAULT` | 0.1 | 300일 실측: day0 로그 아티팩트(P/E=284) 배제, day≥1 즉시 ~1.02 수렴 |
| `ENERGY_TAIL_FRACTION_DEFAULT` | 1/3 | 300일 실측: day~180 이후 정체구간과 일치(스핀업 배제 장치이지 완화 장치 아님) |
| `DETOT_THRESHOLD_DEFAULT` | 1.5 W/m² | **2026-08-06 재설계**(구 1e-3은 m5dev 자인 "유도 미확인" 자리표시자): CERES 관측잔여 ~0.6–0.85 W/m² (Trenberth & Fasullo 2008; Loeb et al. 2012 [미수집]) + tail 표본 표준오차 2σ(0.85+2×0.37≈1.6→1.5) |

### 2.9 EKI 자유변수 노출 규율 (`eki/free_vars.py`)

FREE 49개 중 **수치안정성 파라미터는 EKI 벡터화에서 명시 제외**된다
(`NUMERIC_STABILITY_EXCLUDE`, (module,name) 완전일치): dt/CFL/하이퍼확산/RA 필터/
스텝당 클램프류. 근거: EKI가 이를 흔들면 물리와 무관한 발산, 또는 "수치완화가
관측적합을 개선한 것처럼 보이는 가짜 신호"를 만들기 때문(Stage5 재검토 결함 수정,
2026-08-06). 발굴#24 3분류 규율(①EKI 금지/②fit 금지/③만 EKI)의 코드 강제 지점.

---

## 3. 방법론 문헌 — 채택한 방법 자체의 출처

값이 아니라 **구조·식·절차**의 출처. PROGRESS.md 줄번호는 2026-08-06 시점.

### 3.1 시간적분 — leapfrog + Robert-Asselin + semi-implicit

- **leapfrog + RA 필터**: Robert (1966) / Asselin (1972) [미수집] — `RA_FILTER_DEFAULT`
  0.05는 표준 관행범위(0.03~0.2) 내 설계 선택. 검토 후 **기각된 대안**: Williams
  (2009) RAW 필터 — "필터 진폭 비보존 교정용이고 이번(문제B) 주범과 직교(RA
  어블레이션 영향 −0.15 W/m²뿐)"(PROGRESS 5155–5157행). 필터 재배치 후보도 기각.
- **semi-implicit**: Kwizak-Robert 계열 centered SI (`si_solver.py` 독스트링) —
  오프센터링 노브(α>0.5) 자체가 없는 centered 구현임을 조사로 확인(PROGRESS 4943행).
- **물리증분 양 시간레벨 적용(split-physics 규약)**: 물리 텐던시를 leapfrog 양
  시간레벨(n−1, n+1)에 일관 적용 — 한 레벨만 갱신하던 결함이 +4.37 W/m² 시간이산화
  에너지 주입을 만들던 것을 2026-08-06 "문제B 최종 잔여 주범 수정"에서 제거
  (PROGRESS 5121–5200행). BL 마찰도 양 시간레벨 + 마찰열 재주입(Frierson 2006
  frictional heating 정합, PROGRESS 5276행 이하).

### 3.2 동역학코어 — 스펙트럴 변환·연직구조

- **Simmons & Burridge (1981)** [미수집] — 연직구조행렬 B. 자기수반성(에너지보존
  필요조건)을 실측으로 검증: ‖비대칭부‖/‖대칭부‖ = 1.12e-16 (PROGRESS 4269–4280행).
- **구면조화 + Gauss-Legendre 구적**(표준 스펙트럴 변환): `dycore/harmonics.py`.
  전구평균은 반드시 가우스 가중 면적평균 — 단순 `.mean()` 무가중 진단이 net_toa에
  ~27 W/m² 오프셋을 만들던 잔재를 2026-08-06 일괄 수정(문제A, PROGRESS 4824행 이하).
- **Held & Suarez (1994)** [미수집] — 건조코어 벤치마크 강제(§2.7 상수 9종).
  함수형태·상수 완전 일치 확인, 제트 +29.1 m/s @ −32.2°(PROGRESS 237, 2316–2325행).
  단 m6core에서는 전부 CANDIDATE(ADOPTED 미승격).

### 3.3 복사 — 회색복사 4밴드 picket-fence

- 계보: **Frierson, Held & Zurita-Gotor (2006)** gray-radiation aquaplanet [수집:
  fhz06.txt]. LW τ 원식은 선형+4차 혼합·위도의존형(τ_e=8.4/τ_p=2.2/f_l=0.2) —
  이 사실이 `TAU_EXP=2`의 "Frierson σ² 관행" 인용을 오귀인으로 판정한 근거
  (§2.2, PROGRESS 2209–2227행).
- **대기 SW 흡수(atm_abs)=0**: Frierson 2006 원문 직접인용 확보 — "We have excluded
  solar absorption in the atmosphere for simplicity"(원논문 265–266행, PROGRESS
  3543–3547행). 즉 m6core 투명대기는 원논문과 정확히 일치. Isca 참조실험
  namelist는 atm_abs=0.2를 쓰지만, 사후 산술검정 결과 단독 도입 시 ASR_clear가
  관측 역산치(~285)를 오히려 초과(+22.9) → 보상오차 함정으로 **미채택**
  (지표알베도 동시 재보정 필요 항목으로 이관, PROGRESS 3529–3537, 3651행).
- 밴드 계수 앵커(§2.2 BAND3/4): HITRAN2016+MT_CKD 3.2 continuum κ 표
  (arXiv:2508.09353 Table 1: κ_rot=37, κ_vr=5, κ_cnt,1=0.004, κ_cnt,2=0.0002,
  κ_CO2=110 m²/kg; diffusivity D=1.5) + **Isca GEEN** b_win=147.11→0.0144 환산 +
  **Byrne & O'Gorman (2013)** BYRNE 스킴 b=1997.9→0.196 m²/kg 참조(PROGRESS
  4077–4107행). line-core 밴드(1/2)는 즉시 포화라 gray-kappa 직접비교 부적절 —
  continuum 성분만 Beer 선형누적이 성립해 Band3/4만 문헌보정(비교 타당성 표,
  PROGRESS 4178–4186행). Pierrehumbert 교과서 κ_v≈0.01은 원문 확인 실패로
  확신도 "낮음" 기록만.
- **Kiehl & Trenberth (1997)** [미수집] — OLR_clear 관측목표 264.5의 출처(§4).

### 3.4 구름폐쇄 — Smith (1990) 삼각 PDF

**Smith, R. N. (1990)**, QJRMS 116, 435–460 [미수집] — `clouds/closure.py`의
구간분리 2차식(u=(1−RH)/(1−rh_crit) → 0 / 0.5(1−u)² / 1−0.5(1+u)² / 1)이 원논문과
**정확히 일치**함을 대조 확인, 3점 self-check((rh_crit,0)/(1,0.5)/(2−rh_crit,1))로
코드에 고정(PROGRESS 2194–2208행). omega/qc 보정항은 문헌 아닌 설계 노브(§2.3).

### 3.5 습윤대류 — 간이 Betts-Miller(SBM)

- **Betts (1986)** QJRMS 112, 677–692 / **Betts & Miller (1986)** [미수집, 페이월] —
  준평형 조정의 원조. deep/shallow 이분법의 근거(PROGRESS 3094–3106행).
- **Frierson (2007)** (JAS 64(5), 원고 JAS3935) [부분확인] — SBM 파라미터의 직접
  출처: "relaxes toward a moist adiabat with a prescribed **70% RH** over a fixed
  **2-hr** timescale" → `RH_SBM=0.70`, `TAU_C_S=7200 s` **정확히 일치**(PROGRESS
  2327–2334행). 무강수 얕은대류(β 재정규화)는 Frierson 2007 shallow convection
  동형. 원논문의 정량적 습윤단열 편차 수치는 PDF 추출 실패로 끝내 미확보(정직 기록).
- **옵션C(2026-08-06 대류트리거 재설계)**: Isca `qe_moist_convection.F90`의
  `level_of_zero_precip` 동형 층별 재탐색 + deep/shallow 분리. 대안 옵션 A/B(qref
  조작)는 "Betts(1986)/Frierson(2007)/Isca 어디에도 근거 없음"으로 기각(PROGRESS
  3259–3293행). 상층저온편차 판정 보조문헌: Xu & Emanuel (1989) MWR 117("a few
  Kelvin"), Held GFDL blog #20(~3 K/10 km 기준), Romps (2011).
- 물수지 폐합: sbm_convect 순가습 컬럼 재정규화(+13.19 W/m² 물 주입 제거,
  PROGRESS 5012행 이하) — 방법 규율은 문헌이 아니라 보존칙.

### 3.6 해빙 — Semtner (1976) 0층

**Semtner (1976)**, J. Phys. Oceanogr. 6(3), 379–389 [미수집] — Regime A/B
에너지수지를 처음부터 재유도(`seaice.py`). 스코프 대조 결과(PROGRESS 2070–2088행):
snow-on-ice는 원논문 스코프에 있으므로 **m6core의 snow 부재는 실제 결손**, 리드/
측면융해는 원논문에도 없어(Bitz et al. 2001에서야 도입) 결손 아님. 저면전도
표준형은 Bitz & Lipscomb (1999) 계열과 대조. Isca 운영 해빙(Zhang et al. 2022)은
PDF 확보 실패로 눈 포함 여부 미확인.

### 3.7 해양 열수송 — 규정 Q-flux analytic 형상

analytic cos^n 2-모드 합성은 Merlis et al. (2013) 계보(Russell et al. 1985 식과는
다른 방식임을 명확화, PROGRESS 2165–2172행). 진폭 앵커 Trenberth & Caron (2001)/
Trenberth & Fasullo (2008), 꼬리비 앵커 Liu et al. (2020, ESD) 재분석 4종 + OSNAP
0.45±0.07 PW(§2.6, §4). wiki 최소제곱 적합 n2=0.20은 닫힌형식 극점 발산으로 코드
반영 기각 — 함수형의 실제 하한 n=2를 대수적으로 증명 후 재적합(PROGRESS 2443–2492행).

### 3.8 지표·계절 — slab + force-restore 2층

균일 육지 skin+substrate 2층(force-restore 관행), slab ocean 깊이는 Frierson 2006
계열 관행범위(§2.5의 c_ml divergence 참고). 계절·일주기는 표준 천문 강제
(OBLIQUITY/T_YEAR/T_DAY, §2.5).

### 3.9 Budyko-Sellers 빙선에 대한 정직한 기재

Budyko(1969)/Sellers(1969)/North(1975)는 **m6core PROGRESS.md에 등장 0건**(전수
grep 확인). m5dev 계보의 `bs_ice_line`=30.0 인용(§5)으로만 존재한다 — m6core가
이 방법을 채택했다고 기재하지 않는다.

### 3.10 게이트·검증 방법

- 3게이트(SNOWBALL/물수지/에너지수지) 전부 통과 시만 LIT 승격 — §1.3, §2.8.
- tail-window 판정(스핀업 배제)은 300일 실측 궤적에서 유도(§2.8) — "지표 소멸 ≠
  해결" 규율과 함께 60일 진단 신뢰불가 판명 사례(§2.3 a_cloud 3차)가 실증.
- 보상오차 함정 회피: net_toa 단일 지표가 아니라 SW_CRE/LW_CRE **개별** 목표 동시
  만족을 요구 — CMIP6급도 겪는 함정이라는 문헌 근거(Advances in Atmospheric
  Sciences 2022, 10.1007/s00376-022-2036-z: "large compensating biases"; SimCloud
  [Liu et al. 2021 GMD 14]도 SW_CRE ~10 W/m² 과다 공유, PROGRESS 2785–2843행).

---

## 4. 관측 목표치 표

②관측목표(fit 금지, 정의일치 확인만)와 게이트 타깃. 코드 정본은
`gates/benchmark.py::OBS_TARGETS` + `core/smoke_gate.py`.

| 지표 | 목표값 | 출처 | 비고 |
|---|---|---|---|
| net TOA 불균형 | +0.6~+1 W/m² | CERES EBAF 재구성 ~0.6–0.85 (Loeb et al. 2012 [미수집]; Trenberth & Fasullo 2008 [미수집]) | PROGRESS 1396, 1657, 2595, 4655행. wiki §M-4 목표 표기 +0.6~+1. 과업 지시의 "CERES/Argo" 중 **Argo는 코드·PROGRESS에 인용 없음** — 기재하지 않는다 |
| OLR_clear | 264.5 W/m² | Kiehl & Trenberth (1997), BAMS [미수집] | `OBS_TARGETS["olr_clear"]`. 현재 262.85(−1.65) |
| ASR_allsky | ~239.7 W/m² | "Trenberth 2009"(PROGRESS 3453행 표기 그대로 — TFK09로 추정되나 원문 대조 못함) | ASR_clear≈285 역산용 |
| G(대기 온실효과 지표) | 151 W/m² | Trenberth, Fasullo & Kiehl (2009), BAMS [미수집] (~150–152) | `OBS_TARGETS["g"]` |
| SW_CRE | −45.5 (코드·문서 통일 완료) | CERES EBAF 전지구평균 SW CRE ~−45.7~−45.8 (Loeb et al. 2018 Ed4.0 [미수집]; Liu et al. 2021 SimCloud 관측목표 −45.8) | ~~−45.5(wiki) vs −45.0(benchmark.py) 불일치~~ → **2026-08-06 구름 4차 재보정에서 CERES 근거로 −45.5 단일화**(benchmark.py OBS_TARGETS 수정, 허용 ±2가 CERES −45.7/−45.8을 포함). 이력: 3차 재보정 실측 −46.08 |
| LW_CRE | +27 W/m² | ⚠️출처 불완전 — 상동(참조범위 13~27) | 3차 재보정 실측 26.39 |
| P/E | →1 (\|P/E−1\|<0.05) | m5dev const_table gate1 승계 — 물수지 폐합 자체가 목표(문헌 아닌 보존칙) | 옵션C 직후 0.867 FAIL → convect 물보존 수정 후 회복 이력 |
| 구름량 cf | 0.6~0.7 (목표 0.66) | ISCCP/CERES 관행범위(구체 문헌 미특정 — ⚠️출처 불완전) | PROGRESS 2606–2612행 |
| OHT 피크 | 2.0 PW @ 15–20° | Trenberth & Caron (2001)/Trenberth & Fasullo (2008) [미수집] | §2.6 ADOPTED(부기 있음) |
| OHT 꼬리비(55–62°) | ~23% (0.46 PW@60°N) | Liu et al. (2020, ESD 11) [수집: esd_2020.txt] + OSNAP 0.45±0.07 PW | 2026-08-06 재적합 달성 23.04% |
| SSTeq / SSTpole | ≥290 K / >240 K | 계획서 §Stage0 / wiki AUDIT-LOG 계승(관측 문헌 아닌 건강성 게이트) | §2.8 |

### 4.1 TOA 폐합 기준·타 모델 실측 (병렬 문헌조사, 2026-08-06 편입)

우리 net_toa 목표 **+0.6~+1 W/m²는 "현재 지구의 관측된 불균형 재현" 목표**다 —
CMIP piControl류의 "0 폐합" 목표와 다른 성격임을 구분해 둔다.

**공식 프로토콜에는 정량 기준이 없다**: CMIP6 DECK(Eyring et al. 2016,
doi:10.5194/gmd-9-1937-2016 [수집])은 "stable quasi-equilibrium"이라는 정성 요건뿐.
정량 기준을 명문화한 프로토콜은 PMIP4가 유일 — SST drift <0.05 K/century
(Kageyama et al. 2018, doi:10.5194/gmd-11-1033-2018 [수집]).

**센터 내부 표준은 ±0.1 W/m² 명문화**가 관행:

| 모델 | 기준/실측 net TOA (piControl) | 출처 |
|---|---|---|
| CESM2 | 기준 ±0.1 / 실측 +0.05 | Danabasoglu et al. 2020, doi:10.1029/2019MS001916 [병렬조사] |
| NorESM2 | 기준 ±0.1 / 실측 −0.057 | Seland et al. 2020, doi:10.5194/gmd-13-6165-2020 [병렬조사] |
| GFDL-CM4 | 기준 ±0.1 / 실측 +0.22 | Held et al. 2019, doi:10.1029/2019MS001829 [수집: held2019.txt] |
| GISS ModelE2.1 | ±0.1 명문화 | Kelley et al. 2020, doi:10.1029/2019MS002025 [병렬조사] |
| UKESM1 | +0.009 | Sellar et al. 2019, doi:10.1029/2019MS001739 [병렬조사] |
| HadGEM3-GC3.1 | +0.314 | Menary et al. 2018, doi:10.1029/2018MS001495 [수집] — 자아비판 후속: Ridley et al. 2022, doi:10.1029/2021GL097171 [병렬조사] |
| ACCESS-CM2 | +0.459 | Bi et al. 2020, doi:10.1071/ES19040 [수집: access.txt] |
| CMIP6 앙상블 중앙값 | 0.24 (드리프트 분석) | Irving et al. 2021, doi:10.1175/JCLI-D-20-0281.1 [수집]; CMIP5 선행: Hobbs et al. 2016, doi:10.1175/JCLI-D-15-0477.1 [수집] |

**중간복잡도(우리 급) 모델**: Isca(Vallis et al. 2018, doi:10.5194/gmd-11-843-2018
[수집])는 전지구 에너지 fixer를 두는 관행이며 폐합 실측을 공표하지 않음. 공표된
유일 실측은 PlaSim T42 **−0.11 W/m²**(Angeloni et al. 2020,
doi:10.5194/gmd-2020-245 — ⚠️**철회된(withdrawn) GMD preprint**임을 명시, 정식
게재본 아님 [수집: plasim20.txt]). 튜닝 관행 리뷰: Hourdin et al. 2017(BAMS,
"a few tenths of W/m²") [수집: hourdin.txt].

**마찰열·하이퍼확산 열환원 수정(PROGRESS 5276행 이하)의 문헌 앵커**: Becker (2003),
Burkhardt & Becker (2006) [병렬조사] — 하이퍼확산 미환원 ~0.6 W/m², 마찰열 누락
~2 W/m²의 가짜 에너지 싱크(ECHAM4 적용 시 0.35 W/m² 변화) → 우리 실측
(−0.64/−1.26 W/m²)과 자릿수·부호 정합. 대기 성분 보존 고전 앵커: Boville (2000)
[병렬조사], Williamson et al. (2015, doi:10.1002/2015MS000448 [수집]) — 대기 성분
0.1 W/m² 기준.

---

## 5. m5dev 계보 참조 (`gates/registry.py`)

m6core는 m5dev(Model B)와 **다른 계보**다(발굴#23: 같은 이름이라도 같은 양이 아닐
수 있음 — wiki REGISTRY §M 경고 원문). `gates/registry.py`는 wiki REGISTRY.md의
2026-08-05 확정 판정(M5DEV_SEED)을 코드로 이식해 `M6CORE_LINEAGE_MAP` +
`check_lineage()`로 값 불일치를 기계 추적한다. 주요 계보 인용(코드 citation= 기재):

- `b_win`=27.239 — Williams(JAMES, arXiv:2508.09353) Table 1; Frierson(2006) (①입력상수 예외)
- `tau_dry`=3.5 — Frierson(2006)/Isca linear_tau/CESM gray-radiation-aquaplanet
- `co2_couple`=0.4 — ⚠️미확인(MT_CKD 탐색 실패) — m5dev 측 출처 불명 항목
- `qflux_oht_pw`=2.0 — Trenberth 관측범위(~1.8–2.0 PW) 정합
- `tau_fric`=1.0 — Held & Suarez (1994)
- `bs_ice_line`(30.0) — Budyko(1969)/Sellers(1969)/North(1975) [미수집]
- `c_ml`=25 m — APE/Neale & Hoskins(2000) CONTROL — m6core 50 m와 미해소 divergence(§2.5)
- `sst_pole`(무차원 0.13) — APE 표준 낙차 27 K 대비 39 K ⚠️이탈 확정(m5dev측 재검토 필요)
- `qflux_n`=2.0 — Held-Suarez 오귀속 정정, 진짜 출처 미확인(③재분류)
- a_cloud=0.2329/eps_c=0.1325/rh_crit=0.8103/sw_scale=1.2035 — cpdf_maineki 재보정(문헌 아님, ③)

---

## 6. 출처 불완전 목록 — 다음 보강 과제

### 6.1 커버리지 집계 (2026-08-06)

| 구분 | 수 |
|---|---|
| @const 전체 | **102** (FREE 49 / OBS 39 / LIT 14) |
| 출처 완비(문헌명·표준 명시) | **45** (OBS 32 + LIT 13) |
| ⚠️출처 불완전(아래 6.2) | **8** (OBS 7 + LIT 1) |
| FREE(출처 개념 비적용 — EKI/보정 대상, 목표 관측치는 §4) | **49** |

### 6.2 상수 8건 — 문헌명 자체가 없거나 내부 문서만 인용

1. `CP_SOIL`=800 (land) — "교과서 관행범위 중간값", 문헌명 없음
2. `RHO_SOIL`=1600 (land) — 상동
3. `SOIL_THERMAL_CONDUCTIVITY_W_M_K`=0.65 (land) — 상동
4. `C_H`=1.3e-3 (land) — "해양 중립성층 관행값"뿐. 겸하여 분류 재검토 필요: 같은
   값·같은 성격의 `C_E`는 LIT/CANDIDATE로 재분류됐는데 이 사본만 OBS 잔존
5. `CP_ICE_SI`=2100 (seaice) — "교과서 관행값", 문헌명 없음
6. `T_FREEZE_SEAWATER`=271.35 (seaice) — 인용이 내부 문서(m5dev DESIGN_earthlike.md)뿐
7. `H_ICE_REALISTIC_MAX_M`=10.0 (seaice) — "CICE/관측 관행", 구체 문헌 없음
8. `ICE_ALBEDO`=0.70 (seaice, LIT[CANDIDATE]) — 출처가 문헌이 아니라 m5dev 3-노브
   동시보정 이력(개별기여 분리불가). LIT 분류 유지의 타당성 자체가 보강 대상

### 6.3 그 밖의 보강 과제

- 관측목표 `SW_CRE`/`LW_CRE`/`cf` — 단일 문헌 미특정(코드 주석 "Trenberth류"뿐). §4
- ~~`SW_CRE` 목표 −45.0(benchmark.py) vs −45.5(wiki §M-4·3차 재보정 목표) 불일치~~ —
  **해소(2026-08-06 구름 4차 재보정)**: CERES EBAF ~−45.7~−45.8(Loeb et al. 2018;
  Liu et al. 2021) 근거로 −45.5 단일화, benchmark.py OBS_TARGETS["sw_cre"]=−45.5 수정
- ASR_allsky 239.7의 "Trenberth 2009" — 원문 대조 못함(TFK09 추정)
- m5dev 계보 `co2_couple`=0.4 — 코드 자인 "미확인(MT_CKD 탐색 실패)" (§5)
- [미수집] 표시 문헌 전체(§7) — 문헌명은 확정이나 원문 검증 안 됨. 우선순위:
  Semtner 1976, Held & Suarez 1994, Kiehl & Trenberth 1997, Smith 1990,
  Betts 1986(페이월), Large & Pond 1982
- 조사 자체가 "확인 안 됨"으로 남긴 항목(PROGRESS 정직 기록): Frierson 2007 정량적
  습윤단열 편차 수치, Pierrehumbert κ_v 원저 페이지, Isca 해빙 snow 여부(Zhang et
  al. 2022 PDF 실패), bands.py diffusivity factor D 곱셈 여부·co2_15um 파장경계

---

## 7. 전체 참고문헌 목록 (알파벳순)

표기: **[수집]** 스크래치패드에 원문 확보·대조 / **[병렬조사]** 병렬 문헌조사가
DOI 확인(원문 일부만 확보) / **[미수집]** 코드·PROGRESS에 인용만 존재, 원문 미확보
(서지도 소스에 있는 만큼만 기재 — 지어내지 않음).

> **주1 — arXiv:2508.09353 저자표기 혼선**: PROGRESS.md는 "Koll et al. 2026",
> 코드(`gates/registry.py`)·wiki는 "Williams(2026, JAMES)"로 표기하나, 스크래치
> 원문(williams2026.txt) 대조 결과 실제는 **Williams, A. I. L. (2025)**,
> arXiv:2508.09353v1, 2025-08-12 게시, JAMES 제출 원고(동료심사 완료 여부 미확인).
> 본문 계산이 Koll & Cronin의 PyRADS를 쓰는 데서 온 혼선으로 보인다. 이 목록은
> Williams 2025로 등재한다.

- Andrews, T., Gregory, J. M., Webb, M. J., & Taylor, K. E. (2012). Forcing, feedbacks and climate sensitivity in CMIP5 coupled atmosphere-ocean climate models. *GRL*, 39, L09712. doi:10.1029/2012GL051607 [수집]
- Angeloni, M., Palazzi, E., & von Hardenberg, J. (2020). Evaluation and climate sensitivity of the PlaSim v.17 Earth System Model... *GMD Discussions* preprint. doi:10.5194/gmd-2020-245 — ⚠️철회된 preprint [수집]
- Asselin, R. (1972). (leapfrog 시간필터) [미수집 — 이름·연도만]
- Becker, E. (2003); Burkhardt, U., & Becker, E. (2006). (마찰열·하이퍼확산 열환원) [병렬조사 — 서지 불완전]
- Betts, A. K. (1986). A new convective adjustment scheme. Part I. *QJRMS*, 112, 677–692. [미수집, 페이월]
- Betts, A. K., & Miller, M. J. (1986). (Part II — 대류조정 적용) [미수집]
- Bi, D., Dix, M., Marsland, S., et al. (2020). Configuration and spin-up of ACCESS-CM2... *J. Southern Hemisphere Earth Syst. Sci.*, 70, 225–251. doi:10.1071/ES19040 [수집]
- Bimpiri, K., Hocking, T., & Mauritsen, T. (2026). Climate models with moderate climate sensitivity best simulate the magnitude of Earth's energy imbalance. *ESD*, 17, 877–892. doi:10.5194/esd-17-877-2026 [수집]
- Bitz, C. M., & Lipscomb, W. H. (1999). (zero-layer 저면전도 표준형) [미수집]
- Bitz, C. M., et al. (2001). (해빙 ITD·리드) [미수집]
- Boville, B. A. (2000). (대기 성분 에너지보존) [병렬조사 — 서지 불완전]
- Budyko, M. I. (1969); Sellers, W. D. (1969); North, G. R. (1975). (EBM 빙선 — **m5dev 계보 전용**, §3.9) [미수집]
- Byrne, M. P., & O'Gorman, P. A. (2013). Land-Ocean Warming Contrast... *J. Climate*, 26. (Isca BYRNE 스킴) [미수집]
- Curry, J. A., et al. (1995). Sea ice-albedo climate feedback mechanism. [미수집]
- Danabasoglu, G., et al. (2020). (CESM2) *JAMES*. doi:10.1029/2019MS001916 [병렬조사]
- Emanuel, K. A. (1994). *Atmospheric Convection*, Table 2.1. (열역학 표준값) [미수집]
- Eyring, V., Bony, S., Meehl, G. A., et al. (2016). Overview of CMIP6 experimental design and organization. *GMD*, 9, 1937–1958. doi:10.5194/gmd-9-1937-2016 [수집]
- Forster, P. M., Richardson, T., Maycock, A. C., et al. (2016). Recommendations for diagnosing effective radiative forcing... *JGR-A*. doi:10.1002/2016JD025320 [수집 — 메타데이터 경유, PDF는 차단]
- Frierson, D. M. W., Held, I. M., & Zurita-Gotor, P. (2006). A Gray-Radiation Aquaplanet Moist GCM. Part I. *JAS*, 63, 2548–2566. (원고 JAS3753) [수집: fhz06.txt]
- Frierson, D. M. W., Held, I. M., & Zurita-Gotor, P. (2007). A Gray-Radiation Aquaplanet Moist GCM. Part II. *JAS*, 64, 1680–1693. doi:10.1175/JAS3913.1 [수집: fhz07.txt]
- Frierson, D. M. W. (2007). (SBM 대류 — 70% RH/2 h 출처, 원고 JAS3935, *JAS* 64(5)) [부분확인 — 인용문만 확보, Part II와 다른 논문] 
- Held, I. M., & Suarez, M. J. (1994). (건조코어 벤치마크, *BAMS*) [미수집]
- Held, I. M., Guo, H., Adcroft, A., et al. (2019). Structure and Performance of GFDL's CM4.0 Climate Model. *JAMES*. doi:10.1029/2019MS001829 [수집: held2019.txt]
- Hobbs, W., Palmer, M. D., & Monselesan, D. (2016). An Energy Conservation Analysis of Ocean Drift in the CMIP5 Global Coupled Models. *J. Climate*, 29(5), 1639–1653. doi:10.1175/JCLI-D-15-0477.1 [수집]
- Hourdin, F., Mauritsen, T., Gettelman, A., et al. (2017). The art and science of climate model tuning. *BAMS*. [수집: hourdin.txt — 파일 내 연도 미표기, 2017은 병렬조사 확인]
- Irving, D., Hobbs, W., Church, J., & Zika, J. (2021). A Mass and Energy Conservation Analysis of Drift in the CMIP6 Ensemble. *J. Climate*, 34(8), 3157–3170. doi:10.1175/JCLI-D-20-0281.1 [수집]
- Kageyama, M., Braconnot, P., Harrison, S. P., et al. (2018). The PMIP4 contribution to CMIP6 – Part 1. *GMD*, 11, 1033–1057. doi:10.5194/gmd-11-1033-2018 [수집]
- Kelley, M., et al. (2020). (GISS ModelE2.1) *JAMES*. doi:10.1029/2019MS002025 [병렬조사]
- Kiehl, J. T., & Trenberth, K. E. (1997). (지구 연평균 에너지수지, *BAMS*) — OLR_clear 264.5 출처 [미수집]
- Kopp, G., & Lean, J. L. (2011). (TSI ~1361 W/m²) [미수집]
- Kwizak, M., & Robert, A. (1971). (semi-implicit 스킴 — 코드 표기 "Kwizak-Robert") [미수집]
- Large, W. G., & Pond, S. (1982). (잠열/현열 벌크 교환계수 — 1981 운동량 논문 오귀인 정정 후) [미수집]
- Liu, X., Collins, M., Maher, P., Thomson, S., & Vallis, G. (2021). SimCloud v1.0. *GMD*, 14, 2801–2826. [미수집 — PROGRESS 대조 수치만]
- Liu, Y., Attema, J., Moat, B., & Hazeleger, W. (2020). Synthesis and evaluation of historical meridional heat transport from midlatitudes towards the Arctic. *ESD*, 11, 77–96. doi:10.5194/esd-11-77-2020 [수집: esd_2020.txt]
- Loeb, N. G., et al. (2012). (CERES EBAF, *Nature Geosci.*) [미수집]
- Lunkeit, F., Borth, H., Böttinger, M., et al. (2011). *Planet Simulator Reference Manual, Version 16*. (기술 매뉴얼) [수집: psref.txt]
- Mauritsen, T., Stevens, B., Roeckner, E., et al. (2012). Tuning the climate of a global model. *JAMES*, 4, M00A01. doi:10.1029/2012MS000154 [수집]
- Menary, M. B., Kuhlbrodt, T., Ridley, J., et al. (2018). Preindustrial Control Simulations With HadGEM3-GC3.1 for CMIP6. *JAMES*, 10. doi:10.1029/2018MS001495 [수집]
- Merlis, T. M., et al. (2013). (analytic Q-flux 형상 계보) [미수집]
- Neale, R. B., & Hoskins, B. J. (2000). (APE CONTROL — c_ml 25 m 앵커, m5dev 계보) [미수집]
- North, G. R. (1975). → Budyko/Sellers/North 항 참고
- Perovich, D. K., & Polashenski, C. (2012). (해빙 알베도 관행범위) [미수집]
- Pierrehumbert, R. T. *Principles of Planetary Climate*. (κ_v≈0.01 — 확신도 "낮음" 기록) [미수집]
- Ridley, J., et al. (2022). (HadGEM3 폐합 자아비판) *GRL*. doi:10.1029/2021GL097171 [병렬조사]
- Robert, A. (1966). (leapfrog 시간필터 원조) [미수집]
- Rugenstein, M., Bloch-Johnson, J., Abe-Ouchi, A., et al. (2019). LongRunMIP. *BAMS*, 100(12), 2551–2570. doi:10.1175/BAMS-D-19-0068.1 [수집]
- Russell, G. L., et al. (1985). (Q-flux 방법 — m6core 방식과 구분용) [미수집]
- Séférian, R., Gehlen, M., Bopp, L., et al. (2016). Inconsistent strategies to spin up models in CMIP5. *GMD*, 9, 1827–1851. doi:10.5194/gmd-9-1827-2016 [수집]
- Seland, Ø., et al. (2020). (NorESM2) *GMD*, 13, 6165–. doi:10.5194/gmd-13-6165-2020 [병렬조사]
- Sellar, A. A., et al. (2019). (UKESM1) *JAMES*. doi:10.1029/2019MS001739 [병렬조사]
- Semtner, A. J. (1976). A Model for the Thermodynamic Growth of Sea Ice in Numerical Investigations of Climate. *J. Phys. Oceanogr.*, 6(3), 379–389. [미수집 — 서지는 PROGRESS 기재]
- Sen Gupta, A., Jourdain, N. C., Brown, J. N., & Monselesan, D. (2013). Climate Drift in the CMIP5 Models. *J. Climate*, 26(21), 8597–8615. doi:10.1175/JCLI-D-12-00521.1 [수집]
- Simmons, A. J., & Burridge, D. M. (1981). (σ-좌표 연직구조·각운동량 보존 스킴) [미수집]
- Smith, R. N. (1990). A scheme for predicting layer clouds and their water content in a general circulation model. *QJRMS*, 116, 435–460. [미수집 — 식 대조는 완료]
- Taylor, K. E., Stouffer, R. J., & Meehl, G. A. (2012). An Overview of CMIP5 and the Experiment Design. *BAMS*, 93(4), 485–498. doi:10.1175/BAMS-D-11-00094.1 [수집]
- Trenberth, K. E., & Caron, J. M. (2001). (OHT 관측 재구성, *J. Climate*, 14) [미수집]
- Trenberth, K. E., & Fasullo, J. T. (2008). An Observational Estimate of Inferred Global Warming... *J. Climate*, 21. [미수집]
- Trenberth, K. E., Fasullo, J. T., & Kiehl, J. (2009). Earth's Global Energy Budget. *BAMS*. — G=151, (추정) ASR 239.7 [미수집]
- Trenberth, K. E., Zhang, Y., Fasullo, J. T., & Cheng, L. (2019). Observation-Based Estimates of Global and Basin Ocean Meridional Heat Transport Time Series. *J. Climate*, 32(14), 4567–4583. doi:10.1175/JCLI-D-18-0872.1 [수집]
- Vallis, G. K., Colyer, G., Geen, R., et al. (2018). Isca, v1.0. *GMD*, 11, 843–859. doi:10.5194/gmd-11-843-2018 [수집: isca2018.txt]
- Wexler, A. (1976). (포화증기압 정식화 — ES_TRIPLE 앵커 계열) [미수집]
- Wild, M. (2020). The global energy balance as represented in CMIP6 climate models. *Climate Dynamics*, 55, 553–577. doi:10.1007/s00382-020-05282-7 [수집]
- Williams, A. I. L. (2025). Bridging Clarity and Accuracy: A Simple Spectral Longwave Radiation Scheme for Idealized Climate Modeling. arXiv:2508.09353 (JAMES 제출 원고) [수집: williams2026.txt — 주1 참고]
- Williams, P. D. (2009). (RAW 필터 — 검토 후 기각, §3.1) [미수집]
- Williamson, D. L., Olson, J. G., Hannay, C., et al. (2015). Energy considerations in the Community Atmosphere Model (CAM). *JAMES*, 7. doi:10.1002/2015MS000448 [수집]
- Wyser, K., van Noije, T., Yang, S., et al. (2020). On the increased climate sensitivity in the EC-Earth model from CMIP5 to CMIP6. *GMD*, 13, 3465–3474. doi:10.5194/gmd-13-3465-2020 [수집]
- Xu, K.-M., & Emanuel, K. A. (1989). Is the Tropical Atmosphere Conditionally Unstable? *MWR*, 117, 1471–1479. [미수집 — 서지는 PROGRESS 기재]
- 기타 [수집]되었으나 본문 활용 절이 아직 없는 문헌(병렬 에너지보존·드리프트 조사 계열): Forster 2016, Rugenstein 2019, Sen Gupta 2013, Séférian 2016, Taylor 2012, Andrews 2012, Wyser 2020, Bimpiri 2026, Mauritsen 2012, Trenberth 2019, Wild 2020 — 수집 진행 중인 병렬조사의 산출물로, 후속 절 편입 대기
- 서지 확인불가(다운로드가 차단 HTML): bb06.pdf, lauritzen22.pdf, rugenstein2020.pdf — 원문·서지 모두 미확보로 등재 불가(정직 기록)
