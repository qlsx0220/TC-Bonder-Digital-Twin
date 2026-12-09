# TC Bonder 기말과제 - Iteration 5 설계 검증 보고서

- 작성일: 2026-12-06
- 대상 모델: `CAD/Iteration_2/TC_Bonder_Improved_Assembly.step`
- 검증 목적: 중간고사 설계 대비 기말 개선 형상과 통합 시뮬레이션의 계산·형상 일관성 점검

## 1. 종합 결과

| 검증 항목 | 결과 | 해석 범위 |
|---|---:|---|
| STEP 솔리드 | 55개 | CAD 형상 검증 |
| 무효 솔리드 | 0개 | STEP 재가져오기 검사 |
| 외접 치수 | 500 × 530 × 620 mm | CAD 형상 |
| 본딩 중심선 편차 | 115 → 0 mm | CAD 중심 좌표 |
| 냉각수 ON/OFF 로드셀 주변 온도차 | 56.33 °C | 5노드 집중정수 모델, 1,800 s |
| 정상 자동 사이클 | COMPLETE | 통합 소프트웨어 모델 |
| 안전 고장 시나리오 | 6/6 FAULT | 소프트웨어 인터록 |
| 회귀 테스트 | 통합 7/7, 열모델 3/3 | 자동 단위 시험 |

**핵심 주의:** 위 결과는 CAD 형상 검사와 가정 기반 소프트웨어 시뮬레이션 결과다. 실물 장비의 성능 측정, 3D FEM/CFD 인증 또는 안전 인증 결과가 아니다.

## 2. CAD 형상 및 본딩 중심선 검증

- Iteration 2 STEP 재가져오기: 55개 솔리드, 무효 솔리드 0개
- 외접 치수: 500 × 530 × 620 mm
- 기존 개념의 Z축/상부 본딩 중심선 Y=-90 mm, 하부 몰드 중심선 Y=25 mm → 편차 115 mm
- Iteration 2에서 상부 중심선 Y=25 mm, 하부 중심선 Y=25 mm → 편차 0 mm
- 따라서 개념 CAD 좌표상 115 mm의 본딩축 편차를 제거했다. 이는 조립 정밀도나 실제 본딩 정확도를 보증하는 측정값은 아니다.

![CAD iteration 2](../../CAD/Iteration_2/TC_Bonder_Iteration2_Preview.png)

## 3. 프레임 단면 선택 검토

중간고사 설계 해석 보고서의 2D Euler–Bernoulli 보 프레임 모델은 50 N 중앙 하중에서 아래 결과를 제시했다.

| 각관 단면 (mm) | 단면적 (mm²) | 단면2차모멘트 (mm⁴) | 중앙 처짐 (μm) |
|---|---:|---:|---:|
| 40×40×3 | 444 | 101972 | 5.52 |
| 50×50×3 | 564 | 208492 | 2.82 |
| 60×60×4 | 896 | 470699 | 1.31 |
| 70×70×4 | 1056 | 769472 | 0.85 |

40×40×3 mm 대비 70×70×4 mm의 단면2차모멘트는 약 7.55배, 단면적은 약 2.38배다. 중간고사 2D 해석 표에서 처짐은 5.52 μm에서 0.85 μm로 약 84.6% 감소했다.

![Frame section deflection comparison](frame_section_deflection_comparison.png)

**범위 구분:** 70×70×4 mm는 중간고사 해석에서 선택한 단면이며 기존 개념 CAD에도 이미 반영되어 있었다. 기말 CAD에서는 이 단면을 유지하면서 상부 네 모서리에 8 mm 개념 보강판 8개를 추가했다. 보강판 자체의 변위 감소량은 새 3D FEM으로 계산하지 않았으므로 별도 수치 효과로 주장하지 않는다.

## 4. 본딩축 정렬 및 열관리 구조

![Bond-axis alignment comparison](bond_axis_alignment_comparison.png)

Iteration 2 CAD의 상부 본딩 헤드 구성요소와 하부 XYθ 스테이지의 중심 Y좌표가 모두 25 mm다. 적층 형상은 상부 몰드 → 상부 플래튼 → 히터 블록 → MACOR 8 mm 단열층 → 알루미늄 냉각 블록(100×90×20 mm) → 로드셀로 구성한다. 냉각 블록 내부 U자 유로는 직경 6 mm의 개념 형상이며 유량/압력/누수는 검증하지 않았다.

![Bonding head stack](bonding_head_vertical_stack.png)

## 5. 열관리 모델 비교

