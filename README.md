# Battery Pack Planner · 배터리 팩 용량·구성 설계

<!-- generated-demo-preview -->
![실행 결과 미리보기](docs/preview.svg)

**실행 결과:** [예제 보고서](examples/demo/report.html) · **실행/EXE 빌드:** [BUILDING.md](BUILDING.md)

보고서는 저장소를 내려받은 뒤 브라우저로 열면 됩니다. 그림은 포함된 합성 데이터 또는 설계 예제의 실제 계산 결과입니다.
<!-- end-generated-demo-preview -->

부하전력과 운전시간을 입력해 배터리 직병렬 구성 후보를 계산하고, **전압 범위·사용 가능 에너지·셀 전류**를 함께 검사하는 독립 실행형 포트폴리오입니다.

## 빠른 실행

Python 3.10 이상, 외부 패키지 없음. 아래 명령은 이 프로젝트 폴더에서 실행합니다.

```bash
python app.py --demo --output output
python app.py --config data/demo_config.json --load-w 40 --hours 24 --output custom-output
python app.py --series 4 --parallel 1 --hours 30 --output undersized-output
python -m unittest discover -s tests -v
```

생성된 `output/report.html`을 브라우저에서 열면 계산 카드·조건 검사표·병렬 수 비교 그래프가 표시됩니다. 계산 결과 `result.json`, 후보 목록 `comparison.csv`도 생성됩니다. 인터넷 연결은 필요하지 않습니다. 명시한 부족 사양은 결과에서 FAIL로 표시하고 보고서는 정상적으로 생성합니다. 형식이 잘못된 입력은 오류 종료합니다.

## 구현 범위와 설계 판단

- 명시적인 S/P를 지정하거나 자동 선정할 수 있습니다.
- 자동 S 선정은 셀 최저·최고전압 전체 범위가 시스템 입력창 안에 들어오는 정수 후보 중 목표 정격전압에 가장 가까운 값을 택합니다.
- 필요한 P는 에너지 기준과 연속전류 기준 중 큰 값을 선택합니다.
- 서로 다른 입력을 공정하게 비교하도록 모든 가정과 단위를 보고서에 남깁니다.
- 직접 구현한 부분은 제약 검사·정수 직병렬 선정·후보 비교·입력 검증·HTML/SVG 보고서입니다. 외부 계산 엔진을 사용하지 않습니다.

## 계산식

`E_nominal = S × P × V_cell × Ah_cell`

`E_usable_output = E_nominal × usable_dod × output_efficiency`

`runtime_h = E_usable_output / load_w`

`required_output_Wh = load_w × target_hours × design_margin`

`I_pack_worst = load_w / (S × cell_min_v × output_efficiency)`

`P_required = max(ceil(required_output_Wh / one_string_usable_Wh), ceil(I_pack_worst / cell_max_discharge_a))`

부하전력은 출력 측 전력입니다. `output_efficiency`는 배터리에서 부하까지의 **방전 출력 경로 효율**이며 충방전 왕복효율이 아닙니다. `design_margin`은 요구 에너지를 늘리는 1 이상 배수입니다.

## 입력과 기준 예제

`data/demo_config.json`의 필드를 수정할 수 있습니다. `series`, `parallel`의 `null`은 자동 선정입니다. 전압·전류·용량·부하·시간은 양수, DoD와 효율은 0 초과 1 이하이어야 합니다.

예제 셀 입력 3.2 V / 30 Ah, 4S1P는 12.8 V / 30 Ah / 384 Wh입니다. DoD 0.8, 출력 효율 0.95, 20 W 부하이면 `384 × 0.8 × 0.95 / 20 = 14.592 h`가 됩니다. 30 h를 요구하면 에너지 기준으로 3P가 선택됩니다.

셀 전압 범위 2.5–3.65 V 및 연속전류 10 A 등은 **계산 예제용 입력값**이며 특정 제조사의 검증된 사양이 아닙니다. 실제 셀 데이터시트를 근거로 바꿔야 합니다.

## 검증과 한계

단위시험은 기준 계산, 병렬 수 올림, 전류 우선 조건, 부족 사양 표시, 전압창 불일치, 잘못된 입력과 설계 여유를 확인합니다. 테스트는 `tests/test_app.py`에 있습니다.

이 모델은 정격 에너지에 근거한 일정 전력 계산입니다. 온도·열화·방전 곡선·펄스부하·전압강하·셀 편차·기동전류·충전기 호환성을 모사하지 않습니다. DoD 범위를 실제 차단 전압으로 환산하지 않으며, 전체 셀 전압창 검사는 보수적 독립 조건입니다. 결과는 계산 검토 자료이며 실제 팩의 운전시간이나 안전성 검증 결과가 아닙니다.

## 파일

- `app.py`: 계산·CLI·보고서 생성
- `reporting.py`: 독립 HTML/SVG 렌더링
- `data/demo_config.json`: 재현 가능한 공개 예제
- `tests/test_app.py`: 계산 및 입력 검증

라이선스와 작성자 표기는 공개할 저장소 소유자가 결정할 수 있도록 별도 지정하지 않았습니다.

## 자동 검증과 Windows 실행 파일

`main`에 push하면 [Linux 시험·데모](https://github.com/muralkong/battery-pack-planner/actions/workflows/test.yml)와 [Windows EXE 빌드](https://github.com/muralkong/battery-pack-planner/actions/workflows/windows-exe.yml)가 실행됩니다. Windows 워크플로는 단위시험 → EXE 빌드 → EXE 명령줄 데모 실행을 거칩니다. 실제 성공 여부는 해당 Actions 실행 결과에서 확인합니다.

성공한 Windows 실행의 **Artifacts**에서 `battery-pack-planner-windows` ZIP을 내려받아 전체를 압축 해제하고 `dist/run_demo_windows.bat`을 실행합니다. 결과물 보관 기간은 14일이며, 소스 실행과 직접 재빌드 방법은 [BUILDING.md](BUILDING.md)에 있습니다.
