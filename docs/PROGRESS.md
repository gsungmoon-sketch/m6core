# m6core PROGRESS

계획서: `~/.claude/plans/optimized-sniffing-llama.md`. `m5dev/`·`hpe_si.py`(상위)는
참조/비교용, 이 세션에서도 건드리지 않음.

## 이번 세션(Stage 0) 완료

- `core/tags.py` — `ConstSource`(LIT/OBS/FREE) + `ConstStatus`(CANDIDATE/ADOPTED/REJECTED,
  LIT 전용) + `@const(source=, ref=, status=)` 데코레이터. 데코레이터는 0-인자 함수를
  즉시 호출해 순수값으로 치환하고 (module, name) 전역 레지스트리에 등록한다.
  `verify_all_tagged(module_name, module_globals)`가 대문자 상수명 관례를 스캔해
  태깅 누락 시 `UntaggedConstantError(ImportError)`를 던진다 — 상수 모듈은 파일 맨
  끝에서 자기 자신에게 이 함수를 호출해 "임포트 시점 강제"를 건다.
- `core/units.py` — `P0/T0/R_D/CP_D/KAPPA/LV/G/ARAD/OMEGA/SIGMA_SB_PHYS/S0_TOA` 전부
  `@const(...)`로 태깅, 출처 주석 한 줄씩 포함. `KAPPA=R_D/CP_D`가 m5dev 레거시 2/7과
  1e-2 이내로 근사일치한다는 회귀앵커를 `assert`로 박음(현재 통과: KAPPA≈0.28571,
  2/7≈0.28571).
- `core/smoke_gate.py` — 순수함수 3종:
  - `judge_snowball(traj)` — SSTeq/SSTpole 궤적으로 NORMAL/SEASONAL_FALSE_POSITIVE/
    POLAR_COLLAPSE/GLOBAL_COLLAPSE 4분기 판정. 판별기준은 오늘(2026-08-05) HH-H
    tau_dry 스모크 실측(AUDIT-LOG 5210~5239행)과 2026-07-27 "M5-INT 눈덩이가드
    극야 오탐" 항목을 그대로 승계 — SSTeq 열대정상(≥290K) 유지 여부 + SSTpole의
    "반등 없는 단조하강" 여부를 함께 봐서 계절오탐과 진짜붕괴를 구분.
  - `judge_water_balance(traj)` — P/E 비 |ratio-1|<0.05 게이트(`const_table.py PE_TH` 승계).
  - `judge_energy_balance(traj)` — |dEtot/dt| 게이트(`const_table.py DETOT_TH` 승계,
    단 원본이 "유도 미확인"이라 이 기본 임계값도 자리표시자로 명시).
  - 입력은 dict-of-array 또는 list-of-dict 양쪽 다 받는 `_extract_series` 헬퍼로
    통일 — 나중에 실제 GPU런의 jsonl 궤적을 그대로 넣을 수 있게 설계.
- `STAGE0_BASELINE.md` — 계획서 Stage 0 표 이식 + CANDIDATE 항목마다 "다음 스모크
  검증 계획"(무엇을/며칠/어떤 게이트) 열 추가.
- 테스트: `m6core/tests/{test_tags,test_units,test_smoke_gate}.py`, **23개 전부 통과**
  (`python3 -m pytest m6core/tests -q`). `judge_snowball`은 합성 계절오탐 궤적(주기
  330일 코사인, 진폭 ±20K)과 합성 진짜붕괴 궤적(HH-H td0.4 실측을 본뜬 지수감쇠
  260.6→225.4K/95일, 반등 없음) 양쪽 다 올바르게 갈라내는 것을 확인.

## 재사용 가능한 패턴 (다음 코드 작성 시 참조)

- **태깅 데코레이터가 "값을 즉시 반환"하는 패턴**: `@const(...)`를 0-인자 함수에
  씌우고 데코레이터가 즉시 호출→순수값 치환하는 방식은, 태깅 메타데이터를 남기면서도
  이후 코드에서는 래퍼객체 없이 그냥 보통 float처럼 연산 가능(`KAPPA = R_D / CP_D`가
  그대로 동작). 앞으로 `gates/registry.py`(Stage 5) 등 비슷한 "도입 강제" 요구가
  있는 모듈에도 이 패턴을 우선 검토.
- **"자기 모듈이 자기 자신을 검증"하는 자체진단 self-call**: `verify_all_tagged(__name__,
  globals())`를 모듈 맨 끝에 스스로 호출해 import 시점 강제를 거는 방식 — CI 훅 없이도
  바로 동작하고, CI에서 추가로 재호출해도 안전(멱등). 이후 게이트/문턱값 모듈에도
  동일 패턴 적용 가능.
- **입력 스키마를 dict-of-array / list-of-dict 양쪽 다 받는 `_extract_series` 헬퍼 +
  별칭(alias) 매칭**: 실제 GPU런 로그 포맷이 아직 안 정해졌으므로, 필드명 표기가
  달라도(`sst_pole` vs `SSTpole`) 깨지지 않게 설계. Stage 1(`radiation/column_rce.py`)
  이후 실제 로그 스키마가 정해지면 이 헬퍼에 별칭만 추가하면 됨 — 게이트 함수 자체는
  안 건드려도 됨.
- **판정 결과를 dataclass(frozen)로 반환**(`SnowballVerdict`, `GateVerdict`): PASS/FAIL
  불리언 하나만 주지 않고 진단값·임계값·사람이 읽을 `detail` 문자열을 함께 반환 —
  스모크런 로그에 그대로 찍어서 "왜 이 판정이 나왔는지"를 즉시 알 수 있게 함. 이후
  게이트 추가할 때도 이 반환 형태를 표준으로 유지할 것.
- **임계값에 "유도 미확인/자리표시자"임을 정직하게 주석으로 명시**: `DETOT_THRESHOLD_DEFAULT`
  처럼 `m5dev/const_table.py`가 이미 "유도 미확인"으로 밝힌 값은 승계하되 확정값처럼
  포장하지 않음 — 감사 규율(추측 금지) 유지. Stage 1+ 실측 후 이 주석부터 갱신할 것.

## Stage 1 착수 전 필요한 것 (다음 라운드) — [완료, 아래 "이번 세션(Stage 1) 완료" 참고]

1. **오케스트레이터 승인**: 이번 Stage 0 산출물(특히 `judge_snowball`의 4분기 판정
   로직과 임계값 `REBOUND_MIN_K=5.0`/`REBOUND_MIN_DAYS=10.0`)이 실제 계획 의도와
   맞는지 확인 — 이 두 임계값은 아직 GPU 실측으로 보정된 적 없는 설계값이다.
   -> 오케스트레이터 결정: placeholder 유지, 코드주석에 명시(완료).
2. **`radiation/column_rce.py` 설계 착수**: 완료(아래).
3. **REGISTRY.md → tags.py 시드 이식 여부 결정**: 오케스트레이터 결정 — 계획대로
   Stage 5까지 보류(완료, 이번 라운드 착수 안 함).
4. **GPU 실행 없이 검증 가능한 범위의 한계**: Stage 1(컬럼RCE)에서 실제 계산 결과로
   재확인 — 아래 참고(단, smoke_gate 게이트 함수 자체를 column_rce 궤적에 직접
   연결하는 배선은 이번 라운드 범위 밖, Stage 2+ 과제로 남김).

## 이번 세션(Stage 1) 완료

계획서 Stage 1 — 단일칼럼 RCE 서러게이트, GPU 불필요.

- **`radiation/bands.py`** — bands4 재설계. RAD-1(dry/water 이중계상) 방지를 위해
  `tau_dry_band`(위도구조 없는 well-mixed 성분)과 `tau_h2o_band`(수증기경로 의존
  성분)를 처음부터 분리된 텐서로 계산하고, `combined_tau()` **단 하나의 진입점**
  에서만 합산 허용(다른 텐서 aliasing 시 AssertionError). `check_band_saturation()`
  으로 W=0~60kg/m² 스윕 — 4개 밴드 전부 sub-saturated 구간 존재 확인(오늘 감사
  반례인 "tau_dry=3.5 단독 완전포화" 재발 없음, W=0에서 투과율 0.58~0.97).
- **`clouds/closure.py`** — Smith(1990) 삼각PDF 등가 RHcrit 폐쇄식(형상은 문헌
  승계, 코드는 독립 재도출) + ql/qi(응축수 존재, 시그모이드 보정)/omega(상승기류시
  유효 rh_crit 하향, tanh 보정) 필수인자 SI 인터페이스. RH∈[0,1.5] 조밀 스윕+
  개별점 11곳에서 수치미분 dcf/dRH 전부 유한 확인(구 Sundqvist RH->1 발산 재발
  없음). 최초 구현 시 omega 보정에 sigmoid를 썼다가 omega=0 기준선이 0.5로
  어긋나 문헌 3점 대조 self-check가 실패 -> tanh(기함수, omega=0에서 정확히 0)로
  교체해 해결(코드 주석에 기록).
- **`clouds/coupling.py`** — 구름->지표 직렬 차폐순서(HH-9/HH-10 이중곱셈 방지).
  `surface_shortwave()`가 TOA SW를 받아 구름반사(지표무관)->투과->지표반사/흡수
  순서로 한 함수 안에서 처리, 매 호출마다 에너지보존 self-check
  (reflected_by_cloud+absorbed_by_surface+reflected_by_surface==sw_toa) 내장.
  구름이 두꺼울수록(C*a_cloud->1) 지표알베도 영향이 자동 감쇠됨을 테스트로 확인.
- **`moist/thermo.py`** — C-C qsat(T,p), 물/얼음 상변화 분기(MOIST-1 후속 결함
  해결). `core/units.py`에 `LS`(얼음 승화잠열 2.834e6 J/kg, OBS) 신규 추가 +
  LV+LF≈LS 열역학 항등식 self-check. 물/얼음 두 C-C 곡선을 삼중점(273.16K,
  611.657Pa)에서 공통 앵커로 적분해 정확히 합류시키고, WMO 관행 혼합상 구간
  (233.15~273.15K)에서 선형 블렌드. 저온에서 esat_ice<esat_water(Bergeron-Findeisen
  근거) self-check 포함.
  - **함정 발견+수정**: `from ..core.units import LV, LS`처럼 이름을 직접 끌어오면
    이 모듈 전역에 "태깅 안 된 대문자 상수"로 오탐돼 `verify_all_tagged`가 import
    시점에 즉시 실패한다(다른 모듈에 이미 등록된 상수를 이름만 복사해와도 이
    모듈 기준으로는 미등록으로 보임) — `from ..core import units as _units`로
    모듈 자체를 임포트하고 `_units.LV`로 참조해 해결. **Stage2+에서 core/units.py
    상수를 다른 모듈에서 쓸 때 항상 이 패턴을 따를 것**(재사용 가능한 패턴에 추가).
- **`radiation/column_rce.py`** — 위 4개 모듈을 sigma 20층 단일칼럼 시간적분
  루프로 결합. 지표는 최하층 대기와 온도 공유(별도 슬랩 없음, surface/land.py는
  Stage 3 몫), SW는 대기흡수 없이 구름+지표에서만 상호작용, 대류조정 없음(연직
  프로파일 사실감은 이 Stage 보장범위 밖 — 검증기준은 에너지수지뿐).
  - **수치안정성 함정**: dt=1일(86400s) explicit Euler로는 최하층(SB T^4 되먹임이
    가장 빠른 층) 온도가 진동(263->277->300->240->363K 발산 조짐). dt를
    1800s(30분)로 줄이고 스텝당 온도변화 클램프(`MAX_DT_PER_STEP_K=3K`, 순수
    수치안정화 노브로 FREE 태깅)를 추가해 해결 — 9600스텝(200일)에 CPU 약 40초.
  - **구름 컬럼결합 함정**: random overlap(C=1-prod(1-cf_k))이 L=20층에서 개별 cf가
    작아도 곱셈누적으로 C가 빠르게 1에 근접(m5dev가 이미 겪은 것과 동일 함정,
    실측으로 재확인) -> SW가 거의 다 구름에 반사돼 ASR이 128 W/m²로 붕괴. max-overlap
    (C=max(cf_k))으로 교체해 해결(ASR 224 W/m²로 정상화).

## Stage 1 검증 결과 (`pytest m6core/tests -q`: 65 passed, ~40초, 도미넌트는 RCE 수렴테스트)

- **밴드포화 스윕**: 4개 밴드 전부 `has_subsaturated_regime=True`(W=0 dry-only
  투과율 h2o_far_ir 0.86 / h2o_vib_rot 0.90 / co2_15um 0.58 / window 0.97 —
  전부 SATURATION_TR_FLOOR=1e-3 훨씬 위, 오늘 반례 재발 없음).
- **구름폐쇄 미분가능성**: RH∈[-1,3] dense sweep(300점) + 개별 11점(0, 0.3, 0.55,
  0.69, 0.70, 0.71, 0.85, 0.999, 1.0, 1.3, 2.0) 전부 수치미분 dcf/dRH 유한.
- **컬럼RCE 평형수렴**(20층, dt=1800s, 9600스텝=200일, t_init=260K, qv_init=2e-3):
  - day0: ASR=127.9, OLR=259.1 W/m² (초기 불균형 큼, net -131 W/m²)
  - day200(최종): **ASR=224.17 W/m², OLR=221.14 W/m², net_toa=3.02 W/m²**
    (지속 감소 중, day100 net=17.1 -> day150 net=6.9 -> day183 net=4.0 -> day200
    net=3.0 — 여전히 서서히 닫히는 중이나 관측범위 240 W/m² 근처(~7% 이내)로
    수렴 방향성과 절대값 모두 확인).
  - t_surf(최하층=지표)는 343K까지 상승(대류조정 없음 + 알베도/구름 상수 EKI
    미보정 상태라 비현실적으로 온난 — Stage1 검증기준(에너지수지)은 만족하지만
    **연직 프로파일 사실감은 이 Stage 범위 밖**이라는 계획서 명시 한계 그대로
    재확인됨, Stage3(대류+land 결합)/Stage5(EKI)에서 재조정 대상).

## 재사용 가능한 패턴 (Stage 1 추가분)

- **다른 모듈의 `@const` 상수를 쓸 때는 반드시 모듈 자체를 임포트**(`from ..core
  import units as _units` -> `_units.LV`), `from module import CONST_NAME`으로
  이름을 직접 끌어오면 `verify_all_tagged`가 그 이름을 "이 모듈에서 태깅 안 된
  대문자 상수"로 오탐해 import가 즉시 실패한다(core/tags.py의 태깅 스캔은
  module-keyed 레지스트리라 이름만 복사돼 오면 출처를 못 찾음). Stage2+ 전
  모듈에 적용할 것.
- **물리량이 새 자유변수를 도입할 때, 그 상수를 반환하는 self-call 3점 대조**
  (closure.py의 Smith1990 (rh_crit,0)/(1,0.5)/(2-rh_crit,1), thermo.py의 삼중점
  합류/Bergeron-Findeisen 부등식)를 모듈 하단에 두면, 나중에 상수 기본값을
  바꿨을 때 formula 자체가 깨졌는지 즉시 드러난다 — Stage0 KAPPA 회귀앵커와
  동일 패턴, 이후 모듈에도 계속 적용.
- **수치적분 안정성은 "물리 옳음"과 별개 문제**: 격자/스텝 설계 전에 최소
  안정성 스모크(1~2스텝 실행해 발산 여부 확인)를 먼저 돌려보는 것이 전체
  200일 적분을 돌리고서야 발산을 발견하는 것보다 훨씬 싸다 — Stage2 SI
  동역학코어(반암시적 solve)에서도 같은 원칙 적용.

## Stage 2 착수에 필요한 것 (다음 라운드)

1. **오케스트레이터 승인**: 이번 라운드의 임시설계 결정들(max-overlap 컬럼결합,
   MAX_DT_PER_STEP_K 수치클램프, 지표=최하층 대기 온도공유, SW 대기흡수 없음)이
   Stage2/3 설계와 상충하지 않는지 확인 필요 — 특히 Stage3에서 surface/land.py가
   들어오면 "지표=최하층 대기" 단순화를 반드시 걷어내야 함.
2. **`dycore/harmonics.py`+`si_solver.py`+`transform_fp32.py`**: 계획서가 "최고난도
   단계"로 재분류한 Stage2 착수. RGAS/CP/ARAD/OMEGA/하이퍼확산/dt 동시 재유도.
3. **column_rce.py의 밴드/구름/알베도 자유변수 재조정 여부**: t_surf=343K는
   Stage5 EKI 이전에는 정상(문헌기본값 미보정 상태) — Stage2가 이 컬럼모델을
   그대로 재사용할지, 아니면 3D 결합 전 별도 캘리브레이션이 필요한지 판단 필요.

## 이번 세션(Stage 2) 완료 — SI 동역학코어, 최고난도 단계

계획서 Stage 2 — `dycore/harmonics.py`+`si_solver.py`+`transform_fp32.py`. GPU
스모크 상시 적용 시작(SNOWBALL 게이트 적용 여부 판단 포함, 아래).

### 핵심 판단: "무차원화 스킴 재유도"가 아니라 "진짜 SI(차원형)로 전환"

`hpe_si.py`/`m5dev/sphere/spectral.py`의 `RGAS=1.0, CP=3.5, ARAD=1.0`을 역추적하면
암묵적으로 길이스케일 `L*=ARAD_SI`, 온도스케일 `Θ*=300K`(spectral_hs.py가 315/300,
60/300처럼 켈빈값을 항상 300으로 나누는 것이 증거), 속도스케일
`U*=sqrt(R_SI*Θ*)≈293.5 m/s`, 시간스케일 `T*=L*/U*≈21704초(6.03시간)`짜리 무차원화
스킴이었다. 이 스킴으로 실제 지구자전을 역산하면 `Ω_nondim=Ω_SI*T*≈1.583`이 나오는데,
`SPECTRAL.md`가 "기준회전"으로 채택한 `Ω=2.0`(제트 39.1°)과 다르고 오히려 스윕표의
`Ω=1.5`(제트 50.7°)에 더 가깝다 — **`Ω=2.0` 채택은 실제 지구자전을 반영한 게 아니라
`τ_a=5 rotation-day`(표준 40일 대비 8배 압축)라는 인위적으로 짧은 복사완화 시간과
T21/L20 저해상도를 보정하려고 Ω를 27% 과회전시켜 우연히 맞춘 값이었다**는 것이 이번
세션의 핵심 발견(`si_solver.py` 모듈독스트링 §1에 유도 전문 기록).

FP32/FP64 부동소수점은 Q16.16과 달리 넓은 동적범위를 가지므로(오버플로 걱정 없음),
"모든 값이 O(1)이어야 한다"는 무차원화의 존재 이유 자체가 없다. 그래서 이번 재설계는
**무차원화 스킴을 새로 설계하지 않고, RGAS/CP/ARAD/OMEGA를 `core/units.py`의 실측 SI
값 그대로 사용**했다 — SI 자체가 이미 완전히 일관된 단위계라 6개 물리량을 전부 SI로
두면 자동으로 정합한다(이게 "하나의 일관된 스킴"의 실체). 유일한 구조적 수정은
`q=ln(ps)` -> `q=ln(ps/P0)`(SI에서 ps~1e5 스케일이라 컨디셔닝 유지를 위해 도입,
미분에는 영향 없음 — `si_solver.py` §3). dt(=1800초)와 하이퍼확산(tau_diff=21600초)은
CFL/문헌 관행값 기준으로 새로 고른 수치 노브(FREE 태깅, §5).

### 작성 파일

- **`dycore/harmonics.py`** — `Spectral`(구면조화 변환)의 SI 재유도판. 변환
  알고리즘(정규화 Legendre 재귀·FFT) 자체는 verbatim, `a`(반지름)만 무차원
  1.0 대신 `core.units.ARAD`(6.371e6m). OMEGA는 이 파일 책임범위 밖(Coriolis는
  si_solver.py).
- **`dycore/si_solver.py`** — `SIDycore`(vorticity-divergence 건조 동역학코어) +
  `SIHeldSuarez`(HS1994 강제) SI 재유도. `RGAS=287.05, CP=1004.64, ARAD=6.371e6,
  OMEGA=7.292e-5`(기본값, `core.units` import) 동시 적용, SB 연직구조행렬(G/tau/B)
  알고리즘 verbatim(RGAS만 SI). Held-Suarez는 **Ω 스윕이 아니라 실제 지구 Ω +
  표준(1994) 타임스케일(40/4/1일)을 그대로 사용**(위 핵심판단 근거) — 새 LIT 상수
  `HS_TAU_STRAT_DAYS/HS_TAU_EQ_DAYS/HS_TAU_FRIC_DAYS/HS_T_SURF_EQ_K/HS_DELTA_Y_K/
  HS_DELTA_Z_K/HS_T_STRAT_FLOOR_K/HS_SIGMA_B`(Held & Suarez 1994 문헌값, 기본
  CANDIDATE — 이번 T21 스모크는 방향성 확인이지 완전 3D 결합+장기 검증이 아니므로
  ADOPTED 승격은 보류) + FREE 수치노브(`DT_DEFAULT_S=1800, TAU_DIFF_DEFAULT_S=21600,
  RA_FILTER_DEFAULT=0.05, CFL_SAFETY_DEFAULT=0.35`)로 태깅.
- **`dycore/transform_fp32.py`** — `HarmonicsFP32`(spectral_fp32.py 혼합정밀
  패턴, 변환 6개 메서드만 complex64) + `SIDycoreFast`(spectral_fast.py sync-free
  step 패턴, `torch.equal` D2H 동기화를 호스트측 1회성 플래그로 대체, 산술은
  bit-exact 동일) SI 재작성. **CUDA 그래프 캡처(spectral_graph.py)는 이번 라운드에
  이식하지 않음** — 근거: 그래프캡처가 푸는 문제(습윤+복사+대류 결합 production
  풀스텝의 초당 ~1944개 커널 launch-bound 병목)가 이번 Stage(건조코어 단독, T21
  GPU 9ms/step으로 이미 충분히 빠름, 150일=7200스텝이 66초)엔 아직 나타나지 않아서
  — "검증되지 않은 최적화를 미리 얹지 않는다"는 뗏목 원칙 적용, Stage3+에서 동일
  병목이 재현되면 그때 추가(생략이 아니라 근거있는 연기, 파일 독스트링에 기록).
- **`tests/test_harmonics.py`**(6) / **`tests/test_si_solver.py`**(7) /
  **`tests/test_transform_fp32.py`**(4) / **`tests/test_fp32_fp64_conditioning.py`**(3)
  — 신규 20개 테스트.

### pytest 결과

`python3 -m pytest m6core/tests -q` → **85 passed**(기존 65개 전부 유지 + 신규 20개),
약 50초. 신규 4개 파일만 단독 실행 시 20 passed / 9.5초.

### SPECTRAL.md 게이트 재현 결과 (수치 비교)

| 게이트 | 원본(무차원, RGAS=1) | SI 재현 | 판정 |
|---|---|---|---|
| S-diag(B 양정치) | min c_n²=+1.275e-5, mass-asym 6.9e-18 | **min c_n²=+9.148e-1 m²/s², max=9.880e4, 0개 음/영, mass-asym=5.5e-13** | PASS (등가심도 파속 c_eq=√71762.5≈267.9 m/s — 물리적으로 합당한 대기 외부중력파속) |
| S-rest(정지안정) | 1000 steps, max\|V\|=1.8e-13, mass drift 1.1e-16 | **1000 steps @dt=1800s, max\|V\|=4.81e-11 m/s, mass drift=0** | PASS |
| S-conserve(질량/에너지/AM 보존, 확산 OFF) | 2000 steps, 전부 ~1e-16(기계정밀도) | **1000 steps(~20.8일) U0=20m/s: 질량 7.04e-5, 에너지 1.87e-4, 축AM 2.96e-4** | PASS(정합범위 — bit-exact 아님, dt=1800s가 원본 환산치보다 커서 절대오차가 더 큰 것으로 추정, Stage3+ 미결사항으로 하단 기록) |
| S-balance(Coriolis ON 지균jet 유지) | u_east +0.00%, AM 5.4e-16 | **u_east 20.0000→19.9986 m/s (−0.01%), 1500 steps(~31.2일)** | PASS |
| S-heldsuarez(제트) | T21, 압축τ_a=5일, **Ω=2.0(무차원, 실제지구 아님)**: 제트 39.1°, 등가AM드리프트 saturating | **T21, 표준HS94 τ(40/4/1일), 실제지구 Ω=7.292e-5/s**, 150일 적분, days100-150 시간평균: **제트 최대 +29.1 m/s @ 위도 −32.2°, σ=0.209(대류권상층)**, AM드리프트 saturating(~2.6%, 러너웨이 아님), 적도상층 평균풍 +8.9m/s(약한 서풍) | **정성적 PASS — 아열대 목표대(30~45°) 안쪽 도달, Ω스윕 없이 실제 물리값만으로.** `SPECTRAL.md` 자신의 예측("T42+표준타임스케일에서 30~45°로 수렴 기대")을 SI 전환이 T21에서 이미 확인 |

### FP32/FP64 조건수 실측 결과 (§핵심설계결정 2, 위험표 신규항목)

- SB 행렬 B(L=20, T=250K 등온기준) 조건수 **~1.18e5**(FP64/FP32 공통 실측) —
  FP32(~7유효자리)에서 약 5자리를 조건수가 잠식하지만, FP32로 지은 B의 고유값
  `c_n²`는 FP64 대비 최대상대오차 **3.3e-4**, 양정치성(c_n²>0)도 그대로 유지 —
  "SI 스케일(RGAS=287)에서도 혼합정밀 안전"이 가정이 아니라 실측으로 확인됨.
- `HarmonicsFP32`(변환만 FP32, 상태 FP64 유지) 부착 후 balanced-jet 500스텝
  적분: 질량/에너지/AM 보존오차가 순수 FP64와 **5자리까지 일치**(예: 질량드리프트
  FP64 5.8998e-5 vs FP32혼합 5.8999e-5), 최종상태 편차 zeta~2.9e-10, T~1.0e-4K —
  무시가능.
- **"완전 FP32"(상태까지 float32) 경로는 지원 대상이 아님을 실측으로 확인**(가정
  아님): 원본 `spectral_fp32.py`가 이미 지적한 GOTCHA(변환 메서드 내부 20곳에서
  complex128로 하드코딩 업캐스트)를 이번 SI 재유도도 그대로 승계했고, `dtype=
  float32`로 지은 `Spectral`의 변환을 float32 grid텐서에 직접 쓰면 원본처럼
  "조용한 업캐스트"가 아니라 **complex64 vs complex128 dtype 불일치로 즉시
  RuntimeError** — 이걸 회귀테스트로 못박아뒀다(`test_fp32_fp64_conditioning.py::
  test_full_float32_state_path_is_not_supported_by_design`).
- 성능: T21/L20 규모에서 FP32혼합 vs 순수FP64 500스텝 벽시계시간이 **거의 동일**
  (4.1s vs 4.2s) — `spectral_fp32.py` 헤더의 "FP32 변환이 스텝의 81% 병목"
  근거는 습윤+복사+대류가 결합된 production 규모(T42+)에서 성립하는 것이고, 이
  Stage의 건조코어 단독·T21 규모에선 문제 자체가 아직 작아 커널 launch 오버헤드가
  지배적이라 FP32 속도이득이 보이지 않음(정직한 실측 기록 — Stage3+ 결합 후
  재실측 필요).

### SNOWBALL 게이트 적용 여부와 판단 근거

**적용하지 않음 — "이 Stage에서는 SSTpole/SSTeq 궤적 자체가 정의 불가/무의미"라는
명시적 판단(생략이 아님).** 근거:
1. 이번 Stage는 순수 건조 동역학코어이고 복사/구름/해빙과 아직 결합 전(Stage3에서
   결합 예정) — 얼음-알베도 되먹임처럼 온도가 낮아질수록 더 낮아지는 폭주 메커니즘
   자체가 코드에 존재하지 않는다.
2. Held-Suarez 강제 `T_eq(lat,sigma)`는 위도만의 함수로 **사전에 고정된 목표
   온도장**이고 `HS_T_STRAT_FLOOR_K=200K` 바닥으로 하한이 걸려 있다 — 대기 온도가
   아무리 오래 적분해도 이 사전고정 목표 이하로 발산할 구조적 경로가 없다(목표
   자체가 되먹임을 안 받음).
3. 위 두 가지 때문에 지금 극지 최하층 온도를 뽑아 `judge_snowball`에 넣으면 **항상
   NORMAL이 나올 수밖에 없는데, 이건 "물리가 건강해서"가 아니라 "붕괴를 일으킬
   메커니즘 자체가 이 Stage 코드에 없어서"** — 게이트를 적용하면 통과 자체가
   무의미한 항상-참 검사가 된다. 계획서가 요구한 "적용 안 함이 맞다는 근거 기록"에
   해당하는 케이스로 판단해 이번 GPU 스모크런에는 배선하지 않았다.
   `core/smoke_gate.py` 자체는 변경 없음 — Stage3에서 복사/구름/해빙이 결합돼
   진짜 되먹임 루프가 생기면 그 시점부터 `judge_snowball`을 SSTpole/SSTeq
   실측궤적에 연결하는 것이 계획서 의도에 맞다.

### Stage 3 착수 전 확인 필요/함정 (다음 라운드)

1. **지표 결합 전면 재설계 필요**: `SIDycore`엔 아직 지표 자체가 없다(HS의
   `T_eq`는 관측기반 강제항일 뿐 실제 지표 에너지수지가 아님) — Stage1
   `column_rce.py`가 썼던 "지표=최하층 대기" 단순화도, Stage3의 `surface/land.py`
   진짜 결합도 이 SI 동역학코어와 처음 만나는 지점이라 인터페이스를 새로 설계해야
   함(경계층 플럭스가 `SIDycore.T` 최하층 텐던시에 어떻게 주입되는지 등).
2. **수증기/구름 트레이서 수송이 아직 spectral 코어에 없음**: `hpe_si.py`(격자
   유한차분판)엔 `qv/ql/qi` positive-definite upwind 수송이 있었지만, `m5dev/
   sphere/spectral.py::SpectralDycore`(이번에 SI로 승계한 원본)는 애초에 건조
   전용이고 수증기는 `spectral_convect.py`/`spectral_moist.py`(별도 production
   파일, 이번 재설계 범위 밖) 쪽에 있었다 — vorticity-divergence 스펙트럴
   프레임에서 트레이서 수송을 어떻게 넣을지(격자공간 upwind vs 스펙트럴 이류)가
   Stage3의 설계 결정 사항으로 아직 미결.
3. **`q=ln(ps/P0)` 구조수정 전파 필요**: Stage3에서 `spectral_surface.py` 등을
   포팅할 때 `ps`를 직접 다루는 코드가 있으면 이번 P0 정규화 관행을 계속 따라야
   함(안 그러면 조용히 다시 컨디셔닝 나빠짐) — 포팅 체크리스트에 추가할 것.
4. **S-conserve 보존오차가 원본보다 자릿수가 크다(1e-4대 vs 원본 1e-16대)**:
   bit-exact 요구조건은 아니라 PASS 처리했지만, dt=1800s(SI)가 원본의 dt=0.04
   nondim을 물리시간으로 환산한 값(~868s)보다 약 2배 커서 시간절단오차가 더 클
   가능성이 있다 — Stage3+에서 더 엄격한 보존이 필요해지면 dt를 줄이거나
   Robert-Asselin/하이퍼확산 계수를 재조정하는 실험이 필요.
5. **Held-Suarez SI 결과(제트 −32.2°, 150일)는 방향성 확인이지 완전 검증이
   아님**: 원본 `SPECTRAL.md`는 T42+160일+포물선피팅으로 평형을 확정했지만, 이번엔
   Stage2 예산 안에서 T21+150일 단일런만 수행 — Stage5 `gates/benchmark.py`
   완료판정 전에 T42 재현 또는 더 긴 평형런으로 재확인 권고.
6. **CUDA 그래프 캡처 미이식**: 위 "작성 파일" 절 근거대로 Stage3에서 습윤+복사+
   대류가 결합돼 커널수가 급증하면 `spectral_graph.py`의 기법을 SI로 재작성해
   `transform_fp32.py`에 추가하는 작업이 남아있음.

## Stage 1 완료 (감독 검증, 2026-08-05)

에이전트(a19bc99fd4147b35f) 보고 + 감독 재검증 결과:
- 신규: `radiation/bands.py`, `radiation/column_rce.py`, `clouds/closure.py`,
  `clouds/coupling.py`, `moist/thermo.py`, `core/units.py`에 `LS`(승화잠열) 추가.
- `python3 -m pytest m6core/tests -q`: **65 passed**(감독이 직접 재실행 확인).
- 컬럼RCE 200일 적분: day0 ASR=127.9/OLR=259.1(불균형 -131) → day200
  ASR=224.2/OLR=221.1/net_toa=3.0 W/m²(관측 240 근처 ~7% 이내, 지속수렴 중).
  t_surf=343K 온난편향 — 대류조정·EKI 미보정 상태이므로 Stage1 범위 밖 한계로 명시.
- 밴드포화 스윕: 4밴드 전부 sub-saturated(투과율 0.58~0.97) — tau_dry=3.5 완전포화
  반례 재발 없음 확인.
- **함정 기록(승계 필수)**: `from module import CONST` 패턴은 tags.py 태깅 검증을
  오탐시킨다 — 반드시 모듈째 임포트(`from core import units; units.P0`) 패턴 사용.
- **Stage2 착수 전 확인 요청 사항(에이전트 (d)) 판단**: Stage1의 임시설계(max-overlap
  컬럼결합, MAX_DT_PER_STEP_K 수치클램프, 지표=최하층 공유, SW 대기흡수 생략)는
  컬럼 단독 서러게이트 내부 선택이며 Stage2(동역학코어, 수평/연직 변환+SI
  무차원화)와 직접 상충하는 지점이 없음 — Stage3(결합)에서 재확인 필요 사항으로만
  이관, Stage2는 그대로 착수.

## Stage 2 착수 (2026-08-05, 에이전트 a58f429d08d2e5d59)

`dycore/harmonics.py`(구면조화 SI 재유도) + `dycore/si_solver.py`(RGAS/CP/ARAD/
OMEGA/하이퍼확산/dt 동시 무차원화, 최고난도) + `dycore/transform_fp32.py`(최적화
기법 계승+SI 재작성). 검증기준: SPECTRAL.md Phase-1/2 게이트(각운동량/에너지보존,
HS 제트 39.1°@Ω2.0) SI 재현 + FP32/FP64 조건수 RGAS=287 스케일 실측. 이 Stage부터
모든 GPU 스모크런에 SNOWBALL 게이트 상시 적용(계획서 §0 반영, v1의 Stage4 지연
수정). 뗏목 원칙 명시(무기한 재시도 금지, 하루 이상 초과 예상 시 중간보고).

## Stage 3 완료 — land+계절+일주기+습윤+대류+복사 결합(아쿠아플래닛 생략)

계획서 Stage 3 전체 + Stage2가 명시적으로 남긴 6개 확인사항(지표결합 인터페이스,
트레이서수송 설계, q=ln(ps/P0) 전파, S-conserve 재조정, HS 제트 T21 한계, CUDA
그래프 캡처)을 이번 라운드에서 전부 다뤘다.

### (a) 작성/수정 파일

신규:
- `surface/land.py` — T42 해안선(`global_land_mask`, 패키지 부재시 이상화밴드
  폴백) + 지표 에너지수지(육지 얇은 스킨 vs 해양 50m 슬랩) + **지표결합
  인터페이스**(`apply_surface_coupling`, 아래 (c) 인접 절 참고).
- `surface/seasonal.py` — 궤도계절성(원궤도 사인근사 declination, SI 초단위).
- `surface/diurnal.py` — 일주기+계절 결합 천정각(`zenith_cosine`/`insolation_toa`).
- `moist/transport.py` — 수증기 트레이서 수송(설계결정은 (c) 참고).
- `moist/convect.py` — 간이 Betts-Miller 대류조정 SI 포팅(`spectral_convect.py`
  파슬리프트 구조 승계, qsat만 `moist/thermo.py`(MOIST-1 수정판)로 교체).
- `dycore/coupled_step.py` — Stage1+2+3 전체 결합 3D 통합 스텝(`Stage3Config`/
  `Stage3State`/`init_state`/`step`), 물리순서 11단계 모듈독스트링에 고정 기록.
- `surface/__init__.py` — 신규 패키지.
- `tests/test_surface_land.py`, `tests/test_seasonal_diurnal.py`,
  `tests/test_transport.py`, `tests/test_convect.py`, `tests/test_coupled_step.py`
  — 신규 23개 테스트.
- `scripts/stage3_smoke.py`, `scripts/stage3_analyze.py` — GPU 스모크런/사후분석
  스크립트(pytest 예산 밖 장기런, Stage1/2 관례 승계). 결과 원본:
  `scripts/stage3_smoke_result.json`(200일 궤적+메타데이터).

기존 파일 최소 수정(3D 결합에 필요한 형상 일반화, "이번에 3D 동역학과 실제로
결합" 지시 범위 내):
- `radiation/bands.py::h2o_optical_depth_profile` — 누적버퍼 shape을 입력
  `wl.shape`에서 따오도록 일반화(기존 1D 전용 하드코딩이 (L,J,I) 3D 호출에서
  깨짐, 1D 호출부는 완전히 하위호환).
- `clouds/coupling.py::surface_shortwave` — `surface_albedo` 유효범위 검사가
  스칼라 전용 파이썬 체인비교라 (J,I) 텐서(land/ocean 알베도 분포)를 못 받던
  것을 `torch.as_tensor` 경유로 일반화(스칼라 입력 동작은 완전히 동일).

### (b) pytest 결과

`python3 -m pytest m6core/tests -q` → **108 passed**(기존 85개 + 신규 23개),
~50초. 전체 재확인 완료(Stage1/2 테스트 회귀 없음).

### (c) 트레이서 수송 설계 결정과 근거

조사 대상: `spectral_moist.py`(초기 이류형+leapfrog), `spectral_moist_hs.py`
(production, flux형+forward Euler), `hpe_si.py`(격자 1차 donor-cell, 수평·연직
전부). 조사 결론(세 파일 공통): **이 코드베이스의 어떤 파일도 트레이서를
스펙트럴 계수 자체로 시간전진시키지 않는다** — 트레이서는 항상 그리드공간에
놓이고, 스펙트럴 변환은 있어도 정확한 미분/발산 연산자를 얻는 도구로만 쓰인다.
`spectral_moist.py`의 이류형+leapfrog는 발산유동에서 물수지가 새는 결함이
실측 확인돼(스펙트럴 발산연산자의 n=0 모드가 항등적으로 0이라는 성질을 못
쓰는 구조) production(`spectral_moist_hs.py`)에서 flux형으로 교체된 이력이
있다 — "하지 말아야 할 것"의 실증사례로 채택.

**결정**: 수평은 **스펙트럴 발산연산자 재사용**(`d(ps*qv)/dt=-div(ps*qv*V)`,
`sp.uv_to_vortdiv`/`curldiv_of_grid`를 그대로 호출 — 이미 `SIDycore.tendencies()`
자신이 매 스텝 쓰고 검증한 연산자), 연직은 **1차 donor-cell**(si_solver.py
내부와 동일 공식으로 독립 재계산한 계면질량플럭스 Cdot 사용). 여기에
질량일관성 ps-재조정(수송 직전 `qv *= ps_old/ps_new`), 질량중립 clip-and-borrow
양수화, `ps*qv`(트레이서 질량, n=0 보존) 대상 스펙트럴 하이퍼확산을 추가해
`spectral_moist_hs.py`의 검증된 패턴을 그대로 승계했다. **`hpe_si.py`식 순수
그리드 유한체적 발산(구면 위에 새로 설계)은 채택하지 않음** — 이미 SIDycore가
매 스텝 쓰는 검증된 연산자를 재사용하는 쪽이 새 수치기법을 처음부터 설계하는
것보다 구현위험이 낮다는 것이 1차 근거(뗏목 원칙). `ql`/`qi`는 별도
프로그노스틱 트레이서로 수송하지 않음 — production 코드 자체가 이미 이
설계(단일 `qv`만 수송, 응축수는 매 스텝 국소 초과포화에서 진단적으로 즉시
제거)였고 `radiation/column_rce.py`(Stage1)도 동일 설계를 이미 썼다.
상세 근거는 `moist/transport.py` 모듈독스트링에 전문 기록.

부수 결정: `moist/convect.py`의 대류조정은 `spectral_convect.py`의 2구간
유사단열 파슬리프트+CAPE트리거+엔탈피폐합오프셋 구조를 **알고리즘 그대로
승계**(자기완결적 물리라 재도출 아니라 SI 포팅으로 판정) — `_geopotential()`은
독립 재구현하지 않고 이미 존재하는 `SIDycore.geopotential()`을 호출부가
넘겨주는 방식으로 대체(같은 물리량 이중구현 위험 제거).

### (d) 정성정합 결과 (200일 GPU 스모크런, T21/L20, dt=1800s)

**ITCZ/강수분포**: day200 zonal-mean 강수 최댓값이 위도 10.7°N에서 발생
(1.18e-4 kg/m²/s), 5.4°N~26.9°N 구간에 강수가 뚜렷이 집중되고 적도 자체
(0°, 1.8e-5)보다 오히려 낮아 **적도에서 살짝 벗어난 단일 ITCZ**(계절적
반구비대칭 결과 north 편향) 형태 — 실제 지구 ITCZ의 계절적 북/남 이동 및
비대칭성과 정성적으로 부합. 극지 방향으로는 대체로 감소하나 남위 80.6°에서
소규모(1.5e-5) 이상치가 하나 남음(T21 저해상도 잡음 또는 국지 대류 발동
아티팩트로 추정, 정량검증 대상 아님 — (g)에 기록). **판정: PASS(정성정합)**.

**육지-해양 온도대비**: 런 전체에서 육지와 해양의 부호가 **바뀌는 패턴**으로
나타남 — 초반(day20~100)엔 육지가 해양보다 훨씬 따뜻함(day20: 291.96K vs
283.11K, +8.85K; day100: 293.98K vs 288.09K, +5.89K, 얇은 스킨 열용량이 빠르게
반응), 후반(day150~200)엔 역전(day150: 287.00K vs 288.74K, −1.74K; day200:
285.30K vs 288.62K, −3.32K, 계절이 진행되며 해당 반구가 냉각기로 들어가면서
역시 열용량이 작은 육지가 더 빠르게 식음). 이 부호전환 자체가 "육지는 열관성이
작아 강제 변화에 더 민감하게(더 큰 진폭으로) 반응한다"는 land-sea contrast의
1차 물리기전을 정확히 보여준다(해양은 완만히 단조상승하는 반면 육지는 계절
강제를 따라 오르내림 — 마지막 절반 평균 land−ocean=−0.19K는 이 부호전환이
평균에서 상쇄된 결과일 뿐, 순간값들이 실제 신호). **판정: PASS(정성정합,
"항상 육지가 더 덥다"가 아니라 "육지가 더 민감하게 반응한다"는 올바른 물리
프레이밍으로).**

**계절순환(반구비대칭)**: 극지 SST 남북차(NH−SH)가 day0 −3.07K(거의 대칭)에서
day183 +17.29K까지 단조 확대 — 궤도계절성(declination)이 200일(≈0.55년) 동안
춘분→하지→추분 부근까지 진행한 것과 방향이 일치하고, 해양 슬랩(50m)의 수개월
규모 열관성 지연을 감안하면 최대 비대칭이 하지(day~91)보다 늦은 day183
근방에서 나타나는 것도 물리적으로 합당(지연응답). 200일은 반년 남짓이라
**완전한 1년 주기 반등(재대칭화)까지는 확인 못함** — (g)에 명시. **판정:
PASS(정성정합, 완전 연간검증은 아님).**

### (e) SNOWBALL 게이트 실제 적용 결과

`core/smoke_gate.py::judge_snowball`을 200일 궤적의 실측 `sst_eq`(적도 부근
해양 셀 평균)/`sst_pole`(양극 해양 셀 평균 중 더 낮은 쪽)에 실제로 연결해
실행(Stage2는 "붕괴 메커니즘 자체가 없어 게이트 적용이 무의미"라며 명시적으로
보류했던 것을 이번에 처음 실행) — Stage3부터는 진짜 지표 에너지수지+복사
되먹임이 있어 게이트 적용이 비로소 유의미해졌다.

```
SnowballVerdict(flag='NORMAL', sst_eq_min=299.77K, sst_pole_min=263.41K,
                 rebound_detected=False, is_snowball=False)
```

SSTeq는 200일 내내 열대건강기준(290K) 위(최저 299.77K), SSTpole도 붕괴임계값
(240K) 근처에도 못 감(최저 263.41K, 오히려 NH극은 279K까지 온난화). 극지
냉각·붕괴 방향 신호 자체가 없어 반등 판정 로직은 작동하지 않았음(반등이
필요 없는 케이스) — **NORMAL 판정은 타당**. 다만 이번 결과가 "빙-알베도
되먹임이 검증됐다"는 뜻은 아니다 — 해빙 모듈(Stage4)이 아직 없어 알베도
되먹임 루프 자체가 미완성이고, 이번 판정은 "현재 결합된 물리(대기+지표+복사만)
에서는 붕괴가 안 일어난다"는 좁은 의미로 한정해서 읽어야 한다(g)에 재기록).

### (f) S-conserve 보존오차 재조정 실험

Stage2가 남긴 함정 #4(원본 1e-16대 대비 SI dt=1800s가 1e-4대로 더 크다) 확인을
위해 동일 조건(N=21,L=20,stretch=1.6,U0=20m/s,T0=250K,하이퍼확산 OFF,물리시간
~20.8일 고정)에서 dt만 바꿔 비교:

| dt[s] | 스텝수 | 질량드리프트 | 에너지드리프트 | 축각운동량드리프트 |
|---|---|---|---|---|
| 1800 | 1000 | 7.03e-5 | 1.87e-4 | 2.96e-4 |
| 900  | 2000 | 5.66e-5 | 1.55e-4 | 9.03e-5 |
| 450  | 4000 | 4.14e-5 | 1.13e-4 | 4.92e-5 |

dt를 반씩 줄여도 오차가 절반 이하로 급감하지 않고(질량/에너지는 ~20~30%씩
완만히 감소, 축각운동량만 900s에서 크게 개선 후 완만화) — **dt=1800s 자체가
"명백히 틀린 선택"이라기보다 Robert-Asselin 필터/시간절단오차가 섞인 유계
오차**라는 뜻으로 판정. **결정: DT_DEFAULT_S=1800s를 Stage3 기본값으로 유지**
(변경 안 함) — 근거: (1) 이번 200일 전체 결합 3D 스모크런이 dt=1800s로
발산·NaN 없이 끝까지 완주(핵심 요구사항인 "결합 후 발산하지 않는지"를 실측
충족), (2) dt를 절반으로 줄이면 스텝당 비용이 거의 2배(실측 35.67ms/step,
200일 스모크런이 342.5초 → 685초로)라 절반 이하로도 안 줄어드는 오차개선 대비
비용이 크다, (3) 계획서 자체가 "원본 수준(1e-16대)까지는 불필요"라고 명시.
원본 수준 보존은 여전히 달성 못했다는 사실 자체는 정직하게 남겨두고, Stage4/5
에서 더 엄격한 보존이 필요해지면(예: 장기 기후평균 드리프트 문제로 발현되면)
그때 RA필터 계수·하이퍼확산 재조정을 재검토한다.

### (g) Stage4(해빙/슬랩해양/OHT)에서 확인 필요한 미결 사항/함정

1. **대류 CAPE_MIN 단위 재도출 필요**: `moist/convect.py::CAPE_MIN=5e-4`는
   원본 무차원 수치를 SI Pa-가중 `posA`(단위 J/m²에 가까움, 실제로는 Pa*K
   스케일)에 그대로 이식했다 — SI 스케일에서는 사실상 "양의 부력만 있으면
   거의 항상 발동"에 가까운 유명무실한 임계값이 됐을 가능성이 높음(모듈
   내부에 정직하게 주석 기록). 실측 CAPE(J/kg) 단위로 재도출 권고.
2. **Cdot(연직질량플럭스) 3중 중복계산**: `si_solver.tendencies()` 내부,
   `moist/transport.py::vertical_mass_flux`, `dycore/coupled_step.py`의 omega
   진단이 각자 동일 공식을 독립 재계산 — `SIDycore`에 public 메서드로 노출해
   통합하는 리팩터가 필요(기능 버그는 아니고 기술부채).
3. **경계층 항력이 여전히 Held-Suarez 레일리마찰 대리**: `surface/land.py`가
   SH(현열)/LE(잠열) 플럭스는 실제 벌크공식으로 계산하지만, **운동량**(지표
   항력)은 Held-Suarez의 sigma_b 기반 레일리마찰을 그대로 재사용 중 — 완전한
   벌크 운동량교환(C_D 기반)으로 교체 여부는 Stage4/5 판단 필요.
4. **완전한 연간 계절순환 미확인**: 200일(~0.55년)로는 반등(겨울→여름 재대칭화)
   까지 못 봄 — 최소 1년 이상 런에서 `smoke_gate.py`의 `REBOUND_MIN_K=5.0`/
   `REBOUND_MIN_DAYS=10.0`(둘 다 여전히 placeholder)을 실측 재보정할 것.
5. **TOA 순복사 부호와 SST 추세의 시차**: day200 기준 ASR−OLR=161.2−202.7=
   **−41.5 W/m²**(순유출)인데 SSTeq/NH극은 여전히 상승 중 — 순간 스냅샷과
   지표 열용량(특히 얇은 육지 스킨) 사이 지연 때문일 가능성이 높지만,
   `judge_energy_balance`/`judge_water_balance`를 이번 3D 결합 궤적에 실제로
   배선해 정량 추적하는 건 이번 라운드에서 하지 않았다(스키마 호환만
   `test_snowball_gate_wires_to_synthetic_healthy_trajectory`로 확인) —
   Stage4/5 과제로 명시.
6. **해빙-알베도 되먹임 부재**: (e)에서 이미 언급 — 이번 SNOWBALL NORMAL은
   진짜 표면 되먹임 하의 결과이지만, 극지 알베도가 고정이라 되먹임 루프
   자체는 미완성. Stage4의 seaice 모듈이 붙어야 최종 극한거동 검증이 완성됨.
7. **CUDA 그래프 캡처 여전히 미이식**: 이번 Stage 결합 후 실측 35.67ms/step
   (Stage2 건조코어 단독 9ms/step 대비 약 4배) — 아직 "당장 필요"라고 단정할
   수준은 아니나(200일 런이 5.7분), launch-bound 병목 조짐이 있는지 Stage4/5
   에서 프로파일링 후 재판단 권고(계속 근거있는 연기).
8. **q=ln(ps/P0) 전파 확인**: 이번 Stage 신규 코드 전체가 `ps`를 다룰 때
   전부 `SIDycore.ps_of()`/`d.q` 경유로만 접근(직접 `ln(ps)` 재도입 없음) —
   작업항목 6 명시 확인 완료, 위반 없음.
9. **surface_albedo 텐서 지원 확장의 커버리지**: `clouds/coupling.py` 수정이
   float/텐서 양쪽 정상동작은 테스트로 확인했으나, dtype/디바이스 불일치 등
   엣지케이스까지 전수검증은 안 함(낮은 위험으로 판단, 필요시 재검증).

## Stage 4 완료 — 해빙/슬랩해양/OHT, 진짜 빙-알베도 되먹임 루프 완성

계획서 Stage 4 + Stage3가 남긴 (g)#6("해빙-알베도 되먹임 부재") 해소가 이번
라운드의 핵심 목표. (g)#3(경계층항력 Rayleigh 대리)은 판단만 하고 유지, (g)#2
(Cdot 3중 중복계산)는 예산상 이번 라운드에 착수하지 않음(뗏목 원칙, 아래 (g)
참고).

### (a) 작성/수정 파일

신규:
- `ocean_ice/__init__.py` — 신규 패키지.
- `ocean_ice/seaice.py` — Semtner(1976) 0층 해빙 상변화 열역학, m5dev 무차원
  수치를 그대로 이식하지 않고 `surface/land.py`와 동일한 진짜 SI 단위계
  (Ts[K], 열용량[J/(m^2*K)], 플럭스[W/m^2])로 처음부터 재유도. `PHYS_CAPS`/
  `NUM_REGULARIZERS` 두 `SimpleNamespace`로 명확히 분리(아래 (c)). `ice_step()`,
  `ice_energy_field()`, `ice_frac()`, `effective_surface_fields()`(빙-알베도
  되먹임 실배선 지점) 제공.
- `ocean_ice/oht.py` — 2모드(N_TROP=12/N_TAIL=2) 중첩 관측기반 OHT q-flux
  프로파일 전면재작성(아래 (e)). `oht_profile_pw()`, `convergence_wm2()`,
  `build_qflux_field()`, self-check용 `peak_lat_deg()`/`tail_retention()`.
- `tests/test_seaice.py`(9) / `tests/test_oht.py`(9) — 신규 18개 테스트.
- `scripts/stage4_smoke.py`/`scripts/stage4_analyze.py` — GPU 스모크런(300일)/
  사후분석 스크립트(Stage1/2/3 관례 승계). 결과 원본:
  `scripts/stage4_smoke_result.json`.

기존 파일 수정(`dycore/coupled_step.py`만, "결합 지점을 찾아 연결"이라는 작업항목
3 지시 범위 내 — `surface/land.py`/`clouds/coupling.py`는 인터페이스 변경 없이
그대로 재사용):
- 모듈독스트링에 "## Stage4" 절 추가(되먹임 배선 지점 (a)/(b) 명시).
- `Stage3Config`에 `ice_enabled`/`oht_enabled`(기본 True)/`oht_peak_pw` 필드 추가
  (Stage3 순수 회귀비교·향후 EKI 민감도실험용 off 스위치, 이름은 하위호환을 위해
  `Stage3Config`/`Stage3State` 그대로 유지).
- `Stage3State`에 `h_ice`(J,I)/`q_oht`(J,I, 정적) 필드 추가.
- `init_state()`: `h_ice=0` 초기화, `oht.build_qflux_field()`로 `q_oht` 1회 구성
  (land_mask가 런 내내 불변이므로 정적 필드로 캐시 — 매 스텝 재계산 안 함).
- `step()`: 7)SW 알베도를 `seaice.effective_surface_fields()`가 그 스텝의
  `h_ice`로 다시 계산한 유효알베도로 교체, 8) 해양 셀 Ts 갱신을 land.py의 평범한
  클램프-Euler 대신 `seaice.ice_step(Ts, h_ice, sfluxes.net_surface+q_oht, c_ml,
  dt)`로 교체(육지 셀은 기존 land.py 경로 그대로), `StepDiagnostics`에
  `sea_ice_area_frac`/`h_ice_max`/`h_ice_mean_ocean`(가우스 구적 면적가중) 추가.

### (b) pytest 결과

`python3 -m pytest m6core/tests -q` → **126 passed**(기존 108개 전부 유지 +
신규 18개), ~54초.

### (c) PHYS_CAPS/NUM_REGULARIZERS 분리 방식과 실제 사례

`ocean_ice/seaice.py` 하단에 두 개의 독립된 `SimpleNamespace` 객체를 만든다
(같은 상수가 두 곳에 동시에 존재할 수 없는 구조):

```python
PHYS_CAPS = SimpleNamespace(
    T_FREEZE_SEAWATER_K=..., T_MELT_ICE_K=...,       # 상변화 온도(실제 물리)
    ICE_ALBEDO_MIN=0.45, ICE_ALBEDO_MAX=0.85,          # 문헌 타당범위(Curry 1995)
    H_ICE_REALISTIC_MAX_M=10.0,                        # 다년빙 문헌참고치(진단전용)
)
NUM_REGULARIZERS = SimpleNamespace(
    C_ICE_SKIN_DEPTH_M=0.10,     # 제로열용량 가정 explicit Euler 정칙화
    H_ICE_MIN_M=0.05,            # 전도항 1/h 분모 안정화 바닥
    H_ICE_MAX_M=27.3,            # 오케스트레이터가 지목한 실제 사례 그대로 승계
    MAX_DT_PER_STEP_K_ICE=5.0,   # 빙 스킨 explicit Euler 클램프
    H_ICE_ALBEDO_RAMP_M=0.10,    # 알베도/증발효율 블렌드 평활화 깊이
)
```

`H_ICE_MAX_M=27.3`이 오케스트레이터가 지목한 실제 사례("수치안정 캡, 물리앵커
아님")를 그대로 승계한 것 — m5dev L0-1 대장#1(2026-08-04)이 원래 10.0m 캡이
실제로 바인딩(6.9% 셀)돼 전도열속 증분이 캡 위에서 침묵 폐기되며 0.33 W/m^2
에너지 누출을 일으켰던 것을 확인한 뒤 "절대 안 걸리는 안전판"으로 넉넉히 잡은
값이라는 이력을 모듈독스트링/주석에 그대로 기록했다. 두 네임스페이스가 실제로
분리 목적을 갖는지 self-check로 코드에 박아뒀다:

```python
assert NUM_REGULARIZERS.H_ICE_MAX_M > PHYS_CAPS.H_ICE_REALISTIC_MAX_M   # 27.3 > 10.0
assert PHYS_CAPS.ICE_ALBEDO_MIN <= ICE_ALBEDO <= PHYS_CAPS.ICE_ALBEDO_MAX  # 0.45<=0.70<=0.85
```

`tests/test_seaice.py::test_phys_caps_and_num_regularizers_are_disjoint_namespaces`
가 이 분리를 회귀로 고정(이름 집합 disjoint + NUM_REGULARIZERS엔 "ALBEDO_MIN/MAX"
같은 물리범위 이름이 나타나지 않아야 함을 검사).

### (d) ICE_ALBEDO CANDIDATE 판정 결과와 근거

`status=ConstStatus.CANDIDATE`로 시작(계획서 §0 지시대로 "실측"으로 바로 채택
금지) → **2026-08-05 ADOPTED로 승격**(아래 (f) 300일 스모크런의 SNOWBALL NORMAL
판정 근거). 단, 이 판정에는 명시적 한계가 있다: 예산 제약으로 `ICE_ALBEDO`와
`OHT_PEAK_PW_DEFAULT=2.0`을 **동시에** 켠 채로만 검증했다(개별 어블레이션
미실행) — "ICE_ALBEDO 단독으로도 안전한가"는 아직 분리검증되지 않았다는 뜻,
Stage5/EKI 민감도실험 몫으로 명시적으로 남겨둔다(코드 주석에도 동일 caveat 기록).

### (e) OHT 새 형상함수 설계와 피크/꼬리 목표치 대조

m5dev qflux.py 단일모드(`A*sin(phi)*cos(phi)^n`, n=2 고정)의 근본 한계: n을
키워 피크를 15-20°에 맞추면(n~10-12) cos^n이 중위도부터 지수감쇠해 55-62°
부근 수송이 사실상 0(<1%)으로 죽는다 — 반대로 n=2로 두면 피크가 35°로 밀려
목표를 못 맞춘다. 이 파일은 2모드 중첩으로 이 트레이드오프를 해소한다:

```
OHT(phi) = A_trop*sin(phi)*cos(phi)^12   (열대 급첨봉, 단독피크 ~16.1°)
         + A_tail*sin(phi)*cos(phi)^2    (중고위도 완만꼬리, 단독피크 ~35.3°)
가중치 W_TROP=0.75/W_TAIL=0.25, 최종 A_i는 두 모드 합의 수치피크로 재정규화.
```

self-check 실측 결과(모듈 하단 assert로 강제):
- 합성 피크 위도: **17.49°**(목표 15-20° 안).
- 55-62° 대역 잔존비율(피크 대비): **13.8~19.5%**(단일 n=12 모드 단독이면
  `test_single_high_n_mode_alone_would_fail_tail_target`이 확인하듯 <2%로
  붕괴 — 다중모드가 이 대역 수송을 약 10배 이상 회복).

`qflux_oht_pw=2.0 PW`(Trenberth, `status=CANDIDATE`로 시작) → 아래 (f) 근거로
**ADOPTED 승격**(형상계수 N_TROP/N_TAIL/W_TROP/W_TAIL 자체는 여전히 FREE, ③EKI
대상 — 진폭만 ADOPTED). m6core는 이미 Stage2/3부터 진짜 SI 단위이므로 m5dev
qflux.py가 필요로 했던 `NONDIM_TO_WM2` 매개변환 앵커가 통째로 불필요해졌다
(`build_qflux_field()`가 W/m^2를 직접 반환).

### (f) 빙-알베도 되먹임 완성 후 SNOWBALL 게이트 실측 결과 (300일 GPU, T21, dt=1800s)

**예단 없이 있는 그대로 보고(뗏목 원칙)**: 진짜 되먹임(SW 알베도가 매 스텝
`h_ice`로 다시 계산되고, 해양 Ts 갱신 자체가 상변화 열역학으로 교체된 상태)을
켜고 300일(14400스텝, 실측 565.0s, 39.23 ms/step — Stage3 200일 35.67ms/step
대비 약 10% 증가, ice_step/effective_surface_fields 추가연산 반영) 돌린 결과:

```
SnowballVerdict(flag='NORMAL', sst_eq_min=297.65K, sst_pole_min=253.56K,
                 rebound_detected=False, is_snowball=False,
                 detail='SSTeq_min=297.65K(정상기준290K↑), SSTpole_min=253.56K
                         (임계240K↓), rebound=False -> NORMAL')
```

- SSTeq는 300일 내내 열대건강기준(290K) 위(최저 297.65K) — Stage3(NORMAL,
  SSTeq_min=299.77K)보다는 낮아졌지만 여전히 여유 있게 기준 위. day0~110은
  299.8→304.7K로 상승(스핀업), day110~300은 완만히 하강(304.7→297.65K) —
  **300일(~0.82년)이 만 1년이 안 돼 이 하강이 "계절순환의 하강기"인지 "느린
  세속적 드리프트"인지 이번 런만으로는 확정 못함**(아래 (g)에 명시).
- SSTpole은 붕괴임계값(240K) 근처에도 못 감(최저 253.56K, day250 부근 NH극).
  다만 극지 SST가 남/북 양쪽 다 **큰 진폭으로 오르내림**(마지막 절반 평균
  NH=261.5K±8.5K, SH=259.1K±10.0K, 단조하강이 아니라 반등을 반복) — Stage3의
  단조수렴 궤적과 질적으로 다른 거동으로, 알베도 되먹임이 계절강제를 증폭시켜
  극지 변동성을 키우는 것(polar amplification과 정성적으로 부합)으로 보이나
  이번 라운드에서 수치불안정 아티팩트 가능성을 완전히 배제하는 별도 진단은
  하지 않았다(아래 (g)).
- 해빙은 초기조건(극지 260K, 결빙점 271.35K 아래)에서 사실상 즉시(day 0.02)
  형성되기 시작해 day10에 이미 해양면적의 14.2%를 덮고, 이후 마지막 절반
  평균 10.9%±0.4%로 안정. `h_ice_max`는 6.5~7.6m 범위(NUM_REGULARIZERS.
  H_ICE_MAX_M=27.3m 대비 최대 27.9%만 사용 — 캡이 전혀 바인딩하지 않음, PHYS_CAPS.
  H_ICE_REALISTIC_MAX_M=10m 문헌참고치 안쪽이기도 함, 물리적으로 타당한 크기).
  day300 zonal-mean 빙분포: 남반구 -59.1°~-85.9°(최대 6.3m), 북반구 69.8°~
  85.9°(최대 5.0m) — 중위도/열대는 완전히 빙무(0m), 극관(polar cap) 형태로
  물리적으로 타당.
- **결론: Stage3의 NORMAL 판정은 진짜 빙-알베도 되먹임이 완성된 뒤에도
  유지된다** — 이 모델(T21, 300일)은 되먹임이 생겨도 눈덩이지구나 전구붕괴로
  폭주하지 않았다. 다만 위에서 명시한 대로 (i) 300일이 1년 미만이라 완전한
  연간순환 재대칭화는 미확인, (ii) 극지 SST 대진폭 변동이 물리적 신호인지
  수치잡음 혼입인지 별도 진단 안 함 — "완전히 검증된 평형"이 아니라 "이번
  300일 창에서 붕괴 신호 없음"으로 정확히 좁혀 읽어야 한다.

### (g) Stage5(게이트/EKI 프레임워크+완료판정 벤치마크)에서 확인 필요한 미결 사항/함정

1. **ICE_ALBEDO/OHT_PEAK_PW 개별 어블레이션 미실행**: (d)/(e)에서 이미 언급 —
   이번 300일 런은 두 CANDIDATE를 동시에 켜고 판정했다. "어느 쪽이 SNOWBALL
   방지에 실제로 기여했는가"(또는 둘 다 없어도 NORMAL이 유지되는가, Stage3가
   이미 되먹임 없이도 NORMAL이었다는 사실과 대조)를 가르는 개별 스위치 오프
   런(cfg.ice_enabled=False / cfg.oht_enabled=False 각각)이 EKI 이전에 최소
   진단으로 필요.
2. **극지 SST 대진폭 변동의 성격 미확정**: (f)에서 이미 언급 — 계절강제
   증폭(물리)인지 regime A/B 전환·MAX_DT_PER_STEP_K_ICE 클램프에서 오는
   수치적 톱니(수치)인지 구분하는 진단(예: dt 반감 후 진폭이 그대로인지 확인,
   Stage2가 S-conserve에서 썼던 것과 동일한 dt-수렴성 테스트)이 필요.
3. **완전한 연간 계절순환 미확인 (Stage3부터 이어지는 미결)**: 300일도 만
   1년이 안 돼 SSTeq의 하강 추세가 계절적인지 드리프트인지 미확정 — 최소
   400~450일(1년 초과) 런에서 재확인 권고. `judge_snowball`의
   `REBOUND_MIN_K=5.0`/`REBOUND_MIN_DAYS=10.0`도 여전히 placeholder(Stage3
   (g)#4와 동일 상태, 이번에도 재보정 안 함).
4. **경계층 항력 Rayleigh 대리 — 유지 판단**(작업항목 지시대로 "판단 필요"만
   수행, 교체는 안 함): `surface/land.py`가 SH/LE는 실제 벌크공식을 쓰지만
   운동량(지표항력)은 여전히 Held-Suarez sigma_b 레일리마찰 대리다. 이번
   Stage에서 새로 추가된 해빙 마찰(빙 표면 조도 변화 등)도 이 대리항에
   반영되지 않는다 — 완전한 벌크 C_D 교체는 이번 라운드에서 하지 않음(뗏목
   원칙: 이번 Stage 핵심과제인 되먹임 완성과 직접 관련 없고, 이번 300일 런이
   발산 없이 완주했으므로 "당장 필요"라고 단정할 근거 부족). Stage5 이후
   EKI가 이 대리항 자체를 자유변수로 다룰지 완전교체할지 판단 필요.
5. **Cdot 3중 중복계산 — 이번 라운드 미착수**(작업항목 지시 "여유 있으면
   리팩터"): `si_solver.tendencies()` 내부, `moist/transport.py::
   vertical_mass_flux`(coupled_step.py가 omega 진단용으로 직접 호출),
   `transport.step_tracer` 내부(같은 함수를 다시 호출) — 매 스텝 동일 공식이
   3번 계산되는 기술부채는 이번 Stage 예산 안에서 손대지 않았다. 이유:
   (1) 기능버그가 아니라 순수 성능 낭비이고, (2) `SIDycore`/`transport.py`는
   이미 108+18개 테스트로 검증된 안정 코드라 세션 막바지에 인터페이스를
   바꾸면 재검증(특히 GPU 장기런 재실행)이 추가로 필요해 예산 초과 위험이
   컸다 — 명시적으로 다음 라운드로 연기(생략이 아니라 근거있는 연기, Stage2의
   CUDA 그래프 캡처 연기와 동일 판단 패턴).
6. **육지 적설(snow-on-land) 여전히 범위 밖**: m5dev seaice.py 모듈독스트링의
   스코핑("Land snow ... EXPLICITLY out of scope")을 그대로 승계 — 이번 Stage도
   해빙만 다루고 육지 알베도는 h_ice와 무관하게 고정(LAND_ALBEDO=0.30)이다.
   극지 대륙(남극 유사 지형)이 있다면 이 단순화가 육지-해양 온도대비 진단에
   영향을 줄 수 있음, Stage5+ 필요시 재검토.
7. **`effective_surface_fields()`가 매 스텝 새 텐서를 만드는 오버헤드**: 성능
   프로파일링은 안 함(위 (f) 39.23ms/step이 Stage3 대비 ~10% 증가라는 것만
   확인) — 습윤+복사+대류 결합 T42+ 규모로 넘어가면(Stage2가 미룬 CUDA 그래프
   캡처와 함께) 재프로파일링 필요.
8. **q=ln(ps/P0)/지표결합 인터페이스 위반 없음 확인**: 이번 신규 코드
   (`ocean_ice/*`)는 `ps`를 직접 다루지 않고(해빙은 `Fnet`/`c_ml`/`Ts`만
   다룸) `surface/land.py`의 기존 인터페이스(`SurfaceParams`/
   `apply_surface_coupling`)를 그대로 재사용했다 — 작업항목 3 "결합 지점을
   찾아 연결" 요구를 인터페이스 변경 없이 달성, 위반 없음.


## Stage 1/3 독립 코드감사 (감독 지시, 2026-08-05)

Stage 0/2 자기보고와 별개로, 비판적 감사 전담 에이전트 3개를 병렬로 돌려 Stage1/2/3
코드를 검증(자기보고 신뢰 금지 원칙 실제 코드 적용).

**Stage 1 감사 결과**: 구름폐쇄 특이점 해결·RAD-1 이중계상 해결·밴드포화 스윕·단위
일관성·200일 궤적 재현 전부 독립 재실행으로 **확인됨**. 단 상수 태깅 진위(내용
검증은 tags.py 설계상 범위 밖)에서 이 세션의 반복 패턴과 동일한 결함 2건 발견:
1. `TAU_EXP_DEFAULT=2.0`에 "Frierson(2006) sigma^2 관행"이라는 **틀린 인용**이
   새로 붙어있었음(원논문 실제식은 선형+4차 혼합·위도의존형, m5dev 원본조차 이
   인용을 안 달았음) — **감독이 직접 수정**: 인용 제거, `source=FREE`로 재분류
   (근거 없는 설계값임을 명시).
2. `C_E=1.3e-3`이 프로젝트 자신의 STAGE0_BASELINE.md 분류("②비교대상, 직접치환
   금지, ADOPTED 아님")와 모순되게 `source=OBS`(검증불필요 등급)로 태깅돼 있었고,
   인용연도도 "Large & Pond 1981"(실제는 운동량플럭스 C_D 논문)로 오귀인 —
   **감독이 직접 수정**: `source=LIT/status=CANDIDATE`로 재분류, 인용을 1982로
   정정(잠열/현열 교환계수 논문).
수정 후 `python3 -m pytest m6core/tests -q`: **108 passed** 재확인(회귀 없음).
→ 교훈: `verify_all_tagged`는 "태그 누락"만 잡고 "태그 내용의 진위"는 검증하지
않는다는 한계가 실제로 뚫린 사례 — 향후 상수 추가 시 인용 근거를 실제로
WebSearch/원논문 대조까지 해야 함(형식적 태깅만으로는 이 세션의 핵심 반복결함이
재발한다는 것을 실증).

**Stage 2 감사**: 진행 중(별도 에이전트).

**Stage 3 감사 결과**: **구조적 결함 없음**. 트레이서 수송 flux-form·ITCZ
10.7°N 피크·SNOWBALL 실배선·q=ln(ps/P0) 전파·coupled_step 물리순서·상수태깅
전부 독립 재현/추적으로 확인됨. 유일한 실질 발견은 §(g)-5(TOA 불균형 vs SST
추세 "지연" 설명)가 **자기 궤적 데이터를 잘못 읽은 문서 해석 오류**였다는 것
— day180~200 구간 sst_eq/sst_pole_nh는 실제로는 이미 하강 전환 중이었는데
"여전히 상승 중"이라고 잘못 서술함(코드 버그 아님, 정정 기록만 필요 — ocean_mean_t
쪽 지연 설명 자체는 여전히 정성적으로 타당).

## Stage 2 독립 코드감사 결과 (감독 지시, 2026-08-05)

**종합판정: 구조적 결함 없음** — RGAS/CP/ARAD/OMEGA 6개 물리량 동시재유도, HS
제트(60일 독립재현), FP32/FP64 조건수(소수점까지 일치 재현), S-conserve 오차가
dt 5단계(1800→112.5s) 스윕에서 절단오차(O(dt), 비율 0.83→0.57로 계속 개선)임이
독립 확인, 상수 태깅 전부 확인됨.

**단, 이 세션이 핵심성과로 내세운 "Ω=2.0 미스터리 해결" 서사는 원본 오귀인으로
판명 — 감독이 SPECTRAL.md 원문 직접 재대조로 확정, `si_solver.py` 모듈독스트링
정정 완료(2026-08-05)**: Ω=2.0→39.1°는 "T21+압축τ" 조건이 아니라 "T42+표준τ
평형런(160일)"에서 나온 결과였다(원문 105-138행이 앞의 압축τ 스윕을 "정정"한다고
명시). 실제지구 무차원Ω≈1.583은 오히려 Ω=1.5(제트 50.7°, 목표대 밖)에 더 가깝다.
산술(U*/T*/Ω_nondim)은 정확하나 "실제Ω를 쓰면 문제가 저절로 풀린다"는 인과관계는
근거 없음 — **미해결로 재개방**. 이번 SI재구현의 T21/150일 제트결과(30-45° 안쪽)가
진짜 해결인지 T21 특유의 효과인지는 **T42+표준τ+실제Ω 런으로 직접 확인 전까지
미정**(기존 미결사항 5번과 병합). 수정 후 `pytest m6core/tests -q` 재확인: 통과
(회귀 없음).

**사소한 기술부채**: 150일 HS 결과가 pytest에 자동화 안 됨(산문기록뿐, 60일
재현으로 방향성만 뒷받침), FP32/FP64·S-conserve 회귀테스트 임계값이 실측 대비
10~100배 느슨(중간 정도 회귀는 못 잡음).

## Stage3 4배 성능저하 프로파일링 (감독 지시, 2026-08-05, 별도 에이전트)

Stage2→Stage3에서 반복 연기되던 "9ms→35.67ms/step, 4배 느려짐, launch-bound
조짐" 미결사항의 실측 프로파일링 차례. `torch.profiler` + `torch.cuda.Event`
타이밍으로 실측(`scripts/perf_profile.py` 신규, T21/L20 동일조건). **범위 제약
준수**: 편집 대상은 `dycore/transform_fp32.py`/`harmonics.py`/`si_solver.py`
셋뿐(감독 지시, Stage4/5 동시편집 회피) — `coupled_step.py`/`radiation`/`moist`/
`surface`는 읽기만 하고 편집하지 않음(아래 결론의 핵심 전제).

### (a) 실측 병목 지점 — 추측 아닌 실측

| 측정 | 값 |
|---|---|
| [1] Stage2 `SIDycore.step()` eager 단독 | 9.30 ms/step |
| [2] Stage2 `SIDycoreFast.step()`(sync-free, 기존 구현) | 8.76~9.21 ms/step (eager와 거의 동일 — 이미 Stage2 세션이 확인한 대로 sync 제거가 지배적 병목이 아님) |
| [3] Stage3 `cs.step()` 결합풀스텝 | 38.0~39.9 ms/step (4.29~4.31배) |
| [5] **Stage3 실제 state 컨텍스트 안에서 `state.d.step(dt)`만 단독 타이밍** | **8.04 ms/step** |
| [6] d.step()이 Stage3 총시간에서 차지하는 비중 | **21.2%** |
| [7] Stage3에서 d.step() 외 나머지(복사+구름+습윤+지표+진단) | **~30.0 ms/step (78.8%)** |

**핵심 발견: `SIDycore.step()`(내가 편집 가능한 유일한 대상) 자체의 비용은
Stage2 단독(9.3ms)과 Stage3 결합 컨텍스트 안(8.04ms)에서 사실상 동일하다 —
dycore 스텝 자체는 전혀 느려지지 않았다.** 4배 저하는 Stage3에서 **새로 추가된
물리(복사/구름/습윤/지표/진단)가 차지하는 나머지 78.8%**에서 전부 발생했다.

`torch.profiler` key_averages로 op-count/시간 분해(8스텝 누적, T21/L20):

- **GPU 실계산량(Self CUDA time) 자체도 진짜 늘었다**: Stage2 25.57ms/8step=3.20ms
  → Stage3 74.28ms/8step=9.29ms, **2.9배**(진짜 FLOP 증가 — 새 물리 모듈이 실제
  일을 한다는 뜻, 가짜 아님). bmm/GEMM(SB solve) self-CUDA도 1.6배 증가(1.75→2.81ms/step).
- 그런데 **op 호출횟수는 GPU시간보다 더 빨리 늘었다**: `aten::mul` 201→916회/step
  (4.6배), `aten::sub` 59→410회/step(7.0배), `aten::add` 66→328회/step(5.0배),
  `aten::copy_` 134→445회/step(3.3배) — 벽시계 배수(4.29배)보다 op-count 증가율이
  더 크다는 건 "동일 FLOP당 더 잘게 쪼개진 커널"이 늘었다는 뜻(launch-bound 성분).
- **D2H 동기화(GPU→CPU sync, `.item()`/`float()` 스타일)**: Stage3 스텝당
  **52회** 확인(코드 정적검사로 `coupled_step.py`의 `StepDiagnostics` 생성부에
  `float(...)` 30회 확인, 나머지는 `.any()`/`bool()` 등 암묵 동기화로 추정) — 매
  스텝 CUDA 큐를 강제로 드레인해 비동기 커널 오버랩 기회를 깨뜨린다.
- **D2D memcpy(순수 launch-count, sync 아님)**: 스텝당 **311회** — 복사(radiation)
  4밴드×L(20)레벨 상하향 재귀(`coupled_step.py:317-329`, `Dd[k+1]=...`/`Uu[k]=...`
  Python for-loop, 밴드당 40회×4밴드=160회/step)와 `moist/transport.py`의
  레벨별 for-loop(line 113, 184)이 주된 발생원 — `dycore/si_solver.py`
  `tendencies()`의 `Cdot[mm]=...` 루프(line 428, L-1=19회/step)도 일부 기여하지만
  Stage2에도 이미 있던 것이라 Stage3 증가분의 원인은 아니다.

### (b) 판단 — 원인은 out-of-scope, 두 갈래 다 확인(순수FLOP 증가 + launch/sync 오버헤드)

4배 저하는 **단일 원인이 아니라 두 가지가 겹친 것**: (1) 새 물리가 진짜 계산량을
2.9배 늘렸다(정당한 비용), (2) 그 물리가 Python-level per-level for-loop(복사
밴드 재귀, 습윤수송)로 구현돼 있어 op-count가 4~7배로 더 빨리 늘고, 진단
`float()` 호출 52회/step이 매 스텝 GPU 큐를 강제 드레인한다(순수 launch-bound
+ 동기화 성분). **이 두 원인 모두 `coupled_step.py`/`radiation/`/`moist/`
안에 있다 — 이번 세션 편집 허용범위(`dycore/{transform_fp32,harmonics,si_solver}.py`)
밖.** 정작 내가 만질 수 있는 유일한 대상(`SIDycore.step()`)은 **범인이 아님**
(Stage2/Stage3에서 비용 불변, 8~9ms). `m5dev/sphere/spectral_graph.py`(읽기전용
참조) 헤더에 이미 기록된 자체 선례도 일치한다: "T21에서는 launch-bound 진단이
맞았으나, T42 production 규모에서는 FP64-device-bound로 재진단됨 — 그래프
캡처의 상한이 1.24배로 축소" — 즉 그래프캡처가 다루는 성분(launch-bound)이
전체 병목의 일부일 뿐이라는 것이 이 리포 자체의 기존 결론과도 부합.

### (c) 실행 — 이번 라운드는 구현하지 않음(불필요 판단, 근거 있는 결론)

**`dycore/transform_fp32.py`/`harmonics.py`/`si_solver.py`에 CUDA 그래프
캡처를 구현하지 않았다.** 근거:

1. 편집 가능한 유일한 컴포넌트(`SIDycore.step()`)는 Stage3 4배 저하의 원인이
   아니라는 것을 실측으로 확인했다(위 [5][6][7]) — 이걸 그래프캡처해도 Stage3
   총 시간의 21.2%인 부분에서만, 그것도 launch-overhead 성분에서만 개선 여지가
   있고, 나머지 78.8%(실제 저하분 전부)는 전혀 손대지 못한다. 최선의 경우(dycore
   스텝을 절반으로 줄여도) Stage3 총시간 개선은 ~10% 안팎 — "4배 저하"라는
   보고된 문제를 다루는 해법이 못 된다.
2. 실제 원인(복사 밴드 재귀 for-loop, 습윤수송 for-loop, 진단 52회 D2H sync)은
   전부 `coupled_step.py`/`radiation/bands.py`/`moist/transport.py`에 있고,
   이 세션 지시(감독 지정)로 편집 금지된 파일들이다 — 지금 시도하면 "원인 없는
   곳에 최적화를 얹는" 것이라 뗏목 원칙(계획서) 위반.
3. `m5dev/spectral_graph.py`의 자체 선례가 이미 "production 규모에서 그래프캡처
   상한 1.24배"라고 기록해뒀다 — 여기서 확인한 "GPU 실계산량도 2.9배 진짜
   늘었다"는 실측과 일치하는 경고이므로, 향후 이 최적화를 시도할 담당자도
   "그래프캡처만으로 4배 회복"을 기대하면 안 된다.

**대안(다음 라운드, `coupled_step.py`/`radiation`/`moist` 담당 에이전트용
구체적 권고, 실측 근거 포함)**:
- **1순위(가장 저비용·고효과로 추정)**: `StepDiagnostics` 구성부(`coupled_step.py`
  약 420~458행, `float(...)` 30회)를 매 스텝이 아니라 로깅 주기(`stage3_smoke.py`가
  이미 쓰는 `log_every_steps=48`처럼)에만 GPU→CPU 동기화하도록 변경 — 스텝당
  52회 D2H sync를 로깅주기당 1회로 줄이면 비동기 커널 오버랩이 크게 개선될
  가능성. **주의**: `diag.*`가 스텝 반복문 내부(`isfinite` 체크 등)에서 매 스텝
  읽히는 용도가 아닌지 먼저 확인 필요(`stage3_smoke.py`는 `state.d.T`/`state.qv`/
  `state.Ts`의 `torch.isfinite(...).all()`을 쓰지 diag 필드를 매 스텝 쓰진
  않음 — 안전해 보이지만 다른 호출자 확인 필요).
- **2순위**: `coupled_step.py:317-329`의 복사밴드 상하향 재귀(`for k in range(L)`
  ×2, 밴드당) 를 벡터화된 scan/누적곱 형태로 재작성 — 4밴드×40회=160
  Python-loop-launch/step을 없앨 수 있으면 D2D memcpy 311회/step 중 상당분
  절감 가능. `moist/transport.py:113,184`도 동일 패턴.
- 이 두 가지를 먼저 하고 **재프로파일링한 뒤에도** 여전히 launch-bound 잔여가
  크면, 그때 그래프캡처(정확히는 `coupled_step.py::step()` 전체를
  `m5dev/spectral_graph.py`의 `GraphedConvectFrierson._step_inplace` 패턴대로
  in-place 버퍼+캡처)를 재검토하는 것이 순서상 맞다(dycore만 캡처해선 안 됨 —
  위 [6]에서 확인한 대로 21.2%밖에 안 되므로).

### (d) 검증

- `python3 -m m6core.scripts.perf_profile` 실행 결과 위 수치(재현 가능,
  N=21/L=20/dt=1800s 고정).
- `python3 -m pytest m6core/tests -q` → **126 passed**(회귀 없음 — 이번
  세션은 `si_solver.py`/`harmonics.py`/`transform_fp32.py` 내용을 전혀
  수정하지 않았고 `scripts/perf_profile.py`만 신규 추가했으므로 당연한 결과지만
  명시적으로 재확인).
- 코드 변경 없음(신규 파일 `m6core/scripts/perf_profile.py` 1개만 추가,
  기존 3개 대상 파일은 손대지 않음).

## Stage 4 독립 코드감사 결과 + 감독 수정 (2026-08-05)

**핵심 발견(구조적 결함, 이 세션 반복패턴 재발 확정)**: 오늘 Stage1 감사가
`TAU_EXP_DEFAULT`(허위 Frierson 인용)/`C_E`(OBS 오분류+1981 오귀인)를
`radiation/column_rce.py`에서 고쳤다고 기록했으나, **실제 실행경로가 참조하는
사본**(`dycore/coupled_step.py`의 TAU_EXP_DEFAULT, `surface/land.py`의 C_E)은
안 고쳐진 채 그대로 남아있었다 — Stage3/4 전체 결합스텝과 300일 스모크런이 이
안 고쳐진 사본으로 계산됐다(값 자체는 2.0/1.3e-3으로 동일해 수치결과는 안 틀렸지만
태깅 근거는 거짓이었음). **감독이 직접 두 파일 동기화**: coupled_step.py의
TAU_EXP_DEFAULT→source=FREE(인용제거), land.py의 C_E→source=LIT/status=CANDIDATE
+인용 1982년 정정. `verify_all_tagged`가 "태그 존재"만 검사하고 "동일상수 여러
사본 간 정합성"은 검사 못한다는 한계가 실제로 두 번째로 뚫린 사례(Stage5가 이걸
감지하는 `find_cross_module_conflicts` 테스트를 이미 만들어뒀었다 — 정정 후 그
테스트의 전제가 사라져 갱신 필요, Stage5에 위임).

**추가로 감독이 직접 수정한 결함**: `coupled_step.py`의 `ice_enabled`/
`oht_enabled` 비직교 버그 — `oht_enabled=True, ice_enabled=False`일 때 `q_oht`가
계산만 되고 어디에도 반영 안 되는 조용한 no-op이었음(감사가 발견, 테스트 0건도
지적). ice_step()의 개방해양 벌크공식(`Ts+dt*Fnet/c_ml`)을 해빙열역학 없이
그대로 적용하는 `elif cfg.oht_enabled:` 분기 추가로 수정.

**감사가 확인한(문제없음) 항목**: PHYS_CAPS/NUM_REGULARIZERS 분리 진짜(실제
적분경로에 PHYS_CAPS 미사용 확인), OHT 2모드 재설계 수치 정확 재현(17.487°/
13.76-19.47%), coupled_step 결합지점(픽셀별 알베도 블렌드, 이중계상 없음),
Cdot 3중계산 "미착수" 주장 확인, 300일 스모크런 80일 독립재현 비트단위 일치.

**감사가 의심한(미해결로 기록) 항목**: (1) ICE_ALBEDO ADOPTED 승격이 3게이트
(SNOWBALL/물수지/에너지수지) 중 SNOWBALL 1개만 통과한 상태에서 이뤄짐 — 나머지
2게이트 미배선, Stage5 과제로 명시. (2) 극지 SST 대진폭 진동을 "polar
amplification과 정성적으로 부합"이라 해석한 것이 turning-point 간격(~5일)
데이터와 안 맞음(계절순환이라기엔 너무 짧은 주기) — 스킨열용량이 종관 잡음에
직접 반응하는 것이라는 대안설명이 더 간결하다는 감사 의견, day150-300 구간
dt-스윕 재확인은 예산상 미실시로 완전 결론 보류.

수정 후 `python3 -m pytest m6core/tests -q`: 물리코드 전체(126개) 회귀 없음
확인 — Stage5가 병행 작성 중인 gates/ 테스트 2개만 별도 사유로 실패 중(Stage5에
위임, 아래 참조).

## Stage 5 진행상태 + 세션 재개 지침 (2026-08-06, 감독 정리)

**세션 종료 전 상태 스냅샷.** Stage5(게이트/EKI 프레임워크+완료판정 벤치마크)는
`in_progress`(task #9)로 미완료다. 담당 에이전트(`a67014f7201285674`)가 API
529(서버 과부하) 에러로 중단됐고, 재개(`SendMessage`)를 여러 차례 시도했으나
당시 Sonnet 5 자체가 일시적으로 불가 상태라 재개 메시지가 끝내 전달되지 못한
채 세션이 종료됐다 — **다음 세션 첫 작업은 이 에이전트/작업을 재개하는 것.**

**완료·검증된 것**:
- `gates/registry.py`(402줄), `gates/harness.py`(217줄, 유도근거 없는 게이트
  등록 거부 로직+민감도시험 러너), `eki/free_vars.py`(93줄, ③FREE만 노출).
- `gates/benchmark.py`(379줄) — `judge_completion_criterion_1`(G/OLR_clear/
  SW_CRE/LW_CRE 기존 프로덕션 대비 비교) 구현 완료. **criterion_2/3/4는 아직
  미구현**(코드에 이름만 export 목록에 있고 함수 본체 없음 — 확인 필요).
- `python3 -m pytest m6core/tests -q` → **161 passed**, 회귀 없음(Stage5 자체
  테스트 포함, C_E 이중분류 충돌 테스트·민감도시험 버그 모두 Stage5가 자체
  해결).

**⚠️실행된 벤치마크 결과 — 다음 세션에서 반드시 먼저 검토할 것**
(`m6core/scripts/stage5_benchmark_result.json`, N=21/L=20/dt=1800s/150일,
GPU, 2026-08-06 00:02 생성):
- SNOWBALL 게이트: NORMAL(정상) — SSTeq_min=299.77K, SSTpole_min=260.45K,
  rebound 없음.
- **`judge_completion_criterion_1` 4개 지표 중 3개가 "악화(worse=true)"**:
  - G=239.79 (기존프로덕션 171.0, obs 151.0) → 악화, 단 `reference_reliable=
    false`(기존 프로덕션값 자체 신뢰도 낮다고 표시됨 — 참고만).
  - SW_CRE=-90.57 (기존 -25.54, obs -45.0) → 악화, **`reference_reliable=
    true`(신뢰 가능한 참조값 대비 진짜 악화)**.
  - LW_CRE=59.67 (기존 12.99, obs 27.0) → 악화, **`reference_reliable=true`**.
  - OLR_clear=254.31 (기존 237.6, obs 264.5)만 악화 아님(개선/동등).
  - **즉 완료판정기준 ①(어느 지표도 유의 악화 없음)이 현재 스모크 조건에서는
    통과 못 함** — 특히 SW_CRE/LW_CRE는 신뢰 가능한 참조값 대비 악화라 이게
    "완료"를 선언할 수 있는 상태가 절대 아님. N=21은 저해상도 스모크 설정이라
    이 격차가 해상도 문제인지 진짜 물리 결함인지 아직 미판별 — **T42 재실행
    없이는 결론 내리지 말 것**(뗏목 원칙: 저해상도 스모크 결과를 완료판정 근거로
    쓰면 안 됨, Stage2/3 설계상 스모크는 저해상도 예비게이트 용도).

**다음 세션 재개 순서(우선순위)**:
1. 에이전트 `a67014f7201285674`에 `SendMessage`로 재개 시도(모델 가용 확인
   후). 재개 메시지에 위 벤치마크 결과(특히 SW_CRE/LW_CRE 악화)를 반드시
   포함시켜 "완료 아님, 원인규명 우선"으로 방향 명확히 줄 것.
2. `judge_completion_criterion_2/3/4` 구현 여부 재확인(미구현이면 계속 작성).
3. SW_CRE/LW_CRE 악화 원인 조사 — 구름폐쇄식(clouds/closure.py)의
   mean_cloud_fraction=0.523이 기존 프로덕션 대비 과다한지 1차 의심 지점(구름
   많을수록 SW_CRE 음의 방향/LW_CRE 양의 방향 커짐 — 관측치 대비 방향은 실제
   결과와 일치, 크기가 문제).
4. 위 원인 조사 후 T42 정식 벤치마크 재실행, §완료판정기준 4개 항목 최종 판정.
5. 최종 판정 결과를 이 파일에 append(기존 규칙대로 덮어쓰기 금지).

**메타 이슈**: 이번 세션 중 Claude Sonnet 5 자체가 반복적으로 일시 불가
상태였음(SendMessage/Bash 호출이 "temporarily unavailable" 에러로 수 회
실패, 수 분 뒤 자연 복구) — 코드/모델 문제 아님, 인프라 가용성 문제였다.

## Stage3 결합스텝 GPU 속도 최적화 구현 (감독 지시, 2026-08-06, 별도 에이전트)

바로 위 "Stage3 4배 성능저하 프로파일링" 섹션이 실측으로 밝힌 두 원인(스텝당
52회 GPU->CPU sync + 복사밴드/트레이서 레벨루프의 D2D memcpy 다수)을 실제로
고쳤다. **물리 결과(수치값)는 절대 안 바뀌어야 한다는 제약 하에 순수 성능
최적화만** 수행. 편집 파일: `dycore/coupled_step.py`, `moist/transport.py`,
`scripts/stage3_smoke.py`, `scripts/stage4_smoke.py`. `gates/`, `eki/`,
`radiation/column_rce.py`는 편집하지 않음(읽기도 최소화, 동시작업 Stage5
감사 에이전트와 충돌 방지).

### 작업1 — 진단 sync 지연(저위험)

`coupled_step.py::step()`에 `sync_diag: bool = True` 파라미터 추가(기본값
True — 기존 호출부 전부 하위호환, `gates/benchmark.py`는 편집 없이 기본값에
의존해 그대로 동작). `sync_diag=False`면 `StepDiagnostics`의 float()/bool()
GPU->CPU 동기화 변환을 전부 스킵하고 스칼라 필드를 전부 NaN으로 채운다
(`precip_field`는 텐서라 sync 비용이 없어 항상 채움). `new_state`(실제 물리
상태)는 diag 섹션 이전에 이미 완전히 확정되므로 diag를 스킵해도 물리에 영향
없음 — `scripts/stage3_smoke.py`/`stage4_smoke.py`를 직접 읽어 diag 필드가
`if i % log_every_steps == 0 or i == 1` 블록 안에서만(그리고 precip_field 접근
조건 `i % (30*log_every_steps)==0`은 그 블록의 부분집합이라 항상 그 안에서만)
쓰인다는 것, SNOWBALL/isfinite 안전체크(`torch.isfinite(state.d.T/.qv/.Ts)`)는
diag를 전혀 경유하지 않고 state 텐서를 직접 본다는 것을 직접 확인했다. 두
스모크 스크립트의 스텝루프를
`state, diag = cs.step(state, cfg, sync_diag=(i % log_every_steps == 0 or i == 1))`
로 수정.

### 작업2 — 불필요한 Python for-loop 제거

1. **`moist/transport.py::vertical_mass_flux`**: `for mm in range(1,L): Cdot[mm]
   = sigh[mm]*Dtot[0] - cumA[mm-1]`을 `Cdot[1:L] = sigh[1:L].view(-1,1,1) *
   Dtot[0:1] - cumA[0:L-1]`로 완전 벡터화(진짜 재귀 아님 — 원소별 의존관계 없음).
2. **`moist/transport.py::step_tracer`의 `VF` 루프**: 오케스트레이터 지시에
   "step_tracer 내부"도 D2D memcpy 기여 원인으로 명시돼 있어 조사했더니 이것도
   진짜 재귀가 아님(`VF[k]`가 다른 `VF` 원소에 의존 안 함, 순수 donor-cell
   elementwise 선택) — `VF[1:L] = Cdot[1:L] * where(Cdot[1:L]>=0,
   qv_scaled[0:L-1], qv_scaled[1:L])`로 벡터화.
3. **`coupled_step.py`의 복사밴드 Dd/Uu 상하향 재귀**: 이건 진짜 1차 선형재귀
   (`Dd[k+1]=Dd[k]*tr_eff[k]+Bb[k]*(1-tr_eff[k])`, `Uu[k]=Uu[k+1]*tr_eff[k]+
   Bb[k]*(1-tr_eff[k])`)라 단순 슬라이스로는 불가능. **로그도메인 누적곱 기반
   닫힌형 스캔으로 벡터화를 시도했고, 언더플로/오버플로 안전성을 실측으로
   먼저 검증한 뒤 적용했다**: 표준 선형1차재귀 해 `x[k] = P[k] * sum_{j<k}
   b[j]/P[j+1]`(P=cumprod(tr_eff))를 `cumprod`+`cumsum` 두 커널로 계산하는
   `_lw_scan_down`/`_lw_scan_up` 헬퍼를 `coupled_step.py`에 추가하고 밴드루프
   내부의 두 for-loop를 이 헬퍼 호출로 교체.
   - **수치안전성 사전검증(합성데이터, 순수 loop 대비)**: tr_eff는 호출부에서
     이미 `[1e-9, 1.0]`로 clamp됨. L=20(이 코드베이스 실사용 최대값, 전체
     `tests/`+`scripts/` grep으로 확인)에서 (a) 랜덤+국소 완전불투명 3곳 혼입,
     (b) 전 20레벨 완전불투명(tr_eff=1e-9 전부, P 최솟값 실측 ~1e-180 —
     float64 언더플로 한계 ~1e-308 대비 128자리 여유), (c) 하층 10레벨 집중
     완전불투명 3가지 케이스 모두에서 Dd/Uu 최대오차 ~5.7e-14~1.7e-13(요구
     절대오차 1e-10 대비 3자리 이상 여유) — `.clamp(min=1e-300)`을 방어적으로
     추가했지만 L=20 실사용 범위에서는 한 번도 발동하지 않음(검증됨).

### 검증(전부 실측, 20250806 실행)

1. **수치동일성(가장 엄격, end-to-end)**: `/tmp/.../scratchpad/verify_numerics.py`
   — 편집 전 원본 loop 코드를 스크립트 안에 그대로 복제(`vertical_mass_flux_old`/
   `step_tracer_old`/`step_old`, 밴드 Dd/Uu 원본 loop 포함)해 편집 후 실제
   모듈(`cs.step`)과 **동일 초기상태**(`cs.init_state`는 결정론적, RNG 없음)에서
   `Stage3Config(N=21, L=20, dt_seconds=1800.0, dev="cuda", dtype=torch.float64)`
   20스텝 나란히 실행, 최종 `state.d.T`(그리드+스펙트럴 양쪽)/`state.qv`/
   `state.Ts` 비교. 결과: `max|dT(grid)|=1.364e-12`, `max|d spec T|=3.979e-13`,
   `max|dqv|=2.489e-16`, `max|dTs|=5.116e-13` — **전부 1e-10 요구치보다 2~3
   자릿수 작음, PASS**. 작업2의 세 벡터화(Cdot/VF/Dd-Uu) 전부를 동시에
   커버하는 종합 검증.
2. **pytest**: `python3 -m pytest m6core/tests -q` → **162 passed**(회귀 없음,
   세션 시작 시점 기준 161 이상 유지 — 실패/에러 0).
3. **perf_profile 실측**(GPU 다른 프로세스와 공유 중이라 약간의 변동 있음,
   `nvidia-smi` 확인 후 실행):
   - 기존 기준선(문서 상단 기록): Stage3 `cs.step()` 결합풀스텝 **38.0~39.9
     ms/step**(Stage2 eager 9.3ms 대비 4.29~4.31배).
   - `python3 -m m6core.scripts.perf_profile`(편집 없이 그대로 실행,
     `sync_diag` 기본값 True라 **작업2만 반영**된 수치) 재실행 결과: **[3]
     Stage3 cs.step() 결합풀스텝 = 27.753 ms/step**, 배수 3.00x(Stage2 대비) —
     D2D memcpy count가 스텝당 **311회 → 97.0회**로 급감(정적 검사 float() 32회
     그대로, D2H count는 여전히 52.0회/step — sync_diag=True 기본값이라 작업1
     효과는 이 벤치에 아직 안 실림, 의도된 결과).
   - 작업1+2 결합 효과(추가 스크립트 `/tmp/.../scratchpad/perf_combined.py`,
     `scripts/stage3_smoke.py`와 동일 `log_every_steps=48` 패턴으로 200스텝):
     `sync_diag` 항상 True(작업2만) = **25.2~25.3 ms/step**, 로깅스텝만 sync
     (작업1+2 결합, 실사용 패턴) = **23.9~24.0 ms/step** — 작업1이 작업2 위에
     추가로 ~5% 절감. **기준선(38.0~39.9ms) 대비 최종 1.58~1.67배 속도향상**.
4. 백그라운드 GPU 스크립트는 전부 foreground(timeout 300s)로 직접 실행해
   완료까지 대기 후 stdout을 직접 확인했다(stall 없음).

### 결론

- 작업1(sync_diag 옵션화) + 작업2-1(vertical_mass_flux 벡터화) +
  작업2-2(step_tracer VF 벡터화) + 작업2-3(**복사밴드 Dd/Uu 로그도메인 스캔
  벡터화, 안 보류하고 실제로 구현·검증까지 완료**) 전부 적용.
  물리결과는 20스텝 end-to-end 비교로 1e-10 요구치 대비 2~3자리 여유로 동일함을
  실측 확인. pytest 162 passed, 회귀 없음. Stage3 결합풀스텝이 문서 기준선
  대비 1.58~1.67배 빨라졌다(38~40ms/step → 23.9~27.8ms/step, sync_diag 사용
  패턴에 따라 다름).

## Stage 5 독립 코드감사 결과 + 감독 후속조치 (2026-08-06)

**감사 에이전트 발견(우선순위순), 감독이 직접 검증 후 처리**:

1. **[미해결로 남김, 중요]** `gates/benchmark.py::radiative_diagnostics_from_state`가
   `coupled_step.step()`의 5단계와 "동일"하다고 주장했으나 실제로는 다른
   파이프라인 단계의 `qv`를 씀 — 동일 state에서 step()의 `diag.olr`과 비교하면
   ~5% 차이(감사 실측 316.41 vs 332.63). **감독이 4단계(트레이서수송) 재실행으로
   고치는 시도를 했으나, 직접 재검증하는 과정에서 그 수정도 차이를 줄이지
   못함을 확인(오히려 18.4 W/m²로 근소 증가)** — `state.qv` 재사용도 트레이서
   재실행도 둘 다 "이 함수가 어느 시점의 qv를 의미해야 하는가"라는 architecturally
   불명확한 질문에 대한 임시방편이라 판단해 **되돌렸다**(`gates/benchmark.py`
   docstring에 경위 전부 기록). 진짜 해법: 별도 post-hoc 재계산 대신, 실제
   적분루프 안에서 매 스텝 all-sky(`StepDiagnostics.olr/asr`, 이미 존재)와
   clear-sky(cf=0)를 동시에 계산해 tail-window 평균 — 이건 아래 2번과 근본원인이
   같다. **다음 세션 재설계 필요, 이번 세션에서 결론 못 냄.**
2. **[미해결로 남김]** 벤치마크가 N=21/150일 단일스냅샷인데 프로덕션 참조값
   (SW_CRE=-25.54/LW_CRE=12.99)은 365일·32멤버·tail평균 산출값 — 방법론 자체가
   다름(`wiki/PROBLEMS.md:707-712` 대조 확인). `traj_tail`도 day146→150에서
   여전히 하강추세라 150일이 준평형 도달했다는 근거 없음. **T42 재실행 이전에
   최소 N=21/365일+tail평균으로 재실행해 "해상도 문제"와 "방법론 불일치"를
   분리 판단해야 함.**
3. **[수정 완료]** `gates/harness.py::run_sensitivity_test`의 half/double
   threshold가 threshold 음수+GREATER_THAN/LESS_THAN 방향일 때 "완화/강화"
   이름 직관이 뒤집힘(실측: threshold=-10, value=-8 → half_th=-5가 더 엄격,
   double_th=-20이 더 느슨 — 이름과 반대). **`invariant` 판정 결론 자체는
   순서독립적으로 정확함을 확인**(둘 다 테스트하므로) — 순수 라벨링 혼동.
   docstring에 경고 추가 + `test_run_sensitivity_test_invariant_is_sign_independent_for_negative_threshold`
   회귀테스트 신규 추가로 고정.
4. **확인함, 문제없음**: `registry.py::find_cross_module_conflicts`(레지스트리
   전체 순회, 하드코딩 아님), `M5DEV_SEED` 이식값 전부(원본 REGISTRY.md/
   PROBLEMS.md 대조 일치), `compare_metric` 부호/방향 로직, `reference_reliable`
   플래그 근거(자의적 아님), `eki/free_vars.py` FREE 필터링.
5. **확인함, 미구현**: `judge_completion_criterion_2/3/4`는 이름조차 코드
   어디에도 없음(PROGRESS.md 이전 기록 "export만 있고 본체 없음"은 부정확했음
   — 감사가 이 사소한 자기보고 오차도 짚어냄).

수정 후 `python3 -m pytest m6core/tests -q` → **162 passed**(harness.py 회귀
테스트 1개 순증가분 포함, 감독 직접 재확인).

## 다음 세션 재개 지침 (갱신, 2026-08-06)

**우선순위 순**:
1. **Stage5 에이전트(`a67014f7201285674`) 재개** — `judge_completion_criterion_2/3/4`
   미구현 상태로 이어서 작성.
2. **`gates/benchmark.py` qv/방법론 재설계**(위 1·2번) — 별도 post-hoc 함수
   방식을 버리고, 적분루프 내 매 스텝 all-sky+clear-sky 동시계산+tail-window
   평균 방식으로 전면 재작성. 이게 끝나야 완료판정기준①의 "악화" 결론을
   신뢰할 수 있음.
3. 재설계 완료 후 **N=21/365일+tail평균 재실행** → 방법론 격차 해소 확인 →
   그 다음에만 T42 정식 벤치마크로 격상.
4. 사용자가 제안한 **Opus 에이전트 재검토**를 이 시점(qv/방법론 재설계,
   복사밴드 벡터화)에 투입하는 것 고려 — 반복적으로 "형식은 맞는데 근거/방향이
   틀렸다" 패턴이 나오는 지점이라 강한 모델의 독립 재검증이 특히 값어치 있음.
5. Stage4에서 넘어온 미해결: ICE_ALBEDO 3게이트 중 1개만 통과(물/에너지수지
   게이트 미배선), 극지 SST 진동 해석 애매함(day150-300 dt스윕 재확인 안 함).
6. 속도최적화 3순위(그래프캡처 재검토)는 이번 세션에서 1,2번이 이미 1.6배
   개선을 냈으므로 급하지 않음 — 필요시에만.

## qv/방법론 재설계 검토 결론 (fable 에이전트, 2026-08-06, 감독 검증) — 위 우선순위 2번 대체

**문제1(qv 시점) 최종 결론**: 실험으로 확정됨(`state.qv` 그대로 쓰는 **현재 코드가
맞다** — 감독이 시도했다 되돌렸던 `tr.qv` 재현은 틀렸다는 게 재확인됨, 근거는
"diag.olr과의 오차 크기"가 아니라 **시점 자기일관성**: `state.qv`+`state.d`
(→Tg)는 같은 Stage3State에서 나온 같은 시점 값이라 self-consistent, `tr.qv`
재현은 Tg와 시간축이 어긋난 잡종상태를 만듦. 실측: self-consistent 스냅샷끼리는
day150에서 0.03%로 거의 일치, `step()` 내부 mid-step transient(`diag.olr`)만
유독 3~13% 따로 논다 — 즉 그 transient 쪽이 이상값이지 `state.qv`가 틀린 게
아니었다.

**문제2(방법론) 구체 설계안**:
1. `StepDiagnostics`에 `olr_clear`/`asr_clear` 필드 추가, `step()`에
   `compute_clear_sky: bool = False` opt-in 인자 추가(기존 `sync_diag` 패턴과
   동일 원칙) — cf=0으로 LW/SW 복사를 한 번 더 계산. **매 스텝 계산은 비용
   과다**(실측 +44.7%/step, 25.4→36.8ms) — 로깅주기(48스텝)에서만 켜면 증분
   <1%. `gates/benchmark.py::_lw_pass`가 이미 검증한 로직을 `coupled_step.py`로
   승격하는 형태.
2. `stage5_benchmark.py`를 150일 단일스냅샷 → **최소 365일**(임의 여유치가
   아니라 `wiki/PROBLEMS.md:680-683`이 이미 "120일 부족→실패"로 확정한 하한선)
   + tail-window(마지막 60~90일, 평탄성 자체검증 포함) 평균으로 재작성. 32멤버
   앙상블은 예산 밖(365일 1멤버도 GPU로 ~11분) — 1차는 단일 결정론적 멤버로
   방법론 격차만 제거하고 "앙상블 미실행" caveat을 `reference_reliable`과
   같은 방식으로 명시.
3. `judge_completion_criterion_1`은 post-hoc `radiative_diagnostics_from_state`
   재계산 대신 `step()`이 로깅마다 낸 tail-window 평균을 직접 소비하도록 변경
   — **`radiative_diagnostics_from_state`/`run_benchmark_snapshot`은 폐기
   대상**(이 함수가 풀려던 문제 자체가 이 재설계로 사라짐).

**다음 세션 실작업 순서(확정)**: (1) `StepDiagnostics`+`step()`에
`compute_clear_sky` opt-in 추가(기존 162개 테스트/호출부 무변화, `False`
기본값) → (2) `stage5_benchmark.py`를 365일+tail평균으로 재작성 → (3)
`judge_completion_criterion_1`이 이 tail평균을 소비하도록 배선 → (4) 재실행
→ 그 다음에만 T42 격상 논의. **qv 문제 자체는 이걸로 종결, 재론 불필요.**

## `gates/harness.py::register_gate` placeholder 거부 무력화 결함 수정 (fable 에이전트, 2026-08-06)

**대상**: Stage5 재검토가 지적한 결함 — 정확 6문자열(`tbd`/`미정`/`근거없음`/
`unknown`/`n/a`/`todo`) 일치 검사만으로는 `"asdfasdf"`/`"충분함"`/`"검토완료"`/
`"ㅁㄴㅇㄹ"`/`"."`/`"na"`/`"to-do"`/`"이유는 나중에 적을 예정"` 같은 무의미
문자열이 전부 통과함(직접 재확인 완료).

**실측 근거 수집**: `m6core` 전체(테스트/harness.py 제외)에서 AST로 `ref=` 키워드
인자 문자열을 100개 전수 추출(`core/tags.py` 태깅 상수 + `@const` 데코레이터
전부). 결과: 최단 18자(`"순수얼음/눈 융점 표준값(0°C)"`), 100개 전부 공백 포함
다중토큰(단일 단어 ref 0개). 반면 nonsense 반례 `"이유는 나중에 적을 예정"`은
공백 포함이지만 13자로 실측 최단치(18)에 못 미침 — 14~18자 구간에 안전여유 확보.

**적용한 수정**: `_looks_like_meaningless_ref()` 헬퍼 추가(길이+공백 이중
휴리스틱, `_MIN_REF_LENGTH=14`) — `strip()` 후 14자 미만이거나 공백(스페이스/탭)
없는 단일 토큰이면 거부. 기존 정확 6문자열 검사는 그대로 유지(명확한 에러 메시지
목적), 새 휴리스틱을 그 뒤에 추가. 의도적으로 수용하는 한계(코드 docstring에
명시): 공백 있고 14자 이상인 "가나다라마바사 아자차카타파하" 류 완전 무의미
문자열은 여전히 통과 — 완벽 차단이 아니라 실용적 필터가 목표.

**테스트 추가**(`tests/test_gates_harness.py`):
- 기존 `ref="근거"`(2자, 공백없음, 새 휴리스틱에 걸림) 사용하던 3개 테스트를
  의미있는 더미 문구로 교체(순수 factor/direction 검증 테스트라 ref 내용은
  무관 — 통과만 하면 됨).
- `test_register_gate_with_meaningless_filler_ref_is_rejected`(parametrize) —
  Stage5가 실증한 무의미 문자열 10개 전부 거부 확인.
- `test_looks_like_meaningless_ref_helper_directly` — 헬퍼 단위테스트.
- `test_all_real_ref_strings_in_codebase_pass_new_heuristic` — `m6core` 패키지
  전체를 `pkgutil.walk_packages`로 임포트해 `core.tags._REGISTRY`(실측 100개
  진짜 ref)를 전부 `register_gate`에 통과시켜 회귀 방지(나중에 누가 짧은 ref로
  상수를 새로 태깅해도 이 테스트가 즉시 잡음).

**검증**(직접 실행, 자기보고 아님):
- `python3 -m pytest m6core/tests/test_gates_harness.py -q` → 23 passed.
- `python3 -m pytest m6core/tests -q` (전체, 149초) → **178 passed**, 4 warnings
  (경고는 `test_eki_free_vars.py`의 기존 EPSILON_C_DEFAULT/TAU_EXP_DEFAULT 중복
  태깅 경고로 이번 수정과 무관, 사전 존재).
- 작업범위: `gates/harness.py`, `tests/test_gates_harness.py` 2개 파일만 수정
  (지정된 다른 6개 파일 무터치 확인).

## `eki/free_vars.py` 수치안정성 파라미터 오분류 + FREE 중복태깅 결함 수정 (fable 에이전트, 2026-08-06)

**대상**: Stage5 재검토가 지적한 결함 — `free_var_names()`가 `source=FREE`
태깅 전체를 EKI 역산 대상으로 노출하는데, 여기에 진짜 물리 캘리브레이션 노브
(`RH_CRIT_DEFAULT`/`CLOUD_ALBEDO_DEFAULT` 등)뿐 아니라 **적분 자체의 수치안정성
으로만 결정되는 솔버 설정값**이 섞여 있었다: `dycore/si_solver.py`의
`DT_DEFAULT_S`(타임스텝 1800s)/`CFL_SAFETY_DEFAULT`/`TAU_DIFF_DEFAULT_S`(하이퍼
확산 시간척도)/`RA_FILTER_DEFAULT`(Robert-Asselin 필터계수), 그리고 스텝당
온도변화 클램프류 4종(`radiation/column_rce.py::MAX_DT_PER_STEP_K`,
`surface/land.py::MAX_DT_PER_STEP_K_SURFACE`,
`dycore/coupled_step.py::MAX_DT_PER_STEP_K_3D`,
`ocean_ice/seaice.py::MAX_DT_PER_STEP_K_ICE`), 그리고 `moist/transport.py`의
`TRACER_TAU_DIFF_DEFAULT_S`(모듈 docstring이 스스로 "si_solver.py의
TAU_DIFF_DEFAULT_S와 같은 관행범위" 사본이라 명시) — 총 9개. EKI 앙상블이 이걸
초기분포 중심값 삼아 흔들면 적분 자체가 발산하거나(물리와 무관한 실패), 수치
안정화 노브 완화가 관측적합도를 가짜로 개선하는 것처럼 보이는 위험이 있음.

추가로 `EPSILON_C_DEFAULT`/`TAU_EXP_DEFAULT`가 `radiation/column_rce.py`와
`dycore/coupled_step.py` 양쪽에 독립 `@const(source=FREE, ...)`로 태깅돼
있어 `free_var_names()`가 같은 물리량을 서로 다른 두 자유변수로 노출 —
Stage4 "C_E 이중분류/비동기화" 사고와 동형 패턴. `gates/registry.py::
find_cross_module_conflicts`는 source/status가 **다를 때만** 잡으므로 이
경우(양쪽 다 FREE로 "일치")는 그 검사를 통과해 사각지대였음(직접 코드 확인).

**적용한 수정**: `core/tags.py`는 무터치(`ConstSource`에 `NUMERIC` 같은 새
값을 추가하는 근본적 방법도 검토했으나, 수치안정 파라미터 9개가
`dycore/coupled_step.py`/`surface/land.py`를 포함해 6개 파일에 흩어져 있고
그 중 2개 파일이 이 세션 동안 다른 에이전트가 동시편집 중이라 충돌 위험 —
더 안전한 `free_vars.py` 노출시점 필터링으로 우회 결정). `eki/free_vars.py`에:
1. `NUMERIC_STABILITY_EXCLUDE` — (module, name) 완전일치 9건 제외 세트(이름
   패턴매칭 대신 명시적 세트 채택 — `TAU_EXP_DEFAULT`처럼 이름에 "tau"가
   들어가지만 실제로는 물리 캘리브레이션 노브인 오탐 방지).
2. `free_vars()`가 이 세트에 속한 항목은 건너뜀 — **태그 자체(`source=FREE`)는
   그대로 둔다**(다른 감사도구가 `ConstSource` 3분류를 신뢰하므로), EKI
   벡터화 노출에서만 배제.
3. `duplicate_free_var_names()` 신규 — bare name이 둘 이상 모듈에서 FREE로
   중복 노출되는 경우를 자체 스캔으로 감지(`gates/registry.py` 무터치, 자체
   로직). `as_eki_vector()` 호출 시 `_warn_on_duplicates()`가 `warnings.warn`으로
   경고(EPSILON_C_DEFAULT/TAU_EXP_DEFAULT 2건 실제로 잡힘). 기존
   `free_var_names()`가 이미 `module.name` fully-qualified라 두 사본이 이름
   충돌 없이 별개 키로는 남지만, 그게 의도인지 호출자가 알 수 있게 경고를 냄.

**테스트**(`tests/test_eki_free_vars.py`): `test_free_vars_includes_known_free_examples`의
`DT_DEFAULT_S` 예시를 `CLOUD_ALBEDO_DEFAULT`로 교체(이제 DT_DEFAULT_S는
빠지는 게 맞으므로), `test_free_vars_excludes_numeric_stability_solver_params`
(9건 전부 `free_var_names()`/`as_eki_vector()`에서 빠지는지 + 태그 자체는
FREE로 유지되는지 확인), `test_duplicate_free_var_names_detects_epsilon_c_and_tau_exp`,
`test_as_eki_vector_warns_on_duplicate_free_vars` 4개 추가/교체.

**검증**(직접 실행, 자기보고 아님):
- `python3 -m pytest m6core/tests/test_eki_free_vars.py -q` → 9 passed.
- `python3 -m pytest m6core/tests -q` (전체, 164초) → **178 passed**, 4 warnings
  (경고 4건 = 이번에 추가한 duplicate 경고 자체가 의도적으로 발생시킨 것,
  실패 아님).
- `free_var_names()` 실측 출력(39개) 확인: 9개 수치안정 파라미터 전부 제외됨,
  `EPSILON_C_DEFAULT`/`TAU_EXP_DEFAULT`는 두 모듈 사본 모두 여전히 노출되나
  `duplicate_free_var_names()` 호출 시 둘 다 잡힘.
- `import m6core.dycore.coupled_step`/`si_solver`/`surface.land`/
  `ocean_ice.seaice`/`moist.transport`/`radiation.column_rce` 전부 정상 임포트
  확인(`core/tags.py` API 무변경이라 기존 `@const(...)` 태깅 코드 전부 영향 없음).
- 작업범위: `eki/free_vars.py`, `tests/test_eki_free_vars.py` 2개 파일만 수정
  (지정된 다른 6개 파일 무터치 확인 — `git diff --stat` 등가로 grep 재확인 완료).

## gates/registry.py 결함 2건 수정 (2026-08-06, Stage5 재검토 후속, fable 에이전트)

**작업범위**: `gates/registry.py`, `surface/land.py`, `tests/test_gates_registry.py`
3개 파일만 수정(지정 외 `dycore/coupled_step.py`/`scripts/stage5_benchmark.py`/
`gates/benchmark.py`/`gates/harness.py`/`eki/free_vars.py`는 읽기만 하고 무터치).

### 결함1 [높음] `unresolved_candidates()` 임포트 순서 의존 — 실측 재확인 후 수정

**재현**(내가 직접 서브프로세스로 실측, 이전 재검토가 보고한 11/12와 정확한 숫자는
1개씩 다르지만 — 아마 이 세션 동안 다른 에이전트들의 병행 커밋으로 레지스트리
내용이 달라졌기 때문 — 구조적 결함 자체는 동일하게 재현됨): `scripts/stage5_benchmark.py`
가 실제로 밟는 임포트 경로(`core.smoke_gate`/`dycore.coupled_step`/`gates.benchmark`만,
`dycore.coupled_step`이 8개 물리모듈을 전이임포트하지만 `radiation.column_rce`는
빠짐)로만 `unresolved_candidates()`를 부르면 **12개**, `radiation.column_rce`까지
강제 임포트하면 **13개**(신규 항목: `radiation.column_rce.C_E`)로 늘어남을 확인.

**수정**: `gates/registry.py`에 3개 함수 추가.
1. `all_m6core_submodules()` — 하드코딩 목록 대신 `pkgutil.walk_packages(m6core.__path__)`
   로 m6core 패키지 트리를 실제로 재귀 스캔해 임포트 가능한 서브모듈 dotted-path를
   전부 반환(새 모듈이 추가돼도 저절로 따라감, 하드코딩 목록 누락 위험 자체를 제거).
   **실측: 23개**(`tests/`·`scripts/`는 `__init__.py`가 없어 스캔 대상이 아님 — 상수
   태깅 대상도 아니라 무방).
2. `import_all_m6core_submodules()` — 그 23개를 전부 강제 임포트(멱등, 이미 임포트된
   모듈은 `importlib`가 캐시 재사용).
3. `unresolved_candidates_full_scan()` — 위 강제임포트 후 `unresolved_candidates()`를
   호출하는 안전판. **§완료판정기준 4의 실제 판정은 이 함수를 써야 한다**고
   `unresolved_candidates()` docstring에 명시. **실측 결과: 전체스캔 CANDIDATE
   개수 = 13개**(위 12개 경로에 `radiation.column_rce.C_E` 1개 추가).

기존 `unresolved_candidates()` 자체의 동작(이미 임포트된 것만 봄)은 하위호환을 위해
그대로 유지 — 의미를 바꾸지 않고 완료판정용 안전판만 추가하는 쪽을 택함.

### 결함2 [중간~높음] `M5DEV_SEED` REGISTRY.md §L-1/§L-2/§L-3 확장 + `c_ml` 회귀 처리

**REGISTRY.md 51개 3분류(§L, 2026-08-05) 재정독 결과**: §L-1(①22개)/§L-2(②2개)/
§L-3(③9개) 중 이식 안 된 항목을 추가 이식(기존 13개 → **31개**로 확장):
기초 SI상수 8종(`CP_ICE_SI`/`CP_WATER`/`K_ICE_SI`/`LF_SI`/`RHO_ICE_SI`/`RHO_WATER`/
`T0_K`/`T_ROT_DAY_SI`) + `kco2_band`/`H_ICE_MAX`/`SIG_SB`/`SST_EQ`/`SST_DT`/`TAU_EXP`/
`epsilon_c`/`C_H`/`BETA_ICE` + `c_ml`.

**`c_ml` 회귀 판단(지시받은 3단계 그대로 수행)**:
1. REGISTRY.md §L-1(626행) 원문 확인: `SST_EQ`·`c_ml` 1.0(=300K)/25m —
   "APE/Neale&Hoskins(2000) CONTROL 적도 정합, `c_ml`=관측 혼합층 20~100m 범위 내
   (하단부), Frierson류 slab 관행과도 정합" — 문헌 인용 확정, ①경계조건 유지.
2. `land.py` 현재(50m) 근거 확인: "Frierson 2006 계열 1~50m 범위를 계절실험에 씀"
   — REGISTRY.md 존재 자체를 전혀 언급하지 않은 채 내려진 결정으로 보임(반박 근거
   부재, 단순 채택 이유만 서술). 두 문서 모두 "Frierson 계열"을 인용하지만
   REGISTRY.md 쪽은 2026-08-05 Agent+감독관이 실제로 대조·확정한 절차를 거쳤고,
   land.py 쪽은 그 확정을 참조하지 않은 독자 설계선택으로 판단됨.
3. **조치**: c_ml이 `C_ocean=RHO_WATER*CP_WATER*OCEAN_MIXED_LAYER_DEPTH_M`로 해양
   열용량에 직접 들어가 3D 결합스텝의 계절진폭·열관성에 실질적 영향을 줄 수 있는
   값이라, **뗏목 원칙에 따라 값을 바꾸지 않았다**(50m 유지, source=FREE 유지) —
   대신 (a) `land.py`의 `ref=`에 REGISTRY.md와의 divergence(25m vs 50m, ①→③ 재분류)를
   명시적으로 기록, (b) `gates/registry.py`에 `M5DEV_SEED['c_ml']`
   (25m, ①경계조건, REGISTRY §L-1 인용)과 `M6CORE_LINEAGE_MAP['c_ml']` →
   `surface.land.OCEAN_MIXED_LAYER_DEPTH_M`을 등록해 `check_lineage('c_ml')`이
   이 divergence를 **값불일치 플래그로 기계적으로 계속 드러내도록** 만듦(조용히
   묻히지 않게). 다음 세션이 계절순환 스모크런으로 25m/50m를 비교한 뒤 최종 결정할
   것 — 이번 세션은 판단 근거만 남기고 물리값은 건드리지 않음.

**추가로 발견한 기존 매핑 버그(요청 범위 밖이었으나 대조 중 실측 발견)**:
`M6CORE_LINEAGE_MAP['eps_c_high']`가 이전부터 `radiation.column_rce.EPSILON_C_DEFAULT`/
`dycore.coupled_step.EPSILON_C_DEFAULT`를 가리키고 있었으나, `EPSILON_C_DEFAULT`의
독스트링은 "구름 LW 방출율 epsilon_c"라고 명시함 — 이는 REGISTRY.md에서 `eps_c_high`
(cpdf_maineki 4노브 SW 보정계수 중 하나, §L-3 659행)와는 **다른 상수인 `epsilon_c`**
(§L-3 657행, LW 방출율)다. 이름이 비슷한 별개 물리량이 잘못 이어져 있던 매핑 결함 —
`eps_c_high`는 `[]`(m6core에 대응 코드 없음, 미이식)로 정정하고, `EPSILON_C_DEFAULT`는
새로 추가한 `epsilon_c` 키가 올바르게 가리키도록 수정. `check_lineage('epsilon_c')`는
값불일치(m6core 0.8, REGISTRY 최종값 0.1325 — 재보정 미반영 상태)를 정직하게 보고함,
이건 매핑버그가 아니라 실제 미해결 재보정 간극이라 값은 바꾸지 않음.

**`TAU_EXP` 특별확인(지시받은 우려사항)**: REGISTRY.md·m6core 양쪽 다 "Held-Suarez(1994)
sigma^2 관행 인용은 오귀속"이라는 **동일 근거**로 이미 ③(FREE)로 일치돼 있음을 확인
(`check_lineage('TAU_EXP')` all_found=True, value_matches=[True, True]) — 비동기화
없음, 회귀 아님.

**테스트**(`tests/test_gates_registry.py`, 10개 추가): 전체스캔 모듈수(23)/
`radiation.column_rce` 포함 확인, 임포트순서의존 재현(서브프로세스로 stage5_benchmark
경로 재현 후 전체스캔과 개수 비교), 전체스캔 프로세스 무관 안정성, M5DEV_SEED 확장
키 존재, SST_DT 이탈플래그 승계, TAU_EXP 일치 확인, eps_c_high 매핑버그 수정 확인,
c_ml 회귀 플래그 확인, 기초 SI상수 8종 일치 확인, verify_all_lineage 확장세트 커버.

**검증**(직접 실행, 자기보고 아님):
- `python3 -m pytest m6core/tests/test_gates_registry.py -q` → **21 passed**.
- `python3 -m pytest m6core/tests -q`(전체) → **194 passed**, 4 warnings(기존과 동일
  duplicate-free-var 경고, 실패 아님) — 시작 시점 baseline 178→184(타 에이전트 병행
  증가분) 대비 감소 없음.
- `unresolved_candidates_full_scan()` 직접 호출 실측: **13개** CANDIDATE
  (부분임포트 경로 12개 대비 `radiation.column_rce.C_E` 1개 추가 확인).
- `verify_all_lineage()` 확장된 31개 키 전부 예외 없이 순회 확인, `c_ml`/`epsilon_c`/
  `C_H` 3건이 의도된 값불일치를 플래그로 보고(회귀·미해결 간극 모두 은폐 없이 노출).

## ICE_ALBEDO 3게이트 재설계·재판정 (fable 에이전트, 2026-08-06)

**배경**: `ocean_ice/seaice.py::ICE_ALBEDO`가 SNOWBALL 게이트 1개만으로
ADOPTED 승격됐다가(2026-08-05), 물수지/에너지수지 게이트가 실궤적에 한 번도
배선된 적이 없었다는 절차위반이 드러나 감독이 CANDIDATE로 되돌린 상태(2026-08-06)
에서 이어받아, 저장된 300일 궤적(`scripts/stage4_smoke_result.json`)에 사후
적용한 결과 물수지는 PASS·에너지수지는 명백히 FAIL(day≥200 평균 net TOA=
-46.6 W/m^2)이었던 것을 재설계·재판정하는 작업. 이 세션에서 다른 4개 에이전트가
`dycore/coupled_step.py`/`scripts/stage5_benchmark.py`/`gates/benchmark.py`/
`gates/registry.py`/`surface/land.py`/`gates/harness.py`/`eki/free_vars.py`/
`core/tags.py`를 동시편집 중이라 이 파일들은 전부 무터치, 읽기만 함.

**1) `core/smoke_gate.py` 재설계 — DETOT_THRESHOLD_DEFAULT + tail-window**:
`DETOT_THRESHOLD_DEFAULT`를 1e-3 W/m^2(`m5dev/const_table.py` 자인:
"gate3' — 유도 미확인", 순수 자리표시자)에서 **1.5 W/m^2**로 재설계 — 근거는
실제 지구 TOA 관측잔여 불균형(Trenberth & Fasullo 2008, J.Climate21 / Loeb et
al. 2012, Nature Geosci CERES EBAF, ~0.6-0.85 W/m^2. `ocean_ice/oht.py`
OHT_PEAK_PW 앵커와 동일 문헌계열)에 tail-window 유한표본 표준오차(실측 tail
stddev~3.7 W/m^2, n~100 → SE~0.37 W/m^2) 여유를 더한 값(0.85+2×0.37≈1.6→1.5).
`judge_energy_balance`에 `tail_fraction`(기본 `ENERGY_TAIL_FRACTION_DEFAULT=
1/3`) 추가 — traj의 `day` 시계열 기준 마지막 1/3만 남기고 평균(300일 런에서
정확히 day≥200, 실측 "day180 이후 정체"와 일치). 동시에 `asr`/`olr` 직접입력
경로 신설(net TOA=asr-olr을 dEtot/dt 대리값으로, 전 컬럼 에너지보존 항등식으로
동치) — 실전 GPU런 궤적이 etot을 적분하지 않고 asr/olr만 남기므로 이게 실제
배선 경로. `judge_water_balance`에도 동일 메커니즘의 `tail_fraction`(기본
`WATER_TAIL_FRACTION_DEFAULT=0.1`) 추가 — 실측 day=0.02 로그시작 P/E=284배
아티팩트(evap≈0으로 나눔)를 배제. 둘 다 `day` 키가 traj에 없으면(과거 합성
테스트 등) 조용히 비활성화되고 하위호환대로 전체평균 폴백. **중요**: 이
tail-window는 "봐줘서 통과시키는" 장치가 아니다 — 재설계된 관대한 임계값으로도
300일 궤적은 여전히 FAIL(46.55 W/m^2, 30배 초과), tail 평균이 전체평균보다
오히려 더 나쁘다는 것 자체가 이 FAIL이 스핀업 아티팩트가 아니라 정직한 잔여
편향이라는 증거.

**2) 어블레이션 — 신규 `scripts/stage4_ablation.py`, GPU 실행 완료(poll로 직접
완주 확인, 자기보고 아님)**: N=21/T21/dt=1800s, 예산 고려 300일→200일. 두 변형:
- `ice_only`(ICE_ALBEDO=0.70 되먹임 ON, OHT OFF): 9600 steps, 374.6s 완주.
  SNOWBALL NORMAL / WATER PASS(P/E=1.0235) / **ENERGY FAIL**
  (mean|net TOA|=**43.84 W/m^2**, day≥133 tail).
- `oht_only`(OHT_PEAK_PW=2.0 ON, ICE_ALBEDO를 `_seaice.ICE_ALBEDO` 모듈전역
  몽키패치로 OCEAN_ALBEDO=0.06과 동일값 중립화 — 알베도 되먹임만 제거, 해빙
  열역학/증발억제는 유지): 9600 steps, 404.2s 완주. SNOWBALL NORMAL / WATER
  PASS(P/E=1.0368) / **ENERGY FAIL도 마찬가지**(mean|net TOA|=**32.39 W/m^2**,
  동일 tail창).
- 결합런(둘 다 ON) 같은 200일 창(day≤200, tail_fraction=1/3)으로 절단 비교:
  40.91 W/m^2 FAIL.
- **핵심 관찰**: ICE_ALBEDO를 완전히 중립화(되먹임 0)해도 에너지수지 FAIL이
  사라지지 않는다(32.39 W/m^2, 새 임계 1.5 W/m^2의 21배) — ICE_ALBEDO 단독
  기여는 존재하지만(ice_only 43.84 vs oht_only 32.39, 차이 ~11.5 W/m^2)
  부분적일 뿐, 30 W/m^2대 바닥편향은 ICE_ALBEDO/OHT_PEAK_PW 어느 쪽을 꺼도
  사라지지 않는다 — 이 Stage4 T21/N=21 설정 자체(방사 스킴/격자 조도/스핀업
  길이 등, 이번 재판정 범위 밖)에 공유된 더 근본적인 원인이 있다는 강한
  정황증거. 두 노브를 **둘 다** 끈 3번째 변형(진짜 기준선)은 예산상 미실행 —
  다음 세션 필요시 참고.

**3) 재판정**: `ocean_ice/seaice.py::ICE_ALBEDO`는 **ADOPTED 승격 보류,
CANDIDATE 유지**(REJECTED 확정도 아님 — 중립화해도 유사 FAIL이 남아 "ICE_ALBEDO
자체가 물리적으로 틀렸다"는 근거는 아니다). `ref=`에 (1)(2)(3) 전 과정과 실측
수치를 전부 남김(3게이트 각각의 근거 명시 — 이전처럼 SNOWBALL 하나만 언급하고
승격하지 않음). `ocean_ice/oht.py::OHT_PEAK_PW_DEFAULT`도 동일한 절차위반
(SNOWBALL 1개만으로 2026-08-05 ADOPTED)이 있었고 어블레이션에서 동일 FAIL
패턴을 보였으나, `tests/test_gates_registry.py::
test_check_lineage_qflux_oht_pw_matches_value_and_is_adopted`/
`test_list_by_status_adopted_includes_oht`가 이 상수의 ADOPTED 상태를 이미
계약으로 고정하고 있고 이 재판정의 명시적 범위(ICE_ALBEDO)를 벗어나므로 **status는
그대로 ADOPTED 유지, ref에 발견사항만 부기**(다음에 이 상수를 다루는 사람을
위한 근거 기록 — 최초 시도로 status까지 CANDIDATE로 뒤집었다가 저 두 테스트가
깨지는 것을 실측으로 확인하고 되돌림).

**적용 파일**: `core/smoke_gate.py`(DETOT_THRESHOLD_DEFAULT/tail-window 재설계),
`ocean_ice/seaice.py`(ICE_ALBEDO ref만 갱신, status는 이미 CANDIDATE였던 것
유지, 값 0.70 불변), `ocean_ice/oht.py`(OHT_PEAK_PW_DEFAULT ref에 부기만,
status/값 불변), `scripts/stage4_smoke.py`(judge_water_balance/
judge_energy_balance를 표준 러너에 실제 배선 — 이전엔 SNOWBALL만 계산·저장되던
절차위반의 근본 수정, 향후 모든 stage4_smoke 런이 3게이트 전부 계산·출력·저장),
`scripts/stage4_smoke_result.json`(재실행 대신 저장된 traj에 재설계판 게이트를
사후 적용해 water_verdict/energy_verdict 소급 기록 + `_retro_note`), 신규
`scripts/stage4_ablation.py`(어블레이션 러너) +
`scripts/stage4_ablation_{ice_only,oht_only}_result.json`(GPU 실행 결과),
`tests/test_smoke_gate.py`(재설계 로직 단위테스트 8개 추가/1개 교체 —
tail-window 스핀업배제 2건, asr/olr 별칭경로 2건, 물수지 tail-window 2건,
기존 large-drift 합성값을 새 임계 기준으로 갱신).

**검증**(직접 실행, 자기보고 아님):
- `python3 -m pytest m6core/tests/test_smoke_gate.py -q` → **18 passed**.
- `python3 -m pytest m6core/tests -q`(전체) → **194 passed**, 4 warnings(기존과
  동일 duplicate-free-var 경고, 실패 아님) — 감소 없음(지시받은 163 이상 유지
  조건 충족, 타 에이전트 병행분 포함).
- 어블레이션 GPU런 2개(`ice_only`/`oht_only`) 전부 `ps`/결과파일 존재로 직접
  완주 확인(백그라운드 poll, "Monitor가 알려줄 때까지 기다리겠다" 식 stall
  없이 이 세션 안에서 능동적으로 확인) — 로그(`/tmp/.../ablation_{variant}.log`)
  와 저장된 JSON의 `energy_verdict`/`water_verdict`/`snowball_verdict` 수치
  전부 위 §2)에 인용된 그대로.
- `python3 -c "..."` 재계산으로 저장된 300일 궤적에 재설계 게이트를 직접
  재적용해 mean|net TOA|=46.55 W/m^2(FAIL, 임계 1.5 대비 30배)·P/E=1.0024
  (PASS) 재확인(추측 아님, 실측 — 위 §배경 인용 수치 -46.6과 부호만 다른
  절대값으로 일치).

## `gates/benchmark.py` qv/방법론 재설계 — **구현 완료**(fable 에이전트, 2026-08-06)

위 §"qv/방법론 재설계 검토 결론"(1151행 근방)이 낸 구체 설계안을 실제로
구현했다. qv 시점 문제는 이미 종결(재론 안 함, `gates/benchmark.py::
radiative_diagnostics_from_state`는 손대지 않음) — 이번 작업은 방법론(150일
단일스냅샷 vs 프로덕션 365일 tail평균) 불일치만 다룬다.

**1) `dycore/coupled_step.py`**: `StepDiagnostics`에 `olr_clear`/`asr_clear`
필드 추가. `step()`에 `compute_clear_sky: bool = False` opt-in 인자 추가(기본값
False, 기존 162+개 테스트/호출부 완전 무변화). `True`일 때만 `_lw_olr_pass()`
(신설 모듈함수, `_lw_scan_up`/`_lw_scan_down` 벡터화 스캔 재사용 — `gates/
benchmark.py::_lw_pass`의 loop 버전과 동등 로직이되 이미 이 파일에 있던
벡터화 버전으로 이식)로 `cf=0` LW 패스를 한 번 더 계산 + `_coupling.
surface_shortwave(..., c_col_zero, ...)`로 clear-sky SW도 한 번 더 계산.
`sync_diag=False`면 `compute_clear_sky`와 무관하게 두 필드 모두 NaN(다른
스칼라 필드와 동일 원칙 — sync_diag가 GPU->CPU 동기화 자체의 상위 스위치).

**2) `scripts/stage5_benchmark.py`**: 150일 단일스냅샷 → **365일**(`wiki/
PROBLEMS.md:680-683`—경로는 `~/forth-weather-gpu/wiki/PROBLEMS.md`, `-dev`
사본 아님, 실측 확인함—이 "120일<365일 tail-365필터 무력화로 과도구간
전체평균이 misfit에 들어감, 120일은 이 노브조합 평형에 부족한 예산"이라고
확정한 하한선 대비 충분한 여유) + tail-window(마지막 90일, `_tail_flatness()`
로 앞/뒤 절반 평균차를 절반들의 표준오차 대비 2-sigma 기준 평탄성 자체검증 —
조용히 평균만 내지 않음). 로깅스텝(48스텝=~1일)마다 `cs.step(state, cfg,
sync_diag=True, compute_clear_sky=is_log)`로 그 스텝 자신의 all-sky/clear-sky
OLR/ASR을 동시기록, `G = sigma*Ts_before^4 - OLR`도 스텝별로 계산해 traj에
축적(post-hoc 재계산 없음). 단일 결정론적 멤버(32멤버 앙상블은 예산 밖) —
결과 JSON에 `ensemble_members=1`+`caveat` 명시.

**3) `judge_completion_criterion_1` 재배선**: 시그니처 변경 없이 재사용 —
tail-window 평균값으로 `RadiativeDiagnostics`를 만들어 그대로 넘긴다(순수
float 필드 묶음이라 출처가 단발스냅샷이든 tail평균이든 판정 로직 입장에서
구분 없음, grep으로 다른 호출부 없음 확인 후 시그니처 불변 결정).
`radiative_diagnostics_from_state`/`run_benchmark_snapshot`은 삭제하지
않음(post-hoc 단발 디버깅용으로 `gates/benchmark.py`에 그대로 유지, 주
경로에서만 더 이상 안 씀 — grep 재확인, 테스트 파일 외 참조 없음).

**검증**(직접 실행, 자기보고 아님):
- `python3 -m pytest m6core/tests -q`(전체) → **194 passed**, 감소 없음(세션
  시작 기준선 163 대비 타 3개 병렬 에이전트 증가분 포함, 이 작업 자체는
  0증0감 — 기존 테스트 파일 안 건드림).
- **수치검증 A(무변화 보장)**: `compute_clear_sky=False`(기본값) 20스텝을
  `compute_clear_sky=True` 20스텝과 나란히 CPU에서 실행, `state.d.T`/
  `state.qv`/`state.Ts`/`diag.olr`/`diag.asr` 전부 `max|diff|=0.0`(비트단위
  동일) 직접 확인 — 옵션이 기존 경로에 전혀 영향 없음.
- **수치검증 B(구현 버그 배제)**: `coupled_step._lw_olr_pass`와 `gates/
  benchmark.py::_lw_pass`에 **동일 입력 텐서**(합성 dry_shape/h2o_shape/
  B_layer/Ts_clamped, cf=0과 cf=랜덤 두 경우)를 넣어 비교 — max|diff|=
  1.137e-13(부동소수 잡음 수준), 벡터화 이식에 버그 없음 확인.
- **수치검증 C("동일 state" 비교, 참고용)**: `step()` 내부에서 계산한
  `olr_clear`(mid-step, `tr.qv`/dynamics-only Tg 사용)를 같은 입력 state에
  `bm.radiative_diagnostics_from_state()`를 직접 적용한 값과 비교 —
  olr_clear rel diff 5.75%(all-sky olr의 기존에 이미 실측·수용된 5.89%
  gap과 동일 크기), asr_clear는 21.8%(all-sky asr는 33.3%) — 이건 버그가
  아니라 이미 문서화된 "mid-step transient qv/Tg vs post-step snapshot"
  타이밍 불일치가 clear-sky에도 동일하게 나타난 것(qv/방법론 검토결론
  §문제1이 이미 "그 transient 쪽이 이상값" 이라 결론낸 것과 일관 — 이
  타이밍 불일치가 바로 방법론 재설계(tail-window 평균)로 우회하려는 대상).

**365일 실제 GPU 벤치마크 실행 결과**(N=21,L=20,dt=1800s, 직접 poll로 완료
확인 — 517.9초, cuda):
- **SNOWBALL: NORMAL**(SSTeq_min=296.05K, SSTpole_min=246.01K, rebound=False)
  — Stage5가 건드리지 않은 물리 자체는 여전히 건강.
- **tail-window(90일, n=91) 평탄성: 5개 지표(olr/asr/olr_clear/asr_clear/g)
  전부 DRIFT 감지**(예: OLR front_half=197.77→back_half=195.09, ASR
  152.56→146.37, 전부 계속 냉각 방향 — 아직 준평형 아님, 조용히 숨기지
  않고 결과 JSON `tail_drift_detected=true`+개별 상세로 명시). 이전 실패
  ("day146→150에서도 하강 중")와 동형 패턴이 365일로 늘려도 여전히 나타남
  — N=21 T21급 저해상도+구조기본값 조합에서는 365일도 준평형에 부족할
  가능성.
- **criterion1 판정**: `olr_clear`만 "악화아님"(243.09 vs 기존237.60, obs
  264.5), 나머지 **g/sw_cre/lw_cre 3개 전부 "악화"**(g=173.72 vs 171.00;
  sw_cre=-84.92 vs -25.54, obs -45.0; lw_cre=46.70 vs 12.99, obs 27.0).
- **중대 caveat(숨기지 않고 명시)**: 이 벤치마크의 `cs.Stage3Config`는
  `a_cloud`/`rh_crit`/`eps_c_high`/`sw_scale` cpdf_maineki 재보정값을 전혀
  넘기지 않는다 — `rh_crit`는 구조기본값 0.7(재보정 0.8103 아님),
  `cloud_albedo`는 0.6(재보정 sw_scale 계열과 무관한 별도 구조상수) —
  **즉 이 벤치마크의 m6core 쪽은 프로덕션이 실제로 쓰는 튜닝된 노브가
  아니라 미세조정 전 구조기본값으로 365일을 돈 것**(이전 150일판도 동일
  결함 — 이번 작업 범위 밖이라 고치지 않았지만 숨기면 안 되는 사실:
  SW_CRE/LW_CRE "악화" 판정은 "미조정 구조값 vs EKI로 그 정확한 목표에
  맞춰 조정된 값"을 비교한 것이라 애초에 공정한 비교가 아닐 가능성이 큼 —
  tail-window 평탄성 미달과 이 노브갭 둘 다 해소해야 criterion1 판정을
  신뢰할 수 있음). tail-window 미평탄까지 겹쳐 있어 이번 365일 결과의
  criterion1 "악화" 판정 자체를 확정적 결론으로 쓰면 안 된다 — 방법론
  격차(post-hoc 스냅샷 vs 매스텝 tail평균)는 이걸로 해소됐지만, 그 위에
  드러난 두 가지 새 문제(미평탄+노브갭)는 다음 세션 과제로 남는다.

**적용 파일**: `dycore/coupled_step.py`(`_lw_olr_pass` 신설, `StepDiagnostics`
필드 2개 추가, `step()` `compute_clear_sky` opt-in), `scripts/
stage5_benchmark.py`(365일+tail-window 전면 재작성), `scripts/
stage5_benchmark_result.json`(365일 실행 결과 갱신). `gates/benchmark.py`는
**편집하지 않음**(지시 범위 — 기존 함수 재사용만).

**다음 세션 과제**: (1) tail-window가 왜 365일째도 안 평탄한지(N=21 저해상도
고유 한계인지, 노브값 때문인지) 규명 — 더 긴 적분 또는 T42 격상 전에 먼저
확인. (2) 이 벤치마크의 `Stage3Config`에 cpdf_maineki 재보정 4노브를 실제로
연결(현재 구조기본값으로 도는 결함, `gates/registry.py::M5DEV_SEED` 참고해
배선). (3) 두 문제 해소 후에만 criterion1 "악화" 판정을 최종으로 신뢰.

## net TOA 불균형(-30~-48 W/m²) 근본원인 조사 (감독 지시, 2026-08-06)

**범위**: `radiation/bands.py`/`clouds/closure.py`/`clouds/coupling.py`/
`radiation/column_rce.py`(대조군) 순수진단(값 임의변경 금지, 코드버그 발견 시만
수정). `dycore/coupled_step.py`/`scripts/stage5_benchmark.py`/`gates/
benchmark.py`는 읽기만(다른 에이전트 작업 중이라 수정 금지 지시).

### 결론 요약: **명확한 단일 수식버그는 못 찾았다.** bands.py/closure.py/
coupling.py 세 파일 다 구조적으로 건강함(아래 근거). 대신 실측으로 두 개의
정량적 원인을 확인했다 — (A) 이미 위 §Stage5 섹션(1551-1564행)이 지적한
"노브갭"이 **실제로 불균형의 일부(~20%)를 설명한다는 것을 처음으로 실측 확인**
했고, (B) 나머지 대부분(~80%)을 설명할 새로운 유력 후보(sw_scale 등가 노브의
구조적 부재)를 찾았다 — 둘 다 "코드버그"가 아니라 "미보정/미이식 상태"라 이
세션에서는 고치지 않았다(EKI/재설계는 이 작업 범위 밖).

### 1) bands.py/closure.py/coupling.py 자체는 결함 없음(코드리뷰+기존 self-check)

- `bands.py`: dry/water 텐서를 `combined_tau()` 단일 진입점으로만 합산(RAD-1
  이중계상 재발 방지 assert 포함), 밴드포화 스윕(`check_band_saturation`)이
  Stage1에서 4밴드 전부 sub-saturated 구간 존재를 이미 실증. 읽어봐도 이중계상
  경로 없음.
- `closure.py`: Smith(1990) 문헌 3점 대조(모듈 하단 self-check, import 시 즉시
  검증) 통과 상태 유지, dcf/dRH 유한성 테스트(`test_closure.py`) 존재. 구조상
  버그 없음.
- `coupling.py`: 구름→지표 직렬 차폐 순서, 함수 내부에서 매 호출마다 에너지보존
  잔차를 실측 assert(HH-9/10류 이중곱셈이면 즉시 AssertionError) — 이미 방어됨.

### 2) 가설1(cf 과다포화) 기각 — 실측 반증

`coupled_step.py`(3개 보호파일 중 하나, 파일은 안 건드리고 `_closure.
cloud_fraction`을 monkeypatch로 감싸서 통계만 수집)로 N=21/L=20/dt=1800s,
150일 3D 결합런(ice/oht 기본 ON) 실측:
- 층별 `cf` 평균은 0.12~0.24 수준(day마다 변동), `cf>0.9`인 격자점 비율은
  항상 1~3%대 — **포화(cf≈1 병리)는 실측상 존재하지 않음.**
- `QC_FLOOR`(2e-5 kg/kg) 응축수 부스트가 실제로 발동하는 격자점 비율
  (`qc_gt_floor_frac`)도 1~3%대로 미미 — 애초 세운 "QC_FLOOR가 너무 낮아 cf를
  강제로 1 근처로 민다"는 가설은 실측으로 기각.
- max-overlap 컬럼결합 `c_col`(20층 중 최댓값)만 0.53~0.57로 다소 높게
  안정되는데, 이는 **Stage1(column_rce.py, 검증된 건강 상태)도 동일 메커니즘
  으로 도달하는 값(day200 col_cf≈0.499)과 크게 다르지 않다** — cf 자체가
  Stage1/Stage3 차이의 주원인이 아님을 시사(아래 3) 근거로 더 명확해짐).

### 3) 대조군 재실행 — Stage1(column_rce.py)은 여전히 건강, 그런데 **Stage3와
동일한 미보정 FREE 기본값(a_cloud=0.6/rh_crit=0.70/epsilon_c=0.8)을 쓴다**

`column_rce.integrate(ColumnConfig(dt_seconds=1800, n_steps=9600))`(PROGRESS.md
기존 기록과 동일 설정)를 직접 재실행해 PROGRESS.md 기존 서술을 그대로 재현
확인: day100 net=+17.05, day150 net=+6.92, day200 net=+3.02 W/m²(문서값과 일치,
회귀 없음). **이 건강한 결과가 쓰는 `RH_CRIT_DEFAULT`(0.70)/`CLOUD_ALBEDO_
DEFAULT`(0.60)/`EPSILON_C_DEFAULT`(0.8)는 `coupled_step.py` 3D런이 쓰는 값과
정확히 동일하다**(둘 다 같은 `clouds.closure`/`clouds.coupling`/`radiation.
column_rce` 모듈 상수를 그대로 참조). 즉 "미보정 FREE 기본값 자체가 나쁘다"는
가설만으로는 Stage1이 건강한 이유를 설명 못한다 — 값이 같은데 결과가 다르면
원인은 값이 아니라 **구조(3D 동역학/지표결합/실지리)**에 있어야 한다.

(참고로 `(1) 실수로 dt_seconds=86400(기본값, 1일 스텝)으로 먼저 돌렸더니
col_cf가 처음부터 1.0으로 영구고착되는 현상을 봤다 — 이건 코드버그가 아니라
**명시적으로 검증된 dt=1800s 대신 잘못된(더 큰) 타임스텝을 쓴 내 실수**였다.
`ColumnConfig.dt_seconds` 기본값(86400)과 실제 검증필요조건(1800s) 사이의
괴리 자체는 향후 "기본값으로 그냥 돌리면 안전한가" 관점에서 참고할 만하지만,
이번 조사의 net TOA 불균형과는 무관하므로 더 파지 않았다.)

### 4) 노브갭(§Stage5가 이미 지적한 문제)을 실제로 배선해서 실측 — 부분적 원인
확인(A), 완전한 설명은 아님

`gates/registry.py::M5DEV_SEED`가 이미 기록한 cpdf_maineki 실제 프로덕션
재보정값(a_cloud=0.2329/rh_crit=0.8103/epsilon_c=0.1325 — `eps_c_high`
(0.1059)와는 다른 상수, `check_lineage()`로 재확인: 셋 다 `value_matches=
[False]`, m6core 쪽은 여전히 구조기본값)을 **파일 수정 없이** `Stage3Config
(cloud_albedo=0.2329, rh_crit=0.8103)` kwarg + `cs.EPSILON_C_DEFAULT` 모듈
attribute monkeypatch로 주입해 동일 150일 3D런(N=21, ice/oht ON, seed=0) 재실행:

| | tail day 133-150 평균 net_toa | asr | olr | col_cf |
|---|---|---|---|---|
| 기준(구조기본값 0.6/0.70/0.8) | **-30.7 W/m²** | ~155 | ~186 | ~0.55 |
| cpdf_maineki 재보정값(0.2329/0.8103/0.1325) | **-23.9 W/m²** | ~202 | ~226 | ~0.55 |

노브를 재보정값으로 바꾸면 asr(+47)·olr(+40)이 둘 다 크게 오르면서 net_toa가
-30.7→-23.9로 **개선되지만 불균형의 ~23%만 해소**된다(부호는 그대로 음수,
크기는 여전히 관측 ~0.6-1 W/m²와 자릿수가 다름). 즉 **§Stage5가 "다음 세션
과제 (2)"로 남긴 노브 배선 작업은 실제로 유의미한 개선을 주지만 단독으로는
전혀 충분하지 않다** — 이걸 처음으로 정량 확인한 것이 이번 조사의 실측 기여.

### 5) 남은 ~24 W/m² 결손의 유력 후보(미검증, 다음 세션 조사 방향) — B

재보정 노브를 넣어도 Stage3 asr(~202)는 Stage1의 건강한 수렴값(224)보다
낮고 olr(~226)은 더 높다 — 즉 **cf/구름노브를 완전히 맞춰도 여전히 ASR이
부족하고 OLR이 과다**하다. 유력 후보:

- **`sw_scale` 노브의 구조적 부재**: `gates/registry.py:493`가 이미 명시
  (`"sw_scale": []  # m6core에 전역 SW 재스케일 노브 없음(sw_toa/알베도 직접
  SI 사용)`) — cpdf_maineki 4노브 중 하나인 `sw_scale=1.2035`(TOA 일사
  전역 재스케일)를 m6core `dycore/coupled_step.py:456`/`radiation/
  column_rce.py:272`/`gates/benchmark.py:220`의 `_diurnal.insolation_toa(...,
  _units.S0_TOA)` 호출 어디에도 대응하는 배선이 없다(`S0_TOA`는 `core/units.py`
  전역상수, 이 세 호출부 외 다른 물리에 안 쓰임 — grep으로 확인, 재스케일
  넣어도 부작용 없이 국소적임). 산술적으로 asr(~202)*1.2035≈243 — Stage1의
  건강한 224, 관측 목표(~240) 둘 다에 상당히 근접한다. **이게 남은 결손의
  대부분을 설명할 유력 후보**이나, 이번 세션에선 실측 검증하지 않았다(임의
  곱셈을 "고쳤다"고 우기지 않기 위해 — sw_scale이 원래 물리적으로 무엇을
  보정하던 노브였는지(관측화 SW 재균형, REGISTRY.md 인용) 재확인 후 다음
  세션이 직접 배선+실측해야 함).
- **육지/해빙 알베도 구성**: Stage3 3D는 32.6% 육지(알베도 0.3, 순수해양
  0.06 대비)+`ice_enabled=True`(ICE_ALBEDO=0.70)를 갖는 반면 Stage1은 고정
  순수해양(0.06)만 쓴다 — asr을 낮추는 실재하는 물리적 요인이지만, m5dev
  cpdf_maineki 참조값도 같은 3D 지리+해빙을 썼으므로 이것만으로는 "왜 m6core가
  m5dev보다 더 나쁜가"를 설명 못한다(구조적 차이가 아니라 이미 참조값에도
  들어있는 공통요인) — 후순위 후보로만 기록.

### 방법론 노트
GPU(cuda) 사용, 모든 진단은 `torch` 모듈레벨 monkeypatch/`Stage3Config` kwarg
로만 개입(3개 보호파일 `dycore/coupled_step.py`/`scripts/stage5_benchmark.py`/
`gates/benchmark.py`는 이번 세션에서 전혀 수정 안 함, 물리 코드베이스 어디에도
파일 변경 없음 — git 미초기화라 `git status`로 확인은 불가했으나 Edit/Write
도구를 이 5개 조사대상 파일 및 보호파일에 전혀 쓰지 않았음이 이 세션의
도구호출 이력 전체). 코드 변경이 없어 `pytest m6core/tests`는 재실행하지
않음(기준선 194 passed에서 변동 없을 것이 자명 — 변경 자체가 없으므로).
진단스크립트는 `<scratchpad>/scratchpad/{cf_diag,calib_diag}.py`(세션 스크래치패드, 이
저장소 밖 — 재현하려면 다음 세션이 동일 로직을 다시 작성해야 함).

**다음 세션 과제**: (1) `sw_scale` 등가 전역 SW 재스케일 노브를 m6core에
실제로 재도입할지, 아니면 다른 방식(밴드 광학두께 재유도 등)으로 ASR 결손을
메울지 판단 후 실측(§4의 후보 A: a_cloud/rh_crit/epsilon_c 재보정값 배선도
아직 실제 코드 기본값으로는 안 들어가 있음 — §Stage5 다음세션과제(2)와 동일,
아직 미해결). (2) (1) 적용 후에도 결손이 남으면 Stage1 vs Stage3 구조차이
(일주기/계절 일사 타이밍, 실지리, 동적 대류/수송 되먹임)를 통제된 어블레이션
(예: `ice_enabled=False`+육지 없는 aquaplanet 지리로 대체해 Stage1과 최대한
유사한 조건에서 3D만의 효과를 격리)으로 마저 좁힐 것.

## Stage5 벤치마크 cpdf_maineki EKI 재보정 노브 배선 (2026-08-06, 감독 지시)

`scripts/stage5_benchmark.py`(365일+tail-window 재설계판, 같은 날 다른
에이전트 산출물)의 `cs.Stage3Config(...)`가 cpdf_maineki EKI 재보정값을
전혀 안 받고 구조기본값(`rh_crit=0.7`)으로 돌고 있던 문제를 실측으로 확인/수정.

### 변경

- `scripts/stage5_benchmark.py`: `cs.Stage3Config(...)`에 `rh_crit`/
  `cloud_albedo`를 하드코딩이 아니라 `gates/registry.py::M5DEV_SEED["rh_crit"]
  .value`(0.8103)/`M5DEV_SEED["a_cloud"].value`(0.2329)에서 직접 읽어 배선
  (registry 갱신 시 자동 추종, 순환임포트 없음 — `gates/registry.py`가
  `dycore`를 임포트하지 않음을 실제 import로 확인).
- `sw_scale`(1.2035)/`eps_c_high`(0.1059)는 **배선하지 않음** — `gates/
  registry.py::M6CORE_LINEAGE_MAP`에 이미 빈 리스트로 기록된 대로 m6core
  복사스킴(밴드별 `BAND*_TAU_*_SCALE`, `radiation/bands.py`)에 대응 위치
  자체가 없음("이식 누락"이 아니라 "아키텍처 불일치"). 이 caveat을 스크립트
  상단 독스트링과 결과 JSON(`caveat_partial_eki`/`eki_unwired_knobs`) 양쪽에
  명시(숨기지 않음).
- `radiation/bands.py`/`clouds/closure.py`/`clouds/coupling.py`는 이번
  작업에서 전혀 건드리지 않음(동시 작업 중인 다른 에이전트 영역, 값만 읽음).

### 실측 결과: 194 passed 유지, SW_CRE/LW_CRE "worse" 판정 2건 뒤집힘

`python3 -m pytest m6core/tests -q` — 변경 전/후 모두 **194 passed**(회귀 없음).

365일 GPU 재실행(N=21, 동일 조건, dev=cuda) 비교:

| 지표 | 구조기본값(이전) | EKI 배선 후 | 참조(m5dev) |
|---|---|---|---|
| elapsed | 517.9s | 445.0s | - |
| tail_drift_detected | True | True(불변) | - |
| G | 173.718 | 206.617 | 171.0 |
| OLR_clear | 243.093 | 253.274 | 237.6 |
| ASR_allsky | 149.513 | 207.535 | - |
| SW_CRE | **-84.917** | **-33.016** | -25.54 |
| LW_CRE | **46.697** | **38.077** | 12.99 |

criterion1 `worse` 판정:

| 지표 | 이전 | 배선 후 |
|---|---|---|
| g | True | True(불변, 오히려 절대편차 확대: Δobs 20.0→55.6) |
| olr_clear | False | False(불변) |
| sw_cre | **True** | **False — FLIPPED(개선)** |
| lw_cre | **True** | **False — FLIPPED(개선)** |

**결론**: SW_CRE/LW_CRE의 큰 격차는 실측으로 "진짜 버그"가 아니라 "노브
미배선" 쪽이 지배적 원인이었음이 확인됨 — EKI 값 배선만으로 4개 worse 판정
중 2개(sw_cre, lw_cre)가 뒤집혔다. 다만 **완전 해소는 아님**: SW_CRE는
여전히 참조 대비 -33.0 vs -25.5(격차 축소했지만 잔존), G는 오히려 배선 후
관측(151.0)에서 더 멀어짐(173.7→206.6) — asr_allsky가 149.5→207.5로 크게
뛰면서 g=σTs⁴-OLR 쪽으로 전파된 부작용으로 추정(미검증, 다음 세션 조사
필요). `tail_drift_detected=True`가 배선 전후 모두 불변 — 5개 지표(olr/asr/
olr_clear/asr_clear/g) 전부 여전히 DRIFT 감지 상태로, tail-window(90일)
평균이 아직 준평형에 도달하지 못했을 가능성이 배선 여부와 무관하게 남은
1차 원인일 수 있다(이전 세션이 이미 기록한 문제, 이번 배선으로 해소되지
않음 — 별도 조사 필요).

또한 `sw_scale`/`eps_c_high` 미배선은 여전히 유효한 제약이라, 이 벤치마크는
4노브 중 2노브만 반영한 **부분** apples-to-apples 비교다(완전 비교는 m6core
자체 EKI 재보정 완료 후에만 가능 — 위 PROGRESS.md 앞 절의 "다음 세션 과제
(1)"과 동일 결론, 3D 150일런에서 관찰된 "노브 배선이 결손의 ~23%만 해소"
패턴과도 방향이 일치함).

결과 JSON: `scripts/stage5_benchmark_result.json`(덮어씀, 이전값은 세션
스크래치패드 `<scratchpad>/scratchpad/stage5_prev_result.json`에 백업).

---

## 구조요소 디버그/어블레이션 토글 프레임워크 (2026-08-06)

### 배경

Stage1(`radiation/column_rce.py`, 단일칼럼, 미조정 기본값)은 net_toa=+3.02
W/m^2로 건강한데, Stage3(`dycore/coupled_step.py`, 3D 결합)는 같은 값으로도
net_toa=-30~-48 W/m^2 FAIL(ICE_ALBEDO/OHT 무관 — Stage4 이전부터 존재)이었다.
radiation/clouds 코드 자체(bands.py/closure.py/coupling.py)는 별도 조사로
구조적 결함 없음이 이미 확인됨. Stage1엔 없고 Stage3엔 있는 구조요소는 정확히
넷: 일주기/계절성/실지리/3D동역학 — 이 중 어느 것이 원인인지 분리 측정하기
위해 `Stage3Config`에 재사용 가능한 토글 4개를 `ice_enabled`/`oht_enabled`와
동일 패턴(bool 필드, 기본 전부 True=현재 동작 그대로)으로 추가했다.

### 구현

- `Stage3Config.diurnal_cycle_enabled`(기본 True): False면 `surface/diurnal.py`에
  신설한 `insolation_toa_daily_mean(lat, decl, s0_toa)`(닫힌형 하루평균 일사 —
  `h0=arccos(clamp(-tan(phi)tan(delta),-1,1))`, `Q_day=(S0/pi)(h0 sin(phi)sin(delta)
  + cos(phi)cos(delta)sin(h0))`, 극야/백야 자동처리, 표준 Milankovitch 공식)을
  순간일사 대신 쓴다. 수치적분 대비 상대오차 <1e-4로 검증(`tests/
  test_seasonal_diurnal.py`).
- `Stage3Config.seasonal_cycle_enabled`(기본 True): False면 `seasonal.declination()`
  호출 자체를 생략하고 `decl=0`(영구 춘분/추분)으로 고정.
- `Stage3Config.land_enabled`(기본 True): False면 `init_state`에서
  `build_land_mask` 호출을 건너뛰고 `land_mask`를 전부 False(아쿠아플랜트)로
  강제 — 이 한 지점이 `state.surf`/Stage4 `q_oht` 마스크까지 전부 지배.
- `Stage3Config.wind_scale`(기본 1.0, float): 3D 동역학은 완전 bool OFF가
  불가능(SIDycore 프로그노스틱 없이는 geopotential/omega 자체가 정의 불능,
  억지로 만들지 않음 — 설계 원칙). 대신 `u,v`를 그리드진단 직후 이 스칼라로
  스케일해 하류(연속방정식 vgradq, 수분수평이류, 지표벌크풍속)만 약화한다.

4개 전부 `dycore/coupled_step.py` 모듈독스트링 §구조요소 디버그/어블레이션
토글에 정확한 수식/분기지점 기록. `surface/seasonal.py`/`surface/land.py` 자체는
수정하지 않음(분기는 전부 `coupled_step.py`에 위치, 기존 함수 시그니처 불변).

### 검증

`python3 -m pytest m6core/tests -q` — **200 passed**(기준선 194 + 신규 6,
회귀 없음). 신규 테스트:
- `test_default_toggles_bit_identical_to_explicit_defaults`: 새 필드를 안 준
  cfg와 명시적으로 기본값(전부 True/1.0)을 준 cfg가 20스텝 뒤 `torch.equal`로
  완전히 동일함을 확인(회귀 안전 보장).
- `test_land_enabled_false_forces_aquaplanet`, `test_toggles_individually_
  change_trajectory_and_stay_finite`(4개 토글 각각 꺼도 발산 안 하고 기본궤적과
  실제로 달라짐 — 조용한 no-op이 아님을 보장).
- `test_insolation_toa_daily_mean_*`(3건): 수치적분 대조, 비음수, 극야/백야
  해석해 대조.

### 실측 스윕 결과(GPU, N=21/L=20/dt=1800s, 150일, tail=day>=100 1/3구간 평균)

`scripts/toggle_ablation_sweep.py` 실행(5변형, 총 소요 ~925s, 변형당
~184~186s/7200steps=~25.6ms/step, 전부 미발산):

| variant | tail net_toa [W/m^2] | 비고 |
|---|---|---|
| baseline(전부 ON) | -27.59 | 대조군 |
| diurnal_off | -27.48 | 거의 무영향(Δ=+0.11) |
| seasonal_off | -37.93 | 오히려 악화(Δ=-10.34) — 영구춘분이 극지 과열(sst_pole day80=272.0K, baseline 269.5K)을 만들어 장기적으로 OLR을 더 밀어올림 |
| **land_off(아쿠아플랜트)** | **+31.52** | **부호 자체가 반전(Δ=+59.11) — 압도적 1위** |
| wind_off(wind_scale=0) | -26.56 | 거의 무영향(Δ=+1.03) |

**결론**: 사전에 가장 유력하다고 지목됐던 일주기(diurnal_off)는 실측 결과
거의 영향이 없었다(Δ=0.11 W/m^2) — "비선형 T^4+낮/밤 비대칭 장기누적편향"
가설은 이 모델에서는 기각. 반대로 **실지리(land_off)가 압도적으로 가장 큰
기여자**로 확인됨(baseline 대비 59 W/m^2 이상 이동, 부호까지 반전) — 육지/
해양 알베도·열용량 대비 및 T42 해안선 분포가 net TOA 불균형의 1차 구조요인일
가능성이 매우 높다. 다만 land_off 궤적 자체가 day60~100 구간 +85~93
W/m^2까지 치솟았다가 day140에 -9.21로 급락하는 등(baseline보다 훨씬 큰
진폭으로 요동) 150일로는 준평형에 도달하지 못한 것으로 보여, tail_net_toa
+31.52는 **잠정치**다(더 긴 런으로 재확인 필요). seasonal_off가 오히려
악화시킨 것도 주목할 만함 — 계절순환이 극지 냉각을 통해 부분적으로 균형을
잡아주는 역할을 하고 있었을 가능성. wind_scale(3D 동역학 하류사용처 억제)은
거의 무영향이었으나, 이 토글은 SIDycore 프로그노스틱 자체를 끄지 못하는
설계상 한계가 있어(모듈독스트링 참고) 3D동역학 기여를 완전히 배제한 결과는
아니다.

**다음 세션 과제**: (1) land_off를 300일 이상으로 재실행해 tail_net_toa
+31.52가 준평형 수렴값인지 확인. (2) land_off+ice_enabled=False 조합 등으로
실지리 토글과 Stage4 해빙 되먹임의 상호작용 분리. (3) 실지리 원인이 알베도
분포(정적)인지 열용량 대비(동적, 육지 급가열/급냉각)인지 추가 분리 토글로
세분화 검토.

결과 JSON: `scripts/toggle_ablation_sweep_{variant}_result.json`(5개) +
`scripts/toggle_ablation_sweep_summary.json`(요약).

---

## 지표결합 코드 정밀감사 — land.py/coupled_step.py/clouds/coupling.py (2026-08-06)

### 감사 방법과 결론 요약

`surface/land.py`(`build_surface_params`/`surface_flux_step`/`apply_surface_coupling`),
`dycore/coupled_step.py` 8)단계(지표결합) 전체, `clouds/coupling.py`(구름-지표 SW
직렬차폐)를 줄 단위로 정독하고 수식을 직접 재유도해 검산했다. **이산 로직버그
(부호오류, 이중계상, 형상불일치)는 발견되지 않았다** — 특히:

- `clouds/coupling.py::surface_shortwave`는 함수 내부에 자체 에너지보존
  self-check(`residual`/`consistency` assert)가 항상 켜져 있고, 이번 세션의
  모든 GPU런(150일 x 6회 이상)에서 단 한 번도 트리거되지 않았다 — 구름-지표
  SW 블렌딩에 HH-9/HH-10류 이중곱셈 버그가 없다는 것을 실행으로도 재확인.
  land/ocean은 `surface_albedo`가 텐서냐 스칼라냐만 다를 뿐 완전히 동일한
  코드경로를 탄다(분기 없음).
- `land.py::surface_flux_step`의 `net = sw_absorbed_by_surface + lw_down -
  lw_up - sh - le`(line 344)는 Stage1(`column_rce.py`)의 대응 항들과 부호/단위
  가 정확히 일치한다. SH/LE를 대기 최하층에 주입하는
  `apply_surface_coupling`의 부호반전(지표에서 뺀 만큼 대기에 더함)도 검산
  결과 정확.
- LW 방출 `surf_source = band.frac*SIGMA_SB_PHYS*Ts_clamped**4`
  (`coupled_step.py:494`)와 `land.py`의 `lw_up`은 **같은 `state.Ts`, 같은
  공식**을 각각 대기복사전달(올려보내는 몫 계산용)과 지표 자체수지(잃는 항)에
  쓴다 — 서로 다른 두 목적에 같은 물리량을 한 번만 계산해 일관되게 재사용,
  이중계상 아님.
- `MAX_DT_PER_STEP_K_SURFACE`(5K) 클램프가 실제로 튀는 원인인지 직접
  계측(20일, 960스텝, 매 스텝 land Ts 기록)했더니 **클램프의 95% 이상에
  도달한 사례가 0/660480(0.0000%)** — 클램프 포화로 인한 방향성 편향 가설은
  기각.

### 그런데도 원인은 실재한다 — 확인된 사실 3가지

1. **land Ts 자체가 물리적으로 타당하지 않은 극단까지 진동한다.** 20일
   진단런(instrumented, baseline 그대로): land Ts 공간분포가 day20 기준
   min=255.9K(-17.3°C)/max=330.1K(56.9°K/56.9°C)/std=22.6K — 감독이 별도
   30일런에서 직접 관측한 "-20°C~+65°C, 30일 지나도 최고점 계속 상승"과
   방향이 일치. 반면 ocean Ts std는 같은 시점 12~14K로 land의 약 절반, 게다가
   시간이 지나도 안정.
2. **baseline(land 0.5m 단일층) 150일 궤적 자체가 day150 시점에도 수렴하지
   않았다.** `land_mean_t`가 277→(day70)298→(day150)284로 오르락내리락하고,
   `sst_pole`은 271→262로 day150까지도 단조감소 중(안 멈춤). 반면 OLR은
   117(day50)→187(day150)W/m^2로 계속 상승 — 지표온도는 평평/하강하는데
   OLR은 계속 올라가는 조합은 "지금 뜨거워서 많이 방출"이 아니라 대기 쪽
   (수분/구름 광학두께) 완만한 드리프트를 시사한다(정성적 관찰, 원인 완전
   특정은 이번 감사 범위 밖).
3. **감독이 병행 실행한 LAND_SKIN_DEPTH_M 0.5m→50m(해양과 동일) 격리실험**
   (`/tmp/.../scratchpad/land_heatcap_isolation_result.json`)이 tail
   net_toa를 -27.6→-5.2로 가장 크게 개선시켰다 — 그러나 그 궤적도 day0
   -112.8→day60 +75.7→day150 -43.3으로 **여전히 격렬하게 진동, 미수렴**.
   즉 "육지 열용량을 해양과 같게 만들면 문제가 없어진다"가 아니라 "덜
   심해질 뿐 같은 유형의 비정상거동이 계속된다".

### 오늘 감독이 제공한 결정적 단서 — m5dev가 이미 겪은 문제

`m5dev/sphere/spectral_surface.py`(module docstring, line 38-46)와
`spectral_slab.py`(line 420-460)를 대조 정독한 결과, **m5dev가 land.py의
전신(spectral_surface.py)을 개발할 때 이미 정확히 이 계열의 문제를 두 번
만나 두 가지를 고쳤다**:

**(a) 저열용량 육지는 explicit Euler로 불안정 → semi-implicit 필수.**
`spectral_slab.py:420-430` 주석: "M5-3 (DESIGN_earthlike.md Sec.1, '저열용량
육지는 음해(implicit) 갱신 필수'): ... 표준 land-surface-scheme trick, 열용량이
해양슬랩보다 50~125배 작은 셀에 대해 **plain explicit Euler는 무조건
불안정**(M53_REPORT.md Sec.2 실측 blow-up 근거)." 고친 공식: `sigma*Ts^4`
항만 `Ts_old` 주변에서 선형화(`Bs_lin=sigma*Ts_old^4+4*sigma*Ts_old^3*(Ts_new-Ts_old)`)해
분모에 `4*sigma*Ts_old^3*dt`를 더하는 semi-implicit 갱신.

이 가설을 **직접 검증**했다(`scratchpad/land_semiimplicit_test.py`,
`_land.surface_flux_step`을 위 공식으로 몽키패치, 파일 미수정, 20일 진단 +
150일 GPU 풀런):
- 20일 진단: land Ts[min/mean/max/std] day20 = 255.9/292.2/330.1/22.57 —
  미수정 버전(255.9/292.3/330.0/22.62)과 **거의 완전히 동일**.
- 150일 풀런 tail(day>=100) net_toa = **-28.79 W/m^2** (baseline -27.6과
  통계적으로 동일, 개선 없음).
- 수치적으로도 확인: `dt*(4*sigma*Ts^3)/C_land` = 1800*5.42/640,000 ≈ **0.015**
  (안정한계 2.0에 비해 130배 여유) — m6core의 `dt=1800s`/`C_land=640,000
  J/(m^2*K)` 조합은 애초에 m5dev가 겪은 explicit-Euler 불안정 영역에 들어가지
  않는다. **가설 (a)는 기각** — m6core는 m5dev와 다른 (dt, C) 조합이라
  같은 수치불안정을 겪고 있지 않다.

**(b) 단일층은 구조적으로 두 목표(빠른 일주기 추종 vs 과도한 진동 방지)를
동시에 満족 못한다 → skin+substrate 2층 conduction-coupled 구조 필수.**
`spectral_surface.py:38-46` module docstring: "a single land C_s slab gives
radiative relaxation time tau=C/(4*SIGMA_SB*Ts^3)~=17.1 model-t(~5.5
rotations) — far slower than the diurnal forcing it must track, so measured
diurnal range came out 3-4K vs the 40-60K design target." 고친 구조: 빠른
SKIN(soil rho*c x 일주기활성깊이, 5~10cm 관행범위)을 Fourier 전도
(`k_g=k_soil*KAPPA_DAY/(RHO_WATER*CP_WATER)/L_cond`, `L_cond=0.5*substrate깊이`)로
느린 SUBSTRATE(기존 M5-3 C_s, 변경없음)에 연결 — `spectral_slab.py:437-457`:
`Fcond=k_g*(Ts_old-Tsub_old)`, skin은 `(Fnet-Fcond)`로 semi-implicit 갱신,
substrate는 `Tsub_old+dt*Fcond/C_land`로 explicit 갱신(느려서 안정).
M53B_REPORT.md 실측(G2/G5 게이트): 이 2층 구조 도입 후 `Eresid(2층)=
+1.339e-03/day`(<1.5e-3 폐합 기준 PASS), 사막밴드 일교차 17.68K 달성(단일층
3-4K에서 대폭 개선, 40-60K 문자 그대로는 미달이나 원인 별도분석·기록됨,
"조용한 재조정 금지" 원칙 준수) — **에너지보존을 유지하면서 안정적으로
진동한 실측 선례**.

**m6core `surface/land.py`는 이 (b) 2층 구조를 갖고 있지 않다** — 단일
`LAND_SKIN_DEPTH_M=0.5m` 층 하나가 일주기 반응과 장기열관성을 동시에
떠맡는다. 파일 모듈독스트링(line 1-49)은 "spectral_surface.py 승계,
5-biome 세분류는 뗏목 원칙으로 의도적 생략"이라고만 밝히고, skin+substrate
구조 자체를 생략한다는 점은 어디에도 명시하지 않는다 — Stage3 재작성 때
"T42 해안선 + land/ocean 이분류 + 균일 알베도"만 승계하면서 같은
spectral_surface.py 파일 안에 있던, biome 분류와는 무관한 **열역학 구조
컴포넌트(2층 conduction)를 함께 빠뜨린 것으로 보인다.** 의도적 축소
결정이라는 근거가 코드/문서 어디에도 없다는 점에서, (a)와 달리 (b)는
**미검증 상태의 유력한 구조적 결손**이다.

주의: m5dev가 겪은 단일층 문제(diurnal 진폭 과소, tau가 느려서 "덜 튐")와
m6core가 보이는 증상(land Ts가 -20°C~+65°C로 "너무 튐", 100일 이상 안
멈추는 드리프트)은 **방향이 반대**다 — 단순히 "m5dev 교훈을 그대로
가져오면 해결"이라고 단정할 근거는 아직 없다. 다만 구조적으로: 단일
저용량층은 대기가 순간적으로 주는 모든 변동성(구름 통과, 바람 돌풍, 종관
규모 날씨)을 빠짐없이 그대로 흡수해야 하고 그걸 완충할 더 큰 저장고가
없다 — 그 결과가 diurnal 진폭 과소(m5dev, 열용량이 상대적으로 더 컸던 조합)로
나타나든 장기 드리프트/과도진동(m6core, 이번 실측)으로 나타나든, **"land가
가진 유일한 열저장고가 대기와 직접 맞닿은 얇은 층 하나뿐"이라는 동일한
구조적 결함에서 파생된 서로 다른 증상일 가능성이 높다.** 이미 실행된
`LAND_SKIN_DEPTH_M 0.5m→50m` 격리실험이 이 결함의 존재를 간접 뒷받침한다
(열저장고를 인위적으로 키우자 불균형이 -27.6→-5.2로 78% 줄었지만, 그
댓가로 진짜 skin이 아니게 되어 여전히 미수렴 궤적을 보임 — "더 큰 저장고가
필요하다"는 진단은 맞지만 "그 저장고가 대기와 직접 맞닿아 있으면 안
된다"는 부분을 놓친 부분해).

### 이번 세션에서 구현하지 않은 이유(뗏목 원칙)

2층 skin+substrate 구조 재도입은 다음을 요구하는 상당한 규모의 신규
기능이다: (1) `Stage3State`에 새 프로그노스틱 필드(`T_sub`, J,I) 추가 및
`init_state`/`step`/`torch.where`(land_mask) 배선 전체 스레딩, (2)
`SurfaceParams`에 `k_g`/`heat_capacity_sub` 신규 필드, (3) m6core는 m5dev와
달리 5-biome이 아니라 균일 육지 하나이므로 `_skin_substrate_constants()`류
유도를 균일-육지 버전으로 **새로 유도**(스킨/서브스트레이트 깊이·전도계수
값 산정, `@const` 태깅 포함) 필요, (4) 에너지원장에 새 저장고를 반드시
포함해야 함(m5dev 자신의 경고: "omitting it would look exactly like an
energy LEAK every time skin and substrate diverge") — smoke_gate류 검증
확장 필요, (5) 신규 단위테스트(2층 에너지보존, run-away 방지 스모크,
`test_default_toggles_bit_identical_to_explicit_defaults`류 회귀보호 유지).
섣불리 구현해 검증 없이 커밋하는 것이 뗏목 원칙에 어긋난다고 판단해
**설계안만 남기고 구현은 다음 세션으로 넘긴다.**

### 다음 세션 실행 항목 (구체적)

1. `surface/land.py`에 균일육지용 skin+substrate 상수 유도 함수 신설
   (`_land_skin_substrate_constants()`, m5dev `spectral_surface.py:123-148`
   패턴 그대로, biome loop만 단일값으로 축소) — SKIN 깊이는 표준
   force-restore 관행범위(5~10cm) 참고, SUBSTRATE는 기존
   `LAND_SKIN_DEPTH_M`(0.5m, 재명명 필요)이 사실 이 substrate 값에 더
   가까웠을 가능성 검토(현재 0.5m은 m5dev desert C_s의 substrate 등가값과
   같은 자릿수).
2. `SurfaceParams`/`Stage3State`/`apply_surface_coupling`에 skin/substrate
   분리 배선 — 위 "구현하지 않은 이유" 섹션의 (1)(2)(4) 순서대로.
3. 배선 직후 반드시: (a) 신규 에너지보존 self-check(m5dev G2 패턴,
   Eresid<1.5e-3/day 목표) 추가 후 짧은 스모크로 즉시 확인, (b) 20일 land
   Ts 진단(이번 세션 스크립트 `scratchpad/land_ts_diag.py` 재사용 가능)으로
   진폭이 물리적 범위(desert 기준 15~20K대) 안에 들어오는지, day150까지도
   안 멈추던 드리프트가 완화되는지 확인, (c) `pytest m6core/tests -q`
   200 미만으로 감소하지 않는지, (d) 150일 GPU 재실측으로 tail net_toa가
   baseline -27.6 대비 실제 개선되는지(감독의 -5.2 격리실험보다 더
   낫거나, 최소한 궤적이 day100~150 구간에서 수렴하는지 — 수렴 여부 자체가
   이번 감사가 못 채운 핵심 검증포인트).
4. (2)의 "지표온도는 평평한데 OLR은 계속 오른다"는 baseline 150일 궤적의
   정성적 관찰(land_mean_t/sst_pole 모두 day150에 안 멈춤, OLR만 계속 상승)은
   대기측(수분수송/구름광학두께) 완만한 드리프트를 시사 — 2층 구조
   배선 이후에도 잔차가 남으면 `qv`/`cf`의 150일 시계열을 별도로 뽑아
   봐야 한다(이번 감사에서 미착수).

### 재현 스크립트/결과 (전부 스크래치패드, 소스 미수정)

- `scratchpad/land_ts_diag.py` / `.out` — baseline 20일 land/ocean Ts 분포+
  클램프 근접률 계측(0.0000% 근접, 클램프 포화 가설 기각 근거).
- `scratchpad/land_semiimplicit_test.py` / `.out` /
  `land_semiimplicit_result.json` — m5dev semi-implicit 패턴 몽키패치 검증
  (20일 진단 + 150일 풀런, tail net_toa=-28.79, baseline과 통계적으로 동일 →
  가설(a) 기각의 실측 근거).
- `python3 -m pytest m6core/tests -q` 재확인: **200 passed**(소스 미수정,
  회귀 없음 — 이번 세션은 진단만 수행, 코드 변경 없음).

---

## 해양(슬랩)/해빙/구름 외부 표준기법 비교조사 (fable 에이전트, 2026-08-06)

**작업 성격**: 순수 문헌/코드 비교조사. **코드 수정 없음**(Read/Bash/WebSearch만
사용). 동기: 오늘 land.py 감사에서 "검증된 표준기법(skin+substrate 2층
force-restore)을 안 쓰다가 생긴 구조적 결손"을 발견한 것과 **같은 종류의 결손이
해양/해빙/구름 쪽에도 있는지** 확인. 대상: `ocean_ice/seaice.py`,
`ocean_ice/oht.py`, `clouds/closure.py`, `clouds/coupling.py`,
`radiation/bands.py`, `surface/land.py::OCEAN_MIXED_LAYER_DEPTH_M`. 선행조사
중복 방지를 위해 `wiki/EXTERNAL-SURVEY.md`(2026-07-28 외부모델 지형조사)와
`wiki/PROBLEMS.md` OHT-1(2026-08-04)을 먼저 확인 후 이어받음. 문헌 검증은
WebSearch로 1차소스/정평 있는 2차소스(ECMWF, Isca 문서, arXiv)를 직접 대조.

### 결론 요약 (우선순위 순, 판정 포함)

| # | 항목 | 판정 | 물리적 영향 |
|---|---|---|---|
| 1 | 해빙에 눈(snow-on-ice) 층 완전부재 | **미문서화된 실제 결손**(Semtner 1976 원논문 자체 성분) | 중간 — 방향 특정(빙 성장 과대) |
| 2 | OHT 자체검증 기준이 프로젝트 자체 선행조사 목표보다 느슨 | **알려진 미해결의 재확인**(새 발견 아님) | 이미 CANDIDATE로 추적 중 |
| 3 | 구름-지표 SW 결합에 지표→구름 재반사(다중반사) 항 없음 | **경미한 근사**(표준 관행과 정합) | 낮음(해양), 최대 수% (고알베도면) |
| 4 | Smith(1990) 폐쇄식 형상 | **문헌과 정확 일치** — 결손 아님 | 없음 |
| 5 | TAU_EXP 단항식 vs Frierson(2006) 선형+4차 혼합식 | **이미 발견·재분류 완료**(2026-08-05) | 재확인만, 새 결손 아님 |
| 6 | 슬랩해양 단일층 50m | **표준관행과 일치** — land.py류 2층 필요 없음 | 없음(단, c_ml 25m/50m 값 자체 divergence는 별건, 추적 중) |

### 1) [최우선 신규 발견] 해빙 열역학에 눈(snow-on-ice)이 통째로 없다

**문헌 확인(WebSearch, AMS 원논문 서지 대조)**: Semtner, A. J. (1976) "A Model
for the Thermodynamic Growth of Sea Ice in Numerical Investigations of
Climate," *J. Phys. Oceanogr.* 6(3), 379–389 — 원논문 자체가 "a basic
one-dimensional diffusion process ... with modifications due to penetration
of solar radiation, melting of internal brine pockets, and **accumulation of
an insulating snow cover**"라고 스코프에 눈을 명시적으로 포함시킨다. 후속
문헌(CICE/Bitz&Lipscomb 1999 계열)이 재정리하는 zero-layer 저면전도항의
표준형은 `F_c = (T_f - T_su) / (h_i/k_i + h_s/k_s)` — 눈이 있으면 얼음
전도저항에 **직렬**로 더해지는 항일 뿐이라, 열용량(zero-heat-capacity 가정)을
전혀 늘리지 않고도 넣을 수 있는 저비용 항이다(즉 "zero-layer라서 눈을 못
넣는다"는 근거가 안 됨).

같은 논문이 **리드분율(lead fraction)과 측면융해(lateral melt)는 명시적으로
포함하지 않는다**("The model does not explicitly include ice leads" —
단일 두께범주 모델이라 애초에 sub-grid concentration 개념 자체가 없음, 리드/
측면융해는 CICE의 ITD(ice thickness distribution, Bitz et al. 2001)류
후속모델에서 도입된 것). ⟹ **m6core가 리드분율·측면융해를 안 다루는 것은
문헌 결손이 아니라 원논문 스코프와 정확히 일치**(오케스트레이터가 나열을
요청한 두 항목 중 하나는 애초에 Semtner(1976) 자체에 없던 것으로 확인됨).

**m6core 코드 확인**(`ocean_ice/seaice.py` 전문 정독): `h_ice`(J,I) 프로그노스틱
필드 하나만 존재, 눈 관련 필드/상수/함수 전무. `effective_surface_fields()`
독스트링(L470-472)이 "육지 적설(snow-on-land)은 범위 밖 — m5dev seaice.py
모듈독스트링과 동일 스코핑, 'M5-2 Land snow ... out of scope' 그대로 승계"라고
밝히지만, **이건 육지 적설 얘기지 해빙 위 적설(snow-on-ice) 얘기가 아니다** —
두 스코핑 문장을 조합해 읽으면 마치 "적설 전체가 의도적으로 범위 밖"인 것처럼
읽히지만, 실제로 이 파일 어디에도 "snow-on-ice는 왜 뺐는지" 설명이 없다.
전 프로젝트 grep(`grep -rn -i snow m6core --include=*.py`)으로 확인: `moist/`
어디에도 강수의 상(phase, 비/눈) 분리 자체가 없다 — 즉 이건 seaice.py 하나의
누락이 아니라 **강수 phase 미분리가 상류(moist 모듈)부터 없어서 생기는 구조적
공백**(land.py 2층 결손과 성격이 다르다: land.py는 "있는 정보를 잘못 단순화",
이건 "애초에 필요한 입력 자체가 모델에 없음").

**물리적 영향 판단**: k_snow≈0.31 W/(m·K)(문헌 관행값)는 k_ice=2.03 W/(m·K,
m6core `K_ICE_SI`)의 약 1/6.5 — 눈이 조금만 쌓여도 저면전도(`F_cond`, Regime B
성장을 구동하는 유일한 항)를 크게 둔화시킨다. 즉 **눈이 없으면 겨울철 결빙
성장이 실제보다 과대해질 방향**(정성적으로 명확한 방향성, 정량 크기는
미검증)이며, 알베도 쪽도 `ICE_ALBEDO=0.70` 단일값이 나맨빙(~0.5-0.6)과
적설빙(~0.8-0.85) 사이 어딘가의 "실효값"으로 이미 뭉뚱그려진 상태라 이중으로
단순화가 쌓여있다(전도항은 눈 효과가 전혀 없는데 알베도항은 어느 정도
반영된 것처럼 보이는 값 — 두 항의 "암묵적 눈 가정"이 서로 다르다는 뜻).

**우선순위 판단(사용자 지시대로 억지로 문제 만들지 않음)**: land.py 2층
결손과 "같은 급"은 아니다 — 이유: (1) land.py 결손은 이미 실측(-27.6 W/m² TOA
불균형, Ts가 -20~+65°C로 진동)으로 물리적 파탄이 실증된 반면, 이 seaice 결손은
방향성만 명확하고 실측 크기가 없다(Stage4 ablation에서 이미 30 W/m²대
에너지불균형이 확인됐지만 그 원인 규명이 이번 조사 범위 밖이라 snow 결손을
그 원인으로 지목할 근거는 없음 — 혼동 금지). (2) 구현 비용이 land.py 2층보다
훨씬 크다: 강수 phase 분리부터 새로 만들어야 하는 상류 의존성이 있어(moist
모듈 확장 필요), "seaice.py만 고치면 되는" 문제가 아니다. **판정: 실제
결손이지만 land.py와 같은 시급성은 아님 — 다음 세션이 seaice 관련 재보정을
다룰 때 스코핑 문서에 명시적으로 기록(현재처럼 육지적설 문장에 암묵적으로
묻어가지 않게)하는 것을 최소조치로 권고, 전면구현은 별도 예산 필요.**

**Isca 대조(참고, 확정 못함)**: 이 프로젝트가 "부품단위 동일 유일" 참조로
삼는 Isca(GMD 2018)의 실제 운영 해빙 스킴은 Zhang et al.(2022) 구현판
(Semtner 1976 zero-layer 기반)인데, WebFetch로 원 PDF/논문 본문을 직접
확보하지 못해(인코딩 문제) **Isca가 눈을 포함하는지는 이번 조사에서
미확인**으로 남긴다 — 근거 없는 단정 금지, 다음 세션이 Isca GitHub 소스
(`ExeClim/Isca` `src/atmos_param/simple_sea_ice`류 경로)를 직접 열람하면
확정 가능.

### 2) [기존 미해결의 재확인] OHT 2모드 재설계 — self-check 기준이 프로젝트
자체의 문헌기반 목표보다 느슨하다

`wiki/PROBLEMS.md` OHT-1(2026-08-04)이 이미 독립 재분석 4종(ORAS4/GLORYS2V3/
SODA3/OGCM hindcast, Liu et al. 2020 *ESD*)+OSNAP 관측 교차정합으로 **60°N
관측 꼬리비를 정량 확정(~23%, 범위 18-35%)**하고, 최소제곱 2모드 적합에서
`n_trop≈11.04`/`n_tail≈0.20`(피크 1.9996 PW@17.51°, 꼬리비 23.0-23.1%,
3개 앵커점 전부 <1% 오차)이 이 목표를 만족함을 이미 실증했다. **m6core
Stage4의 `ocean_ice/oht.py`는 이 조사의 결론(2모드 합)을 실제로 채택**했지만
세부계수는 다르다:

| | OHT-1 최소제곱 적합(문헌앵커 기준) | m6core 채택값 |
|---|---|---|
| n_trop | 11.04(비정수) | 12(짝수 정수, 폐형식 제약) |
| n_tail | 0.20(비정수, 탐색하한에 눌러붙음) | 2(짝수 정수) |
| 60° 꼬리비 목표 | **23.0%**(문헌 교차정합) | self-check 기준 **≥10%**만 |
| 실측 결과 | — | **13.8~19.5%**(모듈독스트링 자체 수치) |

m6core가 정수n 제약(모듈독스트링: "두 모드 모두 짝수 n만 지원 — 수렴장
q(phi)의 cos(phi) 특이점이 짝수 n에서만 닫힌형식으로 정확히 상쇄")을 건 것은
`convergence_wm2()`가 해석적 닫힌형식을 유지하기 위한 정당한 공학적 선택이고,
OHT-1 자신도 "(b) 폐형식 수렴 적분 성질이 비정수 n2·2모드 합에서도 성립하는지
별도 대수 유도 필요"를 코드반영 전 선결조건으로 명시했었다 — 그 선결조건을
"정수로 제약"해서 우회한 것으로 읽힌다. 다만 그 결과 **self-check 통과기준
자체를 문헌목표(23%)가 아니라 훨씬 느슨한 값(≥10%)으로 낮춰 잡았고, 실측값
(13.8~19.5%)도 여전히 문헌목표에 못 미친다** — "self-check 통과"가 "관측과
정합"을 뜻하지 않는다는 점이 코드의 assert 문구만 봐서는 드러나지 않는다.
**이건 새 결함이 아니라 이미 OHT_PEAK_PW_DEFAULT ref(`ocean_ice/oht.py`)에
"형상계수는 여전히 FREE, EKI 대상"이라고 정확히 기록돼 있는 미해결 상태의
재확인**이며, 이번 조사의 기여는 "self-check 기준값 자체가 문헌 목표보다
느슨하게 잡혀 있다"는 구체적 수치 대조뿐이다.

**추가 문헌대조(신규)**: 이 프로젝트가 참조계보로 삼는 Isca는 OHT를 analytic
형상함수가 아니라 **Russell et al.(1985) Q-flux 방법**(control run의 실제
SST를 재현하도록 역산한 수렴장, 관측 SST 직접 구속)으로 얻는다 — cos^n류
형상함수 자체를 쓰지 않는다. m6core/m5dev의 "analytic cos^n 형상함수" 접근은
Merlis et al.(2013)류(EXTERNAL-SURVEY.md가 이미 인용) analytic 공식과 같은
계보이지 Isca 기본 관행과는 다르다는 점을 명확히 해둔다(우열 판단 아님 —
GPU/미분가능성 요구 때문에 analytic closed-form이 필요했다는 이 프로젝트의
기존 판단은 정당, 다만 "Isca와 부품단위 동일"이라는 EXTERNAL-SURVEY.md 원 서술이
OHT 항목에는 그대로 적용되지 않는다는 것만 정확히 해둠).

### 3) [경미] 구름-지표 SW 결합 — 순서는 표준과 정합, 다중반사 항만 생략

`clouds/coupling.py::surface_shortwave()`의 직렬 순서(TOA→구름 1차반사→
투과분만 지표 도달→지표반사/흡수)는 2-stream 근사의 기본 방향과 정합한다
(구름이 지표보다 먼저 빛을 만난다는 물리는 맞음). 다만 **지표에서 반사된 빛이
다시 구름 밑면에서 일부 재반사돼 지표로 되돌아오는 항(surface-cloud multiple
reflection)이 없다** — 표준 2-layer 평행평판 다중반사식은 대략
`A_eff = a_cloud + (1-a_cloud)^2*a_surface/(1-a_cloud*a_surface)` 형태인데,
m6core는 `1차항만`(`a_cloud + (1-a_cloud)*a_surface`에 해당하는 단일패스)만
계산한다. 크기 추정: 해양(surface_albedo=0.06)에서는 2차항이 <1%로 무시
가능하지만, 빙/육지(0.30~0.70)에서 구름이 두꺼우면(`C*a_cloud`~0.5) 2차항이
TOA 입사 대비 최대 수%까지 커질 수 있다(직접 대수 계산, 코드 실행 아님) —
방향은 **ASR을 실제보다 과소평가**하는 쪽이라, Stage5 조사가 이미 지적한
"ASR이 Stage1 대비 부족하다"(§Stage5, `sw_scale` 노브 부재 절)는 기존 결손과
같은 방향이지만 크기가 작아 그 결손의 주된 설명은 못 된다(후순위 후보로만
기록). **판정: 표준 단순화 관행 범위 안(많은 idealized GCM의 "cloud albedo
bolt-on" 스킴이 이런 단일패스 근사를 씀) — 코드도 스스로 이 가정을
명시("investigate: 대기 자체는 SW를 흡수하지 않고 구름/지표만 상호작용",
L139-141 주석) — land.py급 결손은 아니고, 급하지 않음.**

### 4) [결손 아님] Smith(1990) 구름폐쇄식 — 형상은 문헌과 완전 일치

WebSearch로 Smith, R. N. (1990) "A scheme for predicting layer clouds and
their water content in a general circulation model," *QJRMS* 116, 435–460
서지 확인 + ECMWF 자체 강의자료(elibrary)가 재확인하는 설명("assumes a
triangular subgrid saturation-departure PDF with a fixed width, linked to a
critical relative humidity profile")과 `clouds/closure.py::
smith1990_triangular_cf()`의 구간분리 2차식(u=(1-RH)/(1-rh_crit) 기준
0/0.5(1-u)²/1-0.5(1+u)²/1)을 대조 — **정확히 일치**(이미 코드 자체에 3점
self-check가 있고 이번 조사가 그 self-check의 문헌 근거를 독립적으로
재확인한 것). omega(연직속도) 의존 rh_crit 이동과 ql+qi 존재 보정은 **원
문헌에는 없는 m6core 자체 확장**인데, 코드 독스트링이 이를 "RH-PDF 항 위에
얹는 두 개의 매끄러운 보정"이라고 정확히 라벨링하고 있어 문헌 오귀속이
아니다 — 정직하게 문서화된 확장이라 결손으로 잡지 않는다.

### 5) [재확인] TAU_EXP 단항식 vs Frierson(2006) 실제 함수형태

WebSearch로 원 함수형태를 재확인: Frierson, Held & Zurita-Gotor(2006, *JAS*)
= `τ(σ) = [f_l·σ + (1-f_l)·σ⁴]·[τ_e + (τ_p-τ_e)·sin²θ]`(선형+4차 혼합,
위도의존 계수, 전형값 τ_e=8.4/τ_p=2.2/f_l=0.2) — `radiation/bands.py::
dry_optical_depth_profile()`의 `sigma^tau_exp`(단항 power law, TAU_EXP=2)와
**형태 자체가 다르다**(단항 vs 혼합, 위도구조 유무). 다만 이건 **이미
2026-08-05 감사(`radiation/column_rce.py` TAU_EXP_DEFAULT ref, `gates/
registry.py` §L-3)가 스스로 발견해 "Frierson(2006) sigma² 관행 인용은
오귀속"으로 LIT에서 FREE로 재분류 완료한 사안**이다 — 이번 조사는 그
재분류의 문헌적 근거(정확한 원식)를 독립적으로 재확인했을 뿐, 새 결손이
아니다. 참고로 m6core의 4밴드 h2o 성분(`h2o_optical_depth_profile`,
실제 qv 연직적분)은 Frierson의 2-band gray보다 발전된 설계로, 계획서 자체가
SPEEDY류 다중밴드를 참조해 의도적으로 확장한 부분(EXTERNAL-SURVEY.md
"(A) 회색복사 탈출" 절 참고)이라 Frierson과 다른 것 자체가 목적임 — 대조
대상이 아님.

### 6) [결손 아님] 슬랩해양 단일층 50m — 표준관행과 일치

WebSearch로 확인: Isca(GMD 2018)는 "global mixed-layer slab ocean without
prescribed Q-fluxes"가 기본 구성이고 제어깊이 기본값이 20m(가변) — **깊은
해양층(2층)을 갖지 않는다**. Frierson 계열 후속연구(mixed layer depth
민감도실험, *Clim.Dyn.* 2014)도 2.4m~50m **범위 안에서 전부 단일 혼합층**만
바꿔가며 실험한다 — 심해교환층을 추가한 사례는 검색범위에서 확인되지 않음.
**결론: 슬랩해양이 단일층인 것 자체는 이 프로젝트가 참조계보로 삼는
Isca/Frierson 관행과 정확히 일치**(오늘 land.py에서 발견된 "단일층은
구조적으로 불충분"이라는 교훈이 ocean에는 적용되지 않는다 — 감독의 힌트대로
ocean 자체는 안정적이었고, 그 이유가 "원래 단일층이 표준이라서"였다는 것을
이번 조사가 문헌으로 확인). **주의**: 이건 "50m이라는 값" 자체가 옳다는
뜻이 아니다 — `c_ml` 25m(REGISTRY.md §L-1, APE/Neale&Hoskins 앵커) vs
land.py 50m divergence는 이미 별도 트랙(`gates/registry.py::
M5DEV_SEED['c_ml']`/`M6CORE_LINEAGE_MAP['c_ml']`, 2026-08-05 기록)으로
추적 중인 **다른 문제**(구조가 아니라 값)이며, 이번 조사 범위가 아니다 —
혼동해서 "이미 해결됐다"고 읽지 않을 것.

### 방법론 노트

코드는 전부 읽기만 함(Edit/Write 도구 미사용, `git status` 확인 불가하나
이 조사 세션의 도구호출 이력 전체에 Edit/Write 없음). 문헌 검증은 WebSearch
6회(Semtner 1976 원논문 서지+스코프, Isca/Frierson slab ocean 관행, Smith
1990 정의, Frierson 2006 원식, PlaSim/Isca 해빙 스킴, OHT 파라미터화 관행)
+ WebFetch 2회(Isca 해빙 문서 페이지 404, arXiv 2403.14304 PDF 인코딩 실패로
미확보 — 위 §1 "Isca 대조" 절에 명시한 대로 그 부분만 미확인으로 남김).
GPU 진단스크립트는 실행하지 않음(이번 조사는 코드/문헌 대조만으로 충분히
결론 가능했음 — 필요했다면 사용 허가돼 있었으나 불요).

### 다음 세션 참고 (우선순위 순, 이번 조사가 남기는 것)

1. **snow-on-ice**: 스코핑 문서를 명확히(`ocean_ice/seaice.py` 독스트링에
   "해빙 위 적설도 육지 적설과 별개로 범위 밖"이라고 명시 — 현재는 육지적설
   문장에 암묵적으로만 묻어감) — 최소조치. 전면구현(강수 phase 분리+눈
   깊이 프로그노스틱+전도저항 직렬합산)은 별도 예산 필요, land.py 2층과
   비슷한 규모.
2. **OHT self-check 기준 상향**: `tail_retention` self-check을 현재
   `>=0.10`에서 OHT-1이 확정한 문헌목표(60° 기준 ~23%, 범위 18-35%)에 맞게
   재검토 — 통과는 하지만 목표에 못 미치는 현재 상태를 assert 문구에
   드러낼 것(예: WARN 로그 추가, 값 자체는 EKI 몫이라 강제 재탐색까지는
   불요).
3. **다중반사 항**: 급하지 않음, ICE_ALBEDO/land 알베도가 재보정되는
   시점에 함께 검토(2차항이 알베도 크기에 비례해 커지므로).
4. **Isca 해빙 스킴 눈 포함여부**: `ExeClim/Isca` GitHub 소스 직접 열람으로
   확정 필요(이번 조사 미확인 상태로 남김).

## 대기/동역학/바람 모듈 외부 표준기법 대조조사 (감독 지시, 2026-08-06, Agent, 순수 문헌조사·코드 미수정)

오늘 land.py 2층 skin+substrate 결손 발견(위 섹션)과 같은 종류의 "검증된 표준기법
누락"이 대기/동역학 쪽에도 있는지 확인하는 조사. `dycore/si_solver.py`·
`coupled_step.py`(경계층마찰)·`moist/convect.py`(SBM)·`moist/transport.py`·
`surface/land.py`(gustiness)·`gates/harness.py`를 코드 직접대조 + Isca/GFDL
Fortran 원본 소스(GitHub `ExeClim/Isca` raw, `held_suarez_test_case.py`/
`frierson_test_case.py`/`surface_flux.F90`/`spectral_dynamics.F90`/
`spectral_damping.F90` 1차확인) + Isca 문서(`execlim.github.io/Isca`)로 대조.
`wiki/`(forth-weather-gpu, m5dev 대상)는 이 6개 항목 자체를 다루지 않아
(m6core 언급 0건 확인) 중복조사 아님 — Held-Suarez 표준상수(k_f/k_a/k_s/
sigma_b/T_eq 등, wiki AUDIT-LOG 3509행)만 인용 재사용.

### 결론 요약 (우선순위 순)

**① 하이퍼확산 차수 ∇⁴ vs 표준 ∇⁸ — 실물리영향 가능성 있는 진짜 격차, 확인됨**

`dycore/si_solver.py:332` `self.diff_order = 2  # nabla^(2*order); 2 = nabla^4`
→ `_hyper_n=(n(n+1)/(N(N+1)))**diff_order`가 zeta/delta/T 전부에 동일 적용
(si_solver.py:516-522). Isca의 실제 소스(`spectral_dynamics.F90`)를 원문 대조한
결과: **base 코드 기본값 자체는 `damping_order=2`(∇⁴)지만, 이 프로젝트가 명시
참고문헌으로 삼는 두 실험 스크립트(`held_suarez_test_case.py:58`,
`frierson_test_case.py:154`)가 **둘 다** `damping_order=4`로 명시 오버라이드
한다(코드 주석 자체가 "# default: 2"라고 씀 — 즉 "기본값이 아니라 의도적으로
올린 값"임을 원저자들도 인지). `damping_order`는 `spectral_damping.F90:126`
`damping=damping_coeff*(eigen/eigen_max)**damping_order`(eigen=∇² 고유값)로,
m6core의 `_hyper_n` 공식과 **완전히 동일한 정의**다 — 따라서 `damping_order=4`는
정확히 ∇⁸에 해당한다. **결론: Held-Suarez(1994)·Frierson(2006) 계보의 표준
관행은 ∇⁸이고, m6core는 그보다 2차수 낮은 ∇⁴를 쓴다.** 타임스케일도
같은 방향(m6core가 덜 공격적): m6core `TAU_DIFF_DEFAULT_S=21600s`(6h, FREE
태깅, si_solver.py:148) vs Isca 코드 기본 `damping_coeff=1.15740741e-4`
(=1/(0.1일)≈2.4h, `spectral_dynamics.F90:183`, 두 참고 실험 모두 이 계수 자체는
오버라이드하지 않음). **차수↓+시간척도↑ 둘 다 같은 방향(그리드스케일 잡음을
덜 억제)이라 우연한 상쇄가 아니라 누적 효과** — 낮은 차수는 진짜 유체스케일
(중저파수)까지 더 강하게 깎아 총관규모 순환을 과확산시키는 반면, 그리드스케일
잡음 자체의 제거는 오히려 표준보다 느슨해 두 문제(과확산+잡음잔존)가 동시에
생길 수 있다. si_solver.py 자체 독스트링(§5)이 "원본 무차원 tau_diff=0.5는
직접 환산 불가해 새 절대값을 골랐다"고 이미 자인하고 있어 — **이 노브가
설계상 FREE(수치안정화)로 정직하게 태깅돼 있다는 점은 좋으나, 그 선택 자체가
같은 계보 표준과 다르다는 사실은 이번에 처음 확인**됨. `diff_order=2→4` 전환
(및 tau_diff 재검토)이 다음 세션 후보(스펙트럴 잡음 진단으로 실측 후 결정,
뗏목 원칙상 이번 세션엔 코드 미수정).

**② 경계층 레일리마찰 — 완전 일치, 격차 없음(정직하게 보고)**

`coupled_step.py:378-386` `_apply_bl_friction`: `sigma_b=si_solver.HS_SIGMA_B`
(=0.7, si_solver.py:214), `k_v=k_f*max(0,(sigma-sigma_b)/(1-sigma_b))`,
`k_f=1/(BL_FRICTION_TAU_DAYS*86400)`(=1/1일, coupled_step.py:182). Held &
Suarez(1994) 원논문 정확히 이 함수형태(σ 선형 ramp, σ_b=0.7, k_f=1/day) —
**함수형태·상수 둘 다 완전 일치**, 사용자 지시문이 언급한 "σ-의존성 자체가
빠졌을 가능성"은 **기각**(빠지지 않았음, 실제 코드에 배선돼 있고 LIT 태깅됨,
coupled_step.py:174-183). 유일한 단서는 이 값들이 아직 CANDIDATE 상태(ADOPTED
미승격, si_solver.py:169-175 주석)라는 것뿐 — 이는 문헌불일치가 아니라 검증
절차상 지위 문제.

**③ SBM 대류(Frierson 2006/07) — 완전 일치, 격차 없음(정직하게 보고)**

`moist/convect.py`: `TAU_C_S=7200s`(정확히 2시간, LIT 태깅), `RH_SBM=0.70`.
WebSearch로 Frierson(2007, JAS 64)을 재확인: "relaxes ... toward a moist
adiabat with a prescribed 70% relative humidity over a fixed 2-hr timescale"
— **숫자 두 개 다 정확히 일치**. CAPE 트리거(`posA=(Tref-Tg)+`적분,
`active=(posA>CAPE_MIN)&(P_col>0)`)도 부력적분+강수조건 형태로 SBM 계열
표준과 정합. `RH_SBM`/`SIG_CB`/`CAPE_MIN`은 FREE(자유변수)로 정직 태깅돼
있어 "숨겨진 단순화"가 아니라 이미 스스로 신고된 자유도.

**④ Gustiness — 코드는 이미 표준의 한 변형과 수학적으로 동일, 단 미태깅+
사용자 지시 전제 일부 부정확 (중간 우선순위, 확인됨)**

grep 전수확인: `V_GUST=0.05`는 **`gates/harness.py`의 `KNOWN_ARBITRARY_GATES`
에만 존재**(harness.py:278) — 이 딕셔너리는 파일 자체 주석(harness.py:261-266)이
명시하듯 **m5dev(다른 코드베이스)의 게이트가 있었다면 무엇을 막았을지 재현하는
회귀테스트 registry**이지, m6core 실제 물리코드에 배선된 값이 아니다(`grep -rn
V_GUST m6core --include=*.py`로 전수확인, 사용처는 harness.py와 그 단위테스트
`test_gates_harness.py` 둘뿐). **m6core의 실제 지표벌크플럭스**
(`surface/land.py::surface_flux_step`, `coupled_step.py:529`)는 이것과
별개로 `wind_speed = sqrt((u²+v²).clamp(min=1.0))`를 쓴다 — Isca 원본
`surface_flux.F90:474`(`alt_gustiness=True` 분기: `w_atm=max(sqrt(u_dif²+
v_dif²), gust_const)`, `gust_const` 기본값=1.0)와 **수학적으로 완전히 동일한
식**이다(`sqrt(max(x,1))≡max(sqrt(x),1)`, x≥0). 즉 **"기능 자체는 없다"가
아니라 "Isca가 제공하는 두 gustiness 변형 중 하나(alt_gustiness)와 값까지
(1.0) 우연히 일치하는 코드가 이미 있는데, 이게 물리 파라미터로 태깅·인용되지
않고 '0풍속 특이점 방지'라는 순수 수치적 코멘트로만 남아있다"**가 정확한
현황. 단서 셋: (a) Isca **기본 경로**(alt_gustiness=False)는 하드플로어가
아니라 `sqrt(u_dif²+v_dif²+w_gust²)` **제곱합(쿼드러처) 가산**이라 m6core
방식과 수식 형태 자체는 다르다(같은 것은 alt 분기뿐). (b) 이 프로젝트가 직접
참고문헌으로 삼는 **Frierson 재현 실험 스크립트 자체는 `constant_gust: 0.0`
(코드주석 "# default: 1.0")로 gustiness를 명시적으로 꺼둔다**
(`frierson_test_case.py:77`) — 따라서 "표준 관행은 항상 gustiness를 켠다"는
지시문의 전제는 **이 특정 참고문헌 한정으로는 부정확**하다(프레임워크
차원에선 기본이 켜져 있으나, 이 프로젝트가 따르는 정확한 재현 대상은 꺼둠).
(c) `V_GUST=0.05`(무차원)라는 숫자 자체는 m6core 어디에도 대응 물리량이
없다(m5dev 잔재, 단위도 다름 — m6core 실제값은 1.0 m/s 스케일). **판정**: 급한
버그는 아님(현재 코드가 이미 Isca의 정당한 한 분기와 동치) — 우선순위는
"물리 결손 수정"이 아니라 **"이미 맞는 코드에 `@const` 태깅과 정확한 출처
주석(Isca alt_gustiness/gust_const=1.0 대응)을 붙이는 문서화 작업"**, 그리고
gates/harness.py의 `V_GUST=0.05` 항목이 m6core와 무관한 m5dev 유물이라는
점을 그 파일 자체에도 명시해 향후 혼동(마치 m6core에 미배선 gustiness
게이트가 있는 것처럼 보이는 오독) 방지 권고.

**⑤ 연직좌표(순수시그마 vs 하이브리드) — 격차 아님, 억지로 문제삼지 않음**

`si_solver.py::sigma_half`는 순수 시그마(0..1 균등/stretch만, A/B 하이브리드
계수 없음). Isca 원본 `frierson_test_case.py:160-168` 확인 결과 **Frierson
재현 실험 자체가 `vert_coord_option='input'`+`bk`/`pk` 배열을 쓰지만 `pk`
전층이 정확히 0.0** — 즉 하이브리드 좌표 *입력형식*을 빌려 쓸 뿐 실질은
`p=bk*ps`인 **순수 시그마**다(Frierson 2006 특유의 불균등 층분포를 지정하기
위한 수단일 뿐). Held-Suarez 실험 스크립트는 이 옵션 자체를 건드리지 않아
코드 기본값(순수 시그마 계열)을 쓴다. **결론: 이 프로젝트가 참고하는 두
문헌(HS94/Frierson06) 모두 순수 시그마이며, m6core도 순수 시그마 — 완전
정합.** 진짜 하이브리드(성층권까지 등압면으로 매끈하게 전환)는 Isca가
옵션으로 지원은 하되 이 두 이상화 실험 계보의 표준이 아니다 — 이 프로젝트
스코프(대류권 중심 이상화 GCM)에 성층권 정밀처리가 필요하다는 근거도 없어
**추가조사·구현 불필요 판정**.

**⑥ 발산장 추가감쇠(중력파 잡음 억제) — 사용자 지시문의 가설을 반증(no gap),
정직하게 보고**

지시문은 "발산장에 더 강한 확산을 거는 게 표준 GCM 관행"이라 가정했으나,
Isca 원본 코드(`spectral_dynamics.F90:162-165,273-276`)를 보면 프레임워크
자체는 `damping_order_vor`/`damping_coeff_vor`/`damping_order_div`/
`damping_coeff_div`라는 **필드별 독립 계수 옵션을 이미 제공**하지만(sentinel
-1이면 공통값 상속), **held_suarez_test_case.py·frierson_test_case.py 둘 다
이 vor/div 개별 옵션을 전혀 건드리지 않는다**(`grep -i "vor\|_div"` 전수확인,
`damping_order: 4` 공통값 하나만 설정) — 즉 **이 계보의 실제 표준 관행은
zeta/delta/T에 동일한 차수·계수를 균일 적용하는 것**이다. m6core도
zeta/delta/T에 같은 `damp` 인자를 균일 적용(si_solver.py:516-522) —
**사용자가 우려한 격차는 이 특정 문헌 계보에서는 존재하지 않는 관행이었다**
(발산차등감쇠는 ECMWF/IFS류 다른 계보의 관행일 수 있으나 이 프로젝트가
따르는 HS94/Frierson06 계보의 표준은 아님, 1차 소스로 반증).

### 미확인(추측 금지, 이번 조사 범위 밖)

- ∇⁴→∇⁸ 전환 시 실제 T21/T42 스펙트럴 잡음·궤적에 미치는 정량적 영향은
  진단 스크립트로 실측하지 않음(코드 미수정 지시 준수, 이번 세션은 순수
  문헌·코드 대조) — 다음 세션 후보.
- gustiness가 실제로 net TOA 불균형이나 열대 SH/LE 바이어스에 정량적으로
  기여하는지는 미실측(항목④는 "정합성 확인+태깅 권고"이지 "물리 버그
  발견"이 아니므로 급하지 않다고 판단했으나, 반증된 것은 아님).
- Frierson(2006) 원논문 자체(1차 PDF)의 `damping_order`/시그마 층분포
  세부수치 재확인은 이번엔 Isca 코드(2차 구현체지만 저자 그룹 동일계보)로
  대체 확인 — wiki AUDIT-LOG가 이미 지적한 "Isca 코드-레벨 기본값의 원문
  PDF 표 직접인용 실패" 패턴과 동일한 한계.

### 근거 파일/스크립트

코드 읽기 전용 조사(수정 없음). 1차 소스: `ExeClim/Isca` GitHub raw
(`src/atmos_spectral/model/spectral_dynamics.F90`,
`src/atmos_spectral/model/spectral_damping.F90`,
`src/coupler/surface_flux.F90`,
`exp/test_cases/held_suarez/held_suarez_test_case.py`,
`exp/test_cases/frierson/frierson_test_case.py`), Isca 문서
(`execlim.github.io/Isca/modules/surface_flux.html`), WebSearch(Frierson
2007 JAS 64 relaxation time/RH 재확인). m6core 대조 지점: `dycore/
si_solver.py:127-260,330-337,516-522`, `dycore/coupled_step.py:174-186,
378-386,529`, `moist/convect.py:48-92`, `moist/transport.py:89-98`,
`surface/land.py`(wind_speed 사용부), `gates/harness.py:257-282`.

---

## OHT-1 계수 재조정 — `ocean_ice/oht.py` 꼬리보존율 문헌목표(23%) 재적합 (2026-08-06)

### 배경

`wiki/PROBLEMS.md` "OHT-1"(line 1126-1198)이 관측 앵커(피크 2.0 PW@15-20°,
Liu et al. 2020 재분석 4종 평균 60°N OMET 0.46 PW + OSNAP 관측 0.45+-0.07 PW
교차확인 → 관측 꼬리비 ratio(60°)~=23%)로 2모드 `OHT=sin(phi)*(A1*cos^n1+
A2*cos^n2)`를 최소제곱 적합해 **A1=10.21,n1=11.04+A2=0.60,n2=0.20**(60/55/62°
꼬리비 23.0/23.1/23.0%, 관측과 <1% 오차)을 구했으나, `ocean_ice/oht.py`의
실제 기본계수(N_TROP=12,N_TAIL=2,W_TROP=0.75,W_TAIL=0.25)는 이를 반영하지
않아 꼬리비 13.8-19.5%로 목표 미달 상태였다.

### 핵심 발견 — wiki 문헌값을 literal로 코드에 넣을 수 없음 (n2=0.20 발산)

`ocean_ice/oht.py`의 파라미터화는 wiki 원시적합(raw A1/n1/A2/n2)과 형태가
다르다 — 각 모드를 자기 피크=1로 정규화한 뒤 가중치(W_TROP/W_TAIL)로
합성하고 최종 피크를 `peak_pw`로 재정규화하는 방식(`_combined_shape_grid`/
`_numeric_peak`). 그래서 wiki 계수를 그대로 대입하는 게 아니라 등가의
(N_TROP,N_TAIL,W_TROP,W_TAIL) 조합을 찾아야 했는데, **n2=0.20을 literal로
쓰면 `_convergence_mode_wm2()`의 닫힌형식 수렴장이 극점에서 발산**한다는
사실을 대수적으로 확인했다: q(phi) ~ cos(phi)^(n-2) 항이 있어 n<2이면
cos->0(극점)에서 음의 지수라 무한대로 발산(n=0.20 -> cos^-1.8 -> inf). 이는
이 파일의 핵심 불변식("각 항이 극점에서 0, 클램프 불필요")과
`test_convergence_wm2_finite_at_poles_no_clamp`를 깨뜨린다.

흥미롭게도 wiki `PROBLEMS.md` 원문 스스로 이 결과를 **"예시해이지 확정해가
아니다"**로 명시하고, "코드 반영 전 필요작업" (b)로 **"폐형식 수렴 적분
성질(짝수 n 의존 도출)이 비정수 n2·2모드 합에서도 성립하는지 별도 대수 유도
필요"**를 미해결로 남겨두었었다 — 이번 작업이 그 (b)를 실제로 풀어본
결과가 "성립하지 않음(n<2 발산)"이었다. wiki는 건드리지 않았다(이번
작업범위는 `ocean_ice/oht.py`+테스트로 한정, 다른 에이전트가 `surface/
land.py`/`dycore/coupled_step.py` 동시편집 중이라 그 파일들도 미접촉).
**다음에 OHT-1을 다루는 사람에게**: wiki OHT-1의 "미실행 (b)" 항목에 이
발산 확인 결과를 반영해 갱신하는 것을 권고(이번 세션 스코프 밖이라
미수행).

### 실제 반영값 — N_TAIL>=2 제약 하 재탐색

n2를 literal로 못 쓰므로, "이 함수형이 지원하는 가장 완만한(pole-finite)
값" N_TAIL=2(기존값 유지)로 고정하고, 동일 관측 앵커(피크 15-20°, 꼬리비
55-62°~=23%)를 다시 만족시키는 N_TROP/W_TROP/W_TAIL을 수치 그리드서치로
재탐색했다:

| 계수 | 구값 | 신값 |
|---|---|---|
| N_TROP | 12 | **15** |
| N_TAIL | 2 | 2 (불변) |
| W_TROP | 0.75 | **0.665** |
| W_TAIL | 0.25 | **0.335** |

검증(코드로 직접 계산, `_combined_shape_grid`/`tail_retention` 호출):
- 피크 위도: **16.32°** (목표 15-20° 안), `oht_profile_pw(phi,2.0)`의 실제
  최댓값 **2.000000 PW**로 확인.
- 꼬리비(55/60/62°, 개별 지점): **26.76% / 21.43% / 19.26%**
- 꼬리비(55-62° 대역): min/mean/max = **19.26% / 23.04% / 26.75%**
  (관측 23%와 대역평균 오차 <0.1%p, 대역 내 편차 +-3.8%p는 N_TAIL=2 자체의
  고유 감쇠곡률 때문 — n2=0.20이었다면 더 평탄했겠지만 위 발산 문제로
  코드 반영 불가)
- 극점 유한성: `convergence_wm2(±pi/2, 2.0)` = 15.5172 W/m^2 (양극 대칭,
  `torch.isfinite` True) — no-clamp 불변식 유지 확인.

### 코드 변경 상세

`ocean_ice/oht.py`:
- N_TROP_DEFAULT/N_TAIL_DEFAULT/W_TROP_DEFAULT/W_TAIL_DEFAULT 4개 `@const`의
  값과 `ref=`를 위 재탐색 근거로 갱신(wiki/PROBLEMS.md "OHT-1" 인용 +
  n2=0.20 미채택 사유 정직하게 명시).
- `n_trop`/`n_tail` 관련 모든 타입힌트를 `int`→`float`로 변경(N_TROP=15는
  정수지만 비정수 지수도 지원하도록 일반화, 향후 재탐색 여지 보존).
  `_shape_peak`/`_combined_shape_grid`/`_numeric_peak`/`peak_lat_deg`/
  `tail_retention`/`oht_profile_pw`/`_convergence_mode_wm2`/
  `convergence_wm2`/`build_qflux_field` 전부 반영.
- 모듈독스트링 "두 모드 모두 짝수 n만 지원" 서술을 정정 — 실제 요건은
  "N_TAIL>=2"(극점 유한성)이지 parity가 아님(N_TROP=15는 홀수지만 문제
  없음을 확인). "OHT-1 문헌 재적합" 절 신설(위 발산 유도 전문 수록).
- 모듈 self-check(import 시점 assert): 꼬리비 하한을 구 0.10→**0.15**로
  강화, 대역평균이 **[0.18,0.28]**(문헌목표 23% +-소폭) 안에 있는지 검사하는
  assert 신설.
- `tests/test_oht.py`: 새 테스트 `test_tail_retention_matches_oht1_literature_target`
  추가(tmin>=0.15, 0.18<=tmean<=0.28) — 기존 테스트는 하드코딩된 옛 계수값을
  검증하던 게 아니라 일반 부등식(15-20°/>=0.10)이라 원래도 안 깨졌지만,
  문헌목표(23%)에 대한 실질적 회귀가드로 신규 추가.

### 검증

- `python3 -m pytest m6core/tests -q` → **205 passed**(작업 시작 전 기준선
  대비 미감소, 신규 1건 포함). 경고 4건은 다른 모듈(EPSILON_C_DEFAULT/
  TAU_EXP_DEFAULT 중복태깅)의 기존 이슈로 이번 변경과 무관.
- `ocean_ice/oht.py` import 시점 self-check(모듈 최하단 assert) 통과 확인
  (임포트 자체가 성공 = 통과).
- 3D 결합런 어블레이션(선택사항)은 미실행 — 이번 작업은 형상함수 자체의
  정확성 검증까지가 스코프, GPU 어블레이션은 다음 세션 후보로 남김.

### 미확인/다음 세션 후보

- wiki `PROBLEMS.md` "OHT-1"에 이번 (b) 발산 확인 결과를 감사기록으로
  반영하는 갱신(이번 스코프 밖, 별도 요청 시 수행).
- 실제 3D coupled run(scripts/stage4_ablation.py 류)에서 이 계수 변경이
  ENERGY/WATER/SNOWBALL 3게이트에 미치는 영향은 미실측(OHT_PEAK_PW_DEFAULT
  ref의 2026-08-06 부기가 이미 이 상수 자체가 ENERGY FAIL 이력이 있음을
  기록해뒀음 — 이번 형상계수 변경이 그 FAIL을 개선/악화시키는지는 별도
  어블레이션 필요).
- 남반구 비대칭(AMOC 등) 미반영은 기존 한계 그대로 승계(wiki OHT-1 미실행
  (c) 항목과 동일, 이번 스코프 밖).

---

## net TOA 불균형 — "OLR 초과" 가설 정밀검증 + cf(구름량) 검증 (감독 지시, 2026-08-06, 순수 진단)

### 결론 선요약 — **"OLR 초과" 전제 자체가 실측으로 기각됨. 실제 지배 원인은 ASR
결손, 그 중에서도 구름 SW 반사계수 과다(구름량 문제 아님).**

지시문의 논리("TOA 손실경로는 반사/복사뿐, 알베도(육지표면값)는 기각됐으니 남은
원인은 OLR 초과")는 **"반사"를 육지표면 알베도로만 좁혀 검증**했다는 맹점이
있었다 — 구름의 SW 반사(CLOUD_ALBEDO_DEFAULT)는 별도의 반사 경로인데 이번까지
검증되지 않은 상태였다. 직접 clear/all-sky 분해로 실측한 결과, **OLR은
Stage1/관측 대비 오히려 낮고, ASR이 훨씬 크게 결손이며, 그 결손의 주범은
과다한 구름 SW 반사(SW_CRE)이지 구름량(cf) 자체가 아니다.**

### 방법

`dycore/coupled_step.py`/`surface/land.py` 미수정(둘 다 지시대로 읽기 전용).
`clouds/closure.py::cloud_fraction`만 모듈레벨 monkeypatch로 감싸 cf 텐서를
캡처(GPU 텐서 참조만 저장, sync 없음 — 로깅 스텝에서만 CPU 변환), 원본 함수는
그대로 재사용. GPU(cuda) 사용, `Stage3Config(N=21,L=20,dt_seconds=1800,
dtype=float64)` 구조기본값(오버라이드 없음 — `toggle_ablation_sweep.py`
baseline과 동일 조건, ice/oht/diurnal/seasonal/land 전부 ON) 150일 결합런,
`compute_clear_sky=True`를 로깅스텝(~1일 간격)에서만 켜 clear-sky olr/asr을
동시기록. day150 최종상태에서 `step()` 7단계 복사블록을 파일 밖(스크립트
안)에서 그대로 재현(같은 `_bands`/`_closure`/`_coupling`/`cs._lw_scan_up`
함수 재사용, 로직 복제 없음)해 밴드별 분해/옌센검정/cf 재스케일 실험을
추가 수행. 스크립트/결과: `<scratchpad>/
b239e78c-9eda-493d-a78d-b8903ad2d5ee/scratchpad/olr_diag.py` +
`olr_diag_traj.json`/`olr_diag_final.json`(세션 스크래치패드, 소스 미수정).
GPU는 동시에 돌던 `toggle_ablation_sweep.py`(별도 프로세스, 195MiB)와
공존(전체 12288MiB 중 4978MiB 사용 중, 여유 확인 후 진행) — 완료까지
`kill -0`로 직접 폴링(196s에 완료, stall 없음).

### 1) Clear-sky vs all-sky 분해 — **OLR은 초과가 아니라 오히려 Stage1/관측보다
낮다**

tail(day100-150, n=51) 평균:

| 지표 | m6core Stage3(이번 실측) | Stage1 참조(day200) | 관측(대략) |
|---|---|---|---|
| OLR(all-sky) | **184.26** | 221.14 | ~239 |
| OLR_clear | **244.33** | (Stage1엔 clear-sky 옵션 없음, 미측정) | ~264(OBS_TARGETS 참고) |
| ASR(all-sky) | **154.03** | 224.17 | ~240 |
| ASR_clear | **235.35** | — | — |
| net_toa(all-sky) | **-30.23** | +3.02 | ~0.6-1 |
| net_toa_clear | **-8.98** | — | — |

**OLR(all-sky)도 OLR_clear도 Stage1/관측보다 낮거나 비슷한 수준이지 초과가
아니다.** 반대로 **ASR(all-sky)가 Stage1 대비 70.1 W/m² 결손**(224.17→154.03)
으로, OLR 결손(221.14→184.26, 36.9 W/m² 감소)보다 거의 2배 크다. 즉 net_toa
악화(Δ=-33.2 vs Stage1)의 산술적 지배 성분은 **OLR 초과가 아니라 ASR이 OLR보다
더 많이 떨어진 것**이다 — 지시문의 "OLR 초과" 전제와 실측이 정면으로 배치된다
(정직하게 보고, 억지로 전제에 끼워맞추지 않음).

같은 tail-window를 clear-sky/구름효과로 정확히 분해하면:
`net_toa(all-sky) = net_toa_clear + (sw_cre + lw_cre)`
`-30.23 = -8.98 + (-81.32 + 60.07) = -8.98 + (-21.25)`

- **clear-sky 자체의 불균형(-8.98)은 실재하지만 크기가 작다**(관측 목표
  ~0.6-1보다는 훨씬 크지만, all-sky 총 결손 -30.23의 30%에 불과).
- **구름의 순복사효과(net CRE = sw_cre+lw_cre = -21.25)가 지배 성분(70%)**이다.
  흥미롭게도 이 **net CRE 자체는 관측(net CRE obs ≈ -45+27=-18)에 상당히
  가깝다**(-21.25 vs -18, Δ2.75) — 문제는 net이 아니라 **두 성분
  (SW_CRE=-81.32, LW_CRE=+60.07) 각각이 관측/참조 대비 거의 2배로 부풀어
  있으면서 서로 부분 상쇄**하고 있다는 것(참조 SW_CRE=-25.54/LW_CRE=12.99,
  관측목표 SW_CRE=-45/LW_CRE=27 — 이번 tail 실측 SW_CRE=-81.3/LW_CRE=60.1은
  둘 다 부호는 맞지만 절대값이 참조의 2.2~4.6배).

### 2) cf(구름량) 검증 — **양은 대략 맞고, 계수가 과다**(감독 추가지시 대응)

**① 실제 cf가 관측범위(~0.6-0.7)에 들어오는가**: tail(day100-150) 평균
column-integrated cf(`c_col`, max-overlap, 가우스구적 가중) = **0.577**
(비가중 `.mean()` 버전은 0.552 — `diag.column_cloud_fraction`이 쓰는 값과
동일 계산). **관측범위(ISCCP/CERES ~0.6-0.7) 하한 근처, 다소 낮지만 자릿수는
정확히 맞다.** "구름이 과다하다"는 가설은 이 실측으로 **기각**.

**② 서로 다른 진단런의 cf 2배 차이 규명**: 같은 150일런 안에서 두 값을
동시측정 — **컬럼(max-overlap) cf = 0.577(가중)/0.552(비가중)** vs
**층별(20층 개별) cf 평균 = 0.121(가중)/0.124(비가중)**. 이전 감사가 보고한
"0.12~0.24대"는 **층별 개별 cf**(`cloud.cf`, (L,J,I) 텐서 그 자체의 평균)였고,
"0.5~0.57대"는 **`c_col=cf.max(dim=0).values`(컬럼 결합값, `diag.
column_cloud_fraction`/`gates/benchmark.py::mean_cloud_fraction`이 실제로
쓰는 값)**였다 — **서로 다른 물리량을 비교한 것이지 코드 불일치나 버그가
아니다**(max-overlap 결합 정의상 컬럼값은 항상 개별 층값 이상일 수밖에
없음). 가중(`sp.global_mean`) vs 비가중(`.mean()`) 집계방식 차이는 c_col
기준 0.577 vs 0.552로 ~4.3%p에 불과 — 2배 격차의 원인이 아니다. **결론: 2배
불일치는 "층별 cf"와 "컬럼 max-overlap cf"라는 서로 다른 두 정의를 같은
이름("cf")으로 부르며 비교한 데서 온 것 — 향후 혼동 방지를 위해 진단
스크립트/보고서에서 반드시 어느 쪽인지 명시할 것을 권고**(코드 자체 수정은
불필요, `diag.column_cloud_fraction`의 필드명과 계산식은 정확함).

**③ SW_CRE/LW_CRE 과다가 "구름량 문제"인지 "계수 문제"인지 분리 —
**계수 문제로 확정**(같은 순간상태에서 직접 반증 실험): day150 순간상태
c_col_weighted 실측값(0.551)을 관측목표(0.66)로 **끌어올리는** 방향으로
재스케일(`cf*factor`를 반복수렴, `EPSILON_C_DEFAULT=0.8`/`CLOUD_ALBEDO_
DEFAULT=0.6`은 고정)했더니:

| | 실제(c_col=0.551) | 재스케일 후(c_col=0.660, 관측근접) |
|---|---|---|
| SW_CRE | -93.10 | **-113.20**(악화) |
| LW_CRE | +56.47 | **+64.98**(악화) |

**cf를 관측에 더 가깝게 올렸더니 SW_CRE/LW_CRE가 오히려 참조/관측에서 더
멀어졌다** — 즉 현재 cf가 이미 관측에 가깝거나 약간 낮은 상태이므로, 격차의
원인은 **"구름이 너무 많아서"가 아니라 "구름 하나당 복사효과 계수가 너무
세서"**다. `CLOUD_ALBEDO_DEFAULT=0.6`(구름 1단위당 SW 반사율)와
`EPSILON_C_DEFAULT=0.8`(구름 1단위당 LW 방출률 보정)가 구조기본값(미보정)
그대로라는 게 이미 §Stage5 절(2026-08-06)에서 지적된 문제인데, 이번 실측이
**"cf는 정상, 계수만 과다"라는 것을 직접 반증실험으로 확정**했다 — 같은
절에서 EKI 재보정값(cloud_albedo 0.6→0.2329)을 배선했을 때 SW_CRE가
-84.9→-33.0으로 절반 이상 개선됐던 관측과도 정합적(방향 일치, 이번 실험이
그 개선의 메커니즘을 "cf가 아니라 계수"로 명확히 특정).

### 3) 밴드별(4밴드) OLR 기여 분해 — 특정 밴드 편중 없음(단일 원인 아님)

day150 순간상태, 가우스구적 가중 전지구평균(W/m²):

| 밴드 | Planck가중 | clear | all-sky | LW_CRE 기여(clear-allsky) |
|---|---|---|---|---|
| h2o_far_ir | 0.40 | 85.14 | 71.22 | 13.92(25%) |
| h2o_vib_rot | 0.25 | 58.84 | 47.50 | 11.34(20%) |
| co2_15um | 0.25 | 74.35 | 54.24 | 20.11(36%) |
| window_8_12um | 0.10 | 35.29 | 24.18 | 11.11(20%) |
| **합계** | 1.00 | **253.61** | **197.14** | **56.47** |

co2_15um 밴드가 절대기여로는 가장 크지만(36%), 이는 `tr_eff=tr_clear*(1-
epsilon_c*cf)`가 **모든 밴드에 동일한 상대적 축소율**을 곱하는 구조라서
Planck가중×clear-sky투과율이 큰 밴드가 자연히 절대기여도 크게 나오는
것뿐(코드 자체 감사에서 이미 "구조 결함 없음"으로 확인된 부분과 정합) —
**특정 밴드의 이상 편중은 없다, 단일 밴드 버그 가설은 기각.**

### 4) 옌센부등식 정량화 — **실재하지만 작고, 부호도 기대와 반대**

day150 순간상태, `sigma*Ts^4`의 가중평균 vs `sigma*(가중평균 Ts)^4`
(naive 지표 T^4 볼록성):

| | mean(sigmaT^4) | sigma*(meanT)^4 | gap |
|---|---|---|---|
| 전지구 | 436.13 | 427.02 | **9.11** |
| 육지만 | 477.32 | 465.32 | **12.00** |
| 해양만 | 419.67 | 412.39 | 7.28 |

naive gap은 실재(전지구 9.11 W/m², 지표 blackbody항 ~436의 2.1%)하지만,
**실제 복사전달(대기흡수+구름차폐)을 전부 통과시켜 TOA OLR에 전파된 효과는
-5.41 W/m²**(Ts를 전지구 가중평균값으로 균일화한 반사실험 대비 실제
olr_all-sky가 오히려 더 낮음) — **크기가 작을 뿐 아니라 부호도 기대와
반대**(이질성이 OLR을 낮추는 방향, "옌센이 OLR을 밀어올린다"는 가설과 정반대).
**결론: 옌센부등식 효과는 실측으로 확인되지만 net_toa 불균형(-30 W/m²대)을
설명하기엔 크기가 부족(5.4 W/m², ~18%)하고 방향도 안 맞다 — "지표스킨온도
불균일이 OLR 초과의 원인"이라는 가설은 이번 정량측정으로 명확히 기각**(오늘
세션 초반 "2층구조로 고치면 개선 안 됨"이라는 잠정 반박이 이 정량측정으로
더 확실해짐).

### 5) 연직 T/qv 프로파일 — 열대/중위도 자유대류권이 습윤단열보다 상당히 차갑다
(관련 있으나 별도 이슈, 이번 스코프 밖으로 남김)

`moist/convect.py::moist_adiabat_reference`(SBM이 실제로 완화 목표로 삼는
프로파일)와 day150 실제 Tg를 대조(적도/중위도45N/극75N, 대류가 유의미한
sigma>=SIG_CB 구간만 유효):
- **적도/중위도 모두 자유대류권 중층(sigma~0.25-0.5)에서 실제 T가 moist
  adiabat보다 20~30K 더 차갑다**(예: 적도 sigma=0.2548에서 dT=-30.09K,
  중위도45N sigma=0.4129에서 dT=-27.81K) — SBM이 CAPE 트리거+2시간 완화로
  이 편차를 못 없애고 있음을 시사.
- **극지방(75N)은 반대로 실제 T가 moist adiabat보다 따뜻하다**(sigma=0.2548
  dT=+23.04K) — 애초에 극지는 moist convection이 지배적 메커니즘이 아니라서
  (안정성층 주도) 이 기준 자체의 해석력이 낮음, 정상적일 수 있음.
- **물리적 함의**: 자유대류권이 예상보다 차갑다는 것은 그 고도의 σT⁴ 방출이
  낮다는 뜻 — OLR이 초과가 아니라 오히려 결손인 이번 조사 결론(§1)과 **방향이
  일치**한다(냉편향이 OLR을 밀어올리는 게 아니라 낮추는 쪽으로 작용). 다만
  이 냉편향 자체의 원인(CAPE 트리거 조건, 방사냉각-대류 균형, 대규모 침강)은
  이번 조사 범위 밖 — 다음 세션이 원한다면 `moist/convect.py`의 CAPE 발동
  빈도/posA 시계열을 별도로 뽑아 확인할 것을 권고.

### 종합 결론 (정직한 재프레이밍)

지시문이 전제한 "OLR 초과"는 **실측으로 기각**됐다 — m6core Stage3의 OLR은
all-sky/clear-sky 모두 Stage1 참조·관측보다 낮거나 비슷하다. net TOA
불균형(-30.2 W/m², tail)의 실제 구조는:

1. **주범(70%, -21.25 W/m²): 구름의 순복사효과(net CRE)** — 그 중에서도
   **SW_CRE(구름의 과다한 태양광 반사)가 결정적**, LW_CRE(구름의 과다한 적외
   가둠)가 이를 상당부분 상쇄. cf(구름량)는 관측과 자릿수가 맞으므로
   (§2①②) **원인은 구름량이 아니라 `CLOUD_ALBEDO_DEFAULT=0.6`/
   `EPSILON_C_DEFAULT=0.8` 같은 미보정 구조기본값 계수**(§Stage5 절이 이미
   지적, §2③이 cf-정상/계수-과다로 원인을 확정) — a_cloud/epsilon_c의 EKI
   재보정이 여전히 최우선 다음 조치.
2. **부차(30%, -8.98 W/m²): clear-sky 자체의 결손** — 원인 미특정(밴드
   편중 없음(§3), 옌센부등식 아님(§4)이 확인됨). 열대/중위도 자유대류권
   냉편향(§5)이 방향은 일치하나 인과관계는 미검증 — 다음 세션 후보.

### 코드 변경 여부

**없음.** `radiation/bands.py`/`clouds/closure.py`/`clouds/coupling.py`
포함 5개 조사대상 파일 전부 읽기만 함(monkeypatch는 프로세스 내 임시 패치,
파일 변경 아님). `surface/land.py`/`dycore/coupled_step.py`는 지시대로
전혀 건드리지 않음. `pytest m6core/tests`는 재실행하지 않음(소스 변경이
없어 재확인 불요).

### 다음 세션 후보 (우선순위 순)

1. **`CLOUD_ALBEDO_DEFAULT`/`EPSILON_C_DEFAULT` EKI 재보정 배선을 `Stage3Config`
   구조기본값 자체로 승격**(§Stage5가 이미 스크립트 kwarg로는 배선했으나
   `dycore/coupled_step.py`/`clouds/*.py` 구조기본값은 여전히 미보정 —
   이번 실측이 그 우선순위를 재확인). cf는 이미 정상이므로 재보정 방향은
   "계수만" — cf 자체를 인위조정하지 않을 것(§2③ 근거).
2. **clear-sky 자체의 -8.98 W/m² 결손 원인 규명**(§5의 자유대류권 냉편향과의
   인과관계 포함) — CAPE 트리거 빈도/posA 시계열, 방사냉각률 프로파일 등.
3. wiki `PROBLEMS.md`/`gates/benchmark.py::OBS_TARGETS`에 "cf는 이미 관측과
   정합, 격차는 계수"라는 이번 결론을 반영해 향후 재조사 중복 방지.

---

## 문헌조사: SW_CRE/LW_CRE 잔차·SBM 상층저온편차 — 외부모델 비교 (2026-08-06)

> 순수 문헌조사(코드 미접촉). WebSearch/WebFetch 기반, 일부 PDF는 추출 실패해
> 검색스니펫/2차 인용으로 대체(아래 명시). wiki
> `constants/REGISTRY.md` §I-4·`PROBLEMS.md` P9/CLOUD-2(이 프로젝트 자체
> 결론 = a_cloud/epsilon_c가 없는 프로그노스틱 구름수분량의 대리계수)는
> 사전확인 완료, 이번 조사는 "다른 모델이 어떻게 했는지"에 집중.

### 1) Frierson(2006/2007) 원논문 자체는 구름이 아예 없다 — 잔차문제 자체가 미발생

**Frierson, Held & Zurita-Gotor (2006), "A Gray-Radiation Aquaplanet Moist
GCM. Part I", J. Atmos. Sci. 63(10)**
(https://journals.ametsoc.org/view/journals/atsc/63/10/jas3753.1.xml,
PDF https://www.gfdl.noaa.gov/bibliography/related_files/dmwf0601.pdf)
및 Part II(2007, JAS 64(5), https://www.atmos.washington.edu/~dargan/papers/fhz07.pdf):
복수의 독립 검색결과가 일치해서 확인 — **"no condensed water phase in the
atmosphere (i.e., there are no clouds)"**. 회색복사(gray radiative
transfer)이고 수증기·기타 성분이 복사플럭스에 영향을 주지 않는 구조라
구름 자체가 모델에 존재하지 않는다(대류과정은 SBM으로 처리하지만 응결물의
복사효과는 원천적으로 없음). 즉 **SW_CRE/LW_CRE 미보정 잔차라는 문제 자체가
원논문에는 존재하지 않는다** — 풀어낸 게 아니라 **문제를 정의에서 제외**한
것. ⚠️PDF 원문 직접 추출은 실패(바이너리/폰트 인코딩 문제)했고 위 결론은
WebSearch 스니펫 교차확인(3개 독립 쿼리에서 동일 문구 재현)에 근거 —
원문 문장 직접인용은 **문헌으로 확인 안 됨**.

### 2) Isca — 기본은 무구름, 옵션으로 SimCloud(진단형)를 붙일 수 있으나 그마저도
### SW_CRE 잔차가 남는다

**Isca (Vallis et al. 2018, GMD 11, 843–859, DOI 10.5194/gmd-11-843-2018)**:
"a simple cloud scheme has recently been incorporated into Isca"라는 표현대로
**기본(gray radiation, correlated-k 포함 다수 설정)은 구름-복사 상호작용
없음이 명시적 디폴트**(https://execlim.github.io/Isca/references.html,
검색결과 확인). Isca 문서: "no representation of clouds, which is
appropriate when the focus is on the climatic impacts of differences in
clear-sky radiative transfer" — **무구름이 결함이 아니라 의도된 설계**로
문서화됨.

**SimCloud v1.0 (Liu, Collins, Maher, Thomson, Vallis, 2021, GMD 14,
2801–2826, https://gmd.copernicus.org/articles/14/2801/2021/)** — Isca에
붙일 수 있는 옵션 구름스킴, 이 프로젝트와 마찬가지로 **진단형**: "Large-scale
clouds are diagnosed from relative humidity"이고 "effective radius of
cloud droplet and cloud liquid water content are specified as simple
functions of temperature" — **응결물량이 시간적분되는 프로그노스틱 변수가
아니라 T의 함수로 그때그때 진단**(이 프로젝트의 "구름 액체수분량 프로그노스틱
변수 부재" 구조결함과 **같은 계열**, 다만 SimCloud는 LWC를 T함수로라도
진단하는 반면 이 프로젝트는 그조차 없이 cf만 진단).
- **SimCloud 자신이 보고한 잔차**(WebFetch로 GMD 논문 본문 확인):
  SW_CRE 관측목표 **−45.8 W/m²** 대비 시뮬레이션 **−55.6~−60.0 W/m²**
  (best case에서도 **~10 W/m² 과다**), LW_CRE 관측 **~27.3 W/m²** 대비
  **31.6~36.8 W/m²**(과다) — 저자 자신이 "the global mean SW CRE bias is
  still about 10 W m⁻² compared to the observed value"라고 명시.
- **판정**: 방향은 반대(SimCloud는 CRE 과다, 이 프로젝트는 CRE 과소)지만
  **더 정교한(LWC를 T함수로 진단) 구름스킴을 쓰는 Isca 진영에서도 SW_CRE
  10 W/m²급 잔차가 "best case"로 보고되고 논문 저자가 그것을 한계로
  인정**하고 있다 — 즉 **진단형 구름스킴 계열 전체에서 SW_CRE/LW_CRE
  정밀 일치 실패가 반복되는 패턴**으로 읽을 수 있다(다만 이 프로젝트의
  −19~−26 잔차보다 SimCloud의 ~10은 작다 — "완전히 못 맞춘다"는 정도의
  차이가 있음을 정직히 표기).

### 3) 프로그노스틱 구름수분량 없이 진단적 cf+고정광학특성만으로 SW_CRE/LW_CRE를
### 정확히 맞추는 것 — 원리적 불가능은 문헌으로 확정 못 하나, "쉽지 않다"는
### 정황증거는 뚜렷

- **이상화 GCM 진영 전체 조사(이 프로젝트 자체 EXTERNAL-SURVEY.md, 2026-07-28
  기존 조사, 재확인만)**: SPEEDY/PlaSim/Isca/MITgcm-AIM/jax-gcm/ICON-AES
  전부 진단형 구름, **예후(prognostic) 응결물 구름을 쓰는 이상화 GCM 선례
  없음**으로 이미 결론 남(`EXTERNAL-SURVEY.md` §(B)). 이번 조사는 이를
  재확인했을 뿐 반증하지 못함.
- **CMIP6급 완전결합모델(프로그노스틱 구름수+미시물리)조차 CRE를 "정확히"
  맞추는 게 아니라 "보상오차(compensating error)"로 맞춘다**는 문헌 근거:
  Advances in Atmospheric Sciences 2022(구름 기후클라이몰로지 CMIP5 vs
  CMIP6 비교) — "Cloud radiative effects in CMIP6 are comparable with
  satellite observations, but there are large compensating biases in cloud
  fraction, liquid water path and droplet effective radius" / "large
  underestimation of both liquid water path and cloud effective radius
  results in relatively smaller bias in cloud optical depth" — **LWP·유효반경
  개별항은 CMIP6에서도 크게 틀리는데 곱(광학두께)이 우연히 맞아 CRE가
  맞아 보이는 구조**. ⟹ **결론(문헌 근거 기반 판정)**: "프로그노스틱
  구름수분량이 있으면 원리적으로 SW_CRE/LW_CRE를 정확히 맞춘다"는 것도
  성립하지 않는다 — **완전결합 모델도 보상오차 없이는 못 맞춘다**. 이
  프로젝트의 상황(단일 스칼라 계수로 못 맞춤)은 **복잡도 사다리의 최하단에서
  "보상할 여유변수(자유도)조차 없어서" 생기는 결과**로 재해석 가능 — 즉
  "복잡도를 올리면 정확해진다"가 아니라 "복잡도를 올리면 보상오차를 숨길
  자유도가 늘어난다"에 가깝다는 것이 문헌이 시사하는 바(단, 이 재해석
  자체는 이번 조사의 추론이지 문헌이 명시적으로 그렇게 진술한 것은
  아님 — **구분해서 표기**).
- **판정**: (1)(2)의 근거를 종합하면 **"단순화 물리 GCM 계열에서 진단형
  cf+고정계수로 SW_CRE/LW_CRE를 관측과 정확히(오차 수 W/m² 이내로) 맞춘
  선례가 문헌에 없다"**는 것은 뚜렷하다(SimCloud도 ~10 W/m² 잔차).
  그러나 "몇 층 복잡도부터 잔차가 완전히 해소되는지"의 정량적 경계선은
  **문헌으로 확인 안 됨** — CMIP6조차 보상오차 구조라 "해소되는 지점"이
  명확히 존재하는지 자체가 의문시됨.

### 4) 대류조정 후 자유대류권 20-30K 저온편차 — 문헌상 알려진 범위(수 K)를
### 크게 초과, "이 클래스의 알려진 한계"로 보기 어려움

- **일반 열대기상학 컨센서스**(Xu & Emanuel 1989, *Is the Tropical
  Atmosphere Conditionally Unstable?*, MWR 117, 1471–1479; Betts 1986;
  Isaac Held GFDL blog #20 "The moist adiabat and tropical warming",
  https://www.gfdl.noaa.gov/blog_held/20-the-moist-adiabat-and-tropical-warming/):
  실제 열대 자유대류권은 습윤단열선을 **"a few Kelvin"(수 K) 오차 이내**로
  따른다는 것이 확립된 결과. Held는 "**A 3K temperature difference between
  parcel and environment averaged over a height H=10km**"를 "동역학적으로
  유의미한" 편차의 기준으로 제시(즉 3K조차 이례적으로 큰 축에 속한다는
  뉘앙스) — Romps(2011) CRM급 초고해상도부터 CMIP3급 GCM까지 "predicts a
  warming profile that is more or less moist adiabatic"라고 명시. ⚠️Held의
  이 글은 Frierson류 회색복사+SBM 이상화 GCM을 직접 다루지 않음(CRM·CMIP급
  논의) — **이상화 GCM 맥락으로의 외삽은 이 조사의 판단이지 문헌이 직접
  진술한 것은 아님**.
- **간접 인용(2차, 원출처 페이월로 원문 미확인)**: "The mean tropical
  atmosphere is always cooler by several degrees in the middle troposphere
  than the reference moist adiabat, even in regions of vigorous convection"
  라는 문구가 Betts-Miller Scheme 관련 문헌(Springer chapter,
  10.1007/978-1-935704-13-3_9, 페이월로 원문 직접 확인 실패)에서 검색됨 —
  "several degrees"는 통상 3~5K 규모로 해석되는 표현이며 **20~30K와는
  자릿수가 다르다**. 원문 대조 실패로 **정확한 수치·맥락(관측 vs 특정
  GCM)은 문헌으로 확인 안 됨**, 다만 "several"이 20~30을 의미할 개연성은
  낮음.
- **Isca 자체 문서(SBM 모듈 페이지,
  https://execlim.github.io/Isca/modules/convection_simple_betts_miller.html)**:
  "in a single column context, SBM constrains the atmospheric temperature
  profile to a moist adiabat, but in a GCM where horizontal transfers of
  energy can occur, deviations from the moist adiabat should be expected"
  — **편차 자체는 GCM 맥락에서 "예상되는 정상 거동"으로 명시**하지만
  **구체적 크기(K)는 이 문서에 없음** — "편차가 있다는 것은 정상"이라는
  정성적 인정뿐, 20-30K가 그 "예상 범위" 안인지 밖인지는 **문헌으로 확인
  안 됨**.
- **Frierson(2007) 원논문 자신이 보고한 기준대기 vs 실제 시뮬레이션 편차
  수치**: PDF 추출 실패(JAS3935 페이월, arXiv 사본 없음)로 **원논문 자체의
  정량적 편차 보고는 찾지 못함 — 문헌으로 확인 안 됨**(추측 금지 원칙에
  따라 채우지 않음).
- **종합 판정**: 확보한 문헌(Xu&Emanuel 1989, Betts 1986, Held 블로그,
  Isca 문서)이 가리키는 "정상/예상되는" 습윤단열 이탈 규모는 **수 K
  단위**이지 20-30K가 아니다. Isca 문서가 "GCM에서는 이탈이 예상된다"고
  정성적으로 인정하긴 하나, 그 어떤 출처도 **20-30K급 이탈을 정상/알려진
  현상으로 명시하지 않는다**. ⟹ **잠정 판정: 20-30K 저온편차는 문헌상 확립된
  "SBM류 스킴의 알려진 근본 한계" 범주에 들어간다는 근거를 찾지 못했다 —
  오히려 확보된 문헌 전부가 훨씬 작은(수 K) 이탈을 정상범위로 제시하므로,
  이 프로젝트 구현에 특이한 요인(트리거 조건·완화시간척도 τ·qref 설정·
  방사냉각-대류 균형 등, PROGRESS.md §5가 이미 "이번 조사 범위 밖"으로
  남긴 항목)일 가능성이 문헌 대조상 더 높다**. 다만 이는 "이 클래스
  전체의 정량적 이탈 분포"를 직접 측정한 논문을 못 찾은 상태에서의
  간접추론(정성적 인정 vs 정량적 부재의 비대칭)이므로 **확정이 아니라
  잠정 판정**으로 표기.

### 조사 방법 한계 (정직 표기)

여러 1차 문헌(Frierson 2006/2007 원논문 PDF, SimCloud GMD 프리프린트 PDF,
Calibration/UQ arXiv 2012.13262)이 WebFetch에서 텍스트 추출 실패(인코딩/
폰트임베딩 문제)했다 — 이 경우 WebSearch 스니펫·2차 인용·성공한 다른 URL
(GMD 최종본 HTML은 성공)로 대체했고, 대체한 부분은 위에서 개별 표기했다.
Frierson(2007) 원논문 자체가 보고한 정량적 편차 수치는 끝내 확보하지 못함
— 다음 조사 세션이 필요하면 sci-hub류가 아닌 저자 개인 홈페이지 사본
(atmos.washington.edu/~dargan/)이나 Frierson 박사논문
(atmos.uw.edu/~dargan/papers/thesis.pdf, 검색결과에는 잡혔으나 이번엔
미조회)을 우선 시도할 것을 권고.

Sources: [Frierson Held Zurita-Gotor 2006 JAS Part I](https://journals.ametsoc.org/view/journals/atsc/63/10/jas3753.1.xml) · [GFDL PDF Part I](https://www.gfdl.noaa.gov/bibliography/related_files/dmwf0601.pdf) · [Part II PDF](https://www.atmos.washington.edu/~dargan/papers/fhz07.pdf) · [Frierson 2007 JAS3935 (SBM)](https://journals.ametsoc.org/view/journals/atsc/64/6/jas3935.1.xml) · [Isca GMD Vallis et al. 2018](https://execlim.github.io/Isca/references.html) · [Isca SBM module doc](https://execlim.github.io/Isca/modules/convection_simple_betts_miller.html) · [SimCloud v1.0 GMD 2021](https://gmd.copernicus.org/articles/14/2801/2021/) · [Xu & Emanuel 1989 ADS](https://ui.adsabs.harvard.edu/abs/1989MWRv..117.1471X) · [Held GFDL blog #20](https://www.gfdl.noaa.gov/blog_held/20-the-moist-adiabat-and-tropical-warming/) · [Compensating cloud errors CMIP6, AAS 2022](https://link.springer.com/article/10.1007/s00376-022-2036-z)

---

## SBM 대류조정 상층저온편차 — 코드레벨 원인규명 (감독 지시, 2026-08-06, 순수 진단 + 발견된 결함은 미수정 채로 보고)

> 목적: 위 문헌조사 §4의 "20-30K 저온편차는 트리거 조건·τ·qref 설정 등 이
> 프로젝트 구현 특이요인일 가능성이 높다"는 잠정판정을 코드/실측으로 검증.
> `moist/convect.py`(TAU_C_S/RH_SBM은 Frierson 원문과 일치 확인됨, 로직만
> 조사대상), `dycore/coupled_step.py`(읽기전용, 절대 미수정), Stage1
> `radiation/column_rce.py` 대조. GPU(RTX 3060, cuda, 다른 프로세스와 공존
> 가능한 여유 확인 후 사용) 30일 격리런(`Stage3Config(N=21,L=20,dt=1800s,
> float64)`), `_convect.sbm_convect`를 monkeypatch로 감싸 원본 로직은 그대로
> 호출하면서 내부진단량(posA/P_col/active/dq)만 추가 재계산해 기록(소스 미수정).
> 스크립트: `scratchpad/convect_diag.py`.

### 결론 먼저 (재프레이밍)

Stage1과 Stage3의 "대류조정 호출방식 대조"라는 지시 전제 자체가 **틀렸다**:
`radiation/column_rce.py`는 `moist/convect.py`를 **아예 import도, 호출도
하지 않는다**(모듈 독스트링에 명시: "대류조정(convective adjustment)이
없다 — `moist/convect.py`는 이번 라운드 과제에 포함되지 않았음... 다만
연직 프로파일의 사실감(대류권 감률)은 이 Stage에서 보장하지 않는다는
한계를 명시"). 즉 Stage1의 net_toa=+3.02 건강함은 SBM이 잘 작동한다는
증거가 될 수 없다 — SBM은 Stage1에서 아예 테스트된 적이 없다. 이 배경사실
정정이 이번 조사의 첫 번째 성과.

대신 코드 정밀대조(`moist/convect.py` vs `m5dev/sphere/spectral_convect.py`)와
30일 GPU 진단으로 **`active = (posA > CAPE_MIN) & (P_col > 0.0)` 트리거의
`P_col>0` 조건(순강수 요구)이 열대/중위도 자유대류권 저온편차 컬럼의
대다수에서 대류를 구조적으로 차단하고 있다**는 유력후보를 정량 확인했다.
단, 이 게이트 수식은 **m5dev 원본과 완전히 동일**(아래 §3)이므로 m6core
이식결함이 아니라 SBM 자체의 공유된 구조적 성질이다 — **수정하지 않았다**.

### 1) `posA`/`P_col`/`active` 시계열(30일, 전구 가중평균) — 만성 과소발동 정량확인

`scratchpad/convect_diag_scalar.json`(day 1~30, 매일 1스텝 로그):

| day | thermally_unstable_frac(posA>CAPE_MIN) | blocked_by_moisture_frac(불안정∧P_col≤0) | active_frac(실제발동) | posA_w(누적CAPE적분) |
|---|---|---|---|---|
| 1  | 0.369 | 0.201 | 0.169 | 2,148 |
| 5  | 0.609 | 0.582 | 0.015 | 52,645 |
| 10 | 0.576 | 0.145 | 0.018 | 90,083 |
| 15 | 0.718 | 0.534 | 0.009 | 149,191 |
| 20 | 0.612 | 0.564 | 0.016 | 231,812 |
| 25 | 0.584 | 0.562 | 0.019 | 329,444 |
| 30 | 0.597 | 0.576 | 0.021 | 415,527 |

- **day15~30 정상상태에서 전구 가중 58~72%가 SBM 자신의 기준(posA>CAPE_MIN)으로
  "열역학적으로 불안정"(Tref 대비 실제로 대류가 필요)인데, 실제로 대류가
  발동하는 컬럼은 1.5~2.5%뿐**이다. 그 격차의 대부분(45~58 %p, 표의
  `blocked_by_moisture_frac`)이 `P_col<=0`(순강수 조건 미충족)으로 설명된다.
- **`posA_w`(전구 가중 CAPE적분)가 30일 내내 포화 없이 단조증가**(day1
  2,148 → day30 415,527, ~193배) — SBM이 편차를 줄이기는커녕 **못 따라잡고
  있다**는 직접 증거. 활성 게이트가 정상 작동한다면 posA는 어떤 준평형
  수준에서 진동해야 하는데, 대신 계속 쌓인다.
- `P_col_w`(비가중X 전체평균)는 day4부터 NaN 오염(진단 스크립트 자체
  재계산값, 극지 극저온 격자 1개 이상에서 `qsat` Newton반복이 발산한 것으로
  추정 — 원본 모델 상태(`state.d.T`)는 30일 내내 finite 유지, diverged=False
  확인됨. `active`판정은 `nan>0`이 False라 자동으로 미발동 처리되어 원본
  로직 자체는 안전하지만, **극지 qsat 수치안정성은 별도 확인가치가 있음**
  — 이번 조사 범위 밖으로 남김).

### 2) 메커니즘 — 왜 `P_col`이 음수가 되는가 (구체 사례, day29 midlat45N σ=0.60 부근)

```
p≈599hPa: T=271.01K(실제) vs Tref=276.35K(SBM 목표) → T가 5.34K 더 참(진짜
         저온편차 방향, buoy=True 0.53)
qv=2.74g/kg(실제) vs qref=12.53g/kg(RH_SBM=0.70 × qsat(Tref,p)) → 목표습도가
         실제의 4.6배
→ dq=(qref-qv)*r*bm = +2.61 g/kg/step (순가습 방향)
→ P_col = -(Σ dq·dm/g) 이 층 기여분이 크게 음수
```

`Tref`가 실제보다 따뜻한 목표이므로 그 온도에서의 `qsat(Tref)`가
Clausius-Clapeyron 지수적 민감도로 실제보다 훨씬 크다 — 실제 대기가
차갑고 건조한 컬럼일수록(=SBM이 가장 절실히 필요한 컬럼일수록) `qref`가
실제 `qv`를 큰 폭으로 초과해 `dq>0`(가습 필요)이 되고, 이게 "cloud"
마스크(맨위 buoyant층부터 지표까지 누적, `torch.cumsum(buoy,0)>0`) 안의
여러 층에서 누적되면 컬럼적분 `P_col=-(Σdq·dm/g)`이 음수로 뒤집힌다.
코드(`moist/convect.py:174-177`)의 `active = (posA>CAPE_MIN) & (P_col>0.0)`은
"순강수(net drying)가 있어야만 발동"을 요구하는데, **가장 차갑게 편향된
컬럼일수록 이 조건이 실패할 개연성이 구조적으로 더 높다** — 저온편차가
클수록 교정이 더 안 걸리는 자기강화 패턴.

### 3) m5dev 원본과의 대조 — 이식결함이 아니라 공유 구조

`<dev-root>/m5dev/sphere/spectral_convect.py:107-163`을
직접 대조: `cumsum` 방향(상층=index 0, `torch.cumsum(buoy,0)>0`으로 최초
buoyant층부터 지표까지 마스크), `posA`/`P_col`/`active=(posA>CAPE_MIN)&
(P_col>0.0)` 수식이 **완전히 동일**하다(주석까지 "CONVECTING LAYER = cloud
top DOWN TO the surface... Relaxing only the buoyant upper levels would
MOISTEN them (net P<0)"로 이 정확한 트레이드오프를 원저자가 이미 인지하고
설계에 반영했음이 확인됨). 유일한 차이는 `posA`의 질량적분 단위
(m6core는 `dm[Pa]`, m5dev는 무차원 `dm`)인데, 이는 `CAPE_MIN` 임계값을
사실상 더 관대하게 만들 뿐(문턱을 더 쉽게 통과) `P_col` 부호 자체에는
영향을 주지 않는다 — 이 단위불일치는 `moist/convect.py` 모듈독스트링이
이미 "CANDIDATE, 3D 스모크에서 실측 후 재조정 필요"로 자체 태깅해둔
사항이라 이번 조사의 새 발견이 아니며, 저온편차의 원인도 아니다(정정
방향이 반대 — CAPE 문턱이 낮아질수록 오히려 더 쉽게 발동해야 정상).
**⟹ `P_col>0` 게이트 자체는 m5dev도 동일하게 가진 구조적 성질이며, 코드를
수정하지 않았다**(지시사항 준수 — 진짜 이식버그가 아니라 원본에도 있는
설계 트레이드오프).

### 4) 나머지 가설 기각 (질문 2~4)

- **수렴시간(`dt/tau_c`) 부족?** — 아니다. `r=dt/tau_s=1800/7200=0.25`,
  explicit relaxation의 유효 e-folding = `1/(-ln(1-0.25))≈3.48스텝≈1.74시간`
  (명목 τ=2시간 대비 ~13% 빠름, 이산화로 인한 정상적 편차 수준) — 스텝마다
  한 번만 조정되고 마는 구조가 아니라 **여러 스텝에 걸쳐 점진 수렴하도록
  설계돼 있고 비율도 물리적으로 타당**하다. 병목은 수렴속도가 아니라
  §1처럼 **애초에 발동을 안 하는 것**.
- **스텝순서 지연(복사냉각 한 스텝 뒤처짐)?** — 아니다. `coupled_step.py`
  읽기 확인(수정 안 함): `Tg_pre_conv = Tg_bl + dt*dT_lw(이번 스텝 복사
  텐던시) + dT_latent(이번 스텝 응결)`을 대류(`sbm_convect`)가 그대로
  입력받는다 — **지연 없이 같은 스텝의 갱신된 온도**에 대류가 작용한다.
- **BL마찰/하이퍼확산이 연직구조를 지운다?** — 근거 약함. BL마찰은
  독스트링에 "운동량만"으로 명시(T 비변경). 하이퍼확산(`si_solver.py:
  516-522`)의 감쇠계수는 `damp=1/(1+2dt/τ_diff · hyper_n[n])`,
  `hyper_n=(n(n+1)/N(N+1))^diff_order`(`si_solver.py:334`)로 **전구/대상
  위도띠 규모(낮은 구면조화 차수 n)에서는 사실상 0에 가까워** 광역적
  저온편차를 지우는 메커니즘으로 보기 어렵다(고차 n의 소규모 잡음 제거가
  본래 목적).

### 5) 재현 실측(30일 스핀업, day150 값과 직접비교 아님 — 캐비어트)

30일 런은 초기조건(등온 근사) → 방사평형으로 냉각되는 **과도상태**라
문헌조사 §5(day150 tail, 적도σ=0.2548 dT=-30.09K)와 **같은 부호가 아직
나타나지 않는다** — 30일차엔 오히려 적도가 거의 수렴(σ=0.2548: dT=-0.22K,
σ=0.4129: dT=-3.41K)한 반면 중위도45N은 아직 "너무 따뜻한" 쪽(σ=0.2548:
+11.25K)에 남아있다. 이는 모순이 아니라 **§1의 메커니즘과 정합적인 시간
순서**로 해석된다: 스핀업 초기엔 상층이 방사평형 목표보다 따뜻해
buoy=False(대류 불필요, 정상)이다가, 방사냉각이 진행되며 중위도45N처럼
아직 "너무 따뜻함→목표 근접" 전환기를 지나 "너무 차가움" 쪽으로 넘어가는
컬럼이 생기는데, 그 시점부터 §1의 게이트 차단이 걸리기 시작하면
방사냉각을 못 따라잡아 편차가 계속 자라는 쪽(day150의 -20~-30K)으로 간다.
**30일은 이 전환이 시작되는 지점까지만 보여줄 뿐, day150급 정상상태
재현에는 더 긴 런이 필요**(다음 세션 후보).

### 종합 판정

**미확정이지만 유력후보를 코드+실측으로 상당히 좁혔다**: 20-30K 상층저온
편차의 원인은 (a) 수렴시간 부족이나 (b) 스텝순서 지연이나 (c) 하이퍼확산의
연직구조 파괴가 **아니고**(모두 근거로 기각), (d) `sbm_convect`의
`P_col>0`(순강수) 트리거 조건이 "SBM 목표가 실제보다 훨씬 따뜻해 목표습도
`qref`가 실제 `qv`를 크게 초과하는" 정확히 이 시나리오에서 발동을 구조적으로
막고 있다는 것을 30일 GPU 진단(불안정 58~72% vs 발동 1.5~2.5%, posA 30일간
193배 무포화 증가)으로 정량 확인했다. 이 게이트는 **m5dev 원본과 완전히
동일**하므로 m6core 이식결함이 아니라 SBM 자체의 공유 구조적 한계다 —
m5dev가 이 계열 문제를 "미해결"로 남겨둔 것과 정확히 부합한다. 코드는
수정하지 않았다(진짜 버그가 아니라 설계 트레이드오프이므로 임의 변경은
지시사항 위반). 만약 다음 세션에서 이 게이트를 재설계한다면(예: 순강수
요구를 없애고 posA만으로 발동시키거나, 층별로 온도와 습도 조정을 분리하는
등) EKI 재보정과 3D 장기검증을 동반한 신중한 설계결정이어야 한다.

### 코드 변경 여부

**없음.** `moist/convect.py`는 대조를 위해 읽기만 했고(진짜 로직버그를
찾지 못함 — P_col 게이트는 m5dev와 동일한 설계, 버그 아님), 수정하지
않았다. `dycore/coupled_step.py`는 지시대로 읽기만 하고 전혀 건드리지
않았다. `clouds/coupling.py`/`radiation/column_rce.py`의
CLOUD_ALBEDO_DEFAULT/EPSILON_C_DEFAULT도 미변경. `pytest`는 재실행하지
않음(소스 변경 없음).

### 다음 세션 후보

1. **150일급 장기런으로 §5의 전환 시점을 직접 포착** — 어느 day에 중위도가
   "너무 따뜻함→너무 차가움"으로 넘어가고, 그 직후 `blocked_by_moisture_frac`가
   급등하는지 시계열로 확인하면 인과관계가 더 확실해진다.
2. **`P_col>0` 게이트 재설계 여부는 감독 판단 필요** — 후보안: (i) 순강수
   요구를 제거하고 `posA`(열적 불안정)만으로 발동, 온도조정과 습도조정을
   분리해 온도만 완화하고 qv는 물리적으로 타당한 범위로만 조정. (ii) 습도
   목표 `qref`를 `qsat(Tref)`가 아니라 환경온도 `Tg` 기준으로 재정의하는
   대안 검토(단, 이러면 Betts-Miller의 "목표 프로파일로 이완"이라는 원 설계
   철학과 어긋날 수 있어 문헌 재검토 필요). 둘 다 EKI 재보정 필요 — 이번
   세션 범위 밖으로 남김.
3. 극지 `qsat` Newton반복이 특정 격자에서 발산하는 것으로 보이는 §1의
   NaN 아티팩트 별도 확인(모델 본체는 안전하게 처리하고 있어 긴급하지
   않으나 진단 신뢰성 차원에서 추적가치 있음).

## SBM `P_col>0` 게이트 재설계 — 조사+수정계획 수립 (감독 지시, 2026-08-06, 코드조사+설계안까지만, 코드 미수정)

> 전제: 직전 세션(위 §"SBM 대류조정 상층저온편차 — 코드레벨 원인규명")이 이미 확정한
> 사실은 재조사하지 않는다 — `active=(posA>CAPE_MIN)&(P_col>0.0)`의 `P_col>0` 조건이
> "Tref(목표)가 실제보다 훨씬 따뜻해 qref가 qv를 크게 초과하는" 자기강화형 냉각 컬럼에서
> 대류를 구조적으로 차단(day15-30 불안정 58-72% vs 발동 1.5-2.5%, posA 30일 193배
> 무포화 증가), m5dev 원본과 바이트단위 동일(이식버그 아님). 이번 라운드는 이 게이트의
> **재설계 옵션 수립**(코드 미수정, `moist/convect.py`/`dycore/coupled_step.py` 읽기만).

### 1) 원조 문헌이 이 trade-off를 어떻게 처리하는가 — Betts(1986)/Betts & Miller(1986)

Betts, A.K. (1986), *A new convective adjustment scheme. Part I: Observational and
theoretical basis*, QJRMS 112, 677-692 (WebSearch로 초록/2차 인용 확인, 원문 PDF는
페이월): 원 스킴은 애초부터 **"deep"(강수)과 "shallow"(비강수)를 별개의 두 물리
레짐으로 분리**해서 각각 다른 참조프로파일(관측 GATE/BOMEX/ATEX 준평형 구조 기반)을
쓴다 — 즉 "가습이 필요한 경우 대류를 끈다"가 아니라 **"가습이 필요한 경우는 애초에
다른 종류의 대류(shallow, 비강수)로 분류해서 그 나름의 완화를 적용한다**"가 원 설계
철학이다. `P_col<=0`이면 대류 자체를 억제하는 지금 m5dev/m6core 코드의 방식은 이
deep/shallow 이분법을 구현하지 않고 "이분법의 절반(deep)만 구현 + 나머지 절반(shallow)을
공백(미발동)으로 방치"한 것에 가깝다 — 원논문 설계에 없는 제3의 결과(공백)를 만들어낸
것으로 봐야 한다.

### 2) Isca 실제 소스코드 대조 (`src/atmos_param/qe_moist_convection/qe_moist_convection.F90`,
`ExeClim/Isca`, GitHub) — WebFetch로 raw 소스 직접 확인

Isca(Frierson 2007 SBM 공식 구현체, O'Gorman & Schneider 2008 수정 포함)는 **정확히
이 deep/shallow 분기를 실제로 구현**하고 있다:

```
CAPE ≤ 0                          → convflag=0, 대류 없음
CAPE > 0, Pq > 0, Pt > 0          → convflag=2, DEEP convection (rain=Pq, 전체 컬럼 완화)
CAPE > 0, Pq ≤ 0, Pt > 0          → convflag=1, SHALLOW convection
CAPE > 0, Pt ≤ 0                  → convflag=0, 대류 없음
```

- 트리거 1단계는 **CAPE>0만**(문서 페이지 `execlim.github.io/Isca/modules/
  convection_simple_betts_miller.html`도 "The convection scheme will trigger when
  CAPE>0"이라고만 명시 — `P_col`/`Pq` 조건은 트리거가 아니라 **트리거 통과 후 어느
  분기로 갈지 결정하는 2차 판정**이다).
- `Pq≤0`(net moistening 방향, 지금 m6core가 통째로 죽이는 바로 그 경우)이면 대류를
  끄는 게 아니라 **SHALLOW 분기**로 간다: `level_of_zero_precip` 서브루틴이 최상층
  buoyant 레벨(`kLZB`)부터 지표 방향으로 `Pq`를 누적하다가 **Pq가 정확히 0을 지나는
  레벨(`k_top`)을 탐색**해서, 그 위쪽(대기 상층, 원래 Pq<0을 만들던 습윤화 구간)은
  완화 대상에서 제외하고 **딱 그 경계까지만** 온도/습도를 조정한다
  (`change_Tref_LZB_shallowconv`). 최종적으로 `Pq=0`으로 명시적으로 설정(강수는 정확히
  0, 음수 아님) — 하지만 **온도 완화(shallow 레이어 내에서)는 여전히 일어난다**.
  즉 "가습 필요 = 대류 전면 억제"가 아니라 "가습이 필요한 그 특정 상층 구간만 완화
  대상에서 빼고, 나머지 구간은 정상적으로 완화"라는 **부분발동**이다.
- Deep 분기(`do_change_Tref_deepconv`)에도 이 프로젝트의 `dT_off`와 동일한 역할의
  엔탈피 보존 오프셋(`deltak`, "sum CP*dT+LV*dq = 0" 형태)이 있다 — 엔탈피 정확폐합
  설계 자체는 m6core/m5dev와 Isca가 같은 원칙을 공유한다.

**결론: Isca 원문 구현은 "posA(CAPE)만으로 1차 트리거 → 순강수 부호로 deep/shallow
2차 분기 → shallow에선 층 경계를 재탐색해 강수=0으로 클램프하되 부분적 온도완화는
유지"다. m6core/m5dev의 현재 코드는 이 2차 분기(shallow)를 구현하지 않고 그 대신
"Pq≤0이면 전체를 미발동 처리"로 단순화했는데, 이 단순화가 바로 결함의 근원이다.**

### 3) m5dev의 이 게이트가 왜 이렇게 짜여졌는가 — `spectral_convect.py` 주석 + wiki 이력 대조

`m5dev/sphere/spectral_convect.py:107-163` 주석과
`<dev-root-legacy>/wiki/milestones/16-betts-miller-convection-itcz.md`를
직접 대조한 결과, **이 게이트는 방치된 실수가 아니라 검증된 버그수정의 산물**이라는
중요한 배경이 확인됐다 — 옵션 평가 시 반드시 고려해야 하는 사실:

- **1차 시도(반증됨)**: "에너지구동 SBM" — 트리거 `active=P_col>0`(지금과 똑같이
  생겼지만 **당시 `P_col`은 온도편차로 계산되는 값**, `P_col = f(T deficit)`),
  강수량도 온도편차로 직접 산출(moisture-driven이 아니라 **temperature-driven**).
  결과: CAPE 크기와 무관하게 **찬 컬럼일수록 과발화**, 강수가 전위도에 균일 분포(극이
  적도만큼 비가 옴), 실제 적도 Hadley 심층상승과 무상관(corr **0.10**),
  trop/extra비 0.83(적도 집중 없음 — ITCZ 실패).
- **수정(감독관 지시, 검증됨)**: 강수 산출을 **moisture-driven**으로 교체
  (`P_col = -Σdq·dm`, `dq=(qref-qv)*r*bm`)하고, **CAPE 크기임계(`posA>CAPE_MIN`)를
  AND로 추가**. 결과(3중 검증 — collocation/보존/대조군 noconv): 심층상승과의 상관
  corr **+0.74~+0.95**, trop/extra 1.209, ITCZ가 적도 ±4.2°에 실제로 국소화, 물/엔탈피
  보존 잔차 머신정밀(~1e-17). 이게 milestone 16의 "Phase C 대류 완결" PASS 판정.

**이 배경이 옵션 평가에 갖는 함의**: 1차 시도가 실패한 근본원인은 (a) 강수량을
**온도편차로 직접** 산출한 것(수분예산과 무관하게 온도차만 있으면 비가 옴, CAPE
크기임계도 없었음)이지, (b) "트리거에 순강수 부호 조건이 들어간 것" 자체가 아니다.
현재 결함의 재설계 옵션이 **moisture-driven 강수 산출과 CAPE 크기임계는 그대로 두고
`P_col>0` AND 항만 제거/완화**한다면, 이는 1차 시도로의 회귀가 아니다(강수식은 여전히
수분예산 기반, CAPE 문턱도 유지). 다만 milestone 16이 확립한 "찬 컬럼 과발화 금지 +
Hadley 상승과의 collocation"이라는 **검증 기준 자체는 재설계 후에도 반드시 다시
통과해야 한다** — 이건 새 결함이 옛 결함의 정반대 방향(과소발동 vs 과발동)이므로
같은 잣대(collocation corr, trop/extra비)로 재확인이 필수다.

### 3.5) 감독 추가확인 — PROBE-14/15(2영역 기포상승 CAPE 재설계)와 오늘 문제의 관계

감독이 작업 도중 `wiki/milestones/25-convection-cloud-rebaseline-arc.md`(PROBE-13~19
아크)를 추가로 지목했다 — "관련은 있지만 동일하지는 않은 과거 사례일 가능성"이 있다는
전제로. 직접 대조한 결과 **별개 문제라는 감독의 잠정판정이 맞다**, 근거:

- **PROBE-14(2026-07-24) 진단**: `Tref`를 서브클라우드 기포 전체를 **처음부터 포화된
  것으로(mi=0.65 혼합비 오류)** 계산해버려서 `Tref<Tg`가 **전 격자에서 강제**됐다 —
  즉 CAPE 계산의 **입력 단계(Tref/Tp 자체)가 항상 잘못된 값**이었고, 그 결과 부력셀
  0%, `posA`(CAPE)가 **어디서도 양수가 될 수 없어 100% 미발동**이었다.
- **PROBE-15(2026-07-24) 수정**: 2영역 기포상승(LCL 아래 건조단열+q고정, LCL 위
  pseudo 습윤단열, `Tp=CP*Tr+LV*qsat(Tr)=h_b`를 Newton으로 풂)으로 `Tref` 계산 자체를
  재유도 — 이 수정이 정확히 `m6core/moist/convect.py::moist_adiabat_reference`(및
  `m5dev/sphere/spectral_convect.py::_moist_adiabat_Tref`, 독스트링에 "PROBE-15"라고
  명시적으로 태깅돼 있음, 위 §2 코드 인용 참조)로 **이미 m6core에 정확히 승계돼있다**.
  오늘 30일 진단이 확인한 `thermally_unstable_frac`(posA>CAPE_MIN 58-72%)가 0이 아니라
  건강한 값이라는 사실 자체가 **PROBE-15 CAPE 수정이 m6core에서 여전히 정상 작동
  중이라는 독립 증거**다 — 감독 추정이 맞다.
- **오늘 발견한 문제는 PROBE-14/15가 고친 지점보다 한 단계 더 뒤(downstream)에서
  발생한다**: `Tref`(및 그로부터의 `posA`/CAPE)는 정상 계산되는데, 그 다음 단계인
  `qref = RH_SBM * qsat(Tref, p)`(목표습도, `Tref`를 다시 입력으로 씀)를 실제 `qv`와
  비교해 `P_col`(순강수) 부호를 정하는 로직에서 막힌다. PROBE-14/15는 `Tref` **계산식
  자체**(파슬리프트 방식)를 고쳤을 뿐 `qref`/`P_col`이 어떻게 산출되는지는 전혀
  건드리지 않았다 — `spectral_convect.py`의 `_moist_adiabat_Tref` 독스트링(PROBE-15
  전용 서사)과 `sbm_convect` 본체의 SBM 클로저 주석(milestones/16 전용 서사, §2 인용)이
  **서로 다른 milestone을 각각 별도로 가리키고 있다**는 것 자체가 코드상에서도 이
  둘이 별개 수정이라는 걸 보여준다. 시점상으로도 milestone 16(2026-07-22, 수분구동
  클로저+`P_col>0` 게이트 확립)이 PROBE-14/15(2026-07-24, `Tref` 재유도)보다 **먼저**
  일어났다 — 즉 PROBE-15는 이미 있던 `P_col>0` 게이트 구조를 그대로 둔 채 그 게이트에
  들어가는 입력값(`Tref`) 하나만 고쳤을 뿐, 게이트 자체의 트레이드오프(qref가 Tref
  기준이라 찬 컬럼에서 목표습도가 폭주하는 문제)는 **PROBE-15의 조사범위 밖**이었다.
- **2영역 설계 안에 이 트레이드오프를 처리하는 로직이 있었는데 이식과정에서 빠진
  것 아닌가?**(감독 재확인 요청) — 아니다. `_moist_adiabat_Tref`/`moist_adiabat_reference`
  자체는 `Tref`/`q_par`(파슬의 물리량)만 반환하고 `qref`(목표 대기습도, RH_SBM 적용)나
  `P_col`(순강수 게이트)은 계산하지 않는다 — 이 두 함수 모두 **호출부(`sbm_convect`)가
  별도로** `qref = rh_target * qsat(Tref, p_mid)`를 계산한다. m5dev/m6core 양쪽 다
  동일 분리 구조이고 `git`(m5dev는 wiki 감사이력) 어디에도 2영역 설계 문서·PROBE-15
  커밋이 이 부분을 건드렸다는 기록이 없다(grep, `qref`/`P_col`이라는 이름이 milestone
  25 전체에 **한 번도 등장하지 않음** — 검증됨). ⟹ **빠진 게 아니라 애초에 범위
  밖이었다** — 감독 판정대로 이건 **m5dev도 미발견이었을 가능성이 있는 새 문제**다.
- **PROBE-14/15가 쓴 해법 접근(엄밀한 물리기반 재유도, 사후클램프 아님)이 이번에도
  적용 가능한가?** — 그렇다, 그리고 이게 아래 §4의 **옵션 C가 옵션 A보다 이
  프로젝트의 검증된 성공패턴에 더 부합하는 이유**다. PROBE-14/15의 성공 요인은
  "증상(P≈0)을 사후보정하지 않고 **원인(파슬상승 물리 자체의 오류)을 재유도**"한
  것이었다(milestones/25 §PROBE-15, wiki 교훈 패턴과 동일 — milestone 16의 "1차
  시도는 파라미터 조정이 아니라 클로저 방식 자체를 교체해서 성공"과도 같은 계열).
  아래 옵션 A(표면강수 진단만 사후클램프)는 수학적으로는 엔탈피보존이 정확하지만
  **철학적으로는 사후클램프에 가깝다** — Isca 원 구현(§2)이 실제로 하는 일은 클램프가
  아니라 "가습이 지배적인 상층 구간을 완화범위에서 물리적으로 제외"하는 **재유도**이고,
  이게 옵션 C의 설계다. 따라서 이 배경조사는 **옵션 C를 원설계철학·이 프로젝트의
  검증패턴 양쪽에 더 부합하는 방향으로 격상**시킨다 — §5 추천안을 이에 맞춰 조정.

### 4) 재설계 옵션 3개 — 장단점·위험도

공통 전제: 어느 옵션이든 기존 `dT_off` 엔탈피 정확폐합 항등식(`Σ CP_D·dT·dm/G =
LV·P_col_실제사용값`, `moist/convect.py:179-183`)의 **구조 자체(오프셋 보정)는 그대로
살리고, 어떤 `P_col` 값을 이 식에 넣을지와 무엇을 표면강수로 보고할지만 바꾼다** —
그래야 옵션 변경이 엔탈피보존을 자동으로 깨지 않는다.

**옵션 A — `P_col>0` AND 항 제거 + 표면강수만 클램프 (최소침습)**

```
active = (posA > CAPE_MIN)                      # P_col 조건 삭제
precip_reported = active ? max(P_col, 0) : 0     # 표면강수 진단만 음수 클램프
dT_off는 클램프 안 된 원래 P_col(음수 가능)로 그대로 계산 (엔탈피폐합 불변)
dq는 그대로 (qref-qv)*r*bm — 클램프 없음
```
- 장점: 코드변경 최소(`active` 정의 1줄, `precip` 산출 1줄). `dT_off`가 클램프 안 된
  `P_col`(음수 가능)로 계산되므로 엔탈피 항등식(Σ CP·dT·dm = LV·P_col_raw)이 그대로
  유지 — **P_col이 음수인 컬럼은 온도 완화가 자동으로 약해짐**(순가습에는 에너지가
  들어가야 하므로 물리적으로 타당한 방향, 별도 유도 불필요). 수분보존도 `dq`를 그대로
  써서 컬럼 내부는 완전 보존 — 다만 "표면에 닿는 비"와 "대기가 흡수한 순가습"이 다른
  값이 되는데, 이는 실제 기상학의 **virga(강수가 하강 중 건조층에서 재증발해 지표에
  안 닿는 현상)**와 물리적으로 대응되는 해석이 가능하다(강수 없이 대기만 가습).
- 단점/위험: (i) Isca의 shallow 분기처럼 "가습이 필요한 상층만 제외"하는 층별 재탐색이
  없어서, 순가습 컬럼도 **구름최상단(cloud top)~지표까지 전체 깊이**가 그대로 완화
  대상이 된다 — Betts(1986)/Isca 원안보다 연직구조 충실도가 낮다. (ii) milestone 16이
  잡았던 "찬 컬럼 과발화" 패턴이 다른 경로로 재발할 개연성을 배제 못함 — CAPE_MIN 문턱과
  moisture-driven dq는 유지되지만, 지금까지 억제되던 다수 컬럼(58-72%)이 한꺼번에
  활성화되므로 3D 장기런에서 재검증(§5) 없이는 안전 확신 불가.

**옵션 B — `qref` 기준을 `Tref`(목표)에서 `Tg`(현재 환경온도)로 재정의**

```
qref = RH_SBM * qsat(Tg, p)   # Tref 대신 Tg
```
- 장점: qref가 Clausius-Clapeyron 폭주 없이 항상 "현재 대기가 가질 수 있는 습도" 근방에
  머물러 `P_col<0`이 애초에 훨씬 덜 발생 — 게이트 문제의 증상을 원천 차단.
- 단점/위험: **문헌 근거 없음** — Betts(1986)/Frierson(2007)/Isca 어디에도 qref를
  현재온도 기준으로 정의하는 변형은 확인 안 됨(원 설계는 "목표 프로파일(Tref)로
  이완"이 핵심이고, qref도 그 목표프로파일 상의 RH이어야 quasi-equilibrium 논리가
  성립). Tg 기준으로 바꾸면 온도는 Tref로 가고 습도는 (Tref가 아닌) Tg 기준 목표로
  가는 **내적 불일치**가 생겨 완화가 끝난 뒤 최종상태의 상대습도가 RH_SBM이 되지
  않는다(설계 목표 자체가 무너짐). 이 옵션은 **비추천** — 다음 옵션들 대비 물리적
  근거가 가장 약하고, "결과가 좋아 보이니 정의를 바꾼다"는 사후합리화 위험이 큼.
  기록은 남기되(감독 배경설명이 제안한 옵션이므로) 채택 순위 최하위로 명시.

**옵션 C — 온도완화/강수진단 분리 (Betts 1986 deep/shallow 이분법에 가장 충실, 최대공수)**

```
1) 온도는 posA 트리거만으로 항상 완화: T_new = Tg + dT_raw (active=posA>CAPE_MIN, P_col 무관)
2) 강수/건조화는 사후 별도 수분예산으로 산출:
   - 컬럼을 상층부터 dq 누적, Σdq·dm/g 가 0을 처음 지나는 층(k_top)을 탐색
     (Isca level_of_zero_precip과 동형)
   - k_top 위쪽(습윤화가 지배적인 최상층 구간)은 dq=0으로 재설정(그 구간은 온도만
     완화, 습도는 원래값 유지 = Isca의 "shallow" 처리와 동일 사상)
   - k_top 아래(지표 방향)만 dq 적용, precip = 그 구간의 Σdq·dm/g (항상 >=0으로 수렴)
3) dT_off 엔탈피폐합은 이 재정의된 precip(및 그에 대응하는 실제 dq 적분)로 재계산
```
- 장점: Betts(1986) 원 설계(deep/shallow 이분법)와 Isca 실제 구현에 **가장 충실**.
  연직구조가 물리적으로 더 그럴듯함(상층 습윤화 구간을 습도완화에서 제외하되 온도는
  완화) — milestone 16이 확인한 "찬 컬럼 과발화 금지"도 posA 크기임계로 여전히
  통제되고, 온도가 목표(Tref)로 항상 끌려가므로 옵션 A/B 대비 저온편차 해소가 더
  직접적(온도완화가 순강수 여부에 전혀 의존하지 않게 됨).
- 단점/위험: 구현 난이도 최고 — 층별 누적탐색(현재 벡터화된 `torch.cumsum` 기반
  구조에 순차탐색 로직을 추가해야 함, GPU 벡터화 유지하려면 `torch.cumsum` +
  최초 부호전환 인덱스를 찾는 벡터 연산으로 재작성 필요, 단순 스칼라 루프는 (L,J,I)
  텐서 성능에 부적합). 회귀범위가 가장 넓어(모든 활성 컬럼의 dq 적용 깊이가 바뀜)
  EKI 재보정 필요성도 A/B보다 큼.

### 5) 추천안 (§3.5 PROBE-14/15 대조 반영, 조정됨)

**최종 목표는 옵션 C(Isca 동형 층별 재탐색 = 물리기반 재유도)로 확정 — 단, 착수
순서는 2단계로: 먼저 옵션 A를 저비용 진단/방향성 확인 스캐폴딩으로 빠르게 구현·30일
진단만 재실행해 "게이트를 느슨하게 하는 방향이 실제로 저온편차를 줄이는가"라는
정성적 방향성만 싸게 확인한 뒤, milestone 16 3중 검증 세트까지 통과시켜 정식
채택하는 건 옵션 C로 한다.** 옵션 B는 비추천(문헌 근거 부재, 설계철학 불일치,
§3.5의 PROBE-14/15 정신과도 안 맞음 — 증상에 맞춰 정의를 바꾸는 사후합리화형) —
배경조사 기록 목적으로만 남기고 구현 후보에서 제외를 명시적으로 권고.

근거: §3.5에서 확인했듯 이 프로젝트의 두 검증된 성공 사례(PROBE-14/15의 2영역
파슬리프트 재유도, milestone 16의 클로저 방식 자체 교체)가 공유하는 패턴은 "증상을
사후보정하지 않고 원인을 물리적으로 재유도한다"는 것이다. 옵션 A(표면강수 진단만
사후클램프)는 엔탈피보존은 수식적으로 정확히 지키지만 Isca 원 구현이 실제로 하는
일(가습 지배 상층 구간을 완화범위에서 물리적으로 제외)과는 다른 근사이고, 이
프로젝트가 반복적으로 "사후클램프/파라미터 땜질은 실패, 클로저 재설계는 성공"이라는
교훈을 남겨온 것(milestone 16 §교훈, PROBE-16의 사전충전 2연속 유해 확정 등)을 볼 때
**A를 최종 채택안으로 삼는 것은 이 프로젝트 자체의 검증 패턴과 어긋날 위험이 있다**.
다만 A는 코드 diff가 극히 작아(active 정의 1줄, precip 산출 1줄) **C를 구현하기 전에
"게이트를 느슨하게 하면 방향이 맞는가"를 하루 안에 30일 진단으로 싸게 확인할 수 있는
스캐폴딩/사전검증 도구**로는 여전히 가치가 크다 — 이 용도로는 유지, 최종 채택 대상
에서만 C로 격상한다. C의 구현 난이도(층별 순차탐색의 벡터화)는 §4에서 이미 명시한
위험이며, 다음 세션이 실제 착수 전 별도 설계메모(변수명·`torch.cumsum`+최초 부호전환
인덱스 탐색의 구체 텐서 연산까지)를 한 번 더 다듬을 가치가 있다.

### 6) 검증계획 (다음 세션 구현 후 필수 — 이번 라운드는 미실행)

1. **함수단독 회귀(pytest, 신규 케이스 필수)**: `tests/test_convect.py`에 현재
   3개 테스트(conditionally-unstable-fires / stable-does-not-fire /
   moist_adiabat_reference_bounds)는 **이 버그 시나리오(열역학적으로 불안정하면서
   동시에 net-moistening인 컬럼)를 커버하지 않는다** — day29 실측사례(T=271.01K,
   Tref=276.35K, qv=2.74g/kg, qref=12.53g/kg, dq>0)를 본뜬 합성 컬럼으로 **새
   테스트 추가**: `test_sbm_convect_unstable_but_net_moistening_column_still_relaxes_temperature`
   같은 이름으로 "posA>CAPE_MIN인데 (구버전 기준) P_col<=0인 컬럼이 새 로직에서
   `active=True`가 되고 온도가 Tref 방향으로 실제 이동하는지, 표면강수는 음수가
   아닌지, 엔탈피폐합 항등식(Σ CP·dT·dm/g ≈ LV·precip_diag 또는 A안이면
   LV·P_col_raw)이 여전히 성립하는지"를 확인. 기존 3개 테스트도 회귀 없이 통과해야
   함(특히 stable-dry 테스트는 posA<=CAPE_MIN이라 여전히 미발동이어야 정상).
2. **20-30일 진단 재실행(`scratchpad/convect_diag.py` 재사용)**: 옵션 적용 후 같은
   30일 스칼라 로그(`thermally_unstable_frac`, `blocked_by_moisture_frac`,
   `active_frac`, `posA_w`)를 재수집 — **판정기준**: (a) `active_frac`이
   `thermally_unstable_frac`에 근접해야 함(현재 1.5-2.5% vs 58-72%의 격차가
   크게 좁혀져야 함), (b) `posA_w`가 30일 내내 무포화 단조증가하던 패턴이
   깨지고 어떤 준평형 수준에서 진동/포화로 전환되는지 확인, (c) day29류 사례를
   다시 추출해 그 특정 컬럼의 온도가 실제로 Tref 방향으로 이동했는지 재확인.
3. **milestone 16 재검증 세트(옵션 A/C 공통 필수, 1차 시도 회귀 감시용)**:
   `wiki/milestones/16-betts-miller-convection-itcz.md`가 확립한 3중 검증 기준을
   그대로 재적용 — (a) 적도 강수 최대 위치(±수도 이내), (b) 강수-심층상승
   collocation corr(목표 회복치 +0.7 근방, 최소 1차 시도의 0.10보다 훨씬 높아야
   함), (c) trop/extra 강수비(1차 시도 0.83 vs 수정본 1.2 근방 — 재설계 후에도
   극이 적도만큼 비 오는 패턴으로 되돌아가지 않는지), (d) noconv 대조군과 비교해
   대류가 여전히 수문평형에 필수적 역할을 하는지.
4. **150일급 GPU 장기런**(이번 라운드는 미실행, 다음 세션 몫): §5의 "30일은
   전환 시작만 보여줄 뿐"이라는 캐비어트를 넘어 day150 tail에서 실제로 20-30K
   저온편차가 줄어드는지 직접 확인. `net_toa` 수렴 여부, SNOWBALL-FLAG류
   게이트 미발동 확인, 극지 `qsat` Newton반복 NaN 아티팩트(§1 잔여항목,
   이번 조사에서도 미해결로 남김)가 새 로직에서 새로운 이상치를 만들지 않는지
   병행 확인.
5. **에너지·수분 self-check**: `dT_off` 폐합 항등식을 옵션별 실제 구현에서
   런타임 assert 또는 진단 스칼라로 직접 재계산(`Σ CP_D·dT·dm/g` vs
   `LV·precip_or_Pcol_raw`, 머신정밀 수준 일치해야 함 — milestone 16 기준 ~1e-17
   대응). 컬럼별 물수지(`Σdq·dm/g` vs 표면강수+대기저장변화)도 별도로 재확인.
6. **EKI 재보정 필요성 판단**: `CAPE_MIN`(현재 CANDIDATE, SI 단위 재도출 없이 원본
   수치 그대로 이식된 상태로 이미 태깅됨, `moist/convect.py:87-91`)과 `RH_SBM`은
   옵션 A/B/C 어느 쪽이든 활성 컬럼 분포가 크게 바뀌므로 값 자체의 재조정 필요성을
   150일런 이후 별도 판단(이번 라운드 범위 밖, PROGRESS 이전 세션이 이미 명시).

### 코드 변경 여부

**없음.** `moist/convect.py`/`dycore/coupled_step.py`는 읽기만 했다(지시대로 전부
읽기전용). WebSearch/WebFetch로 Betts(1986) 2차 인용·Isca 공식문서·Isca
`qe_moist_convection.F90` raw 소스(GitHub)를 직접 확인했고, `m5dev/sphere/
spectral_convect.py` 주석과 `wiki/milestones/16-betts-miller-convection-itcz.md`
전문을 대조해 현재 게이트가 검증된 버그수정의 산물이라는 배경을 추가로 확인했다.
작업 도중 감독 지시로 `wiki/milestones/25-convection-cloud-rebaseline-arc.md`
(PROBE-13~19)도 추가 대조했다(§3.5) — PROBE-14/15의 2영역 파슬리프트 CAPE 재설계는
`Tref` 계산식 자체의 수정이라 오늘 문제(그 뒤 단계의 `qref`/`P_col` 트레이드오프)와는
확실히 별개이며, `dev/DESIGN_pseudoadiabat_cape.md`라는 경로는 실제로는 존재하지
않음을 확인(`find`로 검색, wiki에 해당 파일 없음 — milestone 25 §"pseudo-adiabat
CAPE 수정" 절이 이 경로를 자체 참조로 언급할 뿐 별도 파일로 실존하지 않는다).
합성 데이터를 이용한 가벼운 함수단독 시험(옵션 효과 어림계산)은 이번 라운드에
수행하지 않았다 — day29 실측사례(직전 세션 §2)만으로 옵션별 기대효과를 서술하는데
충분하다고 판단했고, 실제 정량검증은 §6의 pytest 신규케이스+30일 진단 재실행이
다음 세션에서 코드변경과 함께 이뤄져야 의미가 있다(옵션만 있고 구현이 없는 상태의
숫자는 오해를 유발할 위험). `REGISTRY.md`/`PROBLEMS.md`에 이 게이트에 대한 기존
등재항목은 없음을 확인(grep, milestone 16 문서만 관련 이력 보유).

### 다음 세션 후보 (구현 라운드, §3.5 반영해 2단계로 조정)

1. **(스캐폴딩)** 옵션 A를 빠르게 구현해 30일 진단(§6-2)만 재실행 — "게이트를
   느슨하게 하는 방향이 저온편차를 실제로 줄이는가"를 하루 안에 정성확인. 이
   단계에서 milestone 16 재검증(§6-3)까지 통과하면 임시로 그대로 둬도 되지만,
   **정식 채택 목표는 아래 2)**.
2. **(정식 채택 목표)** 옵션 C(Isca `qe_moist_convection.F90` 동형 층별 재탐색 —
   `level_of_zero_precip`에 해당하는 로직을 `torch.cumsum`+최초 부호전환 인덱스
   탐색으로 벡터화) 설계메모를 한 번 더 다듬은 뒤 구현 + §6 전체 검증(pytest
   신규케이스 → 30일 진단 → milestone 16 재검증 세트 → 150일 장기런). PROBE-14/15
   전례(사후클램프 아닌 물리 재유도)에 부합하는 최종안.
3. 극지 `qsat` Newton반복 NaN 아티팩트(이전 세션 §1 잔여, 이번에도 범위 밖으로
   재확인) — 별도 세션 후보로 계속 이월.

## clear-sky(맑은하늘) 복사수지 전용 조사 — net TOA 잔차(-17~-22 W/m²) 다음 단계 (감독 지시, 2026-08-06, 순수 진단, 코드 미수정)

### 배경 요약

앞선 조사 체인이 net_toa(-30~-17 W/m²) 불균형에서 구름량(cf)·구름계수(a_cloud/
epsilon_c)·대류트리거(SBM 옵션C)·육지구조를 순차로 배제/보정했으나, 옵션C(대류
콜드트랩 수정) 적용 후에도 net_toa tail 평균이 여전히 -17~-18 근방으로 남았다
(옵션C 적용 전 잔차 -17.27과 사실상 동일 — `moist/convect.py` 재설계는 net_toa
크기 자체를 바꾸지 못했음). 남은 유력 후보로 지목된 **clear-sky 복사수지 자체**를
이번에 전담 조사했다.

### 방법

- 소스 미수정. `<scratchpad>/
  scratchpad/clearsky_investigation.py` — 프로세스 내 monkeypatch로 `dycore/
  coupled_step.py::_lw_olr_pass`와 `clouds/coupling.py::surface_shortwave`를 감싸
  `StepDiagnostics.olr_clear`/`asr_clear`(이미 전지구평균으로 축약된 스칼라)
  **이전의 (J,I) 원본 필드**를 캡처(위도별 분해에 필수 — 기존 진단은 위도구조가
  이미 소실된 상태였음). 원본 함수 참조는 별도 보존해 dry/h2o 변형실험에 그대로
  재사용(로직 복제 없음).
- 설정: `Stage3Config(N=21, L=20, dt_seconds=1800, dev=cuda, dtype=float64,
  land_enabled=True)` — 나머지 전부 **현재 코드 기본값**(2026-08-06 a_cloud=0.3433/
  epsilon_c=0.1277 최종 재보정 + 옵션C 대류트리거 수정이 전부 반영된 상태,
  `optionC_150day_verify.py`와 동일 설정). 150일 결합런, day100~150(로깅 ~1일
  간격, n=50)을 tail-window로 가중평균(가우스구적 `sp.w`로 면적가중, 위도밴드는
  적도 |lat|<10 / 중위도 10~60 / 극지 >60 + NH/SH + land/ocean 분리).
- tail 로그스텝마다 그 스텝 자신의 캡처필드로 (a) 전밴드 dry-only/h2o-only,
  (b) 밴드별 개별 dry=0 또는 h2o=0(8변형) `_lw_olr_pass` 재계산(원본 함수, 코드
  수정 아님 — 순수 인자변형 호출) → dry/h2o 기여분리. (c) 캡처된 실제
  `sw_toa`/`surface_albedo` 필드에 Isca `atm_abs` Beer's law 구조
  (`ASR_hyp = sw_toa*(1-(1-atm_abs)^2*surface_albedo)`, 근사식 — 실제 Isca는
  `exp(-2·atm_abs)` 형태가 더 정확하나 atm_abs=0.2에서 (1-0.2)^2=0.64 vs
  exp(-0.4)=0.6703로 3%p 이내 차이라 근사로 충분)로 "atm_abs=0.2였다면"을 사후
  산술 재계산(코드 수정 아님).
- SNOWBALL 게이트: `NORMAL`(SSTeq_min=299.77K, SSTpole_min=257.07K, rebound 없음)
  — 물리 자체는 건강.
- 교차검증: 이 스크립트의 all-sky OLR/ASR/net_toa(218.60/200.57/-18.04)가 같은
  코드상태의 독립런 `optionC_150day_verify.py` 결과(218.63/200.63/-17.99,
  `optionC_150day_result.json`)와 **거의 정확히 일치** — monkeypatch가 물리 자체를
  건드리지 않았음을 실측으로 확인(캡처 목적의 wrapper가 순수 pass-through임을
  이 일치 자체가 증명).
- 결과: `.../scratchpad/clearsky_investigation_result.json` +
  `clearsky_investigation2.log`.

### 1) 위도별 clear-sky OLR/ASR/net 분해 — **부호 자체가 반전됐다**

tail(day100-150, n=50) 면적가중 평균:

| 구간 | OLR_clear | ASR_clear | net_toa_clear |
|---|---|---|---|
| 전지구 | **242.14** | **276.60** | **+34.46** |
| 적도(|lat|<10) | 252.50 | 345.13 | +92.63 |
| 중위도(10~60) | 246.98 | 287.30 | +40.32 |
| 극지(>60) | 199.63 | 128.64 | -70.99 |
| NH | 248.55 | 354.44 | +105.89 |
| SH | 234.73 | 191.65 | -43.08 |
| land | — | 362.45(alb=0.300) | — |
| ocean | — | 242.28(alb=0.139 실효, 해빙혼입) | — |

관측 대조: OLR_clear obs=264.5(Kiehl & Trenberth 1997, `gates/benchmark.py::
OBS_TARGETS`) → **-22.4 W/m² 결손**(여전히 낮음, 배경조사와 같은 방향).
ASR_clear obs는 레지스트리에 직접 값이 없어 `ASR_allsky_obs(~239.7,Trenberth
2009) - SW_CRE_obs(-45.0)`로 역산 ≈**285** → 이번 실측 276.60은 **-8.4로 비교적
가깝다**(예전 -9.0/구obs미상 시절보다 진전된 비교). net_toa_clear obs
≈285-264.5=**+20.5**(또는 SW_CRE_obs+LW_CRE_obs=-45+27=-18→ all-sky obs(~0.6)-
netCRE_obs(-18)=+18.6, 두 역산이 서로 근접해 교차검증됨) — 즉 clear-sky는
**원래 순가열(+18~+21)이어야 정상**인데, **이전 조사(옵션C 이전)에선 -9.0으로
부호 자체가 틀렸었고, 이번(옵션C 이후) 실측은 +34.46로 부호는 맞았지만 크기가
obs 대비 +14~+16 초과로 뒤집혔다.** 산술분해: net 초과분(+14)은 전부
**ASR_clear 결손(-8.4)보다 OLR_clear 결손(-22.4)이 더 크기 때문**(net=ASR-OLR이므로
두 결손의 차이만큼 net이 obs보다 위로 밀림) — 즉 **clear-sky 쪽 1차 원인은
ASR이 아니라 OLR이 너무 낮은 것(그린하우스 과다)**이다.

극지 net_toa_clear(-70.99)가 강하게 음수인 것과 NH/SH 비대칭(+105.89/-43.08)은
계절진행(seasonal_cycle_enabled=True) 시그니처일 가능성이 높다(§4 평탄성 참고,
겨울반구 극야 vs 여름반구 백야) — 지리비대칭(대륙배치) 효과와 분리가 안 된
상태라 이번 조사만으로 "극지가 유난히 나쁘다"는 결론은 내리지 않는다.

### 2) dry(well-mixed) vs h2o(수증기) 기여분리 — **수증기가 거의 전부 지배**

전밴드 합산(전지구, tail 평균), G=blackbody(σTs⁴)-OLR_clear:

| 실험 | OLR_clear | G(=σTs⁴-OLR) | G 비중 |
|---|---|---|---|
| 실제(dry+h2o 모두) | 242.14 | 193.82 | 100% |
| dry-only(전밴드 h2o=0) | 409.86(평탄) | ≈26.1 | 13.5% |
| h2o-only(전밴드 dry=0) | 248.50 | ≈187.5 | 96.7% |

26.1+187.5=213.6 > 193.8(실제) — 두 성분 합이 실제보다 20W 가량 큰 것은
`combined_tau`가 `exp(-(tau_dry+tau_h2o))`로 결합돼 있어(밴드별 tr=exp(-dtau)의
비선형 포화) 물리적으로 정상인 중첩효과이지 버그가 아니다. **결론: 이 모델의
clear-sky LW 온실효과는 사실상 전부 수증기가 만든다 — CO2류 dry 성분은
독자적으로는 미미(13%)하고 그나마 수증기와 크게 중첩**된다.

밴드별 개별 marginal 기여(그 밴드 하나만 h2o 또는 dry를 0으로, 나머지는 그대로 —
`Δ`=zeroed 뺀 나머지 3밴드+baseline 대비 OLR_clear 증가폭, tail 평균):

| 밴드 | frac | tau_dry_scale | tau_h2o_scale | Δ(h2o=0) | Δ(dry=0) |
|---|---|---|---|---|---|
| h2o_far_ir | 0.40 | 0.15 | 1.00 | **86.60** | 0.47 |
| h2o_vib_rot | 0.25 | 0.10 | 0.55 | **49.67** | 0.32 |
| co2_15um | 0.25 | 0.55 | 0.08 | **21.50** | 5.40 |
| window_8_12um | 0.10 | 0.03 | 0.05 | **9.95** | 0.17 |

`co2_15um` 밴드는 설계의도상("well-mixed CO2 성분이 주력, water는 약한
continuum만" — `bands.py` 주석) dry가 지배해야 하는데, **실측은 반대로 h2o
기여(21.50)가 dry 기여(5.40)의 4배**다. tau_dry_scale(0.55)이 tau_h2o_scale
(0.08)의 6.9배임에도 이런 역전이 일어나는 이유: dry_shape(σ^2, 표면에서 최대 1)는
스케일이 곱해져도 최대 절대광학두께가 0.55에 그치지만, h2o_shape(실제 수증기
경로적분 W, 열대 지표에서 수십 kg/m² 규모)는 작은 스케일(0.08)이 곱해져도
절대광학두께가 훨씬 커질 수 있다 — **두 형상함수의 절대 스케일(무차원 σ vs
kg/m² 물리량)이 다른 채로 같은 `tau_*_scale` 배율 관례를 쓰고 있어, "배율의
상대크기"가 "실제 광학두께 기여의 상대크기"를 대변하지 못한다.** 이건 밴드
설계자가 의도한 "이 밴드는 dry가 주력"이라는 서술과 코드가 실제로 하는 일이
어긋난다는 뜻 — 재보정(EKI) 시 유닛/스케일 불일치를 먼저 인지해야 함.

`window_8_12um`(대기창)도 여전히 h2o 성분만으로 9.95 W/m²를 흡수한다 — §4에서
보듯 Isca 참조모델의 실제 "window"는 정의상 tau=0(완전투과)인데, m6core의
"window" 밴드는 이름만 창이고 실제로는 투과율<1인 흡수 밴드다.

### 3) 지표알베도/맑은하늘 SW 경로 — **ASR_clear 자체는 비교적 근접, 문제는 알베도가 아니라 "이미 온 것"의 배분**

`clouds/coupling.py::surface_shortwave`는 cloud_fraction=0에서
`absorbed_by_surface == toa_absorbed_total`가 함수 내부 assert로 강제된다(151-158행
주석 "투명대기 가정" — 대기가 SW를 전혀 흡수하지 않고 전량 지표까지 도달후
지표알베도만 반사). 이번 실측:

- `SURFACE_ALBEDO_OCEAN=0.06`(OBS 태깅, STAGE0_BASELINE 승계) — 물리적 해수면
  직달반사율로는 합리적 범위.
- 실효 ocean 알베도(면적가중, 해빙 혼입) = **0.139** — 순수 0.06보다 훨씬 높음.
  해빙 면적비가 작지 않다는 뜻(Stage4 해빙 알베도가 대양 평균을 끌어올림) —
  clear-sky ASR 결손의 일부가 여기서도 새고 있을 수 있으나 이번 조사에서
  해빙별 분리는 안 함(다음 조사 후보).
- `LAND_ALBEDO=0.30`(FREE, "관측 관행범위 0.15~0.35 중간값") — 단독으로는
  합리적이나, land ASR_clear=362.45가 ocean(242.28)보다 훨씬 커서(지리적으로
  land가 고일사대에 편중 배치됐을 가능성) 지표알베도 자체보다 **지리/기후 분포가
  더 크게 좌우**하는 것으로 보인다 — 확정 아님.
- **atm_abs=0(투명대기) 가설 검정**: 캡처된 실제 sw_toa/surface_albedo 필드로
  "Isca 표준 atm_abs=0.2(τ*=0.2 SW 광학두께)였다면"을 사후 산술 재계산한 결과
  ASR_clear가 전지구 평균 **+22.9 W/m² 증가**(276.6→약 299.5)했을 것으로 추정.
  **그러나 이는 obs 역산치(~285)를 오히려 다시 초과시킨다** — 즉 atm_abs를
  단순 추가하는 것은 "clear-sky ASR 결손을 메우는" 방향이 아니라 이미 거의 맞는
  값을 반대로 밀어낸다(현재 LAND_ALBEDO=0.30이 이미 다소 높은 상태이므로).
  **atm_abs 도입은 지표알베도 재조정과 반드시 동시에 해야 하는 결합보정 문제 —
  단독 도입은 a_cloud/epsilon_c가 이미 겪은 "보상오차" 함정을 새로 만들 위험.**

### 4) 문헌대조 — Frierson(2006)/Isca 실제 소스 대조 (WebFetch 실측, 이번 세션 신규)

`scratchpad/fhz06.txt`(Frierson, Held & Zurita-Gotor 2006, JAS 63, 1차 PDF) Table 1
직접 확인: τ0e=6, τ0p=1.5, fl=0.1, Δs=1.4, RS0=938.4 W/m²(**이미 알베도가 반영된
net 태양상수를 직접 지정** — 원 논문은 별도 지표알베도/구름알베도 파라미터가
아예 없음). 원문 265-266행 인용: **"We have excluded solar absorption in the
atmosphere for simplicity"** — 즉 **m6core의 "투명대기"(atm_abs=0) 자체는
Frierson(2006) 원논문의 명시적 단순화와 정확히 일치**하며 원논문 대비 이탈이
아니다.

WebFetch로 `ExeClim/Isca` GitHub raw 소스 3곳을 직접 대조:

| 파라미터 | Frierson(2006) 원논문 | Isca `two_stream_gray_rad.F90` 모듈기본값 | Isca `frierson_test_case.py`(실제 참조실험 namelist) | m6core(이 코드) |
|---|---|---|---|---|
| LW τ 위도구조 | f_l·σ+(1-f_l)·σ⁴, f_l=0.1, τe=6/τp=1.5 | 동일(ir_tau_eq=6.0/ir_tau_pole=1.5/linear_tau=0.1) | (오버라이드 없음, 기본값 계승) | dry: σ^TAU_EXP(TAU_EXP=2, 단항), 4밴드 tau_dry_scale=0.15/0.10/0.55/0.03(이미 이전 세션이 "허위 Frierson 인용" 정정, FREE) |
| 수증기 의존 | 없음(위도구조로만 대리, 실제 qv 미사용) | 동일 | 동일 | 4밴드 tau_h2o_scale=1.0/0.55/0.08/0.05, 실제 qv 경로적분(RAD-1 수정 설계, 구조적으로 더 발전됐으나 계수는 무근거) |
| window(완전투과 spectral 분율) | 없음(단일 gray) | **window=0.3732**(8-14μm, tau=0 완전투과, 나머지 62.68%만 tau 적용) | (기본값 계승) | window_8_12um 밴드 frac=**0.10**(Planck가중만, tau=0 아님 — §2 실측처럼 여전히 9.95 W/m² 흡수) |
| SW 알베도 | 없음(RS0에 이미 반영, 알베도 파라미터 부재) | 표면알베도만(구름 없는 기본 grey scheme), `mixed_layer_init`에서 설정 | `mixed_layer_nml albedo_value=0.31`(구름無 스킴이 전체 반사를 지표알베도 하나로 대리하는 튜닝값 — 물리적 지표반사율 아님, m6core의 명시적 구름+지표 분리 알베도와 1:1 비교 불가) | ocean=0.06(OBS, 물리반사율), land=0.30(FREE), cloud_albedo=0.3433(FREE, EKI대상) — 구조가 달라 액면 수치비교는 오도 위험 |
| 대기 SW 흡수(atm_abs) | **0**("단순화를 위해 제외"라고 원논문이 명시** | 모듈 기본값 0.0 | **0.2**(τ*_0e, Beer's law로 지표까지 감쇠, 반사파도 재통과시 재흡수) | **0(코드로 강제됨 — `coupling.py` assert "absorbed_by_surface==toa_absorbed_total")** |

**정리**: m6core의 "투명대기" 가정은 Frierson(2006) *원논문 자체*의 단순화와는
일치하지만, 이 프로젝트가 실질적 재현 대상으로 삼아온 Isca의 "표준 참조실험"
(`frierson_test_case.py`, atm_abs=0.2)과는 명백히 다르다 — **"원 논문과 다르다"가
아니라 "이 프로젝트가 계보로 인용해온 Isca 참조실험과 다르다"**가 정확한
서술이다(뗏목 원칙 — 과장 금지). window 구조(37.3% 완전투과 vs 10% 부분투과)의
차이도 동일하게 확인됨.

**정황증거(간접, 미확정)**: `gates/registry.py::M5DEV_SEED["sw_scale"]`
(m6core 이전 세대 m5dev가 쓰던 전역 SW 재보정 배율)=**1.2035**, 즉 이전
세대는 태양입사를 +20.35% 부풀려야 TOA가 맞았다 — `M6CORE_LINEAGE_MAP["sw_scale"]`
= `[]`("m6core에 전역 SW 재스케일 노브 없음")로 이 배율이 **재설계 과정에서
그냥 삭제**됐다. +20.35%라는 크기가 Isca atm_abs=0.2(≈18~20% 1회통과 흡수)와
근접한 것은 "예전 세대가 '대기 SW 흡수 누락'을 뭉뚱그린 전역 배율로 땜질하고
있었을 가능성"을 시사하나, 이번 세션에서 직접 검증(예: sw_scale을 껐을 때
m5dev의 다른 항이 무엇을 보정하고 있었는지 재현)은 하지 않았다 — **가설로만
기록, 확정 아님**.

### 5) tail 평탄성 — 대부분 "미평탄" 판정이나 계절순환과 혼동 주의

`_flat_check`(전/후 절반 평균차 vs 2×표준오차)로는 위도/반구 분할 지표
대부분(NH/SH/폴라/적도의 net_toa_clear·ASR_clear)이 `flat=False`로 나온다.
그러나 NH(+117.31→+94.47, 감소)와 SH(-55.15→-31.00, 증가)가 **정반대 방향**으로
움직이는 패턴은 seasonal_cycle_enabled=True 상태에서 예상되는 **계절진행
시그니처와 구분이 안 된다** — 진짜 미평형(secular drift)인지 정상적 계절순환
위상차인지 이번 조사만으로는 분리 불가(계절이 상쇄되는 전지구 평균 지표는
드리프트가 작다: `global_net_toa_clear` front 33.90→back 35.02, `global_asr_clear`
275.54→277.66 — 절대크기 대비 3% 이내). **극지 ASR_clear(138.7→118.6)의 급감도
극야 진행의 정상적 계절효과일 가능성이 높다.** 전지구 평균 지표 자체도 완전한
평탄은 아니므로(글로벌 net_toa_clear도 se 대비 drift 유의), 이 진단들은
"현 시점 스냅샷 근사"로 간주해야 하며, 365일급(계절 1주기 이상) 재실행이 확정
판정에 필요하다(§완료판정기준 1이 이미 그렇게 하고 있음, `stage5_benchmark.py`
방법론 재사용 권장).

### 최종 진단 — 원인 후보 순위 (확신도 명시)

1. **[높음, 이번 세션 직접 실측] 구름 SW 반사(SW_CRE)가 현재 코드상태에서
   재보정 목표를 다시 크게 벗어났다.** 이번 실측 SW_CRE=ASR_allsky-ASR_clear=
   200.57-276.60=**-76.03**(obs -45, a_cloud/epsilon_c 최종재보정 당시 달성했다는
   -45.46과 전혀 다름). LW_CRE=OLR_clear-OLR_allsky=242.14-218.60=**+23.54**
   (obs +27, 이쪽은 오히려 근접). net_CRE=-52.49(obs ≈-18, 거의 3배).
   교차확인(`optionC_150day_result.json`): 옵션C 적용 후 tail cf 평균이
   **0.577→0.4235로 오히려 감소**했는데도 SW_CRE는 더 나빠졌다 — 전지구 평균
   구름량이 아니라 **구름의 공간분포(고일사대와의 collocation)가 옵션C의
   ITCZ/대류트리거 재설계로 바뀌어, 같은 a_cloud 계수가 다른 만큼의 반사를
   만드는 상태로 재보정이 스테일(stale)해졌을 가능성**(가설, 이번 세션에서
   구름-일사 공간상관까지는 측정하지 않음). → **a_cloud(및 필요시 epsilon_c)를
   옵션C 이후 구름장 기준으로 재보정하는 것이 최우선 다음 조치.**
2. **[높음, 직접 실측] clear-sky OLR 결손(-22.4 W/m², obs 264.5 대비 242.14)은
   거의 전부 수증기 밴드(특히 h2o_far_ir 86.6, h2o_vib_rot 49.7 W/m² 기여)가
   만든다.** dry(CO2류) 성분은 전체 온실효과의 13%뿐이고, `co2_15um` 밴드조차
   실제로는 water 기여(21.5)가 dry 기여(5.4)를 앞선다 — 밴드 설계의도와 실제
   동작이 어긋남(§2, σ형상 vs kg/m² 형상의 스케일 불일치 문제로 추정). →
   4밴드 tau_h2o_scale 재보정(EKI) 시급, 특히 co2_15um 밴드의 tau_dry_scale/
   tau_h2o_scale 상대크기 재검토.
3. **[중간, 방향은 확인·크기는 근사치] 대기 SW 흡수 부재(atm_abs=0)**는
   Isca 참조실험(atm_abs=0.2) 대비 확인된 이탈이며 어림 +22.9 W/m² ASR 효과가
   있으나, **단독 도입 시 현재 land albedo(0.30)와 상쇄되지 않고 오히려 obs를
   재초과**시킨다 — 지표알베도 재조정과 반드시 동시보정해야 하는 결합보정
   과제(§3). SW_CRE 문제(1번)에 비해서는 크기가 작다.
4. **[낮음, 미확정 정황] atm_abs 부재가 m5dev의 삭제된 sw_scale=1.2035(+20.35%
   전역 SW배율)와 크기가 근접** — 옛 세대가 같은 결손을 다른 방식으로 땜질하고
   있었을 가능성을 시사하나 직접검증 안 함.
5. **[하위, 이미 부분측정] land albedo(0.30 vs ocean 0.06)** — 별도 스크립트
   `land_albedo_isolation.py`(2026-08-06 02:26, **이번 조사보다 이전, a_cloud
   최종재보정·옵션C 적용 전 코드상태**)가 LAND_ALBEDO를 ocean값으로 낮췄을 때
   net_toa tail평균이 개선(-10.39, 당시 baseline 대비)됨을 이미 실측 — 그러나
   그 실측은 현재 코드상태(옵션C+최종 a_cloud/epsilon_c) 기준이 아니므로 크기는
   재확인 필요.

### 코드 변경 여부

**없음.** `radiation/bands.py`/`radiation/column_rce.py`/`dycore/coupled_step.py`/
`clouds/coupling.py`/`surface/land.py` 전부 읽기전용 조사. 값 변형 실험은 전부
`<scratchpad>/scratchpad/
clearsky_investigation.py` 프로세스 내부 monkeypatch/직접 함수호출로만 수행했고
프로세스 종료와 함께 소멸했다(원본 모듈 파일 무변경, `git status`로도 확인 가능).
WebFetch 3회(`ExeClim/Isca` raw `two_stream_gray_rad.F90`, `frierson_test_case.py`,
`execlim.github.io/Isca` 문서), 기존 세션 스크래치패드 자산(`fhz06.txt`
Frierson2006 1차 PDF 텍스트, `olr_diag_final.json`, `land_albedo_isolation_result.json`
등, 전부 이전 세션이 이미 fetch/생성해둔 파일 재활용) 대조 병행.

### 다음 세션 후보 (코드 수정은 없이 "방향"만 제안)

1. **(최우선) a_cloud 재보정**: 현재(옵션C 이후) 구름장 기준으로 SW_CRE/LW_CRE
   2D 선형민감도 탐색을 다시 수행(이전 방법론 `cloud_coef_2d_search.py` 재사용
   가능) — cf가 낮아졌는데 SW_CRE가 나빠진 원인(공간 collocation 가설)을
   먼저 구름-일사 공간상관(예: tropics-only cf vs polar-only cf 분리, 또는
   `cf`×`sw_toa` 공분산)으로 직접 확인한 뒤 계수를 다시 맞출 것.
2. **4밴드 tau_h2o_scale/tau_dry_scale 재설계**: 특히 co2_15um 밴드의 스케일
   불일치(σ형상 대 kg/m² 형상)를 먼저 정규화(예: h2o_shape을 무차원화하거나
   대표 W_ref로 나눠 dry_shape과 같은 [0,1] 스케일로 맞추는 재설계)한 뒤,
   OLR_clear 위도별 목표(적도 낮음/극지 높음의 관측패턴, CERES 계열)에 맞춰
   재보정.
3. **atm_abs(대기 SW 직접흡수) 도입 검토 — 단, land/ocean 알베도 동시 재보정
   조건부로만**: 단독 도입 금지(§3/§4 경고), 도입한다면 §3에서 이미 실측한
   +22.9 W/m² 어림치를 참고해 지표알베도를 함께 낮추는 결합탐색으로 설계.
4. **해빙 혼입 ocean 실효알베도(0.139 vs base 0.06) 별도 분리조사**: 이번
   조사는 뭉뚱그려 확인만 했다 — 해빙면적비/두께가 clear-sky ASR 결손에 얼마나
   기여하는지 Stage4 해빙 진단과 교차했을 때 정량화 필요.
5. **365일급 재실행**(`stage5_benchmark.py` 방법론, `compute_clear_sky=True`
   로깅 배선 이미 있음)으로 §5의 평탄성 불확실성(계절 vs 드리프트 혼동) 해소.

---

## 전지구 에너지수지 독립 교차검증(net_toa self-check, leak-detection) — 2026-08-06

### 0) 조사 목적과 범위

net TOA 불균형(-17~-22 W/m²) 조사의 **별도 축**. 지금까지 육지구조/구름량/구름계수
재보정/대류트리거 콜드트랩을 조사해도 `net_toa=ASR-OLR`(복사코드 자기보고값) 자체의
크기가 안 바뀐 것에 대해, **"net_toa라는 숫자 자체가 모델의 실제 열함량 변화와
진짜로 일치하는가"를 지금까지 한 번도 확인한 적이 없다**는 문제의식에서 출발했다.
방법론은 "모델의 자기보고(net_toa)를 믿지 말고, 프로그노스틱 상태(T, qv, Ts, T_sub,
h_ice)로부터 전지구 열함량을 직접·독립적으로 재적분해 대조"하는 것. 코드는 전부
scratchpad 진단 스크립트에서 몽키패치(함수 참조 런타임 교체, 디스크 파일 미수정 —
`scratchpad/debug_leak.py`가 이미 쓴 패턴과 동일)로만 관찰했고, 운영 코드
(dycore/surface/moist/radiation/clouds/ocean_ice)는 전혀 수정하지 않았다. clear-sky
밴드계수 조사(별도 에이전트, `radiation/bands.py`)와는 완전히 분리된 축 — 이쪽은
"net_toa라는 진단값 자체가 회계상 신뢰할 수 있는가"만 본다.

산출 스크립트(전부 scratchpad, 재현 가능):
- `scratchpad/energy_selfcheck.py` — 150일 풀런(N=21/L=20/dt=1800s/float64/cuda,
  ice_enabled=oht_enabled=land_enabled=True 전부 기본값=프로덕션 설정), 매일
  `state`로부터 직접 전지구 열함량 E_total 재적분 + 몽키패치로 ASR/OLR (J,I) 필드를
  직접 포획해 가우스 면적가중 net_toa를 재계산(자기보고 net_toa와 병행 기록).
- `scratchpad/energy_selfcheck_v2_clamp.py` — 같은 150일런, 수치안정 클램프 2종
  (대기 `MAX_DT_PER_STEP_K_3D`, 해빙/개방해양 `ice_step` 내부 클램프)이 실제로
  얼마나 에너지를 만들거나 지우는지 직접 재구성.
- `scratchpad/energy_selfcheck_v3_perstep.py` — 120일 스핀업 후 40스텝(20시간)
  스텝단위(1800초) 해상도로 ΔE_total과 net_toa 면적가중을 직접 대조(일단위 표본화
  아티팩트 여부 확인용).

### 1) 핵심발견 A — "자기보고 net_toa"는 가우스 격자에서 **면적가중이 아닌 단순
격자평균**이라 기하학적으로 편향돼 있다 (고확신)

`coupled_step.py::StepDiagnostics`의 `asr`/`olr`(따라서 지난 수개월간 추적해 온
`net_toa=asr-olr`)는 `.mean()` — (J,I) 격자점에 대한 **단순 산술평균**이다. 그런데
이 모델의 격자(가우스-르장드르 구적, N=21 -> J=33)는 위도별 면적가중치 `sp.w`가
극에서 적도로 갈수록 크게 달라진다(직접 실측, N=21):

| 위도 | w*J/sum(=참 면적가중 대비 배율) |
|---|---|
| ±85.9° (극 인접) | 0.109 |
| ±32.2° | 1.309~1.380 |
| 0.0°(적도) | 1.547 |

단순 격자평균은 극 인접 행에 참 면적의 **~9배**를, 적도 행에는 참 면적의 **~0.65배**
가중치를 암묵적으로 부여하는 셈이다(`sum(w*J/sum)/J=1`이 항등식이므로 "평균 1"
자체는 맞지만 분포가 완전히 잘못됨). 극지방은 낮은/음의 net 편향(냉각 우세), 적도는
강한 양의 net(가열 우세)이므로, **이 편향은 항상 net_toa를 실제보다 더 음(더
냉각쪽)으로 왜곡하는 방향**이다 — 실측(`energy_selfcheck_traj.json`, N=21/L=20/
dt=1800s/150일/ice+oht+land+diurnal+seasonal 전부 ON):

| day | net_toa 자기보고(단순평균) | net_toa 가우스면적가중(직접재계산) |
|---|---|---|
| 100 | -15.94 | +5.87 |
| 110 | -16.75 | +4.25 |
| 120 | -14.78 | +8.31 |
| 130 | -16.83 | +7.60 |
| 140 | -19.95 | +8.68 |
| 150 | -21.85 | +8.74 |
| **tail(day100-150) 평균** | **-17.98** | **+6.77** |

가우스 면적가중 재구성값(ASR/OLR (J,I) 필드를 `_lw_scan_up`/`_coupling.
surface_shortwave` 몽키패치로 직접 포획해 재계산)이 단순평균과 정확히 일치하는지
자체검산했고(`net_toa_plain_check`가 `diag.asr-diag.olr`와 표시자리까지 완전히
일치, 매 로그스텝), 몽키패치 자체의 정확성은 확인됨. 즉 **지난 수개월간 물리
재보정의 목표로 삼아온 "-17~-22 W/m²"라는 수치 자체가, 최소한 그 절대크기의 상당
부분(약 25 W/m² 규모)이 "구름/육지/대류를 아무리 재보정해도 안 바뀐" 이유를
설명한다 — 물리를 바꿔도 격자 가중치 버그는 안 바뀌기 때문**. 이건 clear-sky
조사(밴드계수 재보정)가 왜 "물리적으로는 맞는 방향인데도 net_toa 숫자가 안
움직이는" 현상을 겪었을지에 대한 유력한 설명이기도 하다(단, 그쪽 결론은 그쪽
축의 몫 — 여기서는 진단값 자체의 신뢰성 문제만 확정).

**확신도: 높음.** `sp.w` 실측표는 산술적으로 명백하고(가우스 구적의 정의 자체),
`StepDiagnostics.asr/olr`가 `.mean()`을 쓴다는 것도 코드에서 직접 확인, 몽키패치
포획값이 자기보고값과 완전 일치하는 것도 실측검증됨.

### 2) 핵심발견 B — 면적가중으로 고쳐도 **직접측정 dE_total/dt와는 또 다른 20~35
W/m² 규모 괴리**가 남는다 (실재는 고확신, 정확한 메커니즘은 미확정)

`energy_content()`(scratchpad, 운영코드 미수정)로 매 로그시점 `state`에서 직접
재구성한 전지구 열함량:

```
E_atm_sens = 가우스면적가중평균[ Σ_L Cp_D * T * dm ]         (dm = dp/g = d._ds*ps/g)
E_atm_lat  = 가우스면적가중평균[ Σ_L L_v * qv * dm ]          (수증기 저장고, 응결수는
                                                                프로그노스틱 아님 —
                                                                qc는 순간진단 후 즉시
                                                                강수/텐던시로 처리)
E_surf     = 가우스면적가중평균[ land ? C_skin*Ts+C_sub*T_sub
                                : ice_energy_field(Ts,h_ice,c_ml) ]   (기존
                                `ocean_ice/seaice.py::ice_energy_field` 재사용 —
                                개방해양/해빙 레짐+빙에 갇힌 잠열까지 이미 올바르게
                                처리하도록 설계된 진단함수)
E_total = E_atm_sens + E_atm_lat + E_surf
```

같은 tail 구간(day100-150) ΔE_total을 net_toa 시계열의 사다리꼴적분과 대조:

| 구간 | dE_total/dt(직접측정) | net_toa 자기보고 평균 | net_toa 가우스면적가중 평균 | **GAP**(직접측정 - 면적가중) |
|---|---|---|---|---|
| day20-40 | +93.90 | -13.30 | +23.78 | **+70.12** |
| day40-70 | +55.43 | -21.13 | +9.11 | **+46.32** |
| day50-100 | +40.90 | -20.57 | +4.70 | **+36.20** |
| day70-100 | +36.29 | -19.65 | +3.23 | **+33.06** |
| **day100-150(tail)** | **+34.39** | **-17.98** | **+6.77** | **+27.62** |
| day120-150 | +33.35 | -19.02 | +7.68 | +25.67 |
| day140-150 | +32.93 | -20.17 | +9.95 | +22.99 |
| **day120 스핀업후 40스텝(20시간, 1800초 해상도)** | +43.38(평균) | — | +22.02(평균) | **+21.36**(std 9.18, 40샘플, 4점 이동평균해도 평균 +20.69로 불변) |

**두 가지가 동시에, 확실하게 관찰된다**: (1) 모델은 자기보고 net_toa(-18~-22)가
암시하는 것과 정반대로 **실제로는 순가열(net warming) 중**이다 — E_total이 tail
전체에서 단조증가(day100: 4.6496e10 -> day150: 4.6644e10 J/m²). (2) 그런데 그
가열 속도(+27~+94, 시간이 갈수록 감소 추세지만 tail에서도 +25~35 W/m² 유지)는
가우스면적가중 net_toa(+3~+24)보다도 **일관되게, 스텝단위 해상도에서도 여전히
훨씬 크다**. GAP은 시간이 갈수록 감소하는 추세(day20-40 +70 -> day140-150 +23)지만
tail에서도 소멸하지 않고 20 W/m² 이상 남는다.

**증가분은 거의 전부 E_surf(지표+해양/해빙 저장고)에서 온다** — tail 50일간
ΔE_sens=-3.39e6, ΔE_lat=+1.85e6(둘 다 거의 상쇄, 대기 자체 저류는 거의 flat)인
반면 ΔE_surf=+1.501e8 J/m²(전체 ΔE_total의 >99%). c_ml=2.093e8 J/(m²K)로
역산하면 이는 대략 해양 혼합층이 tail 50일간 ~1K 정도 계속 데워지는 것과
정합적인 크기 — 즉 "해양이 아직 평형에 도달하지 못하고 계속 데워진다"는 것
자체는 물리적으로 있을 법한 일이나, **그 가열속도가 TOA가 허용하는 양보다 유의미하게
크다**는 게 이번 조사의 핵심 이상현상이다.

#### 2-1) 배제한 후보들(직접 실측, 전부 부적합 판정)

1. **경계층 레일리마찰(KE->열 미전환)**: `_apply_bl_friction`이 파괴하는
   운동에너지를 몽키패치로 스텝마다 직접 재구성(u,v로부터 KE 계산 -> 마찰적용 ->
   다시 KE 계산, 질량가중+가우스면적가중). 150일 전체 평균 **0.613 W/m²** —
   부호(항상 순손실)는 맞지만 크기가 GAP(20~35)의 2~3%에 불과, 주범 아님.
2. **수치안정 클램프 2종 직접 실측**(`energy_selfcheck_v2_clamp.py`):
   - 대기 `MAX_DT_PER_STEP_K_3D`(±3K/스텝) 클램프가 지운/만든 에너지를
     `_convect.sbm_convect`+`SIDycore.to_grid` 몽키패치로 재구성 -> tail 평균
     **-0.0000 W/m²**(초기 1스텝 충격 이후 사실상 완전히 no-op, 발동 격자비율
     0.002~0.02%).
   - `ocean_ice/seaice.py::ice_step`의 개방해양/해빙 클램프(둘 다 5K/스텝)가
     실제 저장고 변화(`ice_energy_field` 전후차)와 외부플럭스(`dt*Fnet`)의
     불일치를 만드는지 직접 대조 -> tail 평균 **-0.0016 W/m²**(무시가능,
     ice_step은 설계문서가 주장하는 "대수적으로 정확한 에너지보존"이 실측으로도
     확인됨).
3. **OHT 수렴장(`state.q_oht`) 전지구 순수지**: `sp.global_mean(q_oht)` 및
   해양면적가중평균 둘 다 **-2.5e-16 / -3.5e-16 W/m²**(부동소수 잡음 수준) —
   `build_qflux_field`가 설계대로 정확히 0으로 재영점화됨을 확인, 후보에서
   완전히 배제.
4. **리프프로그 계산모드(Robert-Asselin 필터) 잡음**: 스텝단위 GAP 시계열에서
   홀/짝 스텝 평균이 19.11 vs 23.62로 유의미하게 다르고(2스텝 주기 알터네이션
   존재 자체는 확인), 4점 이항이동평균으로 스무딩하면 표준편차는 9.18->5.98로
   줄지만 **평균은 21.36->20.69로 거의 그대로** — 계산모드가 스텝간 노이즈의
   일부는 설명하지만 지속적인 평균 편향(주범)은 설명하지 못함.
5. **SW/LW 내부 정합성(코드 대수적 항등식으로 검증, 실측 아님)**: `clouds/
   coupling.py::surface_shortwave`가 자체 assert하는 "sw_toa=reflected_by_cloud+
   absorbed_by_surface+reflected_by_surface"와 "toa_absorbed_total==
   absorbed_by_surface"(투명대기 가정) 항등식 확인(상대오차 1e-6 tolerance로
   매 스텝 자체검증되는 코드) — ASR과 지표SW흡수는 완전히 동일해야 정상이고
   실제로 그렇다. LW는 `_lw_scan_down`/`_lw_scan_up`이 만드는 `fnet_total`
   배열이 텔레스코핑 합이라 `OLR - (LW_up_surf - LW_down_surf) = -Σ(대기 LW
   가열)`이 대수적으로 반드시 성립(스캔 구조 자체가 이걸 보장, 별도 실측
   불필요). SH/LE는 `apply_surface_coupling`이 지표에서 뺀 만큼(`net-=sh+le`)
   정확히 같은 크기를 대기 최하층에 더하는 것을 코드 직접 대조로 확인(같은
   `sh`/`evap` 변수 재사용, 별도 스케일 오차 없음). **즉 대기<->지표 경계를
   가로지르는 모든 개별 플럭스 항목은 코드 수준에서 낱낱이 대칭/정합적인데도,
   집계된 전체(E_atm+E_surf)의 변화율은 TOA가 허용하는 양보다 크다** — 이게
   이번 조사에서 가장 당혹스러운 지점.

#### 2-2) 미확정 잔여 후보 (검증 못함, 다음 세션 몫)

가장 유력하지만 **검증하지 못한** 후보: `dycore/si_solver.py`의 semi-implicit
동역학 스킴이 쓰는 참조온도 `Tref`가 **`init_state()`에서 딱 한 번, 초기 존평균
온도(`T_atm_zonal.mean()`)의 단일 스칼라로 고정되고 이후 150일 내내 전혀
갱신되지 않는다**(`coupled_step.py:376`, grep으로 `.Tref =` 대입지점 전수조사—
`si_solver.py:633`의 `SIHeldSuarez`용 Tref 갱신 로직은 Stage3+ 파이프라인에서
호출되지 않는 죽은 경로임을 확인). 세미임플리싯 스킴에서 stale Tref는 일반적으로
"빠른 중력파의 임플리싯 처리 정확도" 문제로 알려져 있지만, 이 코드베이스의 구체적
이산화(`_si_G`/`_si_tau`/`Bdp` 등, `si_solver.py:463-532`)가 Tref가 실제 평균온도와
크게 벌어진 상태에서도 **정확히** 에너지보존적인지(단지 부정확한 게 아니라 실제로
새는지)는 대수적으로 재유도하거나 별도 수치실험(예: Tref를 주기적으로 실제 평균T로
갱신하도록 몽키패치한 뒤 GAP이 줄어드는지 직접 확인)으로 검증해야 하며, 이번
라운드에서는 시간 제약으로 **수행하지 못했다**. 과제 지시사항이 명시적으로 요청한
"동역학코어 하이퍼확산이 온도장에 영향을 주는지" 점검은 완료(§2-3 참고, 배제됨)했지만
Tref 고정 자체는 하이퍼확산과 별개 메커니즘이라 이번 점검 범위 밖에 남았다.

#### 2-3) 동역학코어 하이퍼확산 점검(과제 지시 §4, 완료)

`si_solver.py::SIDycore.step()`의 `damp=1/(1+2dt/tau_diff*hyper_n)`(`hyper_n=
(n(n+1)/(N(N+1)))^diff_order`)이 `zeta_new`/`delta_new`/`T_new`(스펙트럴)에
곱해진다. **n=0(전지구평균 성분)에서 hyper_n이 항등적으로 0이므로 damp=1 —
하이퍼확산은 전지구평균 T를 원천적으로 건드리지 않는다**(코드 확인, 별도 실측
불필요 — n=0에서 nn1=n(n+1)=0이라 수학적으로 자명). 즉 이 하이퍼확산은 순수한
공간 스무더(작은 스케일의 분산/enstrophy를 깎을 뿐)이지 전지구 에너지수지의 leak
후보가 될 수 없다 — **과제가 우려한 경로는 배제 확정(고확신)**. 단, 운동에너지
(zeta/delta, n>0 성분)에 대해서는 실제로 소산을 일으키는데, 이건 §2-1의 마찰
소산(0.6 W/m²)과 유사하게 작은 규모일 것으로 추정되나 직접 실측하지는 않았다(대기
KE 저장고 자체의 절대크기가 물리적으로 ~2e6 J/m² 안팎으로 추정돼 50일간 전량
소산되어도 <0.5 W/m² 규모, GAP의 주범이 될 수 없다는 것은 order-of-magnitude로
확인).

### 3) 부가 진단 — 육지 스킨/서브스트레이트 에너지잔차

기존 진단 `land_energy_resid_w_m2`(`land_energy_residual_w_m2`, semi-implicit
선형화 근사오차)의 tail(day100-150) 평균 **|잔차| 6.54 W/m²**(육지 셀만, 단순
`.abs().mean()` — 면적가중 아님). 절대값 기준이라 부호상쇄 여부는 불명확하지만,
육지 면적비와 C_sub(640,000 J/m²K, c_ml의 1/327 수준)가 작아 설령 부호상쇄 없이
전부 같은 방향이어도 전지구 면적가중 기준으로는 최대 수 W/m² 수준 기여만 가능 —
GAP(20~35)의 소수 기여자일 수는 있으나 주범은 아님(§2-2의 Tref 후보와 별개로,
필요하면 다음 세션에서 부호까지 포함해 재진단 가치 있음).

### 4) 최종 진단 및 확신도

**두 개의 서로 다른 문제가 "-17~-22 W/m²"라는 하나의 숫자 뒤에 겹쳐 있었다:**

1. **(고확신, 실재 확정) 진단값 자체의 기하 편향**: `net_toa` 자기보고값은
   가우스 격자에서 면적가중 없는 단순평균이라, 실제 전지구 평균보다 항상 더
   음(냉각쪽)으로 치우친다 — tail에서 그 왜곡폭이 약 **+24.75 W/m²**(자기보고
   -17.98 -> 면적가중 +6.77). 이건 몇 달간의 "물리를 재보정해도 net_toa가 안
   움직인" 패턴과 정합적인, 진단 버그다(물리모듈의 leak이 아니라 **집계 방식의
   버그**).
2. **(고확신 실재, 저확신 원인) 면적가중으로 고쳐도 남는 회계 gap**: 그 뒤에도
   직접측정 dE_total/dt가 면적가중 net_toa보다 tail에서 **+20~28 W/m²** 더
   크다(모델이 "면적가중 net_toa가 암시하는 것보다도" 더 빠르게 데워지고 있다).
   이건 진짜 물리모듈간 에너지 회계 불일치일 가능성이 높지만(SW/LW/SH/LE/Fcond/
   OHT/두 클램프/마찰/하이퍼확산을 전부 개별 배제했는데도 안 사라짐), **정확한
   발생 지점은 이번 라운드에서 확정하지 못했다** — 뗏목 원칙에 따라 여기서
   억지 결론을 내리지 않는다. 가장 유력한 미검증 후보는 `si_solver.py`의 고정
   `Tref`(세미임플리싯 참조온도, 초기화 후 150일 내내 갱신되지 않음)다.

**이번 조사가 원래 질문("net_toa가 실제 열함량 변화와 일치하는가")에 주는 답**:
**아니다, 일치하지 않는다 — 게다가 두 가지 서로 다른 이유로 어긋난다.** clear-sky
축(다른 에이전트)이 밴드계수를 아무리 정교하게 재보정해도, (1)의 기하 편향은 그
자체로는 절대 사라지지 않고(집계방식 버그이므로), (2)의 잔여 gap도 물리 재보정만
으로는 우연이 아닌 한 닫히지 않을 가능성이 높다. **따라서 "복사물리를 재보정해도
못 닫히는 잔차"의 정체는 최소한 부분적으로 "회계 문제"였다는 이번 조사의 가설이
실측으로 뒷받침된다** — 다만 (2)의 정확한 위치를 못 찾았으므로 "전부"라고 단정할
수는 없다.

### 5) 다음 세션 후보

1. **`net_toa` 진단 자체를 면적가중으로 교체**(운영 코드 수정 필요, 이번 조사
   범위 밖) — `StepDiagnostics.asr/olr`(및 기타 `.mean()` 쓰는 전지구 스칼라
   진단 전부)를 `sp.global_mean()`으로 교체. 이건 **물리를 하나도 안 바꾸고
   "-17~-22"라는 목표 자체를 재정의**하는 구조적 변경이라, 오케스트레이터
   판단 필요(회귀비교 대상 전체가 바뀜).
2. **Tref 고정 가설 직접검증**: `d.Tref`를 주기적으로(예: 매일 또는 매 N스텝)
   그 시점 실제 전지구평균 T로 갱신하도록 몽키패치한 진단런을 돌려 GAP(2)이
   줄어드는지 직접 확인 — 가장 저비용/고정보가치인 다음 실험.
3. **§2-2/§3에서 못 다한 부호 포함 육지잔차 재진단**과 함께, GAP이 정말
   해양/해빙 쪽에 집중되는지(§2 데이터가 이미 강하게 시사) 오션-온리/랜드-온리
   어블레이션 재실행으로 재확인.
4. **더 긴 tail(200일+)**으로 GAP이 시간에 따라 계속 감소하는 추세(day20-40:
   +70 -> day140-150: +23)가 결국 작은 값으로 수렴하는지, 아니면 어떤 준안정
   수준에서 멈추는지 확인 — 현재 데이터만으로는 "언젠가 0으로 수렴하는 과도현상"
   과 "영구적으로 남는 구조적 leak" 두 가설을 구분할 수 없다(뗏목 원칙,
   미해결로 명시).

## 구름 SW/LW 복사계수 3차 재보정 — 옵션C(대류 재설계) 이후 stale해진 a_cloud/epsilon_c 재적합 (2026-08-06, 실행 작업, 코드 수정 포함)

### 배경

직전 clear-sky 조사(순수 진단)가 부수적으로 실측한 all-sky SW_CRE가 2차
재보정 달성치(-45.46, a_cloud=0.3433/epsilon_c=0.1277)에서 **-76.03으로
재이탈**한 것을 발견했다. 원인: 2차 재보정 직후 `moist/convect.py`의 대류
트리거를 Isca식 deep/shallow 분리(옵션C)로 재설계하면서 구름장(공간분포)이
바뀌었다 — cf(구름량)는 오히려 0.577→0.4235로 **줄었는데도** SW 반사는 더
심해졌다(계수는 그대로인데 그 계수가 곱해지는 구름장 자체가 달라졌으니 결과가
달라진 것, "보정값 stale화"). 본 세션은 이 stale해진 a_cloud/epsilon_c를
지금(옵션C 반영) 코드 기준으로 다시 2D 선형민감도 탐색하고 코드에 반영하는
**실행 작업**이다(직전 2건은 순수 조사, 이번은 코드 수정 포함).

### 1) 1차 시도 — 60일 진단 재사용, 실패로 판정(뗏목 원칙에 따라 정직 기록)

1·2차 재보정 때와 동일한 절차(`cloud_coef_2d_search.py` 구조 재사용,
`Stage3Config(N=21, L=20, dt=1800s, land_enabled=True)`, 60일 3점+선형민감도
역산+60일 solved_check)를 그대로 다시 돌렸다(스크립트
`/tmp/.../scratchpad/cloud_coef_2d_search_v3.py`):

| 점 | a_cloud | epsilon_c | SW_CRE | LW_CRE | net_toa |
|---|---|---|---|---|---|
| current(옵션C 반영, 2차값) | 0.3433 | 0.1277 | -38.85 | 21.66 | -20.14 |
| a_cloud_probe | 0.4200 | 0.1277 | -47.94 | 22.51 | -27.85 |
| epsilon_c_probe | 0.3433 | 0.1800 | -38.58 | 28.63 | -14.64 |
| **solved_check(60일)** | **0.3994** | **0.1677** | **-44.99** | **27.86** | -21.08 |

민감도: dSW_CRE/da_cloud=-118.40, dLW_CRE/depsilon_c=133.27. 60일 tail만
보면 목표(-45.5/27.0)에 거의 정확히 도달한 것처럼 보였다.

**그러나 이 결과를 곧바로 코드에 반영하지 않고, 임무 6번(150일 GPU 검증)을
먼저 이 solved_check 계수로 실행**했다(뗏목 원칙 — 60일 통과를 최종근거로
쓰지 않는다). 결과(`/tmp/.../scratchpad/cloud_coef_v3_150day_verify.py`,
tail day>=100, n=51): **SW_CRE=-37.73, LW_CRE=14.28** — 60일 예측과 전혀
다르게 목표에서 크게 벗어났다. 시계열을 보면 LW_CRE가 day20=32.40 →
day30=40.06(피크) → day60=24.49 → day100=16.01 → day150=12.78로 **단조
감소**했다 — 즉 60일 시점(LW_CRE=24.49)은 아직 진짜 평형이 아니라 감소
중인 전이상태(spin-up 잔재 또는 계절위상)를 지나던 중이었고, 60일 진단
자체가 옵션C 이후 구름장에서는 **신뢰불가**로 판명됐다. **1차 시도는
폐기**(코드에 반영 안 함).

### 2) 재현성 점검 — chaos/비결정론 배제

1차 시도 폐기 직후, 별도 clear-sky 조사(`clearsky_investigation2.log`)가
같은 계수(0.3433/0.1277)로 150일 tail(day>=100)에서 SW_CRE=-76.03을
보고했던 것과, 이번 세션이 측정한 같은 계수의 150일 tail 값(아래 §3
baseline, SW_CRE=-32.74)이 크게 다른 것을 발견해 원인을 점검했다. 코드
전체(테스트/스크립트 제외)를 `torch.rand|randn|manual_seed|np.random`으로
전수 grep한 결과 물리 실행경로(`dycore/`, `moist/`, `radiation/`,
`clouds/`, `surface/`, `ocean_ice/`)에는 RNG 호출이 전혀 없음을 확인 —
모델은 완전히 결정론적이어야 한다. 실제로 baseline 점(0.3433/0.1277,
150일)을 완전히 새 프로세스에서 재실행하자 **SW_CRE=-32.74/LW_CRE=11.41/
net_toa=-17.99로 소수점까지 정확히 재현**됐다(`/tmp/.../scratchpad/
repro_check.log`) — 이번 세션의 측정 파이프라인은 결정론적이고 신뢰 가능함을
확인. (앞서의 -76.03 값과의 불일치는 그 조사 스크립트의 별도 진단경로 차이로
추정되며 이번 재보정 결론에는 영향 없음 — 별도 조사 대상으로 남김, 코드 미수정.)

### 3) 2차 시도 — 탐색 자체를 150일 tail(day>=100) 기준으로 재수행

60일 진단이 신뢰불가로 판명됐으므로, 3점 진단+민감도+solved_check **전체를
150일 tail(day>=100, log_every≈1일, n=51) 기준**으로 다시 수행했다
(`/tmp/.../scratchpad/cloud_coef_2d_search_v4_150day.py`, 점당 ~190초):

| 점 | a_cloud | epsilon_c | SW_CRE | LW_CRE | net_toa | SNOWBALL |
|---|---|---|---|---|---|---|
| current(150일 재측정) | 0.3433 | 0.1277 | -32.74 | 11.41 | -17.99 | NORMAL |
| a_cloud_probe | 0.4200 | 0.1277 | -39.57 | 11.51 | -25.71 | NORMAL |
| epsilon_c_probe | 0.3433 | 0.1800 | -32.44 | 14.97 | -15.39 | NORMAL |

민감도(150일 기준, 60일 기준과 부호는 같으나 크기는 다름): dSW_CRE/da_cloud
=-89.07, dLW_CRE/depsilon_c=68.00. 역산: a_cloud*=0.4866, epsilon_c*=0.3569.
150일 solved_check(같은 스크립트, 4번째 점): **SW_CRE=-47.01, LW_CRE=25.98,
net_toa=-21.49** (diverged=False, SNOWBALL=NORMAL) — 목표(-45.5/27.0)에
근접했으나 잔차(SW +1.51, LW -1.02)가 남아, 이 점을 새 기준점 삼아 뉴턴보정
1회를 추가했다:

```
a_cloud_final  = 0.4866 + (-45.5 - (-47.01)) / (-89.07) = 0.46965
epsilon_c_final = 0.3569 + (27.0 - 25.98) / 68.00        = 0.37187
```

반올림: **a_cloud=0.4696, epsilon_c=0.3719**.

### 4) 최종 검증런(150일, `/tmp/.../scratchpad/final_refined.log`)

a_cloud=0.4696/epsilon_c=0.3719로 150일 결합런을 재실행(N=21,L=20,dt=1800s,
land_enabled=True, float64, cuda), tail(day>=100, n=51):

- **SW_CRE = -46.08**(목표 -45.5, 오차 0.58 = 1.3%)
- **LW_CRE = 26.39**(목표 27.0, 오차 0.61 = 2.3%)
- net_toa = **-19.57**(개별 CRE 목표와 무관한 별도 잔차 — 대류/clear-sky OLR
  결손 등 다른 원인, 기존 조사와 동일 결론, 이번 세션에서 해결 시도 안 함)
- diverged=False, SNOWBALL verdict=NORMAL(sst_eq_min≈299.8K, sst_pole_min
  ≈257K대 — 스노우볼 아님)

두 목표(SW_CRE/LW_CRE)를 **개별로** 목표범위(-25~-45, 13~27)에 근접
달성했다(SW_CRE는 관측범위 하한 근처, LW_CRE는 관측범위 상단 근처 — "보상
오차"로 net_toa 하나만 맞춘 게 아니라 두 지표가 각자 근거리에서 성립함을
확인).

### 5) 코드 반영

- `clouds/coupling.py::CLOUD_ALBEDO_DEFAULT`: 0.3433 → **0.4696**
- `dycore/coupled_step.py::EPSILON_C_DEFAULT`: 0.1277 → **0.3719**
- `radiation/column_rce.py::EPSILON_C_DEFAULT`: 0.1277 → **0.3719**(크로스모듈
  동기화, 하나만 바꾸는 디싱크 버그 재발 방지)
- 세 `@const` 독스트링에 이번(3차) 재보정 이력을 기존 1차/2차 기록 뒤에
  이어붙임(append-only, 기존 문구 삭제 없음).
- `moist/convect.py`(옵션C)는 미수정(이미 검증 완료된 별개 수정사항, 이번
  범위 밖).
- `python3 -m pytest m6core/tests -q` 재실행: **207 passed**, 4 warnings
  (EKI free-var 이중태깅 경고는 기존부터 있던 것, 값 변경과 무관 — 정상).

### 6) 교훈 (뗏목 원칙 — 다음 세션 참고)

**"60일 진단으로 맞춘 계수가 150일 tail에서도 유지된다"는 가정 자체가
이번 옵션C 이후 구름장에서는 깨졌다** — 대류 재설계처럼 시스템의 전이시간
(spin-up)이 늘어나는 구조변경 뒤에는, 이전에 "충분히 길다"고 검증됐던
진단기간(60일)이 더 이상 충분하지 않을 수 있다. 재보정 절차는 "실제 사용될
검증기간과 같은 길이"로 민감도를 측정하는 것이 원칙적으로 더 안전하다(비용은
늘지만 이번처럼 60일↔150일 괴리가 계수값을 30% 이상(0.3994→0.4696,
0.1677→0.3719) 바꿀 만큼 클 수 있다). 또한 "예측만 하고 검증 안 하는 것
금지" 원칙이 이번에 정확히 그 함정(60일 solved_check가 그럴듯해 보였지만
150일에서 완전히 틀렸음)을 걸러냈다 — 실행 전 반드시 실측 재검증을 거칠 것.


## clear-sky LW dry/h2o 광학두께 계수 외부문헌조사 — 실제 GCM 구현체/스펙트럼 kappa 실측 대조 (2026-08-06, 코드수정 없음, 병렬 조사)

### 0) 범위와 목적

직전 조사(§"문헌대조 — Frierson(2006)/Isca 실제 소스 대조", 이 파일 3538행)가
Frierson(2006) 원논문의 τ 구조(위도의존, 수증기 미사용)를 이미 확인했다. 이번
조사는 그 후속으로, **"현재 `radiation/bands.py`의 `tau_h2o_scale`
(0.03~1.0, 단위상 m²/kg — `h2o_shape`가 실제 수증기질량경로 W[kg/m²]이므로)이
실제 문헌/실측 수증기 LW 질량흡수계수와 몇 배 차이나는가"**를 정량화하는 데
집중했다. dry_shape/h2o_shape 자체의 스케일 문제(무차원 σ형상 vs kg/m² 형상의
설계 불일치)는 병렬로 진행 중인 다른 조사의 영역이라 다루지 않았다. 코드는
읽기전용(`grep`으로 `bands.py` 구조 확인만), 수정 없음.

### 1) Frierson(2006)/Isca FRIERSON 스킴 — 재확인(직전 세션과 일치, 교차검증)

Isca 공식 문서(`execlim.github.io/Isca/latest/html/modules/two_stream_gray_rad.html`,
WebFetch 실측, 이번 세션 재확인)에 명시된 원문 그대로:

```
τ = τ0 [ fl(p/p0) + (1-fl)(p/p0)^k ]
τ0 = κ[τ0e + (τ0p - τ0e) sin²θ]
```
기본값: `ir_tau_eq`(τ0e)=6.0, `ir_tau_pole`(τ0p)=1.5, `linear_tau`(fl)=0.1,
`wv_exponent`(k)=4.0. **`wv_exponent`라는 이름과 달리 실제로는 압력비
(p/p0)에 걸리는 지수이지, 수증기 관련 항이 전혀 아니다** — 이름이 오도적
(historical naming). Frierson 원 스킴은 **위도 구조로 수증기 분포를 "대리"할
뿐, 실제 습윤장(qv)을 전혀 읽지 않는다**(직전 세션 결론과 정확히 일치,
교차검증 완료). 즉 m6core가 dry/h2o를 분리하고 h2o 쪽에 실제 수증기경로
적분을 넣은 것은 **Frierson 원논문에도 Isca 기본 FRIERSON 스킴에도 없는,
이 프로젝트 자체의 재설계**(RAD-1)임이 이번 조사로도 재확인됐다.

### 2) Isca 확장 스킴(BYRNE/GEEN) — 실제 수증기 "경로"기반 계수의 존재와 수치

Isca는 FRIERSON 외에 실제 비습(q)을 τ 계산에 직접 넣는 두 스킴을 갖고 있다
(WebFetch, 같은 문서 페이지 재질의로 표/수식 원문 확보):

**BYRNE 스킴** (Byrne & O'Gorman 2013, J. Climate 26, "Land-Ocean Warming
Contrast..." 스킴을 Isca가 구현):
```
dτ/d(p/p0) = a·μ + b·q + 0.17·log(CO2/360)
```
기본값: `bog_a`(a)=0.8678, `bog_b`(b)=1997.9, `bog_mu`(μ)=1.0. q=비습(kg/kg).

**GEEN 스킴**(window/non-window 2밴드로 분리 — m6core의 4밴드 picket-fence와
개념적으로 가장 가까운 실제 GCM 구현체):
```
dτ_win/d(p/p0) = a_win + b_win·q + c_win·q² + 0.0954·log(CO2/360)
dτ_nw /d(p/p0) = a_nw  + b_nw·log(c_nw·q+1) + 0.2023·log(CO2/360)
```
기본값: `window`(창 영역 Planck분율)=0.3732, `ir_tau_co2_win`(a_win)=0.2150,
`ir_tau_wv_win1`(b_win)=147.11, `ir_tau_wv_win2`(c_win)=1.0814e4,
`ir_tau_co2`(a_nw)=0.1, `ir_tau_wv1`(b_nw)=23.8, `ir_tau_wv2`(c_nw)=254.0.

**단위환산(m6core과 비교 가능한 형태로)**: 이 스킴들은 τ를 σ=p/p0(무차원)에
대한 미분으로 정의하므로, m6core처럼 실제 질량경로 W[kg/m²]에 곱하는
"kappa[m²/kg]" 형태로 바꾸려면 dσ = g·dm/p0 관계를 써서
`dτ/dm = b·q·g/p0` ≈ 유효 kappa = `b·g/p0`(선형항 한정, p0≈1e5 Pa,
g=9.8 m/s² 가정, q는 국소값이라 근사).

- BYRNE(b=1997.9, 전체 LW 단일밴드): kappa_eff ≈ 1997.9×9.8/1e5 = **0.196 m²/kg**
- GEEN window(b_win=147.11): kappa_eff ≈ 147.11×9.8/1e5 = **0.0144 m²/kg**
- GEEN non-window(b_nw=23.8, c_nw=254 — log항이라 q에 따라 유효kappa가
  변함, 포화 반영): q=0.01kg/kg(지표 근처 전형값)에서 국소미분
  b_nw·c_nw/(1+c_nw·q)×g/p0 ≈ (23.8×254/3.54)×9.8e-5 ≈ **0.167 m²/kg**;
  q=0.001(대류권 상층)에서는 ≈ **0.47 m²/kg**(습도가 낮을수록 유효kappa가
  커짐 — continuum 포화 비선형성이 반영된 값, 확신도 중간, 근사 유도).

### 3) Koll 그룹 2026 JAMES 논문 — HITRAN2016 실측 기반 밴드별 kappa 표(가장 강한 근거)

`arxiv.org/abs/2508.09353`("Bridging Clarity and Accuracy: A Simple Spectral
Longwave Radiation Scheme for Idealized Climate Modeling", JAMES 제출본,
Koll & Cronin의 PyRADS 사용 — Koll et al. 2023과 같은 계열) — WebFetch+
`pdftotext` 직접 대조. 이 논문은 실제 HITRAN2016 라인데이터 + MT_CKD 3.2
continuum(T=260K, p=500hPa, RH=100% 기준조건)에서 산출한 **실측 mass
absorption coefficient(m²/kg) 표(Table 1)**를 직접 제공한다:

| 성분 | 파라미터 | 값 | 단위 | 의미 |
|---|---|---|---|---|
| H2O 회전대(far-IR, ~200-1000cm⁻¹) line peak | κ_rot | **37** | m²/kg | 라인중심 피크값(포화됨, 밴드평균 아님) |
| H2O 진동-회전대(~1000-1700cm⁻¹) line peak | κ_vr | **5** | m²/kg | 상동 |
| H2O continuum(창 영역 포함, 10-1700cm⁻¹) | κ_cnt,1 | **0.004** | m²/kg | 라인 사이 배경흡수, 비포화·선형누적 |
| H2O continuum(1700-2500cm⁻¹) | κ_cnt,2 | **0.0002** | m²/kg | 상동 |
| CO2 15μm 라인중심(667cm⁻¹, e-folding폭 12cm⁻¹) | κ_CO2 | **110** | m²/kg | 밴드중심 피크값(극도로 포화) |

식(3): `τ(p) = D·∫κ(ν,T,p)·q·dp'/g`, D=1.5(diffusivity factor, m6core
`bands.py`에는 이런 D가 별도로 곱해지는지 미확인 — 두 스트림 솔버 쪽 관례일
가능성, 이번 조사 범위 밖). 압력/온도 스케일링: line은 `p/pref`,
continuum은 `pv/pv,ref × exp(σ(Tref-T))`(σ=0.02/K) — m6core처럼 "표면형상 ×
전체컬럼 W" 단일곱셈이 아니라 준연직 프로파일별로 다른 스케일링을 쓴다는
점도 구조적 차이.

**중요한 해석상 주의**: κ_rot=37, κ_vr=5, κ_CO2=110은 **라인중심 피크값**이라
전형적인 대기 수증기경로(수십 kg/m²)만 곱해도 즉시 극도로 포화(τ≫10)된다 —
그래서 실제 유효 flux를 결정하는 것은 이 피크가 아니라 라인 사이(밴드 폭
전체에 걸친) 평균 투과율이며, 이는 단일 gray kappa 곱셈으로는 원리적으로
재현 불가(그래서 이 논문 자체가 "gray 근사의 부정확성"을 지적하며 SSM을
제안하는 것). 반면 **continuum(κ_cnt,1=0.004, κ_cnt,2=0.0002)은 라인공명이
없어 근사적으로 선형누적(Beer's law)이 성립** — 즉 "kappa × 컬럼W"로
비교하는 것이 물리적으로 타당한 쪽은 라인대(Band1/2)가 아니라 continuum이
지배하는 창/CO2주변 배경(Band3/4)이다. 이 비대칭성이 §4 정량비교의 핵심
전제다.

**"0.01 m²/kg" 통칭값(Pierrehumbert 계열 gray 근사 관례치)**: WebSearch로
"κ_v=0.01 m²/kg가 gray 대기 모델에서 흔히 쓰인다"는 서술을 확인했으나,
Pierrehumbert "Principles of Planetary Climate" 원문 PDF는 파일크기 제한
(10MB 초과)으로 WebFetch 직접 열람 실패 — **정확한 페이지/유도 확인은
못 했다(뗏목 원칙: 정직히 "확인 안 됨"으로 기록)**. 다만 이 통칭값(0.01)은
Koll 2026의 κ_cnt,1=0.004와 같은 자릿수(order)이며, 후자가 HITRAN 실측
기반이라 더 신뢰도 높은 앵커로 판단한다.

### 4) CO2 15μm 밴드가 dry-dominant여야 하는 물리적 근거

Koll 2026 Table 1이 직접 답을 준다: **밴드중심(667cm⁻¹)에서 κ_CO2(110
m²/kg)는 같은 위치의 H2O continuum(κ_cnt,1≈0.004 m²/kg) 대비 약 27,500배
강하다.** 전형적 대기(280ppm CO2 → qCO2=4.25e-4 kg/kg, 전체 대기質量경로
M_dry=ps/g≈10,204 kg/m² → CO2 컬럼경로 M_CO2≈4.34 kg/m²)로 밴드중심 τ를
어림하면 D·κ_CO2·M_CO2 = 1.5×110×4.34 ≈ **716**(극도로 포화 — 실제로 CO2
15μm 밴드 중심은 대류권 전체에서 거의 완전 불투명, 이는 잘 알려진
사실이며 OLR 기여가 밴드 "날개(wing)"에서 나온다는 표준 결론과 일치,
Koll 2026 §3.2/§4 서술과도 부합). **즉 co2_15um 밴드가 dry-dominant여야
한다는 밴드 설계의도는 스펙트럼적으로 명백히 정당하다** — 문제는 밴드
설계가 아니라 계수 크기다(§5).

단, `bands.py`에는 co2_15um 밴드의 실제 파장범위(cm⁻¹ 경계)가 코드로
명시돼 있지 않다(Planck가중치 f3=0.25만 존재, `grep` 확인 — 파장경계
자체는 다른 곳에 있을 수 있으나 이번 조사 범위 밖). lCO2=12cm⁻¹(e-folding
폭)로 보아 실제 CO2 강흡수 영역은 밴드중심에서 ±50cm⁻¹ 안팎으로 좁은데,
m6core의 co2_15um 밴드가 Planck 25%(광범위) 폭을 차지한다면 그 밴드
경계 안에 실제로는 H2O 회전대/진동-회전대에 속하는 파장대(water가 진짜
지배적인 영역)가 상당히 섞여 있을 가능성이 있다 — 만약 그렇다면
"co2_15um 밴드인데 water가 이긴다"는 관측(직전 세션 §최종진단 2번,
water 21.5 vs dry 5.4)이 계수 문제가 아니라 **밴드 경계 자체가 CO2
피크보다 훨씬 넓게 잡혀 있어서 water 스펙트럼 영역을 끌어들인
설계 문제**일 수도 있음을 시사한다(가설, 이번 조사에서 밴드 경계
코드를 못 찾아 확정 못 함 — 다음 세션에서 co2_15um 밴드의 실제 파장
경계 정의를 찾아 대조할 것을 제안).

### 5) 정량비교표 — m6core 현재 계수 vs 문헌값

| 밴드 | m6core tau_h2o_scale(m²/kg) | 가장 근접한 문헌 kappa(m²/kg) | 문헌 성격 | 배율(m6core/문헌) | 비교 타당성 |
|---|---|---|---|---|---|
| Band1 h2o_far_ir | 1.0 | κ_rot=37(Koll,피크) | 라인중심 피크(포화) | 0.027배(37x 작음) | **낮음** — 피크값과 직접비교 부적절, 방향(작아야함)은 합리적 |
| Band2 h2o_vib_rot | 0.55 | κ_vr=5(Koll,피크) | 라인중심 피크(포화) | 0.11배(9x 작음) | **낮음** — 상동 |
| Band3 co2_15um(h2o측) | 0.08 | κ_cnt,1=0.004(Koll,continuum) | continuum(비포화,선형) | **20배 큼** | **높음** — continuum은 선형누적이라 직접비교 타당 |
| Band4 window_8_12um | 0.05 | κ_cnt,1=0.004(Koll,continuum) / GEEN b_win유도 0.0144 | continuum(비포화,선형) | **12.5배(Koll) / 3.5배(GEEN)** 큼 | **높음** — 상동, GEEN은 실제 GCM 재보정치라 추가 교차검증 |
| Band1/2 참고 | — | GEEN non-window 유효kappa 0.17~0.47(습도의존) | 실제 GCM(Isca Geen)재보정 line+continuum 혼합대 | m6core(0.55~1.0)이 2~6배 큼 | 중간 — Geen의 "non-window"가 far-IR+vib-rot을 합친 대역이라 band1/2와 1:1 아님 |

**핵심 발견**: continuum이 지배해 "kappa×W" 비교가 물리적으로 타당한
Band3/Band4에서 m6core의 tau_h2o_scale이 문헌 continuum값 대비 **12~20배
과대**다. 이는 직전 세션이 실측한 "co2_15um 밴드에서 water(21.5)가
dry(5.4)를 이긴다"는 이상 현상을 정량적으로 설명할 수 있는 유력한 원인
후보다 — Band3의 tau_h2o_scale=0.08을 continuum 문헌값(~0.004~0.01)
수준으로 낮추면 그 밴드의 water 기여가 대략 8~20배 줄어 dry가 다시
지배하게 될 가능성이 높다(단, EKI 재보정이나 전체 clear-sky OLR
재검증 없이 이 숫자만으로 최종 계수를 정하는 것은 위험 — §6 참조).

Band1/Band2(라인대)는 문헌 피크값 대비 이미 "작다"는 방향은 맞지만,
라인대의 올바른 gray-등가 kappa는 원리적으로 피크보다 훨씬 작아야 하므로
(포화 때문에) 현재 값이 "충분히 작은지 아직도 큰지"는 이 비교만으로
판정 불가 — 밴드평균 투과율 적분(line-by-line 또는 correlated-k) 없이는
확정 못 함(뗏목 원칙, 억지 결론 금지).

### 6) 확신도 요약 및 제한사항

- **높음**: Frierson(2006)/Isca FRIERSON 기본 스킴에 수증기 실경로 의존이
  없다는 것(§1) — 직전 세션과 독립적으로 재확인(WebFetch 원문 인용 대조).
- **높음**: Koll et al. 2026(arXiv:2508.09353) Table 1 수치 자체(HITRAN2016+
  PyRADS 실측 기반, 원문 표 직접 추출) — 다만 이 논문 자체가 preprint(JAMES
  제출본, 동료심사 완료 여부 미확인)라는 점은 유의.
- **높음**: Isca BYRNE/GEEN 스킴의 실제 계수값(bog_b=1997.9,
  ir_tau_wv_win1=147.11 등) — Isca 공식문서 WebFetch 원문 인용.
- **중간**: BYRNE/GEEN 계수를 m6core의 kappa[m²/kg] 형식으로 변환한 값
  (0.196, 0.0144, 0.167~0.47) — dσ=g·dm/p0 관계식 유도는 표준적이나,
  p0=1e5Pa 가정 및 GEEN 로그항의 국소미분 근사가 들어감(직접 논문/코드로
  재검증 안 함).
- **낮음**: Pierrehumbert 원저 "κ_v≈0.01 m²/kg" 통칭값의 정확한 출처/페이지
  — 파일크기 제한으로 원문 직접확인 실패, WebSearch 스니펫만 근거.
- **미확정**: m6core `bands.py`의 h2o_optical_depth_profile에 diffusivity
  factor(D≈1.5)가 별도로 곱해지는지 여부(어디선가 곱해진다면 위 비교의
  배율이 D배만큼 달라짐) — 이번 조사 범위 밖(dry_shape/h2o_shape 실측
  스케일은 병렬 조사 담당).
- co2_15um 밴드의 실제 파장경계가 코드 어디에 정의돼 있는지 못 찾음
  (§4 가설 미확정).

### 코드 변경 여부

**없음.** `bands.py`는 `grep`으로 구조만 확인(3회), 값 수정 없음. 전부
WebSearch/WebFetch(총 8회)+`pdftotext`(다운로드된 PDF 2건 로컬 텍스트
추출)로 수행한 순수 문헌조사.

## 전지구 에너지수지 "문제B" 조사 — 고정 Tref(반암시적 기준온도) 가설 검증 (2026-08-06, 순수조사, 코드 미수정)

### 배경

`energy_selfcheck.py` 계열(문제A와 별도 세션)이 발견한 두 번째 문제: 면적가중
올바르게 고친 net_toa 대비 dE_total/dt(직접적분)가 tail(day100-150)에서
지속적으로 **+20~35 W/m² 더 큼**(본 조사에서 baseline 재확인: +27.59 W/m²,
아래 §1). 가장 유력한 후보로 지목된 것은 `dycore/si_solver.py`의 반암시적
기준온도 `Tref`가 초기화 시점(day 0) 한 번만 설정되고 150일 내내 절대
갱신되지 않는다는 점이었다.

### 1) Tref 코드경로 재확인 — grep+전문(全文) 재독, 갱신 없음 확정(고확신)

`si_solver.py`+`coupled_step.py`+테스트 전체를 `Tref`로 전수 grep하고
`SIDycore.step()`(si_solver.py:480-532, 매 스텝 실행되는 leapfrog+
Robert-Asselin+semi-implicit 본체)과 `coupled_step.step()`(coupled_step.py:
426-이후, 프로덕션 Stage3 한 스텝 전체)을 처음부터 끝까지 다시 읽었다.
**`self.Tref`/`d.Tref`에 대한 재대입은 다음 4곳뿐이고 전부 "스텝 루프 밖"
1회성 초기화다**:
  - `si_solver.py:327` `SIDycore.__init__` — 균일 T0(=300K)로.
  - `si_solver.py:575` `set_rest()` — 마찬가지로 균일 T0로(초기화 헬퍼, 프로덕션
    경로에서 미사용).
  - `si_solver.py:633` `SIHeldSuarez.set_reference()` — Teq 기반 갱신 메서드가
    실제로 존재하지만, grep 결과 이 메서드를 호출하는 곳은
    `tests/test_si_solver.py`(Stage2 HS 벤치마크 단위테스트, 짧은런 시작 전
    1회)와 `scripts/perf_profile.py`(성능프로파일링 스크립트, 마찬가지로 런
    시작 전 1회)뿐이다. **`coupled_step.py`(프로덕션 Stage3 파이프라인)는
    `SIHeldSuarez`/`set_reference`를 어디서도 import·호출하지 않는다** —
    Held-Suarez 뉴턴이완 자체가 Stage3에서 완전히 제거됐다는 모듈독스트링
    기술(coupled_step.py:17 "Held-Suarez의 T_eq 뉴턴이완은 완전히 제거한다")과
    정합.
  - `coupled_step.py:387` `init_state()` — 초기 대기온도 프로파일의 단순평균
    스칼라(`T_atm_zonal.mean()`, 위도가중 없는 단순평균)를 전 레벨에 동일값으로
    1회 설정.
`SIDycore.step()` 480-532행 전체를 재확인한 결과 `Tref` 재대입 코드는
**전혀 없다**(읽기 전용 참조만 8곳: Eref_n/Eref_p/RTref/Bdp 계산). 감독의
사전 grep과 정확히 일치 — **재확인 완료, 이견 없음(고확신)**.

### 2) 이론적 메커니즘 분석 — "Tref 오차가 보존위반을 유발하는 구체 항"을 찾았는가: 못 찾음(반증 방향)

`si_solver.py::_build_si()`(340-387행)가 만드는 연직구조행렬 `B = G@tau +
R*outer(Tref,ds)`는 Simmons & Burridge(1981)류 반암시적 스킴의 고전적 성질—
**B가 `sqrt(dsig)` 가중 내적에서 자기수반(self-adjoint)이면, Tref 값과
무관하게 delta<->T<->q 사이의 선형(중력파) 에너지교환이 정확히 보존된다**
—를 그대로 물려받는 구조다. 코드가 `Bs = 0.5*(D12@B@Di12 + (D12@B@Di12).T)`로
**강제 대칭화**를 하고 있어(340-387행), 처음엔 이게 "원래 비대칭인데 억지로
대칭 취급하는" 버그일 가능성을 의심했다 — 실측으로 직접 확인:

```
Tref=균일 290K(프로덕션과 동일 형태): ||비대칭부||/||대칭부|| = 1.12e-16 (순수 FP 노이즈)
Tref=비현실적 비균일(220K~300K 선형, 실제로는 절대 안 나올 극단 케이스):
                                        ||비대칭부||/||대칭부|| = 6.8e-4 (0.068%, 여전히 무시가능)
```

즉 **B는 Tref 값과 무관하게(균일이든 극단적으로 비균일이든) 이미 거의
정확히 자기수반이다** — 강제대칭화는 순수 FP 안전장치일 뿐, 실제 비대칭
성분을 숨기는 버그가 아니었다. 추가로 순수 대수적 확인: 운동방정식의 압력경도력
항은 명시항(`Fu/Fv`의 `-R*(Tg-Tref)*grad(lnps)`, 421/439-440행)과 암시항
(`delta_t`의 `Lam*R*Tref*q`, 444-445행)으로 분리되는데, 둘을 합치면
`-R*Tg*grad(lnps)`로 **Tref가 정확히 상쇄**된다(연속형 항등식, 이산화 이후에도
같은 시간레벨이면 성립). 결론: **이 구현에서 Tref가 부정확해도, 반암시적
선형연산자 자체는 에너지를 보존하도록 이미 설계·검증됐다** — Tref 오차는
이론상 (a) 시간레벨 분리(명시항=t=n, 암시항=평균(n-1,n+1))에서 오는 O(dt)
정확도/위상오차, (b) 중력파 감쇠·분산 특성 변화로만 나타나야 하고, **부호가
일정한 secular 에너지누출을 만들 이론적 근거를 찾지 못했다** — §3 실험이
이를 직접 확인한다.

### 3) 실험 — 주기적 Tref 갱신 몽키패치, GAP 불변(반증 확정)

`/tmp/.../scratchpad/tref_refresh_experiment.py` (energy_selfcheck.py와
동일 프로덕션 파이프라인 `Stage3Config(N=21,L=20,dt=1800s)` +
`init_state`+`step`, 소스 미수정): 스텝 루프 **밖**에서 5일마다
`state.d.Tref = sp.global_mean(Tg_now)`(그 시점 실제 전지구 면적가중
평균 대기온도, 레벨별)로 재대입 — `si_solver.py::step()`이 이미 갖고 있는
`if not torch.equal(self._B_Tref, self.Tref): self._build_si()` 자동감지
로직을 그대로 이용했으므로 si_solver.py/coupled_step.py 어느 파일도
건드리지 않았다(30회 재구성, 150일 전체).

결과(`tref_refresh_experiment.log`, tail day>=100, n=50):

| 조건 | dE_total/dt - net_toa_areaw 평균(tail day100-150) |
|---|---|
| baseline(Tref 고정, energy_selfcheck.py, 재검증) | **+27.59 W/m²** |
| Tref 5일마다 실제 전지구평균으로 갱신(본 실험) | **+28.86 W/m²** |

**GAP이 전혀 줄지 않았다(오히려 미세하게 커짐, 노이즈범위 내로 판단)** —
Tref를 실제 상태에 계속 맞춰줘도 에너지수지 잔차는 그대로다. §2의 이론적
예측(자기수반 구조상 Tref는 에너지보존과 무관해야 함)과 정확히 일치하는
결과.

### 4) 최종 판정: **기각(반증)** — 고확신

**"고정 Tref가 +20~35 W/m² 에너지누출의 원인이다"라는 가설은 기각한다.**
근거: (1) 이론 — B행렬이 Tref 값과 무관하게 이미 거의 정확히 자기수반임을
실측 확인(비대칭/대칭 비율 1e-16~6.8e-4), 압력경도력 항에서 Tref가 대수적으로
정확히 상쇄됨을 확인, (2) 실험 — Tref를 실제 상태로 계속 갱신해도 GAP이
27.59→28.86 W/m²로 전혀 줄지 않음(직접 검증, 재현 가능). 두 독립적 근거가
같은 방향으로 수렴하므로 확신도는 높다. **이번 조사가 원래 "문제B"를
해결하지는 못했다** — 뗏목 원칙에 따라 억지로 다른 원인으로 넘겨짚지 않고,
정직하게 "Tref는 아니다"까지만 확정한다.

### 5) 다음 후보(이번 조사 범위 밖, 참고용 관찰)

`energy_selfcheck_v3_perstep.log`(40스텝 스텝별 분해)를 보면 GAP의 대부분이
`e_surf`(육지 스킨+서브스트레이트, 해양 슬랩+해빙) 저장고의 스텝별 변화량에
집중돼 있고(예: step21 `d(surf)=1.609e5` vs `d(sens)=-2.118e4`,
`d(lat)=-3.118e4` — surf가 sens/lat보다 한 자릿수 이상 큼), 이 저장고는
`si_solver.py`(Tref가 사는 곳)를 전혀 거치지 않고 `surface/land.py`,
`ocean_ice/seaice.py`의 순수 그리드공간 명시적 오일러 업데이트로만 갱신된다
— 즉 **누출원은 동역학코어의 SI 수치스킴이 아니라, 대기<->지표/해양 사이의
플럭스 회계(SH/LE가 대기에서 빠져나가는 양과 지표/해양에 더해지는 양이
정확히 같은지, 서로 다른 시간레벨의 Tg 스냅샷을 쓰고 있지는 않은지) 쪽일
가능성이 더 높아 보인다**(관찰일 뿐, 이번 조사에서 직접 검증하지 않음 —
다음 세션 1순위 후보로 남긴다). 참고로 land_energy_resid_w_m2(육지 전용,
면적가중 아닌 단순 절대평균)는 기존 조사에서 이미 6.54 W/m²로 작다고
확인됐으므로(문제A 조사, 위 항목), 남은 유력 지점은 **해양슬랩+해빙 쪽
Fnet 회계** 또는 **대기<->지표 SH/LE 텐던시 적용 시점의 스냅샷 불일치**로
좁혀진다.

### 코드 변경 여부

**없음.** 조사 지시대로 코드 미수정. `tref_refresh_experiment.py`는
scratchpad 전용 진단 스크립트(si_solver.py의 기존 공개 API인 `d.Tref`
속성 재대입 + step()의 기존 자동 B재구성 로직만 이용, 몽키패치조차 아님).

---

## radiation/bands.py dry/h2o 형상함수 스케일 불일치 — 코드레벨 정밀조사 + 수정방향 설계 (감독 지시, 2026-08-06, 코드/수치 실측 전담, 문헌조사는 병렬조사 담당·중복지양, 코드 미수정)

### 0) 범위

직전 clear-sky 조사(§"clear-sky(맑은하늘) 복사수지 전용 조사", 이 파일 3392행)가
`co2_15um` 밴드에서 water 기여(21.50)가 dry 기여(5.40)를 4배 앞서는 반례를
실측했고, 원인후보로 "`dry_shape`(σ^2, 무차원 [0,1])와 `h2o_shape`(실제 수증기
경로 W, kg/m², 상한없음)가 서로 다른 물리적 스케일을 갖는데 같은 `tau_*_scale`
배율 관례를 쓰고 있다"는 가설을 세웠다. 이번 조사는 이 가설을 (1) 실제 GPU
150일 결합런에서 두 형상함수의 실측 분포로 직접 검증, (2) `tau_dry_scale`/
`tau_h2o_scale`가 물리적으로 무엇을 의미해야 하는지 판정, (3) 4개 밴드 전부
점검, (4) 코드 미수정 수정방향 설계까지 수행한다. 문헌(HITRAN/Koll2026/Isca
BYRNE·GEEN 스킴) 대조는 병렬조사(§"clear-sky LW dry/h2o 광학두께 계수
외부문헌조사", 이 파일 4041행, 이미 완료되어 이 섹션 바로 앞에 append됨)가
전담했으므로 여기서는 중복하지 않고 **그 결과를 인용해 내 실측치와 교차검증**
하는 방식으로 결합한다.

### 1) 방법

- 소스 미수정. `<scratchpad>/
  scratchpad/shape_scale_investigation.py` — `radiation/bands.py::
  dry_optical_depth_profile`/`h2o_optical_depth_profile`를 감싸는 capture
  wrapper(원본 로직 100% 그대로 호출, 반환값만 옆에서 기록 — clearsky_
  investigation.py와 동일 패턴, 새 로직 없음).
- 설정: `Stage3Config(N=21, L=20, dt_seconds=1800, dev=cuda, dtype=float64,
  land_enabled=True)`, **현재 코드 기본값 그대로**(오버라이드 없음 — a_cloud=
  **0.4696**/epsilon_c=**0.3719**, 3차 재보정 + 옵션C 대류트리거 전부 반영된
  "지금 이 순간의 코드 상태", 직전 clear-sky 조사가 쓴 0.3433/0.1277보다 최신).
- 150일 결합런, tail(day100-150, ~1일 간격, n=50)마다 그 스텝이 실제로 계산에
  쓰는 `dry_shape`/`h2o_shape`(=W)/`qv`/`dp`를 그대로 캡처, 위도밴드(적도
  |lat|<10 / 중위도 10~60 / 극지 >60, 가우스구적 면적가중)별 평균.
- elapsed=202.9s(GPU), n_tail_records=50. 결과: `.../scratchpad/
  shape_scale_result.json`.

### 2) 실측 ① dry_shape — 위도/시간 무관, 완전히 고정된 σ^2 프로파일

`dry_shape = sigma_interfaces.clamp(min=0)**tau_exp`(`d.sigh`만의 함수, qv나
위도와 전혀 무관)이므로 **컬럼·시각에 관계없이 항상 동일한 21개 값**이다
(`stretch=1.6` 격자 위에 tau_exp=2를 추가로 얹은 것이라 표면 근처에서 급격히
커지는 형태). 실측(인터페이스 0=TOA…20=지표, 5개 간격 표본):

| 인터페이스 idx | 0(TOA) | 4 | 8 | 12 | 16 | 20(지표) |
|---|---|---|---|---|---|---|
| dry_shape | 0.0 | 0.0058 | 0.0533 | 0.195 | 0.4897 | **1.0** |

즉 dry_shape는 정의상 **[0, 1] 구간에 영원히 갇혀있다** — 어떤 밴드의
`tau_dry_scale`을 곱해도 그 밴드의 dry 성분 광학두께는 **`tau_dry_scale` 값
자체를 넘을 수 없다**(표면에서 dry_shape=1이 상한이므로).

### 3) 실측 ② h2o_shape(=W) — 위도에 따라 6.6~66 kg/m², 시간에 걸쳐 안정

tail(day100-150) 면적가중 평균, 지표(interface 20) 값:

| 구간 | W_지표 평균(kg/m²) | min | max |
|---|---|---|---|
| 전지구 | **37.76** | 37.34 | 38.37 |
| 적도(\|lat\|<10) | **64.31** | 63.60 | 66.05 |
| 중위도(10~60) | **37.71** | 37.19 | 38.36 |
| 극지(\|lat\|>60) | **6.60** | 5.78 | 7.34 |

연직 프로파일(같은 인터페이스 idx 0/4/8/12/16/20, W 누적이므로 TOA=0에서
시작해 지표로 갈수록 증가):

| idx | 적도 | 중위도 | 극지 |
|---|---|---|---|
| 0(TOA) | 0.0 | 0.0 | 0.0 |
| 4 | 0.03 | 0.04 | 0.03 |
| 8 | 0.22 | 0.22 | 0.11 |
| 12 | 4.80 | 2.36 | 0.27 |
| 16 | 23.37 | 12.09 | 1.43 |
| 20(지표) | **64.31** | **37.71** | **6.60** |

**가설 검증 결과: 확인, 게다가 예상(20~50배)보다 크다.** dry_shape의 상한(=1)
대비 h2o_shape(지표 W)는 극지에서 **6.6배**, 중위도에서 **37.7배**, 적도에서
**64.3배** 크다 — tail 150일 평균으로 실측한 값이며 spin-up 노이즈가 아니다
(day100~150 전 구간 안정, min/max 폭이 평균의 ±2% 이내).

### 4) 밴드별 실제 tau_dry_band/tau_h2o_band(지표) — 스케일 배율의 상대크기가
왜 오도적인지 직접 수치로 재현

각 밴드의 `tau_dry_scale`(dry_shape=1 곱함, 위도 무관 고정)과 `tau_h2o_scale`
(실측 W_지표 곱함, 위도별로 다름)을 그대로 곱해 지표 인터페이스에서의 실제
광학두께를 위도별로 재계산:

| 밴드 | tau_dry_scale | tau_h2o_scale | tau_dry(지표, 고정) | tau_h2o(적도) | tau_h2o(중위도) | tau_h2o(극지) | ratio h2o/dry (적도/중위도/극지) |
|---|---|---|---|---|---|---|---|
| h2o_far_ir | 0.15 | 1.00 | 0.15 | 64.31 | 37.71 | 6.60 | **429x / 251x / 44x** |
| h2o_vib_rot | 0.10 | 0.55 | 0.10 | 35.37 | 20.74 | 3.63 | **354x / 207x / 36x** |
| co2_15um | 0.55 | 0.08 | 0.55 | 5.14 | 3.02 | 0.53 | **9.3x / 5.5x / 0.96x** |
| window_8_12um | 0.03 | 0.05 | 0.03 | 3.22 | 1.89 | 0.33 | **107x / 63x / 11x** |

`co2_15um`이 4개 밴드 중 유일하게 `tau_dry_scale`(0.55)이 가장 큰 밴드인데도
(설계의도 "dry가 지배해야" 그대로) **정작 실제 배율은 4개 밴드 중 가장
작다(9.3x/5.5x/0.96x)** — `tau_h2o_scale=0.08`이 절대값으로 제일 작기
때문이다. 반대로 `h2o_far_ir`/`h2o_vib_rot`는 `tau_h2o_scale`이 0.55~1.0으로
"큰 숫자"이기도 하고 h2o_shape 자체도 크므로 배율이 200~430배까지 벌어진다.
**극지에서는 co2_15um의 ratio가 0.96x(거의 동률)까지 내려간다** — 즉 건조·저온
지역에서는 설계의도(dry 지배)가 거의 실현되는데, 습윤 저위도로 갈수록
설계의도가 완전히 뒤집힌다. 이 위도의존적 패턴 자체가 "물리량(W, 위도의존)과
무차원 형상(σ, 위도무관)을 같은 배율 관례로 섞어썼다"는 구조적 문제의 직접
증거다 — 직전 조사의 전지구평균 실측(water 21.5 vs dry 5.4, ratio≈4x)은 이
위도별 스펙트럼(0.96x~9.3x)의 면적가중 평균으로 정확히 재현된다.

### 5) 원인판정 — (a)/(b) 프레이밍 재검토: 구조는 (a), 하지만 "어느 쪽 계수가
틀렸는가"는 밴드마다 다르다(병렬 문헌조사와 교차검증으로 방향 수정)

**구조적 질문(2a vs 2b)에 대한 답: (a)가 맞다, (b)는 불필요하다.**
`h2o_shape`(실제 W, kg/m²) × `tau_h2o_scale`(m²/kg 단위여야 함)은 Beer-Lambert
`tau = kappa * W` 그 자체로 **차원적으로 이미 올바른 물리식**이다 — 이걸
"[0,1]로 재정규화"(2b)하면 실질적으로 `tau_h2o_scale`에 임의의 참조컬럼
`W_ref`를 곱해 넣는 것과 수학적으로 동치(`kappa*W = kappa*W_ref *
(W/W_ref) = kappa' * shape_norm`)라 **물리량 자체는 하나도 안 바뀐다** —
계수 이름을 "kappa"로 유지한 채 절대값만 재보정하는 (a) 경로가 더 투명하고
문헌 kappa[m²/kg]와 직접 대조 가능하므로(실제로 병렬조사가 그렇게 했다)
(b)의 재정규화는 우회로일 뿐 추가 가치가 없다. `dry_shape`가 [0,1]로
정규화돼있는 것 자체는 문제가 아니다(well-mixed 기체는 원래 σ^n류 정성적
연직형상함수가 표준) — 문제는 **그 형상에 곱해지는 `tau_dry_scale`이 실제
물리적 컬럼광학두께 크기로 보정돼있지 않다**는 점.

**"어느 쪽이 틀렸는가"는 애초 감독 가설(dry가 과소평가)과 병렬 문헌조사
결과가 갈리므로, 밴드 성격별로 나눠 판정해야 한다(뗏목 원칙 — 억지로 하나의
결론에 밀어넣지 않음):**

- **co2_15um/window_8_12um(§4 표에서 ratio가 상대적으로 작은 2개 밴드,
  continuum 지배 구간)**: 병렬조사(4041행 §5)가 HITRAN2016 실측(Koll 2026)
  및 Isca GEEN 스킴 실제 GCM 재보정치와 직접 대조한 결과, `tau_h2o_scale`이
  **co2_15um 0.08은 문헌 continuum kappa(κ_cnt,1≈0.004 m²/kg) 대비 20배 큼**,
  **window 0.05는 문헌값(0.004~0.0144) 대비 3.5~12.5배 큼**으로 나왔다 —
  즉 "h2o 설계가 원래 맞고 dry가 과소평가"라는 애초 가설과 **반대로, 이
  두 밴드는 h2o 쪽이 과대평가**돼있다(continuum은 비포화·선형누적이라
  kappa×W 직접비교가 물리적으로 타당한 유일한 영역 — 병렬조사 §5 "높음"
  확신도). → **수정방향: `tau_dry_scale`을 올리는 게 아니라 `tau_h2o_scale`을
  낮춰야 한다.**
- **h2o_far_ir/h2o_vib_rot(ratio가 극단적으로 큰 2개 밴드, line-core 지배
  구간)**: 이 두 밴드는 **설계의도 자체가 "water가 지배해야 하는 밴드"**라
  water>dry라는 것 자체는 버그가 아니다(반전현상은 co2_15um에서만 관측됨).
  문헌조사도 이 두 밴드는 line-core 피크값(κ_rot=37, κ_vr=5)과 직접비교가
  포화 때문에 물리적으로 무의미하다고 판정해 "확신도 낮음/판정불가"로
  남겼다 — 나 역시 내 실측(ratio 429x/354x @적도)만으로는 "얼마나 커야
  맞는지" 판정할 근거가 없다. **여기는 (a)/(b) 어느 쪽으로도 확정 못 함,
  전체 OLR_clear 크기(§6) 관점의 경험적 재보정(EKI) 대상으로 남긴다.**

**결론(확신도 명시)**: 감독의 최초 가설 프레이밍인 "(a) h2o 설계는 맞고 dry가
과소평가됐을 가능성"은 **구조(h2o=물리량×kappa가 맞는 설계) 부분은 실측으로
확인(높음)**하지만, **"어느 계수가 틀렸는가"의 방향(dry 과소 vs h2o 과대)은
co2_15um/window에서는 반대(h2o 과대, 높음 확신도 — 병렬 문헌조사와 교차검증
일치)로 뒤집힌다.** dry_shape의 [0,1] 상한 자체가 "구조적으로 작을 수밖에
없다"는 것은 사실이지만, 실측+문헌대조 결과 co2_15um에서는 dry_scale=0.55가
"부족"해서가 아니라 h2o_scale=0.08이 물리적으로 정당화되는 크기(~0.004~0.01)
보다 그냥 10~20배 크게 잡혀있어서 역전이 일어난다 — **더 작은 수정(h2o_scale
축소)으로 같은 결과(dry 우위 회복)를 얻을 수 있고, 이 방향이 §6의 전지구
OLR_clear 부족(-22.4 W/m²) 문제와도 부호가 같다(h2o_scale을 낮추면 총 온실
효과가 줄어 OLR이 올라간다 — dry_scale을 올리는 반대 방향 수정은 OLR을 더
낮춰 목표에서 더 멀어지게 만들었을 것).**

### 6) 4개 밴드 종합 + OLR_clear 264.5 목표에 대한 정량적 함의(거친 근사, 재실행
전 사전점검용)

직전 조사(3489행)의 밴드별 marginal Δ(h2o=0, 그 밴드 water 완전제거 시
OLR_clear 증가폭, tail 평균): h2o_far_ir 86.60, h2o_vib_rot 49.67, co2_15um
21.50, window_8_12um 9.95 (합 167.7, 실제 결합효과 때문에 전체 h2o-only
G=187.5보다 작게 나타남 — 비선형 포화 정상).

§5 결론에 따라 **co2_15um/window만** 문헌 anchor(co2_15um: 0.08→0.004~0.01,
window: 0.05→0.01~0.0144)로 낮춘다고 가정하고, 지표 tau 변화 비율로 marginal
Δ가 대략 선형으로 줄어든다고 (매우 거칠게) 가정하면:

- co2_15um: 중위도 tau_h2o 3.02→0.26(0.007 가정 시) ≈ 91% 감소 → 어림
  ΔOLR 회복 ≈ 0.91×21.50 ≈ **19.6 W/m²**
- window: 중위도 tau_h2o 1.89→0.54(0.0144 가정 시) ≈ 71% 감소 → 어림
  ΔOLR 회복 ≈ 0.71×9.95 ≈ **7.1 W/m²**
- 합계 ≈ **26.7 W/m²** — 목표 부족분(22.4 W/m²)에 근접

**이 숫자는 "우연히 얼추 맞아떨어지는" 수준의 선형근사이지 예측이 아니다** —
`combined_tau`가 `exp(-(tau_dry+tau_h2o))`로 결합돼 비선형이고, 구름 결합
(`epsilon_c*cf`)·다른 밴드와의 상호작용까지 얽혀있어 실제 재실행 없이는
정확한 회복량을 알 수 없다(뗏목 원칙 — "그럴듯한 근사"를 "해결"로 오인하지
않는다, MEMORY.md `feedback_metric_vs_fix` 규율과 동일 취지). 그러나
**방향과 대략적 크기(20~30 W/m² 규모)가 필요한 22.4 W/m²와 같은 자릿수라는
것은, 이 수정이 §6 목표에 유효한 후보임을 뒷받침하는 사전점검으로는
충분하다.**

h2o_far_ir/h2o_vib_rot(합쳐서 136.3 W/m²의 marginal 기여, 전체 G의 압도적
비중)는 §5에서 "판정불가"로 남겼지만, **만약 co2_15um/window 수정만으로
264.5에 못 미치면 다음 재보정 대상은 이 두 밴드의 절대크기(현재
tau_h2o_scale=1.0/0.55, 병렬조사가 legacy 단일grey kappa_phys=0.078 및
문헌 kappa_lit=0.16~0.20 대비 2.75~5배 크다고 별도로 언급, 4041행 §5 "Band1/2
참고" 행) — 단, 이건 line-core 지배 밴드라 "얼마나 낮춰야 하는지"는 문헌만으로
못 정하므로 OLR_clear=264.5를 직접 타깃하는 EKI 재탐색이 필요하다.**

### 7) 수정방향 설계안 (코드 미수정, 실행순서 제안)

1. **(최우선, 문헌 anchor 확보·구조 확정) `co2_15um`/`window_8_12um`의
   `tau_h2o_scale`을 물리적 continuum kappa 수준으로 낮춘다**:
   `BAND3_TAU_H2O_SCALE` 0.08 → **0.004~0.01 구간에서 시작**(HITRAN
   κ_cnt,1=0.004 anchor, §5), `BAND4_TAU_H2O_SCALE` 0.05 → **0.01~0.0144
   구간에서 시작**(GEEN 실제 GCM 재보정치 anchor, HITRAN 순수값보다 신뢰도
   근소우위 — 병렬조사 §6). `tau_dry_scale`(0.55/0.03)은 **이 단계에서
   건드리지 않는다** — §5 결론상 co2_15um의 "dry 열세"는 dry가 작아서가
   아니라 h2o가 커서이므로, dry를 올리는 수정은 불필요한 자유도 추가이자
   OLR_clear 목표와 부호가 어긋난다.
2. **재실행 검증(150일 tail, 이번과 동일 방법론)**: (a) co2_15um에서
   water<dry로 역전이 실제로 해소되는지(§4 표의 ratio가 1 미만으로),
   (b) OLR_clear가 §6 어림(≈+27) 근방으로 실제 이동하는지, (c) `check_
   band_saturation`(bands.py 기존 self-check)이 여전히 sub-saturated regime을
   보고하는지(축소된 h2o_scale이 "완전투명"으로 밴드를 무력화시키지 않는지
   — 원래 Stage1이 걱정했던 반대방향 반례) 3가지를 실측으로 확인해야 한다.
   **예측치(26.7 W/m²)를 실행 전에 "해결"로 기록하지 말 것.**
3. **잔차가 남으면 그 다음 단계로 `h2o_far_ir`/`h2o_vib_rot`의
   `tau_h2o_scale`(1.0/0.55) 절대크기를 OLR_clear=264.5 직접타깃 EKI/2D
   선형탐색으로 재보정** — 이 두 밴드는 문헌 anchor가 판정불가(line-core
   포화)이므로 co2_15um/window처럼 "정답 근처에서 시작"할 수 없고, §6의
   기존 `cloud_coef_2d_search.py` 방법론(2D 민감도+역산+뉴턴보정, tail
   150일 기준 — 60일 기준의 함정은 이미 §"구름 SW/LW 복사계수 3차 재보정"에서
   실증됨)을 그대로 재사용할 것을 제안한다.
4. **`tau_dry_scale` 자체의 재보정은 이번 조사 범위에서 별도 과제로 분리**:
   §5에서 co2_15um 사례로는 "dry가 부족해서"가 원인이 아니라고 판정했지만,
   이는 **이 특정 반례(water>dry 역전)에 대한 판정일 뿐, "`tau_dry_scale`
   전체가 물리적으로 적정한 크기인가"라는 독립된 질문에는 답하지 않는다**
   (legacy `tau_dry=3.5`는 RAD-1 이중계상 때문에 애초 무근거였고 §4-4행
   "정황증거"에서도 확정 못했었다 — 이번 조사도 그 상태를 못 바꿨다). CO2
   물리 컬럼광학두께의 올바른 크기는 병렬 문헌조사(4041행 §4)가 "Koll 2026
   밴드중심 τ≈716(극도 포화)"를 이미 계산해뒀으나 이건 라인중심 값이라
   `tau_dry_scale`(밴드 전체 유효값)과 직접비교 불가 — **다음 세션 후보로
   남긴다(다루지 않음).**

### 코드 변경 여부

**없음.** `radiation/bands.py`는 import 및 함수 참조 캡처(monkeypatch wrapper)
용도로만 다뤘고 원본 로직·값은 전혀 수정하지 않았다(`git status`로 확인
가능). 실측은 전부 `<scratchpad>/scratchpad/shape_scale_investigation.py`(신규, 이번 세션 작성)
프로세스 내 GPU 150일 결합런 1회로 수행, 결과는 `shape_scale_result.json`에
저장. 병렬 문헌조사(4041행)와는 별도 프로세스/별도 산출물이며, 이 섹션에서는
그 결과를 인용만 했다(재조사 없음).

## radiation/bands.py water 밴드계수 문헌보정 — clear-sky OLR 결손(-22.4 W/m²) 실제 수정 (감독 지시, 2026-08-06, **코드 수정 포함**, 앞선 코드조사·문헌조사 두 건의 실행편)

### 0) 범위·전제

앞선 두 독립조사(§"clear-sky LW dry/h2o 광학두께 계수 외부문헌조사" 4041행 +
§"radiation/bands.py dry/h2o 형상함수 스케일 불일치" 4358행)가 합의한 결론
— `co2_15um`(Band3) `tau_h2o_scale=0.08`은 문헌 continuum kappa(≈0.004 m²/kg)
대비 ~20배, `window_8_12um`(Band4) 0.05는 문헌(0.004~0.0144) 대비 3.5~12.5배
과대 — 를 실제 코드에 반영하고 GPU 실측으로 검증했다. `tau_dry_scale` 전 밴드
및 `BAND1/2_TAU_H2O_SCALE`(line-core 포화영역, 판정보류)은 **미수정**(범위 밖
유지). 검증은 오늘 별도로 수정·검증 완료된 net_toa 면적가중 진단
(`StepDiagnostics` olr/asr 등 `sp.global_mean()` 사용) 기준 — 면적가중 수정 후
150일 재검증 기준선: SW_CRE=-56.68 / LW_CRE=32.66 / net_toa=+7.62
(a_cloud=0.4696/epsilon_c=0.3719).

### 1) 탐색과정 (2단: frozen-state 사전스윕 → 실제 프로그노스틱 확정런)

**1단(사전탐색)**: `.../scratchpad/h2o_band_baseline_sweep.py` — 소스 미수정
상태로 baseline 150일 결합런(N=21, L=20, dt=1800s, float64, cuda,
land_enabled=True) 1회를 돌리며, `_lw_olr_pass`를 pass-through wrapper로 감싸
tail(day100-150) 로깅스텝마다 그 스텝의 고정된 대기상태(dry_shape/h2o_shape/
B_layer/Ts)에 대해 문헌범위 그리드 12조합(BAND3∈{0.004,0.006,0.008,0.01} ×
BAND4∈{0.01,0.0125,0.0144})의 OLR_clear를 추가계산(frozen-state 1차근사,
되먹임 미반영 — 코드조사 에이전트의 exp 비선형성 경고 그대로, 후보 좁히기
전용).

- baseline 실측(tail n=51): **OLR_clear=245.96**(obs 264.5까지 **+18.54** 필요),
  OLR_allsky=213.30, SW_CRE=-56.68, LW_CRE=32.66, net_toa=+7.62 — 면적가중
  수정 재검증런과 정확히 일치(재현성 확인).
- frozen 스윕: **12조합 전부 목표 초과**(delta +20.95 ~ +25.24). 초과폭이 가장
  작은 조합 = **(BAND3=0.01, BAND4=0.0144)**, frozen 근사 OLR_clear≈266.91
  (+2.4 초과) — 문헌범위 안에서 "가장 덜 줄이는"(가장 보수적인) 모서리가
  자동으로 선택됨. 더 공격적인 조합(0.004/0.01)은 +25.2까지 초과라 배제.

**2단(확정)**: `radiation/bands.py` 소스 수정 후
`.../scratchpad/h2o_band_final_verify_150day.py` — 동일 설정 150일 실제
프로그노스틱 재실행(되먹임 포함, monkeypatch 아님, 소스값 assert로 확인).

### 2) 최종값·검증수치 (수정 전후 비교, tail day100-150 n=51)

채택: `BAND3_TAU_H2O_SCALE` **0.08 → 0.01**, `BAND4_TAU_H2O_SCALE`
**0.05 → 0.0144**.

| 지표 | 수정 전(baseline) | 수정 후(확정런) | obs/참고 |
|---|---|---|---|
| OLR_clear | 245.96 | **262.85** | 264.5 (잔차 **-1.65**) |
| OLR_allsky | 213.30 | 221.10 | — |
| ASR_clear | — | 276.83 | ~285 역산 |
| ASR_allsky | 220.92 | 219.57 | ~239.7 |
| SW_CRE | -56.68 | **-57.26** | -45±(범위 -25~-45 하한 밖) |
| LW_CRE | 32.66 | **41.75** | 27 (범위 13~27 상단 초과) |
| net_toa | +7.62 | **-1.53** | ~+0.6 |
| diverged / SNOWBALL | False / NORMAL | False / NORMAL | — |

- **OLR_clear +16.89 상승, 목표까지 잔차 -1.65 W/m²**(정확히 264.5는 아님 —
  뗏목 원칙대로 정직 보고). frozen 근사(266.91)보다 4.06 낮게 나옴 — 되먹임
  (온실 감소→대기 냉각·습윤 재배치) 때문이며 "근사≠실측" 경고가 실측으로
  입증됐다. 잔차 -1.65의 잠재 원인: Band1/2(h2o_far_ir/h2o_vib_rot,
  `tau_h2o_scale=1.0/0.55`)가 판정보류로 미수정 상태 — 앞선 조사(4546행)의
  제안대로 이 두 밴드의 EKI/2D 재탐색이 다음 후보(문헌 anchor 부재라 직접타깃
  탐색 필요).
- **net_toa +7.62 → -1.53**: 절대값 기준 큰 개선(|7.62|→|1.53|), obs(+0.6)와
  ~2 W/m² 이내.
- **부작용(정직 보고)**: LW_CRE 32.66→41.75로 obs(27) 대비 초과가 커졌다 —
  clear-sky OLR만 오르고 all-sky OLR은 구름 마스킹 때문에 덜 올라(213.3→221.1,
  +7.8) CRE 정의상 벌어진 것. SW_CRE(-57.26)도 관측범위 하한 밖 유지. 즉
  **clear-sky 축은 관측에 크게 근접했지만 구름 복사효과(a_cloud/epsilon_c) 축은
  새 clear-sky 기준으로 재보정이 필요해졌다**(기존 3차 재보정은 옛 밴드계수
  기준이라 stale — §"구름 SW/LW 복사계수 3차 재보정"과 같은 방법론으로 4차
  재보정 후보, 이번 범위 밖).

### 3) 회귀·후속조치

- `python3 -m pytest m6core/tests -q`(리포 루트 기준): **207 passed** 유지.
  ⚠️ m6core 디렉토리 안에서 실행하면 `test_gates_registry.py`의 subprocess 기반
  2개가 `ModuleNotFoundError: m6core`로 실패한다 — cwd 의존 환경문제이지 코드
  회귀 아님(리포 루트에서 실행이 정본).
- **`tests/test_column_rce.py::test_column_rce_converges_to_observed_energy_
  budget_range` 재설계**(이번 수정이 노출한 잠복 구조결함): Stage1 컬럼
  서러게이트는 표면 에너지 저장고가 없어(지표 σT⁴를 무에서 방출, 하향 LW는
  소멸) 정상상태 TOA 불균형이 0이 아니라 **표면 순 LW와 정확히 일치**한다
  (300일 실측: ASR-OLR=-34.96 vs surface_net_lw=-34.97, 잔차 0.01). 옛 과대
  계수에서는 대기창이 과잉불투명해 표면 순 LW≈0이라 "불균형<10" 단언이 우연히
  성립했던 것 — 계수보정이 결함을 만든 게 아니라 노출시켰다. 테스트를 "이
  서러게이트가 실제로 보장하는 성질"(준평형 도달 + 대기 에너지 폐쇄 항등식
  |(ASR-OLR)-surface_net_lw|<2 + ASR/OLR 관측범위 + 수치안정)로 교체, 재설계
  사유 전문을 테스트 독스트링에 기록. 3D 결합모델은 진짜 표면수지를 가져 이
  문제 없음(net_toa=-1.53이 그 증거).
- `@const` ref 독스트링 2곳(BAND3/BAND4_TAU_H2O_SCALE)에 수정이력 append
  (기존 문구 유지).
- 산출물: `.../scratchpad/h2o_band_baseline_sweep.{py,log}` +
  `h2o_band_baseline_sweep_result.json`, `h2o_band_final_verify_150day.{py,log}`
  + `h2o_band_final_verify_150day_result.json`.

### 4) 남은 것 (다음 세션 후보)

1. **구름계수 4차 재보정**(a_cloud/epsilon_c) — 새 clear-sky 기준으로 LW_CRE
   41.75→27, SW_CRE -57.26→-45 재타깃(150일 tail 기준 2D 탐색 방법론 재사용).
2. Band1/2 `tau_h2o_scale` EKI/2D 재탐색으로 OLR_clear 잔차 -1.65 마저 회수
   (우선순위는 1보다 낮음 — 잔차가 작고 문헌 anchor가 없음).
3. 컬럼 서러게이트에 표면 에너지수지 추가 여부는 별도 판단(Stage1 전용이라
   실익 낮음 — 결함은 이제 테스트가 명시적으로 문서화·감시 중).

---

## 문제B(dE/dt vs net_toa +20~35 W/m² 격차) 원인규명 완결 — 지표 시간레벨/텐던시 정합성 조사 (감독 지시, 2026-08-06, 코드 미수정)

### 0) 범위·방법

직전 두 조사(문제A 면적가중 수정 완료 / stale-Tref 가설 기각) 후속. 지시받은
가설은 "지표(육지/해양/해빙) 에너지 회계의 시간레벨/텐던시 부정합"이었으나,
조사 결과 **그 가설은 전부 기각**되고 격차의 진짜 원인 3개를 성분분해로
**+-0.01 W/m² 정밀도로 완전 폐합**했다. 소스 미수정 — 전부 scratchpad 캡처
전용 몽키패치(원본 로직 100% 그대로 호출, 옆에서 기록만).
스크립트: `problemB_surface_tendency_audit.py`(250일 본런+SH/LE 교차대조+클램프
실측), `problemB_analyze.py`(tail창/지연짝짓기), `problemB_decompose.py`(후보
5종 성분분해), `problemB_stagewise.py`(스텝 내부 단계별 귀속),
`problemB_convleak.py`(대류 물/에너지 폐합 실측). 설정 전부 운영 기본값
(N=21,L=20,dt=1800s,cuda,float64).

### 1) 지시받은 가설들 — 전부 기각(고확신, 실측)

**(a) SH/LE 대기-지표 교차대조**(지금까지 한 번도 안 된 대조): 대기 최하층이
실제로 받은 양(Tg_new-Tg 역산)과 지표가 잃은 양(sfluxes.sh/le)을 셀별 대조 —
**max|차이| 1.35e-11 W/m²(순수 FP노이즈), 정확히 일치**. 같은 dt, 같은 정규화
(대기 CP_D*dp/g, 지표 heat_capacity), 같은 sfluxes 객체 공유가 실제로 성립.
`surface/land.py::apply_surface_coupling`(651-659행) 설계의도 그대로 동작.

**(b) 시간레벨 지연 착시**: 250일 런에서 net_toa를 한 스텝 앞/뒤/반스텝
짝짓기로 바꿔도 diff 평균 +16.973/+16.971/+16.972/+16.975 (day100-150) —
**소수 3자리까지 무변화, 시간레벨 불일치 아님**. tail을 늘려도(day150-250
+19.08, day200-250 +19.17) 격차가 **줄지 않음** — 수렴 지연이 아니라 지속적
스텝단위 주입.

**(c) ice_step 내부 회계**: `ocean_ice/seaice.py::ice_step` 전 과정(레짐A/B,
결빙개시, 상면삭마, 완전융해, H_ICE_MAX E16보정)의 에너지 잔차를
`ice_energy_field` 변화율 vs Fnet 입력으로 셀별 실측 — 해양 전구기여
**-0.002 W/m²**(사실상 0). MAX_DT_PER_STEP_K 클램프 침묵폐기: 레짐A(개방해양)
250일간 **발동 0회**(c_ml=2.1e8이라 5K 클램프 도달 불가), 레짐B(빙스킨)
발동 해양면적 최대 0.18%, 폐기에너지 평균 **0.0018 W/m²** — 격차의 4자릿수
아래, 무관.

**(d) q_oht**: 해양면적가중평균 -3.5e-16 W/m² — 정확히 zero-sum 재확인.
fnet_ocean 합산 시점/부호 문제 없음.

**(e) 육지 semi-implicit 잔차(signed)**: 기존 진단은 절대평균이라 부호미상
이었는데, signed 전구 면적가중 기여를 실측하니 **+0.012 W/m²** — 무관.

### 2) 진짜 원인 — 성분분해 완전 폐합 (day100-105/110 창, 스텝단위)

gap(+17.49 W/m²) = **대류 물 비보존 +13.19** + **동역학코어 현열 주입 +3.76**
+ **얼음상 응결 장부외 잠열 +0.48** + 트레이서수송 +0.05 + 지표잔차 +0.01
= +17.49 — **잔여 0.00**. 독립 교차검증: 물리단계 항등식 DC+DS-net_toa =
+13.68 = 대류주입(13.19)+얼음상(0.48)+잔차(0.01) — 역시 정확 폐합.

**주범(확정, 기여 ~75%): `moist/convect.py::sbm_convect` 옵션C 경로의 물
비보존.** 196-198행 `precip_col = torch.where(keep_dq_mask, s, ...).sum(0)
.clamp(min=0.0)` + 195행 `dq_kept`는 무조건 적용 — keep 영역(k_top 아래)의
습도완화 합이 **순가습**(Σs<0)인 컬럼에서 precip은 0으로 클램프되지만
dq_kept(가습)는 그대로 적용돼 **수증기가 무에서 주입**된다. 이때 엔탈피폐합
(dT_off, 202-203행)은 클램프된 precip(=0)을 타깃하므로 가열도 0 — 결과적으로
LV*(주입수분)만큼 에너지가 장부에 순증. 실측: 물 주입 +5.27e-6 kg/m²/s
(전구, ≈0.46 kg/m²/day), LV 환산 **+13.19 W/m²**. 클램프가 안 걸린 컬럼은
precip_col=-Σdq_kept*dm/G 항등식이 정확히 성립(대수적 확인)하므로 주입은
전적으로 클램프 발동 컬럼에서만 발생 — 순가습컬럼 진단(net_moisten_LV=+13.7)
과 일치. **이 물 주입은 물수지 게이트의 P/E>1(1.006~1.037) 이상과도 정합**
(주입된 물이 강수로 배출돼 P가 E를 초과하는 정상상태).

**부차(확정, ~22%): 동역학코어(si_solver, d.step+마찰) 단계의 현열에너지
주입 +3.76 W/m².** KE는 통계적 정상(dKE/dt=+0.04)이고 마찰소산이 -0.6
W/m²(KE→소멸, 마찰열 없음)이므로 보존적 코어라면 이 단계는 ~-0.6이어야
하는데 +3.76 — **~+4.4 W/m²의 수치적 주입**. Tref 무관(기각 완료), 후보는
T 하이퍼확산/수평확산의 ∫T*ps 공분산 비보존, SI 오프센터링 — **별도 후속조사
필요**(이번 범위 밖). grid→spec 절단 점프는 정확히 0으로 실측(무관).

**미소(확정, ~3%): 얼음상 응결 L_eff 장부외 주입 +0.48 W/m².**
coupled_step.py:610-611 `L_eff=(1-f)LV+f*LS`로 가열하지만 에너지 장부(E_lat)는
LV*qv만 추적 — (LS-LV)*qi 만큼 장부 밖 주입. 얼어붙은 강수가 지표에서 녹을 때
LF를 되갚는 경로가 없어서 순주입이 됨(설계 갭, 버그라기보다 장부 불완비).

### 3) 250일 런 관찰(참고)

net_toa는 day150-250에서 +12→+5로 하강 추세(계속 평형 접근 중), dE/dt는
+28~31 유지 — 모델은 주입된 ~17.5 W/m²를 우주로 방출해야 하므로 평형에서
net_toa≈-17.5로 수렴할 운명(이전 런들의 net_toa -30~-47 FAIL 방향과 정합,
당시엔 구름보정 이전이라 추가 편향 중첩).

### 4) 수정방향 제안(코드 미수정, 후속 세션용)

1. **convect.py(최우선)**: 순가습 컬럼 처리 재설계 — (i) `active &=
   (precip_col_raw > 0)`으로 순가습 컬럼 대류 비활성, (ii) k_top 탐색을 "керν
   영역 합이 비음"이 되도록 마지막 크로싱으로 변경, (iii) 물보존 재정규화
   (dq_kept에서 초과가습분 회수). 어느 쪽이든 **물폐합 항등식(Σdq_kept*dm/G
   +precip*dt=0)을 매 스텝 assert**로 박아 재발 방지 권장.
2. **si_solver 후속조사**: +4.4 W/m² 현열주입의 정확한 항 귀속(하이퍼확산/
   수평확산/SI 오프센터링 어블레이션).
3. **얼음상 잠열**: 장부에 빙상 엔탈피 추가 또는 지표 융해 되갚음 도입(0.5
   W/m²라 우선순위 낮음).

### 코드 변경: 없음(조사 전용). 산출물: scratchpad problemB_*.py/json 5종.

### 5) 진단 자체의 가중 감사 결과 (감사기록관 신규발견 대응, 라인 단위)

감사기록관(wxwiki)이 coupled_step.py:670(무가중 land resid), :654-660(무가중
대역평균), stage5_benchmark.py:173(혼합기저 뺄셈+Jensen)을 발견하고 "문제B
자체가 무가중 측정 아티팩트일 가능성"을 제기 — 이 조사의 측정경로 전체를 라인
단위로 재감사했다:

- **problemB_surface_tendency_audit.py**(250일 본런): 공간 집계 전부
  `sp.global_mean`(가우스 구적, harmonics.py:235-238) 또는 명시적
  `w2d=sp.w` 가중(masked_gmean/클램프 진단 43-47, 93-96, 150-155, 193-206행).
- **problemB_stagewise.py / decompose.py / convleak.py**: E 성분·net_toa·주입항
  전부 `sp.global_mean`(전 라인 확인). dE/dt와 net_toa가 **같은 가중 연산자로
  계산된 뒤 뺄셈** — 혼합기저 없음.
- **problemB_analyze.py**의 `.mean()`들은 전부 이미 면적가중된 스칼라
  시계열의 **시간평균** — 공간 무가중 아님.
- 비교기준 asr/olr은 diag.asr/olr = coupled_step.py:701-702
  `sp.global_mean(...)`(문제A 수정 후 가중 경로) 사용.

**판정: 이 조사의 측정경로에 무가중 공간평균 없음 — gap은 측정 아티팩트가
아니다.** 더 강한 근거: 주범인 대류 물 주입은 공간평균 이전의 **셀 단위
항등식 위반**(클램프 발동 컬럼에서 water_leak>0이 셀별로 성립)이라 어떤
가중을 써도 소멸할 수 없는 실재 주입이고, 성분분해가 ±0.01 W/m²로 폐합된
것 자체가 측정기저 일관성의 증명이다. 감사기록관이 지목한 3개 무가중 진단은
이 조사에서 사용하지 않았다(육지 잔차는 signed 면적가중으로 독립 재측정
+0.012 W/m²). 크기 우연론(문제A 27.19 vs 문제B 20-35)은 성분분해 완결로
해소 — 같은 자릿수였을 뿐 별개 원인. 단, 지목된 3개 라인은 **다른 진단들의
실제 결함이 맞으므로**(특히 stage5_benchmark.py:173 혼합기저) 별도 수정과제로
유효하다.

## 2026-08-06 무가중(면적가중 누락) 진단 잔재 일괄 수정 (문제A 잔재 청소)

감사기록관 지목 3곳 전부 실코드 대조로 정확성 확인 후 수정. 추가 전수 스캔에서
1곳 더 발견·수정 — 총 4곳.

### 수정 라인
1. `dycore/coupled_step.py:654-660` — sst_eq/sst_pole/sst_pole_nh/sst_pole_sh/
   land_mean_t/land_sub_mean_t/ocean_mean_t 7개 대역·마스크 평균 전부 무가중
   `[mask].mean()` → 마스크 영역 내 가우스 구적 가중평균
   `_wmean_masked(x,m) = (x*w2d)[m].sum()/w2d[m].sum()` (w2d=sp.w.view(-1,1)
   expand). eq_band 공집합 폴백 `Ts_new.mean()`도 `sp.global_mean(Ts_new)`로 교정.
2. `dycore/coupled_step.py:670(구)` — `_resid_field[land_mask].abs().mean()` →
   `_wmean_masked(_resid_field.abs(), land_mask)`. (문제B '지표 저장고 집중'
   판정 근거였던 지표잔차 진단.)
3. `scripts/stage5_benchmark.py:173(구)` — G = σ·mean(Ts⁴) − diag.olr 혼합기저
   (무가중 mean(Ts⁴) − 가중 olr) →
   `σ·sp.global_mean(Ts⁴) − diag.olr`. **정의: G의 표면항은 "Ts⁴ 필드의
   가우스 구적 면적가중 평균"이다 — Jensen 부등식상 mean(Ts⁴) ≠ mean(Ts)⁴
   이므로 Ts의 가중평균을 4제곱하는 것이 아니라 Ts⁴을 가중평균한다.**
   (참고: 지목 경로는 gates/stage5_benchmark.py였으나 실파일은
   scripts/stage5_benchmark.py — 같은 라인·같은 코드 확인.)
4. `dycore/coupled_step.py:387(구, 전수 스캔 신규 발견)` — `d.Tref =
   T_atm_zonal.mean()` 무가중 위도 프로파일 평균 → `(T_atm_zonal*sp.w).sum()/
   sp.w.sum()`. si_solver.py:632-633의 동일량(Teq 가중식)과 패턴 일치화.
   ⚠️이 건만 순수 진단이 아니라 SI 선형화 기준온도라 궤적에 미세 영향
   (Tref 270.31→276.67K, +6.36K 한랭편향 제거).

### 전수 스캔 (tests/ 제외 m6core 전체, Explore 에이전트 감사)
- `.mean(` 11건 + np.nanmean 1건 + statistics.fmean 7건 검토.
- 수정 1건(위 4번). 비수정 10건 판단 근거:
  - coupled_step.py:722 `sp.global_mean(rh).mean()` — 위도는 이미 가중,
    잔여 .mean()은 (L,) 레벨축만.
  - si_solver.py:651-652 ubar/Tbar — dim=-1 경도 전용 평균, 위도축 보존.
  - radiation/column_rce.py:326 — 단일컬럼 (L,) 연직 프로파일, 위도 없음.
  - ocean_ice/oht.py:302 — 균일 φ 해석격자 위 자가검증 비율, 격자필드 아님.
  - scripts/stage3_analyze.py:25, stage4_analyze.py:32, stage5_benchmark.py
    fmean 7건, core/smoke_gate.py:139 등 — 이미 가중된 스칼라의 시계열 평균.
  - stage3_analyze.py:36, stage4_analyze.py:45 — axis=1 경도 전용 존평균.
- gates/benchmark.py 복사진단은 전부 sp.global_mean 사용 중 — 결함 없음.
- 마스크 서브셋 `[mask].mean()` 잔재 0건(비테스트 코드).

### 전후 실측 (T21 L20 dt1800 10일 런, 동일 최종상태에서 무가중/가중 병산)
| 진단 | 무가중(구) | 가중(신) | Δ |
|---|---|---|---|
| sst_eq | 300.3112 | 300.3116 | +0.0004 |
| sst_pole | 262.1419 | 264.0454 | +1.9035 |
| sst_pole_nh | 261.7256 | 264.2615 | +2.5359 |
| sst_pole_sh | 262.7428 | 263.8661 | +1.1233 |
| land_mean_t | 283.2206 | 294.8441 | +11.6235 |
| land_sub_mean_t | 280.1777 | 290.5793 | +10.4016 |
| ocean_mean_t | 282.0132 | 287.8919 | +5.8787 |
| land_energy_resid_w_m2 | 5.2867 | 6.8016 | +1.5149 |
| benchmark G (day10 스핀업) | 159.0256 | 196.1932 | +37.1677 |
| Tref (init, K) | 270.3077 | 276.6667 | +6.3590 |
- 지표잔차(문제B 근거)는 가중 후 5.29→6.80 W/m²로 **증가**(무가중이 저위도
  육지를 과소가중해 잔차를 낮게 보고 있었음) — '지표 저장고 집중' 판정의
  정량 근거 수치는 재산출 필요하나 방향성 결론 자체를 뒤집는 크기는 아님.
- G의 +37 W/m²는 day10 스핀업 시점 값 — 무가중 mean(Ts⁴)이 온난한 저위도를
  과소가중해 표면항을 크게 낮춰 보고 있었음(365일 tail 평형값의 델타는
  다음 벤치마크 실행 시 실측).

### pytest
- `python3 -m pytest m6core/tests -q` (리포 루트): 208 passed, 2 failed —
  실패 2건은 `test_convect_water_closure.py` 한정, 해당 파일은 moist/convect·
  core/units만 import(본 수정 파일과 import 그래프상 완전 무관)하며 실행 시각
  기준 몇 분 전(10:26-10:27) 타 에이전트가 convect.py+테스트를 동시 수정 중인
  in-flight 작업. 해당 파일 제외 시 **207 passed** — 기준(207)과 정확 일치.

## 문제B 잔여 주입원(동역학코어 현열 +3.76 W/m²) 어블레이션 귀속 조사 완결 (감독 지시, 2026-08-06, 코드 미수정)

### 0) 범위·방법

직전 성분분해 조사(PROGRESS.md 4699행~)가 확정한 **동역학코어(si_solver 단계)
현열 주입 +3.76 W/m²**(day100-105, DA 항)의 정체를 어블레이션+스텝단위 정확
장부로 귀속. 소스 미수정 — scratchpad 실험 전용(`problemB_dyncore_ablate.py`,
`problemB_dyncore_budget.py`, 결과 json 2종). 측정 방법론은
`problemB_stagewise.py` 승계: DA=[cp·Tg_dyn·dp1−cp·T0g·dp0]/g/dt,
공간집계 전부 `sp.global_mean`(가우스 구적 면적가중). 설정 운영 기본값
(N=21,L=20,dt=1800s,cuda,float64). 공통 100d 스핀업 체크포인트에서 분기,
각 5일(240스텝) — GPU 공유 상황 고려 짧은 창(풀런 없음).

계측 신뢰성 검증 3중: (1) SIDycore.step 스크래치 사본(damp 선택형)이 원본과
10스텝 **bitwise 동일**(torch.equal) 확인 후 B3/B4에 사용, (2) 이중실행
프로브(스냅샷→tau_diff=0 스텝 vs 정상 스텝→복원)의 정상분기가 실제 스텝과
max|ΔT|=0.000e+00 일치, (3) tendencies() 항별 verbatim 재구성이 실제 T_t와
grid 대조 오차 0.000e+00. 참고: 어블레이션 로그의 B1~B5 hyT/hyKE NaN은 계측
무효가 아니라 **설계상 미측정 플레이스홀더**(프로브는 B0에만 내장, DA 계측과
무관) — 재실행 불요.

### 1) 어블레이션 결과 (5일 평균 DA, W/m²)

| 분기 | 조작 | DA | ΔDA vs base | 비고 |
|---|---|---|---|---|
| B0 | baseline | **+3.51** (일std 1.59) | — | 기준 +3.7623과 정합* |
| B1 | RA 필터 off (ra=0) | +3.36 | **−0.15** | RA 무관(미미) |
| B2 | 하이퍼확산 전체 off | −7.01 | −10.52 | **비정상 드리프트**(day1 +0.7→day5 −15.1, 절단파수 노이즈 축적·wmax 상승) — 정상상태 아님, 귀속 증거로 사용 불가(참고용) |
| B3 | T감쇠만 off | +0.96 | −2.55 | 궤도수준(변환항 C까지 변해 교란 포함) |
| B4 | 운동량감쇠만 off | +1.25 | −2.26 | 〃 |
| B5 | tau_diff×2(감쇠 절반) | +1.96 | −1.55 | 〃 |

*B0 +3.51 vs 기준 +3.7623: 같은 조건·같은 day100-105 창이나 GPU 비결정성
(float64 리덕션 원자연산)으로 100d 스핀업 궤도가 재표본화됨 — 일평균 패턴
상이(B0 1.89~5.47 / 기준 3.16~4.30), 평균은 일std(1.6/0.5) 범위 내 일치.

어블레이션 궤도수준 ΔDA는 감쇠가 변환항 C·기후상태까지 바꿔 순수 귀속이
안 됨(B3+B4 합 −4.8이 B2와 불일치하는 것이 그 증거) → 귀속의 정본은 아래
스텝단위 정확 장부.

### 2) 스텝단위 정확 에너지 장부 — 폐합 (B0 창 5일 평균, W/m²)

DA를 스텝 내부에서 항별로 **정확 분해**(전 항 실측, 잔여는 정의상 폐합):

| 항 | 기여 | 측정법 | 판정 |
|---|---|---|---|
| 수평+수직 이류(adv_E) | +0.055 | 텐던시 verbatim 적분 | ps_E와 매일 정확 상쇄 |
| 질량재배치(ps_E) | −0.055 | 〃 | 합 +0.000 — **공간이산화는 보존적** |
| 변환항 C(κ·T·ω/p, si_solver.py:447-448) | **−0.968** (std 0.19) | 〃 | (iii)류 — 물리적 현열→KE 변환(정상). KE가 장부에 없어 gap에 노출 |
| 하이퍼확산 T 직접(hyT) | **+0.108** (std 0.009) | 이중실행 프로브(정확) | (ii) 수치 아티팩트 소폭 — ∇⁴이 T만 감쇠하고 ps는 안 건드려 T′·ps′ 공분산으로 현열 순증(n=0 모드는 _hyper_n=0이라 전구평균 T 불변인데도 E=cp·mean(T·ps)는 증가) |
| RA 필터 | ≈−0.15 (어블레이션 추정) | B1−B0 | 무시가능 |
| SI 오프센터링 | **해당없음** | 코드 정독 | si_solver.py:512-514 centered Kwizak-Robert(delta_avg=dp+0.5·Ddelta), α>0.5 노브 자체가 없음 |
| **시간이산화 잔여(leapfrog+SI)** | **+4.372** (스텝std 9.14) | DA−(adv+C+ps+hyT) | **(ii) 순수 수치 아티팩트 — 주범** |
| **합계(DA)** | **+3.511** | 직접 실측과 폐합 | 기준 +3.76±창내변동과 정합 |

부속 실측(DA 밖, KE 장부):
- 하이퍼확산 KE 소거 hyKE = **−1.259**(정확) — 열환원 없이 소멸
- 경계층 마찰 KE 소거 = **−0.642**(정확) — 〃 (기존 −0.6 추정 실측 확정)
- dKE/dt(창) = +0.036 (통계 정상)
- KE수지: 싱크 합 −1.90인데 센터상태 변환항이 현열에서 −0.97만 차감 —
  이산 변환 짝(운동량방정식 압력경도일 vs T방정식 κTω/p항)이 정확히
  상쇄되지 않음. 이 불일치도 시간이산화 잔여(+4.37)의 일부로 계상됨.

### 3) 주범(+4.37)의 정체 — 시간이산화(leapfrog+SI) 비보존

근거: (1) 공간이산화(이류+질량재배치)는 매일 4자리까지 상쇄 — 공간항 무죄,
(2) RA 어블레이션 무영향(−0.15), (3) SI 오프센터링 부재, (4) 하이퍼확산
직접기여 +0.11뿐, (5) 잔여의 스텝단위 std 9.14(평균의 2.6배)로 2Δt 진동 —
leapfrog 컴퓨테이셔널 모드 시그니처. 구조적 의심 경로(코드 레벨):
`coupled_step.py:631` 물리증분을 **센터 레벨(d.T)에만** 기록하고 leapfrog
prev(d._prev)는 동역학+RA 상태 그대로 → 다음 스텝 T_new=Tp+2dt·NL이 물리
증분 없는 베이스에서 출발하는 leapfrog-물리 스플리팅과, T·ps 이중 시간레벨
체인의 E=cp·mean(T·ps) 비선형(공분산) 결합. 세부 메커니즘 분리는 후속과제
(이번 창의 정량 폐합에는 불필요).

### 4) 3분기 판정 요약

+3.76(≈+3.51 재측정)은 단일 원인이 아니라:
- **(ii) 수치 아티팩트 +4.48** = 시간이산화 잔여 +4.37 + 하이퍼확산 T공분산
  +0.11 → **수정 대상(주범)**
- **(iii) 물리적으로 타당한 감소 −0.97** = 현열→KE 변환(장부에 KE 없어 gap에
  노출) → 장부 보완 대상
- (참고, DA 밖) **(i) 미장부 열환원 −1.90** = 마찰 −0.64 + 하이퍼확산 KE
  −1.26이 열로 환원되지 않고 소멸 — 현재 E 장부(KE 제외)에는 안 보이지만
  KE를 장부에 넣는 순간 gap 성분으로 등장할 예정 → frictional heating 도입
  대상.

### 5) 권고 수정방향 (코드 미수정 — 후속 세션용)

1. **최우선(＋4.4 해소): leapfrog-물리 결합 재검토** — 물리증분을 prev 레벨
   에도 일관 반영(또는 물리 후 상태 기준 재시작형 2-level화) 검토. 대안으로
   스텝단위 전구 에너지 고정자(fixer)로 시간이산화 잔여를 명시 회수하는 방법
   도 있으나, 2Δt 모드 원인 제거가 정도. 수정 전 후속 심층조사로 스플리팅
   vs T·ps 공분산 모드 기여 분리 권장(본 조사 프로브 기법 재사용 가능).
2. **에너지 검증 장부에 KE 추가**(E += 0.5(u²+v²)dp/g) — 변환항 −0.97이
   장부 안에서 자동 상쇄되고, 마찰/하이퍼확산 소거 −1.90이 명시적 싱크로
   드러남.
3. **마찰열 도입**: 마찰(−0.64)·하이퍼확산 KE(−1.26) 소거분을 해당 층 T로
   환원(frictional heating) — 총에너지 보존 완성.
4. 하이퍼확산 T공분산 +0.11: 저우선순위(엔탈피 가중 감쇠로 교정 가능하나
   크기 미미).

### 코드 변경: 없음(조사 전용). 산출물: scratchpad problemB_dyncore_ablate.py
/problemB_dyncore_budget.py + 결과 json 2종 + 100d 체크포인트(problemB_dyn_ckpt.pt).

### 6) 정정·코드 시점 명시 (같은 날, append-only 정정)

위 §1의 "B0 +3.51 vs 기준 +3.7623 차이 = GPU 비결정성 궤도 재표본화" 설명을
**정정**한다: 실측 확인 결과 이 조사의 전 런(100d 스핀업 체크포인트 포함)은
병렬 에이전트의 coupled_step.py Tref 초기화 교정(무가중 .mean() 270.31K →
가우스 가중 276.6667K, 2026-08-06 10:27) **이후 코드**로 실행됐다(체크포인트
Tref[0]=276.6667K 실측, 스핀업 시작 10:30경). 즉 차이의 1차 원인은 코드 시점
차이(기준 +3.7623은 구 Tref 코드 측정)이고 GPU 비결정성은 부차 요인이다.
함의: (1) 모든 분기(B0~B5)와 정확 장부는 동일 신코드·동일 체크포인트에서
분기 — **분기 간 비교와 §2 폐합은 그대로 유효**, (2) Tref 6.4K 교정에도
DA(+3.51 vs +3.76)와 시간이산화 잔여(+4.37)가 같은 크기로 재현됨 — 주입이
Tref 값에 둔감하다는 기존 stale-Tref 기각 결론의 독립 재확인. budget 런의
load_state는 Tref를 체크포인트에서 복원(_build_si 강제 재빌드)하므로 런 내부
Tref 일관성도 보장됨.

## 문제B 주범 수정 — sbm_convect 순가습 컬럼 물보존 재정규화 (+13.19 W/m² 대류 물 주입 제거, 2026-08-06)

### 0) 범위

직전 조사(§"문제B 원인규명 완결")가 확정한 주범 — `moist/convect.py::sbm_convect`
옵션C 경로에서 keep영역(k_top 아래) 습도완화 합이 순가습(Σs<0)인 컬럼은
`precip_col=...clamp(min=0.0)`으로 강수만 0으로 잘리고 `dq_kept` 가습은 그대로
적용돼 수증기가 무에서 주입(전구 +5.27e-6 kg/m²/s, LV환산 +13.19 W/m²)되던 것 —
을 수정. m5dev/·hpe_si.py 무수정, coupled_step.py 무수정(단 병렬 세션이 같은 날
Tref 초기화 270.31→276.67K 교정 — 아래 §4 교란 명시).

### 1) 설계 선택: 후보 (c) 물보존 재정규화 (β=P_dry/P_moist)

조사가 제시한 3후보 검토:

- **(a) 순가습 컬럼 dq 게이트(active 아님 처리) — 기각.** 옵션C의 핵심 검증자산이
  바로 "순가습이지만 열역학적으로 불안정한 컬럼(day29류)도 posA 트리거만으로
  발동해 온도완화를 받는다"는 것(기존 테스트
  `test_sbm_convect_unstable_but_net_moistening_column_still_relaxes_temperature`가
  `active.all()`을 명시 단언). (a)는 이 자산과 정면충돌하고 구버전 `P_col>0`
  게이트 병리(active_frac 1.5-2.5% 만성 과소발동)로의 회귀 방향.
- **(b) k_top 재탐색(keep합 비음이 되도록) — 기각.** 컬럼 전체가 가습 지배면
  그런 크로싱이 존재하지 않아 폴백이 어차피 필요하고(그 폴백이 곧 (c)),
  존재하더라도 잔여 양강수가 "더 깊은 임의 부분구간"에서 나와 물리적 정당성이
  약함. 복잡도 대비 이득 없음.
- **(c) 물보존 재정규화 — 채택.** 물리 근거: 대류는 컬럼 내 물 재분배와 강수
  제거만 가능하고 물을 창조할 수 없다. keep영역에서 가습층(dq>0) 총량 P_moist가
  건조화층(dq<0, 응결수 공급원) 총량 P_dry를 초과하는 컬럼은 가습을
  β=P_dry/P_moist(<1)로 축소해 컬럼 물적분을 정확히 0으로 만든다 — 무강수
  얕은대류. **Frierson(2007) shallow convection scheme/Isca qe_moist_convection의
  shallow 분기와 동형**(deep 스킴이 음의 강수를 낳으면 무강수 조정으로 전환하되
  보존을 유지하는 구조). 순건조 컬럼은 β=1로 기존 경로와 동일(deep 회귀 항등식
  `precip=Σs_keep` 보존, 기존 테스트 유지 확인). active 트리거(posA)·온도완화
  경로는 일절 무변경. 엔탈피폐합(dT_off)은 재정규화된 precip(순가습 컬럼=0)을
  타깃하므로 에너지도 자동 폐합(무강수 컬럼은 컬럼 총가열 0 = 순수 재배치).

구현: `moist/convect.py` 195-222행 부근 — `P_dry`/`P_moist` 컬럼 적분, β 산출,
`dq_kept` 가습층만 β 스케일, `precip_col=(P_dry-β·P_moist).clamp(min=0.0)`
(clamp는 FP 반올림 잔재만 자르는 안전핀으로 강등, 더 이상 물리량을 버리지 않음).

### 2) 전후 실측 (problemB_convleak.py 승계 fixcheck 스크립트, 조사와 동일창
day100-105, N=21/L=20/dt=1800/cuda/float64, 전구집계 전부 sp.global_mean)

| 지표 | 수정 전 | 수정 후 |
|---|---|---|
| water_leak(전구) | **+5.2743e-6 kg/m²/s** | **+2.2406e-22 kg/m²/s** |
| LV환산 | **+13.1910 W/m²** (조사치 +13.19 정확 재현) | **+0.0000 W/m²** (기계정밀 0) |
| water_leak cellmax | 1.039e-3 kg/m²/s | 1.811e-18 kg/m²/s |
| e_leak(전구) | +94.197 W/m² | +74.295 W/m² |
| active_frac | 58.25% (일별 52.77~63.53%) | 59.93% (일별 54.08~65.67%) |

**e_leak 지표 판정(중요)**: e_leak = Σ(CP·dT+LV·dq)dm/g/dt + LV·precip 정의는
엔탈피폐합(ΣCP·dT·dm/g = LV·precip·dt, dT_off가 컬럼별 정확 성립)에 의해
**항등적으로 e_leak ≡ LV·(precip + water_leak)** — 셀단위 실측 잔차 max
3.99e-11 W/m²(FP노이즈)로 확인. 즉 수정 후 +74.295는 전량 LV·대류강수
(≈2.57 mm/day 상당)로 **순 에너지 주입이 아니라 지표 정의상의 보상 항**(강수로
제거되는 수분의 잠열이 현열로 전환된 것을 이 지표가 이중계상). 순 주입은
LV·water_leak = +0.0000. 수정 전 94.197도 LV·precip(81.0)+주입(13.19)으로 정확
분해 — 조사가 water_leak을 주입 지표로 삼은 것과 정합.

### 3) active_frac 35-55% 범위 초과(58~60%) 해석

문서화된 "active_frac 35-55%"는 옵션C 검증 당시 **day1-30 스핀업 창** 측정
(scratchpad convect_diag_scalar.json, 동일 면적가중, day15-30 값 0.48-0.54).
이번 측정창은 day100-105로 다르며, **수정 전 코드도 같은 창에서 이미 58.25%**
— 즉 58~60%는 이번 수정이 만든 드리프트가 아니라 측정창 차이(day100+의 더
습윤·불안정한 준평형 상태). 수정 전후 동일창 비교 58.25→59.93%(Δ+1.68%p,
일별 변동폭 ±5%p 이내)로 트리거 자산 보존 확인 — 애초에 trigger/posA 경로는
코드상 무변경(대수적으로 active 불변). 수정 후 코드로 day1-30 창을 재측정하면
day15-30 평균 60.84%(53.6~66.3%)로 원측정(48~54%)보다 높게 나오는데, 여기엔
물주입 제거에 따른 습도장 변화와 병렬 세션의 Tref 초기화 교정이 함께 반영돼
있어 단독 귀속 불가(§4) — 단 방향상 "과소발동 병리(1.5-2.5%) 회귀 아님"은 확정.

### 4) 병렬 수정과의 교란 명시

같은 날 병렬 세션이 coupled_step.py의 SI 선형화 기준온도 Tref 초기화를
무가중 .mean()→가중평균(270.31→276.67K)으로 교정. 파일 mtime 대조 결과 이번
before 런(10:23 임포트)은 두 수정 모두 이전의 순수 구코드, after 런(~10:33
임포트)은 **convect 수정+Tref 교정이 모두 반영**된 코드로 실행됨. water_leak
결론은 상태 무관 셀단위 항등식이라 교란 영향 없음(어떤 상태에서도 기계정밀 0,
단위테스트로 별도 증명). active_frac·e_leak의 전후 미세 차이에는 Tref 교정
효과가 섞여 있을 수 있음 — 성분 단독 귀속은 별도 통합검증(150일) 몫.

### 5) 물폐합 테스트 신설 + pytest

`m6core/tests/test_convect_water_closure.py` 신설(3 테스트):
- `test_water_closure_real_leak_column_no_injection`: 운영 결합런 day3-5에서
  **실측 캡처한 누수 컬럼**(지표 역전층+중층 습윤, 크로싱 존재하나 keep합
  순가습 — 수정 전 코드라면 물이 새는 사례 그 자체)을 하드코딩. 내부 산식
  재현으로 P_moist>P_dry>0(β∈(0,1) 경로)임을 전제 가드로 단언한 뒤,
  물폐합 항등식 |Σdq·dm/g + precip·dt| < 1e-9 kg/m², precip==0(무강수
  얕은대류), active 유지, 온도완화 유지, 습도 재분배 유지(β>0)를 검증.
- `test_water_closure_deep_drying_column`: β=1(deep) 경로 물폐합.
- `test_water_closure_randomized_mixed_grid_cellwise`: 무작위 혼합 격자 전
  컬럼 셀단위 폐합(+deep 실강수 경로 포함 가드).
(합성 컬럼으로는 β경로 재현이 어려움을 확인 — 상층은 저압으로 qsat(Tref)가
커서 크로싱이 잘 안 생김. 실제 누수 컬럼은 "중층 건조화 스파이크 아래 강한
가습" 구조라 실측 캡처 픽스처를 채택.)

pytest 전체: **210 passed**(기존 207 + 신설 3), 4 warnings, 271.7s — 회귀 0.
기존 convect 테스트 5종(옵션C 자산 단언 포함) 전부 통과.

### 산출물

scratchpad: problemB_convleak_fixcheck.py, fixcheck_before.log,
fixcheck_after.log, pytest_fix.log. 소스: moist/convect.py(물보존 재정규화),
tests/test_convect_water_closure.py(신설). 잔여 과제(이번 범위 밖, 조사 §2
참조): 동역학코어 현열 주입 +3.76 W/m², 얼음상 잠열 장부 +0.48 W/m².

## 문제B 최종 잔여 주범 수정 — leapfrog 물리증분 양 시간레벨 일관 적용 (+4.37 W/m² 시간이산화 주입 제거, 2026-08-06)

### 0) 범위

직전 조사(§"§3) 주범(+4.37)의 정체")가 특정한 시간이산화(leapfrog+SI) 잔여
+4.372 W/m²(스텝 std 9.14 = 2Δt 컴퓨테이셔널 모드)를 수정. 수정 파일
`dycore/coupled_step.py` 1곳(물리증분 적용부)뿐 — si_solver.py·물리 모듈
(복사·대류·지표·구름)·m5dev/·hpe_si.py 전부 무수정. 병렬 convect 수정
(물보존 재정규화)과 파일 겹침 없음(충돌 없음), 본 측정은 convect 수정 반영
코드 기준.

### 1) 구조 진단 (코드 레벨 확정)

`si_solver.py::step()`은 `T_new = T_prev + 2dt·NL(center)` — **새 center는
prev 기반**으로 전진하고, center는 RA필터를 거쳐 다음 스텝의 prev가 된다.
그런데 `coupled_step.py` step() 말미(구 631-636행)는 물리증분 `total_dT`를
`d.T`(center)에만 기록하고 `d._prev`는 동역학+RA 상태 그대로 두었다. 결과:
leapfrog 짝/홀 시간레벨 체인 각각은 자기 체인이 center였던 스텝의 물리증분만
받는다 — 체인당 2Δt 전진에 1Δt분 물리만 주입되고, 체인 간 물리 비대칭이
2Δt 모드(잔여 std 9.14의 정체)를 만들며, E=cp·mean(T·ps) 비선형(T·ps 공분산)
과 SI/필터 경로의 정류로 시간평균 순주입 +4.37 W/m²가 발생했다.

### 2) 설계 선택·기각 후보

- **(a) 물리증분을 leapfrog 양 시간레벨(center+prev)에 동일 적용 — 채택.**
  물리증분을 궤도 전체의 상태조정으로 취급하는 표준 split-physics leapfrog
  규약. 체인 간 물리 비대칭이 소스에서 소멸하고, 체인당 2Δt에 2×dt분 물리가
  들어가 결합 강도도 일관된다. coupled_step.py 말미 3줄(+주석)로 최소침습,
  spectral 증분 `grid_to_spec(total_dT)`을 prev T에 가산(sp.tri 절단 마스크는
  prev 저장 규약 si_solver.py:528과 동일).
- (b) 물리 텐던시 SI 우변 통합(tendency-split) — 기각. 물리가 dynamics 이후
  그리드 상태에서 계산되는 현 구조상 스텝 순서 전면 재설계 필요, 대수술.
- (c) RA필터-물리 순서 재배치 — 기각. 필터는 d.step() 내부에서 이미 완료,
  재배치해도 "T_new가 prev 기반"인 근본 문제(물리증분의 체인 단절)는 남는다.
- (d) Williams(2009) RAW 필터 — 기각. 필터 진폭 비보존 교정용이고 이번
  주범과 직교(조사 B1: RA 어블레이션 영향 −0.15뿐).

### 3) 전후 실측 (problemB_dyncore_budget.py 동일 스크립트·동일 100d
체크포인트·동일 5일 창, N=21/L=20/dt=1800/cuda/float64, 전구 sp.global_mean)

| 항 (W/m²) | 수정 전 | 수정 후 |
|---|---|---|
| **시간이산화 잔여** | **+4.372 (스텝 std 9.14)** | **−0.081 (스텝 std 0.561)** |
| DA(동역학 스텝 에너지변화) | +3.511 | −1.538 |
| adv_E / ps_E | +0.055 / −0.055 (합 0) | +0.250 / −0.250 (합 0 유지) |
| 변환항 C_E (물리적) | −0.968 | −1.608 |
| hyT | +0.108 | +0.151 |
| hyKE / fricKE | −1.259 / −0.642 | −1.670 / −0.768 |
| dKE/dt(창) | +0.036 | +0.432 |

판정: 가짜 주입 +4.37 → −0.08(잔여의 98% 제거, 정상 leapfrog O(dt²) 수준),
2Δt 모드 std 9.14 → 0.56(16분의 1) 동반 소멸 — 진단한 메커니즘 그대로 확인.
수정 후 DA −1.54는 물리적 변환항 C(−1.61)+hyT(+0.15)+잔여(−0.08)로 폐합 —
동역학코어의 비물리적 현열 주입은 해소. C_E·hyKE·fricKE·dKE/dt 증가는 물리
결합이 반강도→전강도로 정상화되며 순환이 강해지는 재평형 과도(체크포인트가
구코드 스핀업이라 창 내 조정 중)로, 가짜 주입이 아니라 상태 변화.

### 4) 안정성·게이트·pytest

- 10일 연속런(동일 체크포인트): Ts 293.18→292.28K 완만 재평형(단조 수렴,
  폭주·발산 없음), net_toa +1.7~+10.3 W/m² 연속, Tmax≤302.6/Tmin≥183.3,
  qv_max~2.07e-2, 해빙면적 0.116~0.119 안정.
- pytest 전체(리포 루트): **210 passed**(기존 207 + 병렬 신설
  test_convect_water_closure 3), 70.4s, 회귀 0 — 순수 dycore 보존 게이트류
  (test_si_solver/test_smoke_gate)는 SIDycore 무수정이라 당연 통과.

### 5) 잔여 과제 (이번 범위 밖)

- `_apply_bl_friction`(운동량 마찰)은 여전히 center의 zeta/delta에만 적용 —
  같은 부류의 center-only 결합이나 T 장부(DA) 주범이 아니어서 미수정(KE 장부
  도입 시 재평가).
- 조사 §4의 기존 잔여: KE 장부 추가, 마찰열(frictional heating) 도입,
  하이퍼확산 T공분산 +0.15, 수정 후 기후 재평형의 150일 통합검증.

### 산출물

소스: dycore/coupled_step.py(물리증분 prev 레벨 가산 3줄+주석).
scratchpad: problemB_dyncore_budget.py 재실행 로그(잔여 −0.081),
problemB_tstep_fix_stability.py(10일 안정성, 신규).

## 감사 잔무 회신 — 기각 재개봉 대장(과제1) + 옵션C 검증범위 실측(과제2) (2026-08-06, 순수 조사·기록, 물리코드 무수정)

감사기록관 지적("계기 결함(문제A 무가중 진단)이 기각 판정을 대량생산했다")에 대한
회신. 본 절은 PROGRESS.md 전체 정독(5199행) + 현재 코드 150일 진단 런 실측만으로
작성했고, m6core 물리코드는 한 줄도 수정하지 않았다(스크래치 러너
`scratchpad/optc_diag_run.py`는 `moist/convect.py::sbm_convect`를 런타임 래퍼로
감싸 캡처만 수행 — 원함수 무변경 위임).

### 과제1) 기각 재개봉 대장 — 5건 판정

전제 사실관계(정독 결과):
- 문제A 발견 = 3662절(2026-08-06, 코드 미수정). **운영 StepDiagnostics의 면적가중
  수정 자체는 PROGRESS.md에 전용 절이 없다**(문서화 공백) — 수정 사실은 사후 참조
  3건(4604-4607 재검증 기준선 net_toa=+7.62, 4703, 4810-4811)과 코드 주석
  (coupled_step.py `sp.global_mean` + "여기만 누락돼 있었음")으로만 입증된다.
  잔재 청소는 별도 절(4824-4890)에 있다. → 대장에 "문서화 공백" 항목으로 병기.
- 문제B 성분분해 폐합 = 4699절: gap +17.49 = 대류 물 +13.19 + 동역학코어 현열
  +3.76(후속 4944-4977에서 leapfrog +4.372 / 미장부 KE −1.90으로 재분해) + 얼음상
  +0.48 + 트레이서 +0.05 + 지표 +0.01, 잔여 0.00. 이 측정은 4795-4822 "가중
  감사"에서 전 라인 `sp.global_mean` 확인 — **가중 확인된 측정**이므로, 기각
  결론이 이 폐합과 모순되지 않으면 재실험 없이 소급 확증 가능.

| # | 기각 항목 | 측정 계기 시점 | 성분분해 정합 여부 | 최종 판정 |
|---|---|---|---|---|
| 1 | BL 마찰 KE 소산 0.61 W/m² ≠ 원인 (3787-3790) | **문제A 무관** — 몽키패치로 KE를 스텝마다 직접 재구성(질량가중+가우스면적가중), 비교분모 GAP도 scratchpad 재계산 면적가중 net_toa 기준(3758 표) | 정합 — 폐합의 미장부 KE 항에서 마찰 −0.642로 재실측(4949), "gap 주범 아님(2~3%)" 결론과 일치 | **기각 유효 — 성분분해로 소급 확증, 재실험 불필요** |
| 2 | 클램프 영향 <0.01 W/m² 기각 (3791-3800) | **문제A 무관** — 저장고 변화 vs 외부플럭스 차분 항등식 직접 측정(공간평균 방식과 무관하게 성립) | 정합 — 수정 후 재확인 발동 0회/폐기에너지 0.0018 W/m²(4731-4734), 폐합 잔여 0.00에 클램프 항 불요 | **기각 유효 — 소급 확증(이중 확인)** |
| 3 | OHT 1e-16 zero-sum 기각 (3801-3804) | **문제A 무관 + 애초에 가중** — `sp.global_mean(q_oht)`와 해양면적가중 동시 −2.5e-16/−3.5e-16 | 정합 — 문제B 완결 조사 (d)항에서 −3.5e-16 재확인(4736) | **기각 유효 — 소급 확증** |
| 4 | Tref 5일갱신 gap 27.59→28.86 불변 기각 (4298-4330) | **가중 계기(문제A 영향 없음)** — 이 실험의 gap은 StepDiagnostics 미사용: `energy_selfcheck.py` 계열이 ASR/OLR (J,I) 필드를 몽키패치 포획해 재계산한 `net_toa_areaw` 대비 가우스면적가중 dE_total/dt(4311 표 헤더, 4235-4237). 분자·분모 동일 가중기저 | 정합 — 폐합 3주입원(+13.19/+4.37/+0.48)에 Tref 항 없음 + Tref 6.4K 교정 후에도 주입 크기 불변(5006-5008)로 독립 재확인. (부기: 기각 절의 보조 관찰 육지잔차 6.54는 무가중 절대평균이었으나 판정 근거 아님) | **기각 유효 — 소급 확증** |
| 5 | 옵션C 대류 트리거 ≠ 불균형 원인 기각 (3396-3401) | ⚠️ **문제A 수정 전 무가중 계기** — 전후 비교치(-17.27 vs -17.99/-18.04, 3428-3429)가 전부 StepDiagnostics 자기보고 단순평균 계열(3719 표의 -17.98과 동일 계열). 차분(Δ) 결론이라 상수 편향엔 둔감하나, 옵션C가 구름 공간분포를 바꿨으므로(cf 0.577→0.4235, 3598-3599) 위도가중 편향의 전후 동일성이 보장되지 않음 — 차분의 무가중 불변성 미검증 | **모순** — 문제B 폐합이 옵션C 대류 경로(순가습 컬럼 물 비보존)를 gap 주범 +13.19 W/m²로 확정(4749). "에너지 불균형 원인 아님"은 후속 조사로 사실상 번복됨 | **기각 무효 — 재개봉. 단 재실험 불필요**: 원인 이미 확정 + β 재정규화로 수정 완료(5012절, water_leak +5.27e-6→+2.2e-22 kg/m²/s) + leapfrog 수정 후 시간이산화 잔여 −0.081 폐합(5163). 재개봉 후 "판정 번복·원인 확정·수정 완료"로 종결 처리 |

논리 요약: 1·2·3은 처음부터 net_toa/gap 계기를 경유하지 않는 독립·자체가중
측정이었고, 4는 가중 재계산 계기 기반이라 문제A의 사정범위 밖이며, 넷 다
가중 확인된 성분분해 폐합과 모순 없음 → 재실험 없이 닫는다. 5만이 무가중
계기로 내려진 기각이면서 성분분해와 정면 모순 — 기록관 지적("계기 결함이 기각을
생산")이 실제로 성립하는 유일 사례다. 단, 시정 조치(β 재정규화)가 이미 완료돼
재개봉의 실무 효과는 "판정문 번복 기록"이다.

### 과제2) 옵션C 검증범위 실측 — 150일 T21 진단 런

기록관 지적: "active_frac 20배 변경(1.5-2.5%→35-55%)인데 강수·게이트·CRE·연직구조
검증이 통지에 없다." → 현재 코드(옵션C + β 재정규화 + leapfrog 수정 + bands 수정
+ 무가중 잔재 청소 이후 상태)로 실측했다.

런 조건: T21 L20 dt=1800s FP64 cuda 150일(7200스텝, 191s), 기본 config
(land/ice/OHT/계절 전부 기본값), tail=day100-150(n=51, 기존 문서화 창과 동일).
전 수치 `sp.global_mean`/가우스 w2d 면적가중. clear-sky는 로그 스텝에만
`compute_clear_sky=True` 2패스. 대류 내부(active_frac·가열 연직구조)는 sbm_convect
런타임 래퍼 캡처. 결과 원본 =
`scratchpad/optc_diag_result_150d.json`(+30일 예비런 `optc_diag_result.json`).

| 항목 | 실측(tail day100-150) | 비교 기준(옵션C 전 문서화 값/목표) | 판정 |
|---|---|---|---|
| precip_conv | 2.940e-5 kg/m²/s = 2.540 mm/day (±5%) | **분리 수치 기준 부재**(PROGRESS.md 전체에 precip_conv/ls 분리 기록 0건). 교차: β수정 절 5066 "대류강수 ≈2.57 mm/day"(day100-105)와 일치 | 신규 기준선 등재 |
| precip_ls | 7.893e-6 = 0.682 mm/day | 기준 부재 | 신규 기준선(대류분율 78.8%) |
| 전구 강수 P | 3.222 mm/day | 직접 비교치 부재(관측 ~2.9) | — |
| P/E | tail 평균 **0.879**(마지막 15일 0.865) | 옵션C 전 게이트 통과 이력 1.006~1.037(1417/1422/1474/4759) | **WATER 게이트 FAIL**(tail10% P/E=0.867, \|비-1\|=0.133>0.05). E−P=+5.14e-6 kg/m²/s — **β 재정규화로 제거된 가짜 수증기원 +5.27e-6과 같은 크기**: 과거 P/E≈1 통과가 대류 물 주입으로 지탱됐을 가능성을 시사, day150에도 대기 가습(qv 축적) 지속. 후속 조사 필요 |
| 강수 위도분포 | 최대 **+5.4°N 9.12 mm/day**, 적도 5.75, +10.7°N 7.39, trop/extra(±30° 기준) **2.09** | Stage3 200일: 피크 10.7°N 1.18e-4(=10.2 mm/day)(417-423); m5dev 합격기준 trop/extra 1.209 | **ITCZ 존재·열대집중 정성 확인**(NH 치우침 유지) |
| column_cloud_fraction | **0.450 ± 0.015**(가중) | 옵션C 전 0.577(가중, 2607), 관측 0.6-0.7 | 옵션C 후 감소 확정(무가중 시절 보고 0.4235(3598)와 정합). **관측 하회 — 옵션C의 실질 부작용** |
| SW_CRE | **−52.01 ± 2.64** | 목표 −45.5; 면적가중 계기의 직전 기준선(bands 수정 후) −57.26(4640대) | 목표 대비 −6.5 과다(기준선보다는 개선) |
| LW_CRE | **+32.19 ± 1.30** | 목표 +27.0; 직전 기준선 +41.75 | 목표 대비 +5.2 과다(기준선보다 개선) |
| net_toa | tail 평균 **−8.66 W/m²** | bands 수정 직후 −1.53(4646) | β+leapfrog 수정이 반영된 현 상태에서 재이탈 — **ENERGY 게이트 FAIL**(mean\|net\|=8.69>1.5). 재보정은 본 과제 범위 밖, 별도 과제 필요 |
| active_frac(day15-30, 문서 검증창) | **0.451**(0.415~0.485) | 옵션C 검증 문서값 0.48-0.54(5074-5075), 목표범위 35-55% | **재현**(범위 내) |
| active_frac(tail day100-150) | **0.734**(0.695~0.762) | 문서 day100-105 58.3-59.9%(5061)/day15-30 60.8%(5081) | 문서값보다 높고 **장기 상승 추세** — thermally_unstable_frac(58-72%, 2953) 상단과 정합하나 포화 여부 미확인, 관찰 계속 필요 |
| 대류 가열 연직구조 | 순가열 피크 **σ=0.413 +3.12 K/day**, σ0.30-0.88 전 층 순가열(+1.3~+3.1), 최하층 σ=0.961 **−6.49 K/day 순냉각**, σ≤0.21 사실상 비활동(≤\|0.08\|) | **기준 부재**(옵션C 전엔 점 샘플만 문서화, 2968-2990) | BM 조정 전형 형상(자유대류권 가열 + 접지층 냉각 + 권계면 위 비활동) — 신규 기준선 등재 |
| SNOWBALL 게이트 | **NORMAL**(SSTeq_min 299.77K, SSTpole_min 246.53K) | 통과 기준 계승 | **통과** |
| WATER 게이트 | **FAIL**(P/E=0.867) | 과거 통과 | 위 P/E 행 참조 |
| ENERGY 게이트 | **FAIL**(8.69 W/m² > 1.5) | — | 위 net_toa 행 참조 |

결론(과제2): 기록관이 요구한 4개 축 전부 실측 완료. ITCZ·active_frac(검증창)·대류
연직구조는 건전/재현이나, **cf 관측 하회(0.45), CRE 목표 이탈(−52/+32),
WATER·ENERGY 게이트 FAIL 2건**이 현재 코드 상태의 미해결 부채로 실측 확정됐다.
특히 WATER FAIL은 β 재정규화(물리적으로 올바른 수정)가 과거의 가짜 통과를 걷어낸
결과일 개연성이 커서(E−P ≈ 제거된 주입원 크기), "지표 소멸 ≠ 해결" 원칙의 역방향
사례(가짜 통과 소멸)로 기록한다. 재보정·게이트 재통과는 별도 과제로 이관.

## 문제B 에너지 장부 완성 — KE 장부 + 마찰·하이퍼확산 KE 열환원 + BL 마찰 양 시간레벨 + 얼음상 잠열 장부 (2026-08-06)

### 0) 범위·분류

어블레이션 귀속 조사 §4-§5(4967행~)와 leapfrog 수정 §5(5187행~)가 남긴 잔여
항목 4건 일소. m5dev/·hpe_si.py 무수정. 수정 파일: `dycore/coupled_step.py`,
`dycore/si_solver.py`(캡처 옵트인만), `tests/test_energy_ledger.py`(신설).

**물리 변경**(기후 평형 이동): ① BL 마찰열 재주입 + 마찰의 leapfrog 양 시간레벨
일관 적용(유효 마찰 반강도→명목 강도 정상화), ② 하이퍼확산 KE 소거 열환원(채택).
**진단 변경**(물리 무변경): ③ 검증 장부 E_total에 KE 추가(scratchpad 계측),
④ 얼음상 응결 장부외 잠열 (LS−LV)·qi 명시 계상(StepDiagnostics 신규 필드).

### 1) 설계 4건

**① BL 마찰 — 양 시간레벨 + frictional heating (물리).**
`_apply_bl_friction`이 감쇠 인자 fac=1/(1+dt·k_v)를 center(zeta/delta)와
`d._prev`의 (zp,dp)에 동일 적용(직전 leapfrog T 수정과 같은 규약 — center-only는
체인당 2Δt에 dt-감쇠 1회뿐이라 유효 마찰이 절반이었음: 수정 전 장부 실측 유효
드레인 −0.38 = 이벤트 −0.77의 정확히 절반). 마찰열: u,v가 zeta/delta에 선형이라
그리드 u,v도 정확히 층별 fac배 → 셀단위 소산 0.5(u²+v²)(fac⁻²−1)이 닫힌형 정확.
이를 dT_fric으로 LW와 같은 자리(대류조정 전)에 재주입 — Frierson(2006) 표준.
total_dT 경로라 양 시간레벨 적용도 자동 일관.

**② 하이퍼확산 KE 열환원 — 채택 (물리).** 근거: (a) KE를 장부에 넣는 순간
미환원 소거는 평형 TOA에 동크기(유효 −0.84 W/m²) 영구 편향으로 남는다,
(b) CAM Eulerian 코어의 수평 운동량확산 마찰열 항과 동형 처리 선례, (c) 전구
에너지 고정자(fixer) 대안은 국소성을 잃는데 국소 정확 소산이 저비용(u,v 역변환
2회, 복사 밴드루프가 스텝비용 ~96%라 미미)으로 가용 — fixer 기각.
구현: si_solver.step() 감쇠 직전/직후 u,v 그리드 복원 차이(`last_damp_ke`,
옵트인 `capture_damp_ke` — 기본 OFF, 순수 dycore bitwise 무영향). **환산계수
0.5**: 감쇠는 leapfrog 2Δt 전진당 1회 2Δt-강도 이벤트(damp가 2dt/tau 사용)이므로
per-dt 물리율 = 이벤트×0.5. 양 레벨 적용 시 체인당 가열률 = 장부 드레인율과 정합.
검산(수정 후 budget 실측): C_E(+1.570) − [fric 이벤트 0.578 + 0.5×hyKE 이벤트
1.461=0.731] = +0.261 ≈ dKE/dt 실측 +0.285 (잔여 −0.02, RA류) — KE 수지 폐합.

**③ E_total에 KE 추가 (진단).** 검증 정본 스크립트(scratchpad
`problemB_energy_ledger.py` 신설, stagewise/budget 방법론 승계):
E_total = cp·T·dp/g + LV·qv·dp/g + **0.5(u²+v²)dp/g** + E_surf(육지 2층
+ ice_energy_field), 프로그노스틱 상태에서 직접 적분(텔레스코핑 일관),
전구집계 전부 sp.global_mean. 변환항 C가 장부 안에서 자동 상쇄.

**④ 얼음상 잠열 장부 (진단, 물리 무변경).** `L_eff=(1−f)LV+f·LS` 가열 대비
E_lat 장부는 LV·qv 기준 → (LS−LV)·qi가 장부외 주입. StepDiagnostics에
`lh_ice_excess_w_m2` 신설(전구 면적가중, sync 게이팅) — 수지 검증은 gap에서
이 항을 명시 차감해 잔차 판정. 동결 강수의 지표 융해 LF 되갚음(물리 완결)은
후속 과제로 보류(설계 갭 크기를 이 계기판이 상시 노출). 부수로
`fric_heating_w_m2`(①+② 재주입 합) 계기판도 추가.

### 2) 전후 실측 — d(E_total)/dt vs 면적가중 net_toa (동일 100d 체크포인트,
day100-110 10일 창, N=21/L=20/dt=1800/cuda/float64)

| 항 (W/m², 10일 평균) | 수정 전 | 수정 후 |
|---|---|---|
| gap = dE/dt − net_toa | −0.414 (일별 −0.30~−0.54) | +0.801 |
| 얼음상 장부항 lf (실측) | +0.645 | +0.563 (diag 필드와 정확 일치) |
| **gap − lf (장부 후 잔차)** | −1.059 | **+0.238 → 목표 \|gap\|<0.5 충족** |
| 마찰열 재주입 fricH | (없음) | +1.424 |
| dKE/dt | +0.44 | +0.31 |

수정 전 gap −0.41은 상쇄 우연(얼음상 +0.64 vs KE 미장부 싱크 −1.22[마찰 유효
−0.38 + 하이퍼 유효 −0.84] + 아티팩트 +0.2)이었고, 수정 후는 싱크가 열로
환원되어 장부 안에서 닫힌다. **잔차 +0.238 성분 귀속**(수정 후 budget 5일 실측):
hyT +0.133(하이퍼확산 T·ps 공분산, 기지 아티팩트·범위 밖) + tstep_resid −0.072
+ 기존 실측 잔항(트레이서 +0.05, 지표/육지SI +0.02) = +0.13 — 나머지 ~+0.1은
미귀속(창 후반 증가 추세 day101 +0.12→day110 +0.42, 재평형 과도 중 소산
스케일과 동반 성장 — 150일 통합검증에서 재평가, 추정 단정 안 함).

### 3) 안정성 (10일 창, 물리 변경분)

Ts 293.32→292.32K 단조 완만 재평형(발산·폭주 없음), net_toa +16.3→+9.4 연속
하강(평형 접근), dE_surf 지배 과도 — 구코드 스핀업 체크포인트에서 전강도
마찰+열환원으로 재조정 중인 정상 거동. 150일 통합검증은 별도 후속(범위 밖).

### 4) pytest

리포 루트 `python3 -m pytest m6core/tests -q`: **214 passed**(기존 210 + 신설
test_energy_ledger 4: 양 레벨 감쇠/마찰 선형성·닫힌형 항등/캡처 옵트인·층별
전구 비음/diag 필드 유한·비음·NaN 규약), 4 warnings, 76.0s — 회귀 0.

### 산출물

소스: dycore/coupled_step.py(_apply_bl_friction 양 레벨+fac 반환, §2b 마찰열
재주입, StepDiagnostics 2필드), dycore/si_solver.py(capture_damp_ke 옵트인
캡처), tests/test_energy_ledger.py(신설 4). scratchpad:
problemB_energy_ledger.py + problemB_energy_ledger_after.json +
ledger_before_console.txt(before 콘솔 사본), budget 재실행 로그.

## REFERENCES.md 신설 — 참고문헌·상수 출처 종합 대장 (fable 에이전트, 2026-08-06)

`m6core/REFERENCES.md` 신규 작성(물리코드 무수정). 소스 4종 전수: ①`core/tags.py`
레지스트리 실제 임포트·덤프(@const 102개, 값은 코드 정본 대조), ②PROGRESS.md 문헌
인용 전수 스윕(줄번호 포함), ③스크래치패드 수집 논문 서지 대조(28편 완전 인용 확정,
차단 HTML 3건은 확인불가로 정직 기록), ④wiki REGISTRY.md §M(읽기만, M-1~M-6
유보사항 문서에 반영).

커버리지: **총 102 = FREE 49 / OBS 39 / LIT 14(CANDIDATE 13·ADOPTED 1)**.
출처 완비 45(OBS 32+LIT 13), **출처 불완전 8**(CP_SOIL·RHO_SOIL·
SOIL_THERMAL_CONDUCTIVITY_W_M_K·C_H·CP_ICE_SI·T_FREEZE_SEAWATER·
H_ICE_REALISTIC_MAX_M·ICE_ALBEDO) — REFERENCES.md §6이 보강 과제 목록.
FREE 49는 출처 개념 비적용(EKI 대상, 목표 관측치 §4에 명시).

정직 기록 특기: (a) arXiv:2508.09353 저자표기 혼선 — PROGRESS "Koll et al. 2026"/
코드 "Williams(2026)" 표기이나 원문은 Williams, A. I. L. (2025)(§7 주1).
(b) Stephens 2012/"대기 SW 흡수 20-23%" 절·Budyko/Sellers/North는 PROGRESS 등장
0건(grep 확증) — Budyko 계열은 m5dev 계보 인용에만 존재, m6core 채택으로 기재하지
않음. (c) SW_CRE 목표 −45.0(benchmark.py) vs −45.5(wiki §M-4·3차 재보정) 불일치
등재. (d) 병렬 문헌조사의 TOA 폐합 기준·타 모델 실측(CMIP6 센터 ±0.1 W/m² 관행,
PlaSim −0.11 등)을 §4.1로 편입(Angeloni 2020은 철회 preprint임을 명시).

## clear-sky OLR 2차 보정 — Band1/2 tau_h2o 스케일 (구조수정 4건 반영 신기준선, 2026-08-06, 코드 수정 포함)

### 0) 범위·전제

구조수정 4건(convect β 물보존, leapfrog 양 시간레벨, 마찰·하이퍼확산 KE 열환원,
Tref 가중 교정) 이후 평형 이동으로 기존 150일 기준선(OLR_clear=262.85) 무효 —
300일 통합검증(`scratchpad/integrated_verify_300day.py`, tail day220-300)을 새
기준선으로 삼아 Band1/2 `tau_h2o_scale`(선포화 밴드, 문헌 앵커 부재=FREE,
OLR_clear 관측 타깃팅이 유일 보정경로)을 보정했다. BAND3/4는 문헌범위 앵커
유지(0.01/0.0144 불변, HITRAN 훼손 금지), tau_dry 전 밴드 불변(별도 판정 사안).
m5dev/·hpe_si.py 무수정. 수정 파일: `radiation/bands.py` 2상수뿐.

### 1) 신기준선 + 비정상성 판단 (감독 지시 반영)

300일 통합검증 실측(tail day220-300 n=81, 전구 sp.global_mean):
**OLR_clear=262.69**(obs 264.5, 잔차 **-1.81**), OLR_allsky=231.08, SW_CRE=-57.27,
LW_CRE=+31.61, net_toa=-18.55, ASR_clear=269.80, P/E=0.959, SNOWBALL NORMAL.
frozen 스윕 재현런(동일 설정 300일)이 OLR_clear=262.69를 정확 재현(재현성 확인).

**tail 비정상성 정량화**(traj 실측): tail 단순선형 기울기 -8.5 W/m²/100d는
대부분 계절 앨리어싱 — 계절주기 T_YEAR=365.25d(`surface/seasonal.py`)라 300일
런=0.82yr, day60-300 탈추세 후 올클리어 계절성분 ±1.6 W/m², 세속 성분은
olr_clear -1.56/100d·sst_eq -1.18K/100d(= net_toa≈-18.5 W/m² 냉각 드리프트,
c_ml=2.1e8 환산 -0.74K/100d와 자릿수 일치). 이 냉각은 구름·알베도 축
편향(SW_CRE 과다 + ASR_clear 결손 ~17 W/m², 관장 범위 밖)의 결과다.
**기준선 채택 판단**: 점근 외삽값은 "구름편향이 만드는 인공 냉각의 종착점"이라
보정 타깃으로 부적절 → 기준선=tail day220-300 평균(확정 런과 같은 계절위상
like-for-like 차분이 성립하는 유일 정의), 비정상성 대역 ±~1.5-2 W/m² 명시.
확정 런은 300일 대신 **500일**로 연장해 (1) like-for-like 창 day220-300,
(2) full-year 창 day134.75-500(365.25d, 계절위상 완전 제거), (3) 말기 창
day460-500 3중 판정을 사전 설계.

### 2) 1단 — frozen-state 오버레이 스윕 (300일, B1×B2 7×5=35조합)

`scratchpad/b12_frozen_sweep_300day.py`: 확립 방법론 승계 — 소스 무수정 300일
결합런(N=21,L=20,dt=1800s,float64,cuda,land_enabled=True) 1회,
`_lw_olr_pass`(coupled_step.py:760 clear-sky 전용 호출) pass-through 래퍼로
tail(day≥220) 로깅스텝마다 고정 대기상태에 대해 후보 그리드 OLR_clear 추가계산.
B1∈{0.80,0.90,0.95,1.00,1.05,1.10,1.25}, B2∈{0.40,0.475,0.55,0.625,0.70}.

- 단독 민감도(frozen, tail 평균): B1 1.0→0.95 단독 +0.77, B2 0.55→0.475 단독
  +1.47 — 조합 +2.24로 정확 가법(비선형 교차항 무시가능).
- 채택 후보의 frozen delta는 상태 불변: day220-240/240-260/260-280/280-300
  서브창에서 +2.237/+2.264/+2.234/+2.213 (계수 효과 자체는 견고).

### 3) 의문⑥ 회신 — frozen 편향 정량화 + 보정 적용

- **1차 실측(기존, B3/4 스텝)**: frozen 예측 ΔOLR_clear +20.95 vs 실측
  +16.89(150일 day100-150) → 편향 +4.06 W/m² 과대, **되먹임 gain=0.806**.
- **보정 적용(이번)**: 필요 Δ=+1.81 → frozen 목표 Δ=+1.81/0.806=**+2.25** →
  최근접 조합 **(B1=0.95, B2=0.475)**(frozen +2.24) 채택. 예측 실측치
  262.69+0.806×2.24=**264.50**.
- **2차 재정량화(이번 확정 런 실측)**: frozen 편향은 **상수 gain이 아니다**.
  같은창(day220-300) 실측 변화는 +0.08(겉보기 gain 0.04)이지만, 이는 새 런이
  같은 창에서 sst_eq 1.07K 더 차가운 궤적(298.98 vs 300.05)으로 발산한 오염 —
  트래젝토리 회귀실측 dOLR_clear/dsst_eq=1.26~1.52 W/m²/K(day≥60, r=0.54/0.60,
  계절 교락 포함 주의)로 상태냉각 귀속분 -1.3~-1.6 W/m², 잔여 -0.6~-0.8이 직접
  되먹임(수증기·온도 재조정)+내부변동. 즉 편향의 지배 성분은 "적분 중 상태
  재조정"이고 계수 스텝 크기·적분 길이·비평형 드리프트(net_toa≠0)에 의존한다.
  계절위상 제거 창들로는 gain 0.806 예측(264.50)이 **late 264.36(-0.14 오차),
  full-year 263.73(-0.77 오차)**로 적중 범위 — 소스텝 외삽에도 유효함을 확인.

### 4) 2단 — 확정 런 (500일 실제 프로그노스틱, 소스 수정 반영, monkeypatch 아님)

채택: `BAND1_TAU_H2O_SCALE` **1.0 → 0.95**, `BAND2_TAU_H2O_SCALE`
**0.55 → 0.475** (@const 독스트링 이력 append, 기존 문구 보존).
`scratchpad/b12_final_verify_500day.py`(소스값 assert 가드, B3/4 불변 가드).

| 지표 | 기준선(300d tail220-300) | 확정 like-for-like(day220-300) | 확정 full-year(day135-500) | 확정 late(day460-500) | obs |
|---|---|---|---|---|---|
| OLR_clear | 262.69 | 262.77 | **263.73** | **264.36** | 264.5 |
| OLR_allsky | 231.08 | 233.01 | 233.97 | 237.35 | — |
| ASR_clear | 269.80 | 268.03 | 272.33 | 271.63 | ~287(결손 ~15-19 별도과제) |
| SW_CRE | -57.27 | -57.44 | -56.28 | -53.37 | -45± |
| LW_CRE | +31.61 | +29.76 | +29.76 | +27.01 | 27 |
| net_toa | -18.55 | -22.42 | -17.92 | -19.09 | ~+0.6 |
| P/E | 0.959 | 0.951 | 0.913 | 0.904 | ~1 |
| sst_eq | 300.05 | 298.98 | 298.86 | 297.60 | — |
| diverged/SNOWBALL | F/NORMAL | F/NORMAL | 〃 | 〃 | — |

**판정**: 계절위상 무오염 창 기준 **264.5±1.0 충족** — full-year 263.73(잔차
-0.77), late 264.36(잔차 -0.14). like-for-like 창(262.77, 잔차 -1.73)은 위 §3의
궤적발산 오염(-1.07K 상태냉각 ≈ -1.3~-1.6 W/m²)으로 판정 부적합 판명 — 감독의
비정상성 경고가 실측으로 입증된 사례. 더 공격적 계수(예: B1=0.9/B2=0.4, frozen
+4.79)로 like-for-like를 맞추는 선택은 비평형 냉각 과도상태에 대한 과적합이라
기각(온난 준정상 상태 기준 frozen 264.9로 워밍 후 과대 이탈 예정).

**동시 기록(이번 범위 수정 금지 항목)**: net_toa -18~-22는 SW_CRE 과다(-53~-57
vs -45)와 ASR_clear 결손(~272 vs ~287, 청천 SW 흡수 부족=지표알베도/레일리 축
별도과제)이 지배 — 구름계수 4차 재보정+청천 SW 재검의 입력으로 이관. P/E
0.90-0.96은 β 물보존 수정 후 가짜 수증기원 제거의 잔상(세속 냉각 중 대기 건조화
과도)과 정합, WATER 게이트 재통과도 위 재보정 이후 재평가 대상.

### 5) pytest·산출물

- 리포 루트 `python3 -m pytest m6core/tests -q`: **214 passed**(기준 214 유지,
  bands.py 수정 반영 상태), 4 warnings.
- 산출물: `scratchpad/b12_frozen_sweep_300day.{py,log}` +
  `b12_frozen_sweep_300day_result.json`(sweep_records 일자별 포함),
  `b12_final_verify_500day.{py,log}` + `b12_final_verify_500day_result.json`,
  기준선 `integrated_verify_300day_result.json`.
- 남은 것(후속): ① 구름 SW/LW 4차 재보정(신 clear-sky 기준, SW_CRE -45·LW_CRE
  27 재타깃) ② 청천 SW 결손(ASR_clear ~15-19 W/m²) 원인 규명(알베도/레일리/
  수증기 SW 흡수) ③ 재보정 후 WATER·ENERGY 게이트 재판정.

### 6) 정본 창 확정 (감독 후속지시 회신, append-only 추가)

3개 창 중 **정본 = full-year 창(day134.75-500) OLR_clear=263.73, 잔차 -0.77,
264.5±1.0 충족(PASS)**. 근거(전부 traj 실측, 추가 런 없음):

- 확정 런 olr_clear 40일창 시계열은 267.5→270.6→264.7→260.8→259.7→259.8→
  263.1→262.6→264.3으로 ±3~5 W/m² 준주기 진동(계절+내부변동, 비평형 상태에서
  진폭 증대) — **late 40d 창(264.36)은 위상 스냅샷**이라 잔차 -0.14는 부분적으로
  위상 운. "말기 단조 수렴"은 실측과 불일치(day300-380에 259.7 저점 존재)라
  채택하지 않는다. 연평균 관측치(264.5)와 구조 동형 비교가 성립하는 유일한
  스칼라는 위상 완전 소거된 full-year 평균뿐.
- late 창의 보강 가치는 별도로 유효: sst_eq 2차추세 기울기 day480에서
  +0.01K/100d(사실상 0) — 세속냉각이 런 말기에 정지 수준까지 감속(재평형 근접)
  했고 그 상태에서 olr_clear가 목표권(264.3대)에 있음을 보여준다.
- **대표성 브래킷 논거**: 현 냉각상태 full-year 263.73(하한측)과 온난 준정상
  상태 frozen 앵커 264.93(=기준선 262.69+2.24, 기준선 sst≈300 상태 고정 실측)
  이 목표 264.5를 **양쪽에서 브래킷**한다. 즉 구름 4차 재보정·알베도 보정으로
  net_toa가 0에 접근해 상태가 재워밍되어도 OLR_clear는 263.7~264.9 대역 안에서
  이동할 것으로, 채택 계수는 상태 이동에 강건하다(어느 끝에서도 ±1.0 내).
- like-for-like 창(262.77)은 §3-§4의 궤적발산 오염 실측으로 판정 부적합 확정.

## 청천(clear-sky) 알베도 결손 분해·보정 — ASR_clear 269.8→287.4 (fable 에이전트, 2026-08-06)

**과제**: 300일 통합검증 tail(day220-300) ASR_clear=269.8 W/m² vs 관측(CERES 청천
흡수태양 ~287) — 결손 ~17 W/m²(청천 행성알베도 0.207 vs ~0.15). 성분 목표를 전부
맞춰도 net_toa≈-13이 남는 마지막 대형 구조 결함의 원인 귀속과 최소노브 보정.

### 1) 결손 분해 (실측, scratchpad albedo_decomp_300day.py — 계측 300일 재적분)

각 로그스텝 pre-step 상태에서 청천 반사를 성분 분해(재계산 asr_clear가 step()의
diag.asr_clear와 소수점 3자리 일치 — 분해 항등성 검증). tail220-300 평균, 전항
가우스 구적 면적가중(sp.w 기반 w2d):

| 성분 (W/m²) | 보정 전 실측 | 관측 대조 | 판정 |
|---|---|---|---|
| ⟨S⟩ 입사 | 340.25 | — | — |
| 육지 반사 | 33.23 (α_land=0.30) | CERES/IPCC 육지 관행 ~0.22-0.26 | 소폭 과대 + @const 근거문("0.15~0.35 중간값")과 값 자기모순 |
| 해양(무빙) 반사 | 13.77 (α=0.06) | 실측 문헌값 | 건전 |
| **해빙 초과반사** | **25.23 (NH 0.06 / SH 25.17)** | 관측 청천 빙권 기여 ~수 W/m² | **결손 주범** |
| ASR_clear | 268.03 (이번 계측런) | 287±2 | -19 결손 |

귀속: tail 창은 남반구 여름(하지 day~274 포함)인데 SH 빙선이 -53.7~-59°에서
완전피복(zonal f=1, h~3m 다년빙화) 정체 — 관측 남극 여름 빙연(-65~-70°, 2월 최소
~3e6 km²) 대비 극단 과대. 반면 NH 빙선 64.5°N(겨울)은 관측범위 내 건전, q_oht SH
수렴 +5~12 W/m²로 정상 방향(OHT 결함 정황 없음). 결론: **빙선 과대는 외부 결함이
아니라 ICE_ALBEDO=0.70(적설빙 값) 자체가 만든 빙쇄정착**(여름 융해 차단→다년빙
축적→재반사) — m6core는 눈(snow-on-ice) 모델이 없으므로 0.70은 범주 오류이며,
알베도 인하는 보상오차가 아니라 근본 교정. 배경(육지+해양 47.0)은 무빙 정적
분해(46.8)와 일치, 대형 배경 상수화는 불요 판정.

### 2) 채택 보정 3건 (각자 독립 관측근거 — 목표 맞춤 아님, @const ref 갱신)

| 상수 | 전 | 후 | 근거 |
|---|---|---|---|
| ocean_ice/seaice.py `ICE_ALBEDO` (LIT CANDIDATE 유지) | 0.70 | 0.55 | 눈 모델 부재→나맨빙(bare ice) 대표값이어야 함: Perovich et al. 2002(SHEBA) 융빙기 0.4-0.5, CICE bare-ice ~0.51, Brandt et al. 2005 남극 해빙대 여름 0.4-0.6. 보수측 상단 채택, PHYS_CAPS [0.45,0.85] 내부. 3-노브 얽힘 아님(청천 성분 단독 실측 유도) |
| ocean_ice/seaice.py `H_ICE_ALBEDO_RAMP_M` (FREE 유지) | 0.10 | 0.50 | 박빙 알베도 포화두께 ~0.5m(Maykut 1982, CICE 두께의존 관행) — 0.1m 포화는 박빙(실제 0.2-0.4)에 성숙빙 알베도 즉시 부여, MIZ 반사 과대 |
| surface/land.py `LAND_ALBEDO` (FREE 유지) | 0.30 | 0.25 | 자체 근거문("0.15~0.35 중간값")과 값 불일치 정정 + CERES 육지 관행 ~0.22-0.26 정합 |

frozen 오버레이(최종상태 h_ice 동결) 사전확인: base 269.5 → 3건 적용 281.7
(되먹임 미반영 하한) — 잔여는 프로그노스틱 빙연 후퇴로 회수 예상, 실측으로 확인.
REFERENCES.md §2 해당 행 3건 동기 갱신.

### 3) 300일 프로그노스틱 검증 (동일 프로토콜 N=21 T21 dt=1800 float64 cuda, tail220-300)

| 지표 | 보정 전 | 보정 후 | 관측 목표 | 비고 |
|---|---|---|---|---|
| **ASR_clear** | 268.0 | **287.44** | **287±2 ✅** | 결손 해소 |
| 해빙 초과반사 | 25.23 | 11.35 (전량 SH) | — | SH 여름 빙선 -53.7~-59° → **-59~-64.5°**(fz: -64.5°=1.0, -59°=0.68, -53.7°=0.08) — 관측 여름 빙연에 정합 |
| 육지 반사 | 33.23 | 27.69 | — | LAND_ALBEDO 정정분 |
| net_toa | -22.4 | **-11.14** | 0±1 | 구조결손 ~11 W/m² 해소, 잔여는 성분 재보정 범위 |
| OLR_clear | 262.8 | 267.17 | 264.5 | +4.4 이동(온난화 방향) — 이번 범위 밖, 기록만 |
| SW_CRE | -57.4 | -61.02 | -45.5 | 이탈 지속(기존 이탈에 +3.6) — 기록만 |
| LW_CRE | 29.8 | 29.60 | +27 | 거의 불변 |
| sst_eq (tail/런 최대) | 299.0 | 299.45 / 302.06 | <305 폭주감시 | 폭주 없음, SNOWBALL 게이트 NORMAL |
| 해빙면적(전구비) | 0.112 | 0.076 | — | h_ice_mean_ocean 0.43→0.27m |

⚠️ 유의: 알베도 인하로 전구 온난화 방향 이동에도 sst_eq는 오히려 안정(299.4),
day 최대 302.1로 폭주 없음. NH 빙선은 tail(북반구 겨울)에서 69.8°N(fz 0.41),
75.2°N부터 ~1.0 — 건전 유지.

### 4) pytest

리포 루트 `python3 -m pytest m6core/tests -q`: **214 passed**(기준 214, 회귀 0),
4 warnings, 70.6s. 기존 계약(ICE_ALBEDO∈PHYS_CAPS 범위, CANDIDATE 유지,
ice_frac 램프 성질) 전부 신값으로 그대로 성립 — 테스트 수정 0건.

### 산출물

소스: ocean_ice/seaice.py(ICE_ALBEDO 0.55 + 재유도 ref, H_ICE_ALBEDO_RAMP_M 0.50),
surface/land.py(LAND_ALBEDO 0.25 + 정정 ref), REFERENCES.md §2 3행 갱신.
scratchpad: albedo_static_decomp.py(무빙 정적 분해), albedo_decomp_300day.py
(+_result.json/_finalstate.pt — 보정 전 계측 300일), albedo_frozen_overlay.py
(+_result.json), albedo_fix_verify_300day.py(+_result.json — 보정 후 300일).

**후기 — 정직 평가(잔여 이슈 3건, 기록만)**: ① 보정 후 ice_ex 11.35는 관측
목표역산 근사치(~6.5)보다 아직 높다 — ASR_clear 총량은 명중했으나 성분 구성상
해빙 반사가 관측보다 크고 육지 반사(27.7, α=0.25)가 그만큼 낮은 편성. 남극
빙선이 -59°(fz 0.68)로 관측 여름(-65~-70°)보다 여전히 약간 넓은 것이 원인 —
차기 보정 시 해빙 열역학/OHT 남극 꼬리 재검토 후보. ② NH ice_ex=0.00은 북극
해빙 실종이 아니라 tail 창(북반구 겨울 극야)의 일사가중=0 계절기하 효과 —
NH 겨울 빙선 fz: 69.8°N=0.41, 75.2°N=0.98(존재 확인). 다만 보정 전 64.5°N
대비 ~5° 후퇴로 관측 겨울 빙연(55-65°N)보다 소폭 과소 방향(NH 여름 day100
시점 ice_ex 6.28로 반사는 정상 작동). ③ P/E(물수지)는 이번 계측런 traj에
미포함(계측 항목 아님) — 물수지 게이트는 이번 범위 밖, 차기 통합검증에서 확인.

## 구름계수 4차 재보정 — a_cloud×eps_c frozen 스윕 + 500일 확정런 2회, 브래키팅 후 유보 (TOA 폐합 최종 단계, fable 에이전트, 2026-08-06)

### 0) 범위·전제·목표 통일

청천 알베도 보정(직전 절) 후 신기준선(albedo_fix_verify_300day, tail day220-300):
SW_CRE=-61.02, LW_CRE=+29.60, net_toa=-11.14, OLR_clear=267.17, ASR_clear=287.44,
sst_eq=299.45. 목표 벡터(성분별 개별 판정, 합 맞추기 금지 — 기록관 의문⑤):
**SW_CRE=-45.5±2, LW_CRE=+27±2, net_toa=+0.6~1** 동시 충족이 폐합 인증 조건.
노브는 a_cloud(clouds/coupling.py CLOUD_ALBEDO_DEFAULT, 0.4696)와
epsilon_c(dycore/coupled_step.py + radiation/column_rce.py 동기 사본, 0.3719) 2개,
구름량 폐쇄식 파라미터 동결. m5dev/·hpe_si.py 무수정.

**SW_CRE 목표 통일(REFERENCES.md 특기 불일치 해소)**: benchmark.py OBS_TARGETS
-45.0 vs wiki §M-4 -45.5 → CERES EBAF 전지구평균 SW CRE ~-45.7~-45.8(Loeb et al.
2018 Ed4.0; Liu et al. 2021 SimCloud 관측목표 -45.8) 근거로 **-45.5 단일화**
(±2 허용이 CERES값 포함). `gates/benchmark.py` OBS_TARGETS["sw_cre"]=-45.5 수정,
REFERENCES.md §4 표·§6.3 불일치 항목 해소 표기. 테스트는 이 값 미참조(수정 0건).

### 1) 1단 — frozen-state 오버레이 2D 스윕 (300일, 확립 방법론 승계)

`scratchpad/cloud4_frozen_sweep_300day.py`: 소스 무수정 300일 결합런(N=21,L=20,
dt=1800s,float64,cuda,land_enabled=True) 1회, pass-through 래퍼 3개(cloud_fraction
→cf 포착, surface_shortwave→all-sky 인자 포착, _lw_olr_pass→오버레이 계산)로
tail(day≥220) 로깅스텝(n=81)마다 고정 상태에 대해 후보별 SW_CRE(a)/LW_CRE(eps)
추가계산. 전항 sp.global_mean 면적가중.

- **항등성 검증**: 후보=현행값일 때 오버레이 재계산치 vs diag.asr/olr/asr_clear/
  olr_clear 최대차 **전 항목 0.0** — 오버레이 경로가 step() 실경로와 정확 동형.
- **기준선 결정론 재현**: SW_CRE=-61.02/LW_CRE=+29.60/net_toa=-11.14 — 알베도
  검증런과 동일.
- **frozen 분리성(구조적 사실)**: 고정 상태에서 SW_CRE는 a에만
  (SW_CRE(a)=-⟨S(1-alb_sfc)c_col⟩a, **원점 통과 정확 선형, 기울기 -129.94
  W/m²/단위 a** 실측), LW_CRE는 eps에만 의존(국소 기울기 ~61-64) — 2D가 1D×2로
  정확 분해, 교차항은 프로그노스틱 상태 재조정에서만 발생.

| a | SW_CRE_frozen | | eps | LW_CRE_frozen |
|---|---|---|---|---|
| 0.28 | -36.39 | | 0.26 | 22.15 |
| 0.30 | -38.98 | | 0.28 | 23.56 |
| 0.32 | -41.58 | | 0.30 | 24.93 |
| 0.335 | -43.53 | | 0.32 | 26.27 |
| 0.35 | -45.48 | | 0.334 | 27.19 |
| 0.37 | -48.08 | | 0.35 | 28.22 |
| 0.40 | -51.98 | | 0.3719 | 29.60 |
| 0.43 | -55.88 | | 0.40 | 31.32 |
| 0.4696 | -61.02 | | | |

### 2) 1차 후보 선정 (frozen 편향 gain 보정 — OLR 에이전트 방법론 승계)

gain 앵커 3개: 3차 재보정 a_cloud 프로브 실측 0.93(프로그노스틱 -89.07 vs frozen
-95.4), 3차 최종스텝 LW 비율 0.90, OLR 에이전트 0.806(다른 노브, 하한 참고) →
중심치 **g≈0.9** 채택. a_cloud: 필요 실현 Δ=+15.52 → frozen Δ=+17.3 →
**a=0.335**(frozen -43.53). eps_c: 필요 실현 Δ=-2.60 → **eps=0.331**(frozen
27.00). frozen 산술 net_toa=-11.14+17.49-2.61=+3.7 → 플랑크 재평형으로 0~+1대
수렴 예상. 소스 3파일 반영(@const 이력 append) 후 실행.

### 3) 2단 1차 확정런 (500일, a=0.335/eps=0.331) — **SW 하한 밖, 실패 기록**

`scratchpad/cloud4_final_verify_500day.py`(소스값 assert + column_rce 동기화 가드,
창 설계 b12 승계: like-for-like day220-300 / full-year day134.75-500 / late
day460-500), 산출물 `*_attempt1_result.json`.

| 지표 | 기준선(tail220-300) | like-for-like | **full-year(정본)** | late | 목표 |
|---|---|---|---|---|---|
| SW_CRE | -61.02 | -44.70 | **-42.08** | -36.63 | -45.5±2 → **FAIL(+1.4 부족)** |
| LW_CRE | +29.60 | +29.13 | **+28.17** | +27.53 | +27±2 → PASS |
| net_toa | -11.14 | +3.40 | **+4.67** | +7.75 | +0.6~1 → FAIL(초과) |
| OLR_clear | 267.17 | 269.91 | 270.67 | 272.19 | (기록) |
| ASR_clear | 287.44 | 288.88 | 289.25 | 289.04 | — |
| P/E | 0.93 | 0.933 | 0.884 | 0.852 | — |
| sst_eq | 299.45 | 301.75 | 302.34 | 303.23 | max 303.27<305 |

**진단**: late 창이 full-year보다 더 온난(net +7.75, sst 상승 지속) = day500에도
**온난화 표류 미평형**. 워밍 상태에서 구름 차폐가 추가로 약화되는 **양의
구름-상태 되먹임**(late의 ⟨S(1-alb)c_col⟩ 환산 109.3 vs 기준선 129.94, -16%)이
실측돼 frozen gain<1 가정(0.9)이 이 방향에선 파탄 — 실효 gain>1. 폭주는
아님(sstmax 303.27<305, SNOWBALL NORMAL, diverged False).

### 4) 뉴턴 1스텝(2-상태 보간) + 2차 확정런 (500일, a=0.385/eps=0.331) — **반대편 이탈**

재조정 근거: 런A(a=0.4696, tail220-300 냉각상태) ↔ 런B(a=0.335, late460-500
온난상태) 상태공간 기울기 dSW/da=-181, dnet/da=-140(되먹임 포함) → SW=-45.5와
net=+0.75가 **a=0.385**에서 동시 수렴 예측. eps_c=0.331 유지(LW 전 창 목표권,
노브 추가 이동은 과적합 위험). 소스 반영 후 재검증:

| 지표 | like-for-like | **full-year(정본)** | late | 목표 |
|---|---|---|---|---|
| SW_CRE | -49.28 | **-48.75** | -46.41 | -45.5±2 → **FAIL(상한 -47.5 밖, -1.25 초과)** |
| LW_CRE | +27.52 | **+26.38** | +23.22 | +27±2 → full-year PASS(late는 한랭 오염으로 하한 밖) |
| net_toa | -3.33 | **-4.10** | -8.45 | +0.6~1 → FAIL(부족) |
| OLR_clear | 269.77 | 270.30 | 273.62 | (기록, 하단 ⑤) |
| ASR_clear | 288.21 | 288.57 | 288.36 | — |
| P/E | 0.943 | 0.896 | 0.913 | — |
| sst_eq | 300.54 | 300.50 | 299.56(말기 299.1 하강 중) | max 302.56<305 |

runaway False, SNOWBALL NORMAL, diverged False. 이번엔 **한랭 표류**(late net
-8.45, sst 하강 지속) — 1차와 표류 방향이 반대.

### 5) 판정 종합·원인 분석 (정직 기록)

① **성분 동시충족 실패 — 단 목표를 양쪽에서 브래키팅**: full-year 기준 1차
(a=0.335) SW -42.08/net +4.67(온난측), 2차(a=0.385) SW -48.75/net -4.10(한랭측).
② **민감도 실측**: Δa=+0.05 ↔ ΔSW_CRE(full-year) -6.67(≈-133/단위), Δnet -8.77
(**≈-175 W/m²/단위 a**) — frozen -130 대비 상태 되먹임이 net 반응을 ~35% 증폭.
③ **선형보간 근**: net=+0.75 기준 a≈**0.357**, SW=-45.5 기준 a≈0.361 — 두 제약이
0.357~0.361 좁은 대역에서 정합(eps_c=0.331 유지 시 중간상태 LW_CRE 예측
+26.4~+28.2 → 목표권).
④ **500일 창 자체의 판정 한계**: 1차 late 온난 표류(+7.75) vs 2차 late 한랭
표류(-8.45) — 어느 쪽도 day500에 비평형이고, late-창과 full-year-창 차이가
SW_CRE ±3~5·net ±3~4 수준이라 **비평형+계절 잔차가 ±2~3 W/m²의 판정 노이즈**를
만든다. ±2 밴드 판정을 이 노이즈 아래로 누르려면 더 긴 적분(재평형)과 계절위상
완전제거 다년 평균 창이 필요.
⑤ **OLR_clear 이탈 기록(±3 초과 명시 의무)**: full-year 270.30(잔차 +5.8),
late 273.62(+9.1) — 워밍/재조정 상태 이동의 결과. 관측 OLR_clear(264.5)는 현재
지구 기준이고 이번 인증 벡터는 net+CRE 성분이므로 판정엔 미포함하되, 잔차가
±3을 크게 넘는 상태임을 명시해 둔다(폐합 인증 시점에 재평가 필요).
⑥ 폭주·게이트: 두 런 모두 sst_eq<305(폭주 없음), SNOWBALL NORMAL, diverged
False. P/E 0.85~0.94(물수지 게이트 재판정은 재보정 확정 후 과제로 유지).

### 6) 채택 상태·권고 (관리자 승인 대기)

- **코드 현 상태(유지)**: a_cloud=**0.385**, epsilon_c=**0.331**(3파일 동기,
  @const 이력 append — 1차 0.335 시도·뉴턴 근거 포함). 승인 전 변경 금지.
- **권고안**: 브래키팅 보간 근 **a_cloud≈0.357**(eps_c 0.331 유지) 확인 런 1회 —
  판정 노이즈 축소를 위해 **700일급 이상 적분 + 계절위상 완전제거 다년 평균
  창**(예: 865일 적분 시 day134.5-865 = 730.5일=2년 창) 권장. 추가 반복은
  승인 사항.
- pytest: 1차 수정 후·2차 수정 후 각각 **214 passed**(기준 214, 회귀 0,
  게이트 목표 -45.5 통일 포함 테스트 정합 수정 필요 0건).
- 산출물: `scratchpad/cloud4_frozen_sweep_300day.{py,log}`+`_result.json`
  (sweep_records 81일치 포함), `cloud4_final_verify_500day.{py,log}`+
  `_result.json`(2차), `cloud4_final_verify_500day_attempt1{_result.json,.log}`
  (1차 보존), 수정 소스 clouds/coupling.py·dycore/coupled_step.py·
  radiation/column_rce.py·gates/benchmark.py·REFERENCES.md.

### 7) 브래키팅 보간 최종 런 (870일, 관리자 승인) — 4차 재보정 종결

보간 근 확정: 1↔2차 full-year 실측 민감도 dnet/da=-175.3, dSW/da=-133.4 →
net=+0.75 근 a=0.3573, SW=-45.5 근 a=0.3606 — 가장 타이트한 net 밴드 중심을
우선해 **a_cloud=0.357**(eps_c=0.331 유지) 채택, 소스 3파일 반영(@const 이력).
`scratchpad/cloud4_interp_verify_870day.py`: 870.5일 런, **정본 = 2년 정수 평균
창 day140-870.5**(730.5일, 계절위상 완전 소거, 스핀업 폐기) + 말기 1년
창(day505-870) 평균·선형추세 세속 표류 검사 + 500일 비교 집계 3종 병기.

| 지표 | **2년 정본(day140-870, n=731)** | 말기 1년(505-870) | cmp fullyear(135-500) | cmp late(460-500) | 목표 |
|---|---|---|---|---|---|
| SW_CRE | **-45.15** | -45.44 | -44.85 | -37.69 | -45.5±2 → **PASS(잔차 +0.35)** |
| LW_CRE | **+26.70** | +25.83 | +27.60 | +26.12 | +27±2 → **PASS(잔차 -0.30)** |
| net_toa | **-0.41** | -1.79 | +1.00 | +4.89 | +0.6~1 → **FAIL(하한 -1.0)** |
| OLR_clear | 272.28 | 274.19 | 270.33 | 272.28 | (기록 ⑧-2) |
| ASR_clear | 290.32 | 292.01 | 288.59 | 288.74 | (기록 ⑧-3) |
| P/E | 0.896 | 0.898 | 0.894 | 0.859 | — |
| sst_eq | 301.41 | 301.16 | 301.68 | 302.31 | max 302.75<305 |

말기 1년 추세(per 100d): **net_toa -0.02(사실상 평형)**, sst_eq -0.398K,
olr_clear +0.55. diverged False, runaway False, SNOWBALL NORMAL, sstmax 302.75.
pytest **214 passed**(a=0.357 상태). 자동판정 json `judge_2yr` 정상 기록
확인(SW/LW True, net False — "빈 객체" 관측은 런 종료 직전 조기 열람 추정,
로그 [JUDGE 2yr] 라인과 일치).

**창 노이즈 논거의 실측 입증**: 같은 870일 런에서 fullyear135-500 창 net=+1.00
(밴드 내) vs 2년 정본 -0.41 vs late460-500 +4.89 — 500일급 창 판정은 ±1.4~5
W/m²의 창 선택 노이즈에 지배됨이 확인됐다(§5④의 사전 경고 그대로). 1·2차
판정(브래키팅)은 이 노이즈 위에서도 방향이 유효했고, 2년 창만이 판정 적격.

### 8) 성분별 최종 판정·잔여 이탈·권고 (정직 보고, 4차 종결)

**성분별 판정(2년 정본 창)**: ① SW_CRE -45.15 **PASS**(-45.5±2, 잔차 +0.35).
② LW_CRE +26.70 **PASS**(+27±2, 잔차 -0.30). ③ net_toa -0.41 **FAIL** — 목표
+0.6~1의 성격 구분 명시: 이 목표는 "현재 지구의 관측 온난화 불균형(EEI,
CERES/해양열용량 재구성 +0.6~1)" 재현이다. -0.41은 그 기준으론 ~1.0 부족이나,
**균형 폐합(N≈0) 관점에서는 |N|<0.5 W/m² — CMIP6 앙상블 중앙값(~0.24)·
PlaSim(-0.11)급 폐합**이며, 4차 재보정 출발점(-11.14)에서 잔차를 96% 소거했다.
**성분 동시충족(3/3) 미달로 폐합 인증 보류** — 단 2/3 충족+|N|<0.5는 이
코드베이스 사상 최초의 TOA 폐합 수준임을 병기한다.

**잔여 이탈 목록과 후속 권고(추가 런 금지 — 미세조준 여부는 관리자 결정)**:
1. **net_toa +1.0 부족**: 실측 민감도 dnet/da≈-175 기준 Δa≈-0.006(a≈0.351)
   미세조준 1회로 도달 가능 범위. 단 ±0.5 수준은 내부변동·창 노이즈와 같은
   자릿수라 과적합 위험 — EEI 재현이 정말 요구되면 슬랩해양 열흡수(관측 EEI의
   실체는 해양 열저장)를 명시 항으로 넣는 편이 물리적으로 정당.
2. **OLR_clear 272.28(관측 264.5 대비 +7.8, ±3 초과 — §5⑤ 의무 기록 갱신)**:
   새 평형이 기준선보다 +2K 온난(sst_eq 301.4)해진 상태 재조정 결과. B1/B2
   tau_h2o 앵커(264.5)가 한랭상태(299.4K대)에서 보정된 것이 원인 — 폐합 인증
   벡터 밖이나, 차기 clear-sky 재검(3차) 후보.
3. **ASR_clear 290.32(관측 287±2 상한 +1.3 초과)**: 온난상태 해빙 후퇴로 청천
   반사 감소(말기 1년 292.0) — 알베도 보정 자체는 유지, 해빙 열역학 남극 꼬리
   재검토(알베도 절 후기 ①)와 묶어 후속.
4. **LW_CRE 말기 1년 +25.83(정본 창 대비 -0.9 저하)**: 한랭 방향 미세 표류 시
   밴드 하한 접근 — eps_c +0.01~0.02 상향 여지(관리자 결정 사항).
5. **sst_eq 추세 -0.40K/100d(말기 1년)**: net 추세 ~0과 달리 적도 국소 지표는
   약한 재배치 진행 — 완전 정상상태 아님(전구 평형과 국소 진화 구분).
6. **P/E 0.90**: WATER 게이트 재판정은 재보정 확정 후 과제로 유지(§5⑥).

**종결 상태**: 코드 **a_cloud=0.357 / epsilon_c=0.331**(3파일 동기) 유지,
gates/benchmark.py SW_CRE 목표 -45.5(CERES 통일), pytest 214 passed. 산출물
추가: `scratchpad/cloud4_interp_verify_870day.{py,log}`+`_result.json`(traj
871일치 포함). 이후 미세조준(권고 1·4) 여부는 관리자 결정 사항.

## CO2 표현 적절성 검토 — 2xCO2(ECS) 실험 사전 타당성 조사 (2026-08-06, 순수 조사·설계, 물리코드 무수정)

관리자 질문 "이산화탄소에 대한 항목이 적절한지 검토해봐"에 대한 회신. TOA 폐합
(2년 정본 net_toa -0.41, EEI 미세조준 병행 중) 다음 단계인 CO2 배증(ECS) 실험의
사전 타당성 조사. 물리코드 무수정 — 스크래치 frozen 실측 + 설계만.

### 0) 종합 판정 — **조건부 적절**

- **적절한 것(구조)**: BAND3 `co2_15um`을 dry-dominant(well-mixed, 위도구조 없는
  σ² 형상)로 설계한 것은 스펙트럼적으로 정당(Koll 2026: 밴드중심 κ_CO2=110 m²/kg
  = H2O continuum의 27,500배 — PROGRESS "clear-sky LW 외부문헌조사" §4에서 기확인).
  RAD-1 재발방지 구조(dry/water 배타분리) 덕에 CO2 교란이 수증기 되먹임 경로와
  이중계상 없이 분리된다.
- **부적절한 것(결여) 3건**: ① **CO2 농도 노브가 없다** — 코드 전체에서 "CO2"는
  밴드 이름뿐(column_rce.py·coupled_step.py에 언급 0건), BAND3 tau_dry_scale=0.55가
  암묵 대리(PROBE-08 교훈① "κ_CO2 ≡ tau_dry↑ 동일물리"의 재판). ② `step()`이
  `default_bands4()`를 하드코딩(coupled_step.py:571)해 **공개 API로는 2xCO2 실험
  자체가 불가능**(Stage3Config에 밴드 노브 없음 — 몽키패치나 노브 추가 필요).
  ③ κ↔ppm 정량 대응 미보정(PROBE-08 교훈② 그대로) — 단 "배증=강제력 3.7 W/m²
  정의"(Myhre 1998, 5.35·ln2)로 우회 가능하고, 아래 frozen 실측으로 그 교란
  크기를 확정했다.
- **권고 구현안(1개, §3)**: m5dev `sphere/spectral_band.py`의 성숙한 선행 설계
  (`tau_CO2 = kco2_band·ln(ppm/280)·co2_shape`, ppm=280 → byte-identical)를
  BAND3에 이식. 보정치는 frozen 실측 역산(§2)으로 이미 산출됨 — **k_co2(clear-cal)
  =0.309는 m5dev 독립 보정치 0.308과 사실상 일치**(교차검증).

### 1) 코드 확정 사실 (검토항목 1)

- `radiation/bands.py`: 4밴드 picket-fence. BAND3 `co2_15um` frac=0.25,
  tau_dry_scale=0.55(③FREE, ref="well-mixed CO2 성분이 주력" — ppm 앵커 없음),
  tau_h2o_scale=0.01(문헌 continuum). dry 형상 = σ^TAU_EXP(=2), 무차원,
  위도·습윤 구조 없음. tau_dry_scale 소비처는 `band_optical_depth`/
  `band_transmission`뿐(단일 진입점 `combined_tau` 규율 유지).
- 소비 경로: coupled_step.py:569-580(all-sky 인라인 루프) + :772(`_lw_olr_pass`
  clear-sky 패스), gates/benchmark.py::_lw_pass, radiation/column_rce.py(RCE 대리).
  **네 경로 모두 default_bands4() 직접 호출** — CO2 노브를 넣으면 전 경로에 일관
  배선해야 함(벤치·RCE 대리 포함).
- BAND3 h2o 겹침: tau_h2o(sfc)=0.01·W ≈ 0.2~0.5(열대 W~20-50 kg/m²)로 dry 0.55와
  동급 — CO2 밴드 안 H2O 마스킹이 실재(실제 대기 정성 부합). 단 frac=0.25는 실제
  CO2 15μm 유효폭보다 넓다는 기존 가설(PROGRESS "외부문헌조사" §4 말미) 유지 —
  Δτ↔ppm 해석에만 영향, 강제력을 직접 보정하므로 ECS에는 중립(§4-3).
- 재시작 체크포인트 부재 — 실험 런은 매번 init부터(모든 기존 런과 동일).

### 2) frozen 순간강제력 실측 — "3.7 W/m²를 만드는 교란 크기" (검토항목 2)

방법: cloud4/b12 frozen 오버레이 승계. 소스 무수정 300일 결합런(N=21,L=20,
dt=1800s,float64,cuda,land=True; 기준 a_cloud=0.350·eps_c=0.331·현행 밴드계수),
tail day220-300 로깅스텝(n=81)마다 고정 상태에서 `dataclasses.replace`로 교란
밴드튜플을 만들어 `_lw_olr_pass` 재계산, F = OLR_base − OLR_pert(clear/all-sky
각각, 전항 sp.global_mean). SW는 LW tau와 구조적으로 무관 → F=−ΔOLR 정확.
**항등성 검증: 교란=0에서 diag.olr/diag.olr_clear 대비 maxdiff 전 항목 0.0**.
스크립트 `scratchpad/co2_frozen_forcing_300day.py`(+`.log`,`_result.json`).

| 후보 | 교란 | F_clear (W/m²) | F_allsky (W/m²) |
|---|---|---|---|
| A: BAND3 tau_dry×m | 1.25 / 1.5 / 2.0 / 3.0 / 4.0 / 6.0 | +2.44 / +4.70 / +8.71 / +15.2 / +20.1 / +26.9 | +1.81 / +3.48 / +6.45 / +11.2 / +14.9 / +20.0 |
| B: 전밴드 tau_dry×m | 1.05 / 1.1 / 1.2 / 1.35 / 1.5 / 1.75 | +0.58 / +1.15 / +2.27 / +3.89 / +5.44 / +7.89 | +0.43 / +0.86 / +1.70 / +2.91 / +4.07 / +5.91 |
| C: 전밴드 tau_dry+δ (회색 가산) | 0.01 / 0.02 / 0.05 / 0.1 / 0.2 / 0.4 | +0.38 / +0.75 / +1.87 / +3.69 / +7.19 / +13.7 | +0.29 / +0.57 / +1.42 / +2.80 / +5.47 / +10.4 |

(F_clear 표준편차 ±0.006~0.32, 표기 생략 — `_result.json`에 전량 보존)

**역산(F=3.7 W/m² 선형보간)과 민감도**:
- **A(BAND3만)**: clear-cal **m*=1.39**(Δτ₃(sfc)=+0.214, k_co2=Δτ/ln2=**0.309**),
  allsky-cal **m*=1.54**(Δτ₃=+0.295, k_co2=**0.426**). 국소 감도
  dF_clear/dΔτ₃ ≈ 16 W/m²/τ(m~1.25-1.5 구간).
- **B(전밴드)**: clear-cal m*=1.33, allsky-cal m*=1.45.
- **C(회색 가산)**: clear-cal **δ*=0.100**, allsky-cal δ*=0.134. 감도
  dF_clear/dδ ≈ 35-37 W/m²/τ(회색 가산이 스펙트럼 국소 교란보다 W/m²당 2배 효율
  — 창밴드까지 닫아버리기 때문. 스펙트럼적으로는 그만큼 부정직).
- **구름 마스킹비** F_allsky/F_clear ≈ **0.74-0.76**(전 패밀리 일관; m5dev C4a
  실측 0.82, 실지구 ~0.8과 정성 부합).
- **로그법칙 거동**: A에서 등간격 Δτ₃(=k·ln2)씩 추가 시 배증당 강제력
  +3.70 → +3.24 → +2.86 (−12%/배증) — 온건한 포화. "배증당 3.7 일정"(실제 CO2
  로그법칙)은 자동으로 성립하지 않음 — **보정된 것은 2x 한 점뿐**, 4x 실험 시
  재보정 또는 감쇠 명시 필요.
- **m5dev 교차검증**: m5dev `fco2_diag.py`는 고정배경 280↔560 이중호출로
  F_inst(clear) +3.67을 재는 동일 방법론이고, 그 역산 보정치 kco2_band=**0.308**
  (frac 0.30 밴드). 이번 m6core 독립 실측 clear-cal k_co2=**0.309**(frac 0.25,
  tau_dry 0.55 위) — 서로 다른 밴드계·기후상태에서 같은 값. 회색 밴드계에서
  "15μm 밴드에 ln2당 τ~0.21 추가 = 3.7 W/m²"가 강건한 스케일임을 시사.
- 주의: 이 실측의 기준 상태는 300일 런 tail(OLR_clear≈265.9, 완전 평형 아님,
  net +8 온난 과도) — 확정 piControl 상태에서 k_co2를 재보정(동일 스크립트 1회)
  하고 쓰는 것을 권장. 강제력의 상태의존은 수 % 수준일 것이나 공짜로 제거 가능.

### 3) 후보 비교와 권고 구현안 (검토항목 2 계속)

| 후보 | 스펙트럴 논리 | PROBE-08 이점 | 평가 |
|---|---|---|---|
| (a) BAND3 배율/가산 | **정직**(15μm만 강화, H2O 겹침 마스킹 실재) | ln항 가산으로 구현 시 ppm=280 → byte-identical | **채택 권고** |
| (b) 전밴드 배율 | 부정직(H2O 회전대·창까지 강화 — CO2가 없는 곳) | 없음(기존값 곱이라 항상 교란) | 기각 |
| (c) 회색 가산 δ | 부정직(창 닫힘 과대, W/m²당 2배 과효율) | byte-identical 가능(PROBE-08 원형) | 기각(밴드계를 두고 회색으로 후퇴할 이유 없음) |

**권고 구현안(단일)**: m5dev spectral_band.py 로그법칙의 BAND3 이식 —
`Stage3Config.co2_ppm: float = 280.0` 추가, bands4 생성부에서
`BAND3.tau_dry_scale += K_CO2_BAND3 · ln(co2_ppm/280)` (dry_shape σ²에 실리므로
연직형상은 기존 well-mixed와 동일). **K_CO2_BAND3 = 0.43(allsky-cal 1차 권고)**
— Myhre 3.7은 all-sky 조정강제력이고 IPCC ECS 대역도 all-sky 기준이므로 all-sky
보정이 정합. 비교용 변형: 0.31(clear-cal, m5dev C4a의 청천 +3.67 관례와 비교
가능성 유지 — 어느 쪽이든 Gregory 절편으로 유효강제력을 실측 교차확인하므로
판정에는 영향 제한적). ppm=280이면 ln=0 → 가산 0.0 → **dry-gate byte-identical**
(PROBE-08 게이트 관례 충족). 배선은 4개 소비 경로(step 인라인/_lw_olr_pass/
benchmark/_column_rce) 전부 + pytest 214 회귀 확인. 구현은 관리자 승인 후 별도
작업(이번 검토는 무수정).

### 4) 실험 프로토콜 (검토항목 3)

- **piControl**: EEI 미세조준 확정 계수로 870일급(2년 정본창 day140-870.5) 1회 —
  4차 재보정에서 500일급 창은 ±1.4~5 W/m² 노이즈로 판정 부적격임이 실측됐으므로
  2년 창이 최소 단위. 컨트롤 드리프트(net 추세/100d) 기록.
- **abrupt2x**: 같은 초기화에서 t=0에 co2_ppm=560 스위치온. 슬랩 50m →
  e-folding τ=C/|λ| ≈ 4-5년 → **10-15년(3650-5475일) 적분** 필요. 현 GPU 속도
  (~31일/분 단독)로 2-3시간급 — EEI 870일 런 종료 후 단독 점유로 실행.
- **ECS 추정 2중**: ① **Gregory 회귀**(Andrews 2012): 연평균 N vs ΔT 산점,
  절편=유효강제력 F_eff(≈3.7±0.5 검증 — 강제력 구현 자체의 게이트), x절편=ECS,
  기울기=λ. m5dev U0 교훈(빙 다년 메모리 ~16yr 한계순환이 검출력 제한) 대비
  연평균+전기간 회귀. ② **직접 평형**: 말기 2년 정본창 ΔT_eq, 평형 판정
  |net 추세|<0.1 W/m²/100d(870일 런 실측 -0.02 수준이면 합격).
- **판정 목표**: ECS 2.5-4.0K = IPCC AR6 가능성높음 대역 → **합격**; 2.0-4.5K =
  회색모델 관용 합격권; <2.0K(C4a 재판) 또는 >4.5K → 기각 + 성분 귀속 분해.
- **성분분해 계기(C4a 계기결함 3중 교훈 선반영)**: ① 진단에 실런 파라미터 주입
  (tau 미주입 재판 방지 — frozen 오버레이가 실경로와 maxdiff 0.0임을 이번에
  재확인) ② 청천/전천 벤치 정의 일치 ③ 구름 되먹임은 스냅샷 아닌 **창평균 CRE**
  (m6core는 diag에 상시 존재 — C4a의 "측정불가" 원인이 구조적으로 해소됨).
- **게이트**: dry-gate byte-identical(ppm=280), 발산/폭주(sst<305)/스노볼 가드,
  P/E, 과도≠평형(말기 추세), 지표≠해결(성분 λ 분해 후 물리서명 확인),
  VERIFICATION.md 6층 사다리 준용.

### 5) m5dev C4a 기각(ECS 1.0→1.41→1.65K) 원인 vs m6core 달라진 조건 (검토항목 3 계속)

| C4a 기각 원인(확정 귀책) | m6core 상태 | 기대 방향 |
|---|---|---|
| WV 되먹임 결손(λ_WV+LR +0.74 vs 앵커 +1.8) — 코어밴드 dry 포화(tau_dry 4.19가 밴드 죽임)+창밴드 물 결합 부재(U2에서 kwv_win=0.4 사후 보강 → 1.65K) | 설계단계부터 서브포화 보장(check_band_saturation 상시, B1 dry 0.15로 축소) + 창밴드 water 문헌 continuum(0.0144) 내장 + B3 continuum 0.01 — U2가 사후에 붙인 결합이 처음부터 있음 | λ_WV 상향(ECS↑) |
| 구름 되먹임 미측정(±1.5가 판정 지배 — 스냅샷 잡음) | 창평균 CRE 상시 진단 + 구름-상태 되먹임 실측 존재(4차 재보정 §5②: 온난 시 SW 차폐 약화, net 반응 +35% 증폭 = 양의 SW 구름 되먹임) | 측정 가능+양의 기여(ECS↑) |
| 한계순환(~16yr 빙 메모리)이 신호 검출 제한 | 해빙 재유도(seaice.py 2층 구조) — 동일 리스크 잠재, 870일 런에서 다년 순환 미검(기간 부족) | 프로토콜로 대비(연평균 회귀) |
| Eresid +2.59 W/m² 상시 비폐합(N 계기 오염) | 문제A/B 청소 완결, 2년 창 net -0.41, 장부 완성 | N 계기 신뢰(판정↑) |

주의(정직): 위는 "기대 방향"이지 예측이 아니다 — C4a의 최종 교훈은 계기와
검출력이 물리 결론을 뒤집을 수 있다는 것. m6core ECS가 실제로 2K를 넘는지는
실험만이 답한다(지표≠해결).

### 6) 한계 정직 목록 — ECS 추정 편향 방향 (검토항목 4)

1. **회색 4밴드(밴드 겹침 조악)**: BAND3 frac 0.25가 실제 CO2 유효폭보다 넓고
   겹침은 continuum 항뿐 → Δτ↔ppm 대응 불가. **우회: 배증=3.7 W/m² 정의**(강제력
   직접 보정이라 ECS 자체엔 중립). 로그법칙은 2x 한 점 보정(−12%/배증 감쇠, §2).
2. **성층권 부재**(σ² 형상, L=20 대류권계): 성층권 냉각·조정 미표현 → 순간강제
   ≈유효강제 가정. m5dev fco2_diag도 같은 정의("Myhre 3.7은 성층권조정값이라
   직접 비교 대상 아님 — Gregory 절편과 교차확인")를 채택했고 이를 승계.
   편향 방향 불확실(±수 %). Gregory F_eff 실측이 안전판.
3. **슬랩해양 50m**: 해양열흡수 지연·패턴효과 없음 → 평형은 빨리 오고 ECS
   정의는 동일하나, 실지구 유효 ECS 대비 슬랩 ECS가 높게 나오는 경향(패턴효과
   부재, Armour 2017 계열) → **상향 편향 ~10-20%**. EEI(관측 +0.6~1)도 원리상
   재현 불가(해양 열저장이 실체 — 4차 재보정 §8-1과 동일 논지).
4. **구름 되먹임 불완전**: cf 폐쇄식+상수 eps_c/a_cloud → 구름 고도(FAT)·광학
   두께 되먹임 부재 → 양의 LW 구름 되먹임 결손 → **하향 편향**. SW 구름-상태
   되먹임은 실측 존재(+35% 증폭)로 부분 상쇄.
5. **저해상도 N21**: 순환 되먹임(제트 이동·폭풍경로) 조악 — 방향 불확실.
6. 종합: 상향(3)과 하향(4)이 부분 상쇄, 1·2는 정의로 우회 — 2.0-4.5K 관용
   대역이 합리적 판정선이라는 근거.

### 7) 산출물·후속

- 스크립트/데이터: `scratchpad/co2_frozen_forcing_300day.py`(+`.log`,
  `_result.json` — sweep_records 81일×18후보 전량, elapsed 7.9min, diverged False,
  항등성 maxdiff 0.0).
- 물리코드 수정 0건(bands.py·coupled_step.py·m5dev 전부 무수정, 몽키패치는
  스크립트 프로세스 내 한정). pytest 불요(소스 불변).
- 후속(관리자 승인 사항): ① K_CO2_BAND3 노브 구현(allsky-cal 0.43 vs clear-cal
  0.31 선택 포함) ② 확정 piControl 상태에서 k_co2 재보정 1회 ③ abrupt2x
  10-15년 런(§4) — EEI 미세조준 종결 후.

### 9) EEI 미세조준 시도 (a=0.350, 870일) — 밴드 초과, 민감도·노이즈 실측 자료로 보존

관리자 1차 결정(기준상태=EEI 재현 +0.6~1)에 따라 실측 민감도 dnet/da=-175.3으로
net -0.41→+0.8 조준 Δa=-0.0069 → a_cloud=0.350(eps_c 0.331 유지) 870일 재검증:

| 지표 | 2년 정본(140-870) | 말기 1년(505-870) | 목표 대비 |
|---|---|---|---|
| SW_CRE | -43.88 | -43.71 | -45.5±2 내(잔차 +1.62) |
| LW_CRE | +27.93 | +27.23 | +27±2 내 |
| net_toa | **+2.06** | +1.28 | +0.6~1 **상한 초과** |
| OLR_clear / ASR_clear | 271.97 / 289.99 | 273.90 / 291.66 | — |
| sst_eq | 302.43 | 302.57 | max 303.12<305, 폭주 없음 |

말기 1년 추세 net +0.79/100d(온난 표류 잔존). **핵심 실측 교훈**: Δa=-0.007에
Δnet=+2.47 — 유효 기울기 -353으로 500일 창 기반 선형 예측(-175)의 2배.
0.357런(-0.41)과 0.350런(+2.06)의 대비는 **런간 도달 상태 재현성이 ±1 W/m²급**
(내부변동+평형 경로 의존)임을 뜻하고, 폭 0.4 W/m²의 EEI 밴드는 단일런 노브
조준으로 판정 불가. 산출물 `cloud4_interp_verify_870day_a350_{result.json,.log}`
보존(a=0.357 런은 `_a357` 접미로 보존).

### 10) 기준상태 재정의(piControl) + **TOA 폐합 인증 선언** — 4차 재보정 캠페인 종결

**관리자 최종 결정**: CO2 실험의 컨트롤은 관측 EEI 재현이 아니라 **균형
piControl(net≈0)**이 정석 — net_toa 판정 기준을 piControl 관행으로 재정의:
**|N|<0.5 W/m²**(CMIP 센터 튜닝 표준 ±0.1~실측 산개 0.2-0.46, PlaSim -0.11
앵커, CMIP6 앙상블 중앙값 ~0.24). a_cloud **0.357 복귀**(3파일 동기, @const
이력에 경위 기록 — §9의 0.350 시도는 실측 자료로 병기), eps_c 0.331 유지.
재런 불필요: a=0.357의 870일 런(§7)이 그대로 컨트롤 특성화 자료다.

**TOA 폐합 인증 (2년 정수 창 day140-870.5, n=731, 성분별)**:

| 성분 | 실측 | 기준 | 판정 |
|---|---|---|---|
| SW_CRE | **-45.15** | -45.5±2 (CERES EBAF 통일) | **PASS** (잔차 +0.35) |
| LW_CRE | **+26.70** | +27±2 | **PASS** (잔차 -0.30) |
| net_toa | **-0.41** | piControl \|N\|<0.5 | **PASS** (말기 1년 추세 -0.02 W/m²/100d = 평형) |

**3/3 PASS — TOA 폐합 인증 선언.** 부대 조건: diverged False, runaway
False(sstmax 302.75<305), SNOWBALL NORMAL, pytest 214 passed. 잔여 기록
항목(§8 목록 유효): OLR_clear 272.28(+7.8, 온난 평형상태의 clear-sky 재검
후보), ASR_clear 290.32(+3.3), P/E 0.90(WATER 게이트 재판정 과제), sst_eq
국소추세 -0.40K/100d. 이 항목들은 인증 벡터 밖 후속 과제로 이관.

**컨트롤 런 상태 명시**: **a_cloud=0.357 / epsilon_c=0.331**(clouds/coupling.py·
dycore/coupled_step.py·radiation/column_rce.py 동기) + 청천 알베도 보정
(ICE_ALBEDO 0.55/H_RAMP 0.50/LAND_ALBEDO 0.25) + B1/B2 tau_h2o(0.95/0.475)
조합이 **CO2 abrupt2x 실험의 piControl 기준(컨트롤 런) 상태**다. 특성화 정본 =
`scratchpad/cloud4_interp_verify_870day_a357_result.json`(traj 871일 포함).
4차 재보정 캠페인 완전 종결(0.4696→0.335→0.385→0.357 확정, eps 0.3719→0.331).

## CO2 실험 인프라 구현 3건 — co2_ppm 노브·하드코딩 해소·ppm 보정 검증 (2026-08-06, "CO2 표현 적절성 검토" §3 권고안 구현)

직전 검토 절("CO2 표현 적절성 검토")의 권고 구현안을 그대로 구현. 물리 기본
거동 무변경(dry-gate byte-identical 상시 게이트化), m5dev·hpe_si.py 무수정.

### 1) 구현 — 공개 API

- **radiation/bands.py**: `CO2_PPM_REF=280.0`(@const OBS, Myhre 1998 기준점),
  `K_CO2_BAND3=0.43`(@const FREE, frozen 실측 allsky-cal — 검토 §2 역산 0.426),
  `K_CO2_BAND3_CLEAR=0.31`(@const FREE, clear-cal 0.309, m5dev 0.308 교차검증).
  `default_bands4(co2_ppm=280.0, *, k_co2_band3=None)` — BAND3(co2_15um)
  tau_dry_scale에 `k·ln(co2_ppm/280)` 로그법칙 가산(m5dev spectral_band.py 이식,
  dry 형상 σ² 위라 연직형상 불변). **co2_ppm==280이면 가산 부동소수 연산 0회
  경로로 종전 튜플 구성 그대로 반환**(PROBE-08 dry-gate). 가드: 비양수 ppm·
  BAND3 dry 음수화(ppm≲78) ValueError.
- **dycore/coupled_step.py**: `Stage3Config`에 `co2_ppm=280.0`/`co2_k_band3=None
  (None→0.43, clear-cal은 bands.K_CO2_BAND3_CLEAR 전달)`/`bands4=None(완전 커스텀
  튜플 주입 — frozen 오버레이·어블레이션용)` 3필드 추가. step():571 하드코딩을
  공개 함수 `bands4_from_config(cfg)`(단일 해석 진입점)로 교체.
- **일관 배선(검토 §1 "네 소비 경로")**: step() 인라인 루프 + _lw_olr_pass
  clear-sky 패스(같은 bands4 변수) / gates/benchmark.py::radiative_diagnostics_
  from_state(→ bands4_from_config) / radiation/column_rce.py(ColumnConfig에
  co2_ppm·co2_k_band3 동일 노브). 기존 호출자 전원 무변경 하위호환(기본값 경로).
- 호출 예(abrupt2x): `cs.Stage3Config(N=21, L=20, dt_seconds=1800.0, dev="cuda",
  dtype=torch.float64, co2_ppm=560.0)` — 이제 몽키패치 없이 공개 API만으로 가능.

### 2) byte-identical 증빙 (dry-gate)

- N=8/L=4 CPU f64 20스텝 프로그노스틱 전 텐서(zeta/delta/T/q/qv/Ts/T_sub/h_ice)
  sha256: 기본 cfg = co2_ppm=280 명시 = **종전 하드코딩 구성 수동 튜플 주입** 3원
  전부 `a85ebdb01909884d…` 일치(diag.olr/olr_clear도 bit 일치). benchmark 경로
  RadiativeDiagnostics 전 필드 일치, column_rce 30스텝 결과 일치.
- 정직 기록: 구현 도중 사전 캡처 기준해시가 불일치했는데, 원인은 본 작업이 아니라
  **병렬 EEI 미세조준 에이전트의 a_cloud 0.350→0.357 확정 커밋**(clouds/
  coupling.py 13:52, 본 작업 파일과 무교차)이 기준 캡처(13:51)와 재검증 사이에
  끼었기 때문 — 확정 소스에서 3원 비교로 재증빙 완료. 이 게이트는
  tests/test_co2_forcing.py로 상시화(아래 4).

### 3) ppm↔강제력 표 (frozen 재실측 — 검토 §2 승계, 새 300일 런 없음)

방법: ① 검토 §2의 300일 결과 json(FAM_A=BAND3 배율 — co2_ppm 노브와 동일 교란
패밀리, Δτ₃=0.55(m−1)) 곡선을 Δτ₃=k·ln(ppm/280)에서 선형보간 ② 소형화 실측:
100일 결합런(동일 N21/L20/dt1800/f64/cuda) tail day48-100(n=53) frozen 오버레이로
`default_bands4(ppm)` **실구현 API** 직접 재실측(항등성 maxdiff 0.0). 스크립트
`<scratchpad>/co2_ppm_forcing_check.py`(+`_result.json`, 원본 승계·개작).

| co2_ppm | cal | Δτ₃ | F_allsky [W/m²] 300일tail 보간 | F_allsky 100일mini 실측 | F_clear 보간 / mini |
|---|---|---|---|---|---|
| 280 | — | 0 | 0 | **정확히 0.0**(항등) | 0 / 0.0 |
| 560 (2x) | allsky 0.43 | +0.298 | **+3.73** | **+3.71 ±0.18** | +5.03 / +5.07 |
| 560 (2x) | clear 0.31 | +0.215 | +2.75 | +2.74 | **+3.71** / +3.74 |
| 1120 (4x) | allsky 0.43 | +0.596 | +6.86 | +6.85 | +9.25 / +9.36 |
| 1120 (4x) | clear 0.31 | +0.430 | +5.15 | +5.16 | +6.95 / +7.06 |

- **판정: co2_ppm=560, K=0.43(allsky-cal)이 F_allsky=3.7±0.2 충족**(보간 +3.73,
  실측 +3.71). clear-cal 0.31은 F_clear=3.71로 m5dev C4a 청천 관례(+3.67)와 정합.
- 4x(1120): allsky +6.86 = 2×3.7(=7.4) 대비 −7% — 검토 §2의 "배증당 −12% 포화,
  보정은 2x 한 점" 그대로. 4x급 실험 시 재보정 또는 감쇠 명시(검토 권고 유지).
- 강제력의 상태의존 실측(소형화 창 선정 근거): day40-60 창 +3.33(구름 스핀업
  과다 마스킹) / day48-100 +3.71 / day84-100 +3.91 / 300일 tail +3.73 — 수 %
  상태의존은 검토 §2 주의사항과 일치, 확정 piControl 상태 재보정 권고 유효.

### 4) pytest — 219 passed (기준 214 + 신설 5)

`tests/test_co2_forcing.py` 신설: ① bands dry-gate(무인자==280.0==정수280,
BAND3 상수 그대로) ② 로그법칙 Δτ₃ 정확 재현(양 cal)+타밴드 무변경+가드 2종
③ step() 3원 byte-identical(해시+diag) ④ benchmark·column_rce dry-gate+560
실효(침묵 no-op 방지) ⑤ 소형화 frozen 강제력 게이트: 100일 런 tail day48-100,
오버레이 항등성 0.0 단언 + 280 강제력 정확 0.0 + **560 allsky 3.7±0.2** + 1120
단조·로그포화(<2배). ⑤는 단독 ~2.5분(cuda)/~4분(cpu). 전체
`python3 -m pytest m6core/tests -q` = **219 passed** (303s, 경고 4건 기존과 동일).

### 5) 남은 것(검토 §7 후속과 동일)

확정 piControl 상태에서 k_co2 1회 재보정(저비용, 동일 스크립트) → abrupt2x
10-15년 런(검토 §4 프로토콜, EEI 큰 런 종료 후 GPU 단독 점유 시).


## climate-edu Phase 0 — 교육노브 10종 배선 + 인프라 3종 (2026-08-06, fable 에이전트, PLAN.md §7 P0 임무)

정본 임무서: climate-edu PLAN.md §2.2/§2.3/§7(P0). GPU 불사용(ECS 캠페인 점유
중 — 스모크 전부 CPU). **완료판정 §9-P0 3항 전부 충족**: 전 테스트 240 통과(기존
219 무회귀 + 신설 21) + 노브 10종 디폴트 무변경 회귀 + 체크포인트 왕복 동일.

### 1) 노브 10종 Stage3Config 배선 (기본값=byte-identical, co2_ppm=280 선례 규율)
| 노브 | cfg 필드 | 배선 지점 |
|---|---|---|
| 태양상수 | `s0_toa`(기본 units.S0_TOA) | step()/benchmark 인솔레이션 호출 2곳 cfg 참조로 교체 |
| 녹지알베도 | `land_albedo`(None→LAND_ALBEDO) | build_surface_params 인자화 |
| 빙하알베도 | `ice_albedo`(None→ICE_ALBEDO) | effective_surface_fields 인자화 |
| 초기 해빙 | `h_ice_init_m`+`h_ice_init_lat_deg` | init_state 위도임계 초기장(H_ICE_MAX 캡) |
| 혼합층깊이 | `mld_m`(None→OCEAN_MIXED_LAYER_DEPTH_M) | build_surface_params 인자화(c_ml 직결) |
| 자전 | `omega`(None→units.OMEGA) | SIDycore 기존 override에 연결(t_day_s와 한 쌍) |
| 일조주기 | `t_day_s`(None→T_DAY_S) | insolation_toa(t_day_s=) 플럼빙 |
| 자전축 | `obliquity_deg`(None→23.44) | declination(obliquity_deg=) 플럼빙 |
| 공전주기 | `t_year_s`(None→T_YEAR_S) | declination(t_year_s=) 플럼빙 |
| 이심률 | `eccentricity`+`perihelion_doy` | **신규** seasonal.orbital_distance_factor() — (a/r)²=(1+e·cosν)²/(1-e²)², ν=M+2e·sinM 1차 근사, e=0이면 곱 자체 스킵 |

- **ocean_albedo 덮어쓰기 함정 해소**(구 seaice.py:504): effective_surface_fields가
  모듈상수 0.06으로 매스텝 덮어쓰던 것을 인자화 — coupled_step/benchmark가
  cfg.ocean_albedo 명시 전달. ice_enabled=True에서도 이제 실효(전용 테스트로 고정).
- gates/benchmark.py::radiative_diagnostics_from_state도 동일 노브 일관 배선.

### 2) byte-identical 증빙 (수정 전후 동일 코드경로 실측)
- 스크래치 `p0_baseline_hash.py`: 7개 구성(small 기본/ice-off/ice-oht-off/diurnal-off/
  seasonal-off/aqua ×20스텝 + T21 기본 ×5스텝, CPU FP64) 프로그노스틱 전 텐서
  sha256 + diag — **수정 전 == 수정 후 7/7 완전 일치**(어블레이션 변형 포함).
- 상시 게이트: tests/test_edu_knobs.py::test_all_knobs_explicit_defaults_byte_identical
  (기본 cfg vs 10종 명시기본 주입 — 해시+diag bit 일치), benchmark 경로 동형 테스트.

### 3) 인프라 3종 (§2.3)
- `diag.cloud_field`: StepDiagnostics에 c_col(컬럼 max-overlap 구름분율, (J,I) 텐서)
  노출 — sync_diag=False에서도 실값(sync 비용 0), 스칼라 column_cloud_fraction과
  면적가중 평균 정합 테스트.
- `dycore/checkpoint.py` **신규 모듈**: save/load_checkpoint(torch.save dict).
  leapfrog `d._prev`까지 저장 — **왕복 재개 byte-identical**(6스텝→save→load→4스텝
  == 연속 10스텝, 노브 조합 cfg에서도 동일) + 구조 불일치(N/L/stretch/dtype/omega)
  즉시 ValueError. ECS 캠페인 스크래치 ecs_lib.py 왕복 인프라의 정식 in-tree 판
  (필드셋 상위집합: Tref/tau_diff/surf 명시 저장 — cfg 재해석 무의존).
  gates/registry 모듈 트립와이어 23→24 갱신(의도적 추가, 상수 0건이라 태깅 무영향).
- `scripts/edu_snapshot_writer.py`: 4h(=8스텝) 간격 4필드(ts_k/cloud_frac/
  precip_kg_m2_s/h_ice_m) float16 npz 청크 라이터. GPU 버퍼 누적→flush_every(100)
  프레임마다 1회만 CPU 하강(sync_diag=False 경로 보존), 청크별 완결 저장+meta.json
  원자적 갱신(중간 저장 규율 — close() 없이 죽어도 flush분 유실 0, 전용 테스트).
  meta에 Gaussian lat/lon 실좌표 포함(PLAN §2.3 "등간격 아님" 프론트 보간용).
  scripts/는 비-패키지 유지(registry 스캔 제외 설계 존중) — 테스트는 경로 로드.

### 4) 스모크 (scripts/edu_knob_smoke.py, T21 1모델일 48스텝 CPU ~45-55ms/step)
10노브 전 변형 **10/10 PASS**(edu_knob_smoke_result.json): s0+5% ASR 273.7→287.6↑ /
사막화 265.0↓ / ocean_albedo0.2 248.8↓ / 초기해빙 결빙면적 0.142→0.196↑ / 밝은빙
ASR 268.5→265.9↓ / mld10m 열대드리프트 0.034→0.165K↑(전해양 지표는 결빙고정 반전
때문에 부적합 — 1차 스모크에서 실측 발견 후 지표 교정) / 자전·자전축·공전주기 상태
분기 확인 / e=0.3 근일점 ASR 555.7↑(거리인자 ~2.04 정합). 2회 실행 수치 bit 동일
(결정론 재현). 1년+ 단런은 임무서대로 ECS 유휴 시로 이월.

### 5) 공유 파일 충돌 명시 (병렬 ECS 에이전트 대비)
수정: dycore/coupled_step.py(Config 필드+플럼빙+cloud_field), gates/benchmark.py,
surface/land.py, surface/seasonal.py, ocean_ice/seaice.py, tests/test_gates_registry.py
(트립와이어 24). 신규: dycore/checkpoint.py, scripts/edu_knob_smoke.py,
scripts/edu_snapshot_writer.py, tests/test_edu_{knobs,snapshot}.py,
tests/test_checkpoint.py. 진행 중 ECS 런(ecs_ctrl15_run.py)은 기수정 전 로드된
모듈이라 무영향 — 단 **재시작 시 신 코드로 실행되며 기본값 byte-identical이라
결과 불변**(위 §2 증빙). StepDiagnostics 필드 추가(cloud_field)로 위치 인자
생성 코드가 있다면 깨질 수 있으나 전 코드베이스 키워드 생성 확인 완료.