목표 히터 온도 350°C, 모델 시간 1,800 s, 주변 온도 25°C의 5노드 집중정수 모델에서 냉각수 ON/OFF를 비교했다. 비교시험은 펌프 OFF에 따른 열변화를 관찰하기 위해 소프트웨어 인터록을 끈 조건이며, 통합 안전시험에서는 인터록을 켜고 펌프 정지 시 과온 차단을 확인했다. 비교시험은 펌프 OFF에 따른 열변화를 관찰하기 위해 소프트웨어 인터록을 끈 조건이며, 통합 안전시험에서는 인터록을 켜고 펌프 정지 시 과온 차단을 확인했다. 비교시험은 펌프 OFF에 따른 열변화를 관찰하기 위해 소프트웨어 인터록을 끈 조건이며, 통합 안전시험에서는 인터록을 켜고 펌프 정지 시 과온 차단을 확인했다.

| 열 노드 | 냉각수 ON (°C) | 펌프 OFF (°C) | OFF−ON (°C) |
|---|---:|---:|---:|
| Heater | 349.35 | 356.27 | 6.92 |
| MACOR hot | 344.07 | 352.03 | 7.96 |
| MACOR cold | 40.54 | 113.95 | 73.41 |
| Cooling block | 35.64 | 110.24 | 74.60 |
| Load-cell region | 33.41 | 89.74 | 56.33 |

냉각수 ON에서 로드셀 주변 온도는 펌프 OFF보다 56.33°C 낮게 계산되었다. 이는 해당 모델 파라미터 하에서 냉각수의 영향이 나타난 시나리오 결과이며, 실제 장비 온도 예측값으로 간주하지 않는다.

![Thermal coolant comparison](thermal_coolant_on_off_comparison.png)

## 6. 통합 자동 공정 검증

기본 레시피는 350°C, 25 N, 5 s, 냉각수 ON, 인터록 ON이다. 정상 사이클은 COMPLETE에 도달했고 모델 시간은 3016.3 s, 유지 조건이 충족되어 계측된 유지시간은 5.1 s였다. 최대 히터 온도는 348.05°C, 최대 냉각 블록 온도는 35.56°C, 최대 로드셀 주변 온도는 33.29°C, 최대 하중은 25.00 N이다. 완료 전 히터 온도는 80°C 이하로 냉각되었다.

![Integrated temperature response](../../Simulation/Integrated_Validation/integrated_normal_cycle_temperature.png)

### 안전 인터록 시나리오

| 고장 주입 | 최종 상태 | 히터 출력 |
|---|---|---:|
| 도어 열림 | FAULT | 0.0 W |
| 비상정지 | FAULT | 0.0 W |
| ALIGN 중 진공 손실 | FAULT | 0.0 W |
| BOND 중 냉각수 유량 손실 | FAULT | 0.0 W |
| BOND 중 과하중 | FAULT | 0.0 W |
| 펌프 OFF 및 냉각 블록 과온 | FAULT | 0.0 W |

자동 검증에서는 통합 공정 단위 테스트 7/7, 열관리 모델 회귀 테스트 3/3이 통과했다. CAD STEP 검증도 정상 종료했다.

## 7. 한계 및 후속 필요 작업

1. 최종 gusset CAD 형상에 대한 신규 3D 구조 FEM은 수행하지 않았다.
2. 100×90×20 mm 냉각 블록 유로는 형상 개념이며 CFD, 압력강하, 누수, 실제 냉각유량 실험은 수행하지 않았다.
3. 열용량, 열접촉, 열손실, 냉각 효과 및 액추에이터 응답은 가정 기반이다. 실제 센서 계측으로 보정되지 않았다.
4. 도어 패널/힌지/인터록은 개념 구조다. 안전 인증된 물리 인터록 회로가 아니다.
5. Fusion 360에서 전체 이동 구간의 Z축 간섭, 상·하부 몰드 접촉, 카메라 시야, 체결/공차 검토를 추가해야 한다.
6. GUI와 시뮬레이터는 실제 모터·히터·펌프·카메라·로드셀을 구동하지 않는다.

## 8. 재현 방법 및 파일

- CAD 검증: `CAD/Iteration_2/verify_iteration2.py`
- 통합 공정 검증: `Simulation/test_integrated_process.py`
- 통합 검증 결과 생성: `Simulation/run_integrated_validation.py`
- 열모델 회귀 시험: `Simulation/Thermal_Management/test_thermal_model.py`
- 통합 결과 요약: `Simulation/Integrated_Validation/integrated_validation_summary.json`
- 열 결과 요약: `Simulation/Thermal_Management/results/thermal_test_summary.json`

## 9. 사용 자료

- 사용자 제공 중간고사 발표자료: `교육용 TC 본더의 설계 및 제어 시스템 개발`
- 사용자 제공 중간고사 설계 해석 보고서: `교육용 TC 본더 설계 해석 및 검토 보고서`
- 기말 개선 CAD 및 Python 모델: 본 프로젝트 폴더의 Iteration 1–4 산출물
