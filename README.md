# 3D_Analysis · 골조와 매트기초 통합해석

[모델 편집 및 결과표 사용법](RESULTS.md) · 지내력, 지점반력, 절점변위, 부재력과 조합별 극값
**[GUI 검증 예제 5개](references/README.md)** · Windows에서는 Python 3.12 설치 후 Start_GUI.bat 실행 → REFERENCE TESTS → Load & run test.

Python 3.12와 PyNiteFEA 3.4.0으로 검증한 명령행 프로그램이다. 기둥 하단과 기초판이 절점을 공유하며, 조합마다 새 모델에서 압축전용 Winkler 스프링의 접촉 상태를 반복 계산한다.

[형상, 하중, 구속, 부재력도 및 P–M 사용 안내](MODELING.md) · [평면 골조 예제](portal.json) · [원형 기둥과 기초 예제](round.json)

## 실행

저장소 폴더에서 다음 명령을 실행한다. 최초 설치에는 인터넷이 필요하다.

**Windows PowerShell**

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe analyze.py
.\.venv\Scripts\python.exe plot.py
~~~

**Linux / macOS**

~~~sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python analyze.py
.venv/bin/python plot.py
~~~

기본 예제는 example.json이다. 다른 모델은 예제를 복사해 편집하고 가상환경의 Python으로 아래처럼 실행한다. 같은 출력 경로는 성공 시 덮어쓴다. 실패하면 이전 결과가 남을 수 있으므로 종료 코드 0을 확인한다.

~~~sh
python analyze.py my_model.json -o results/my_report.json
python plot.py results/my_report.json
python -m unittest -v
~~~

## 입력 규약

단위는 kN, m, rad이며 Y축이 위쪽이다. 지표면은 Y=0이다.

| 항목 | 입력 |
|---|---|
| mat | 원점에서 +X, +Z 방향으로 놓은 기초 경계 상자의 두 변 X, Z와 두께 thickness, 목표 요소 간격 mesh, 균일 지반반력계수 ks(kN/m³), 탄성계수 E(kPa), 포아송비 nu |
| frame | 골조 공통 E, nu, 단면적 A(m²), 두 단면2차모멘트 Iy, Iz 및 비틀림상수 J(m⁴). PyNite 기본 국부축 사용 |
| nodes | 절점명별 [X,Y,Z]. Y=0이면 기초 요소망에 해당 위치를 삽입해 강접한다. 교차부는 명시적으로 절점을 공유하도록 분할한다 |
| members | 부재명별 [시작 절점명, 끝 절점명] |
| loads | 하중조건별 [절점명, 전역 방향, 값]의 목록. FX, FY, FZ, MX, MY, MZ 지원. 하향력은 음의 FY |
| combinations | 조합명별 하중조건과 계수. 각 조합은 순하향력이 필요하다 |

**자중은 자동으로 포함하지 않는다.** 예제는 기둥 4개와 보 4개에 수직하중 합계 100 kN, 높이 3 m에서 횡하중 합계 0 또는 ±40 kN을 적용한다. 수평 강체운동 방지를 위해 기초 중심의 DX·DZ, Z=0 변 중앙의 DX를 구속한다. 이 구속은 실제 마찰·활동 저항을 모사하지 않으며 수평반력과 국부 응력에 영향을 준다.

## 결과 읽기

- results/report.json의 각 조합에서 summary는 수직반력 합계, 접촉면적 및 비율, 들림 절점 수와 면적, 최소·최대 접지압, 최대 침하량을 제공한다. residual은 원점 기준 힘과 모멘트의 평형 잔차(X,Y,Z 순)다.
- springs는 분담면적, 침하량(mm, 아래가 양), 반력 [FX,FY,FZ], 접지압과 들림 여부를 담는다. 절점 강성은 ks × 분담면적이다. 침하량 절댓값 1e-10 m 이내의 경계점은 접촉·들림 면적에서 모두 제외한다. 면적은 각 사각형을 중심점과 네 변을 잇는 삼각형 4개로 나눠 추정한다. 중심 변위는 네 꼭짓점의 평균이며 삼각형 내부는 선형 보간한다. 기존 절점 분담면적 합계도 lumped_contact_m2와 lumped_uplift_m2에 보존한다.
- nodes는 입력 절점의 [DX,DY,DZ,RX,RY,RZ]이며 변위 단위는 m다. members는 부재별 하위 구간 양단 국부력으로 각 끝의 [Fx,Fy,Fz,Mx,My,Mz] 순서다.
- plates는 Quad 중앙 국부 모멘트 [Mx,My,Mxy] (kN·m/m), 전단력 [Qx,Qy] (kN/m), 절점 순서를 담는다.
- results/report.png는 전체 조합에 같은 색상 범위를 사용한다. 흰색 ×는 들린 절점이다.

## 기초 검토

선택 입력인 limits에 사용하중 조합명별 허용값을 지정한다. **example.json의 값은 판정 동작을 보여 주기 위한 가상 값이다.** 지반조사보고서에 맞춰 순압력과 총압력 기준, 장기·단기 하중을 구분하고 필요한 자중을 포함해 입력한다. 프로그램은 하중조합의 용도나 허용값의 타당성을 판별하지 않는다.

| 키 | 비교값 |
|---|---|
| bearing_kPa | 전체 지반 절점의 최대 접지압(kPa) |
| settlement_mm | 기초판 전체 최대 하향 침하량(mm) |
| differential_mm | 기초에 연결된 입력 절점의 모든 쌍 중 최대 높이 변화 차이(mm) |
| slope | 각 쌍의 높이 변화 차이를 수평거리로 나눈 비의 최댓값. 1/500은 0.002로 입력 |

foundation.base_mm에 기초 연결점별 침하량을, pairs에 각 쌍의 거리와 부등침하 및 기울기를 기록한다. 들린 점의 변위는 음수이며 기울기는 강체 회전을 포함한다. checks에서 실측 대신 해석값(value)을 허용값(limit)으로 나눈 비율(ratio)이 1 이하이면 OK, 초과하면 NG다. 허용값 생략 또는 비교할 쌍이 없으면 NOT_CHECKED로 둔다. NG는 해석 실패와 구분하며 프로그램은 정상 종료한다.

기본 예제의 풍하중 조합에서 최대 접지압은 19.979 kPa로 예시 허용값 18 kPa를 초과한다. 접촉률은 기존 절점 합산 56.25%에서 경계 보간 62.22%로 변경됐다. 반력과 해석 모델은 동일하다. summary.mean_contact_kPa는 수직반력 합계를 보간한 접촉면적으로 나눈 값이다.

## 검증 및 남은 작업

가상환경에서 python benchmark.py로 강체기초 이론해와 비교할 수 있다. 4 m 정사각형 기초 중앙 기둥에 수직력 100 kN과 모멘트 120 kN·m를 가했다. 강체에 근접하도록 기초 탄성계수를 3×10¹⁰ kPa로 높인 별도 시험이다. 편심 1.2 m에서 삼각형 접지압 분포의 폭은 3 × (2 − 1.2) = 2.4 m이고 최대 압력은 수직력의 두 배를 접촉면적으로 나눈 값이다.

| 요소 간격 | 접촉면적(m²) | 최대 접지압(kPa) |
|---|---:|---:|
| 1 m | 10.400 | 18.572 |
| 0.5 m | 10.000 | 20.000 |
| 0.25 m | 9.657 | 20.659 |
| 강체 이론해 | 9.600 | 20.833 |

최소 간격에서 두 값 모두 상대오차 1% 이내다. 이 결과는 해당 강체 근사 시험에 한정된다. 실제 유연한 기초에서는 별도의 요소망 수렴성 검토가 필요하다.

[1차 개발 계획](PHASE_1.md) 중 기초 검토 단계까지 진행했다. 수평 지지조건 입력 및 부재력 시각화는 아래 확장 기능을 참조한다. KDS 설계 및 실무 설계용 정확도 검증은 완료되지 않았다.

## 데스크톱 GUI

Python 3.12 가상환경을 만든 뒤 아래 명령으로 설치하고 실행한다. CLI 전용 설치에는 Qt가 필요 없다.

| 환경 | 설치 | 실행 |
|---|---|---|
| Windows PowerShell | `.\.venv\Scripts\python.exe -m pip install -r requirements-gui.txt` | `.\.venv\Scripts\python.exe gui.py` |
| Linux / macOS | `.venv/bin/python -m pip install -r requirements-gui.txt` | `.venv/bin/python gui.py` |

1. 기본 예제 또는 **Open**으로 읽은 모델에서 왼쪽 목록을 선택한다. mat은 기초와 기본 지반, frame은 공통 재료와 단면, loads는 하중이다. 셀을 두 번 클릭해 JSON 값으로 편집한다. 이름은 왼쪽 칸에 따옴표 없이 쓴다.
2. **Preview**로 형상을 갱신한다. 3D 화면에서 왼쪽 드래그는 회전, 가운데는 이동, 오른쪽은 확대·축소다. 절점이나 부재를 클릭하면 대응하는 입력 행이 선택된다. **Save model**로 모델을 저장한다.
3. **Run analysis**로 별도 프로세스에서 해석한다. 조합을 선택하고 Deformed(변형 배율 조정), Pressure(접지압), Settlement(침하)를 확인한다. 변형도는 변위가 적용된 절점을 직선으로 연결한다. 흰색 ×는 들림을 뜻한다.
4. **Export results**로 전체 조합의 JSON을 저장한다. 입력을 바꾸면 결과가 초기화되므로 먼저 내보낸다. GUI 검증은 같은 가상환경에서 `python gui_check.py`로 실행한다.

### 영역별 지반반력계수

선택 입력 zones에 직사각형 영역을 추가한다. 예를 들어 기초의 오른쪽 절반은 이름 east, 값 [2,4,0,4,60000]으로 입력한다. 순서는 [최소 X, 최대 X, 최소 Z, 최대 Z, ks]이며 단위는 m와 kN/m³이다. 영역은 기초 내부에서 경계만 공유할 수 있다. 주황색은 별도 영역, 기본 영역은 하늘색이다.

영역 경계에 요소망을 분할하고 각 요소 면적의 1/4과 해당 ks의 곱을 절점별로 합산한다. 경계에서 pressure_kPa 및 지도는 절점 분담면적 평균값을 표시한다. 지내력 검토와 요약 최댓값은 영역별 압력 중 큰 값인 peak_kPa를 사용하므로 지도 최댓값과 다를 수 있다.

## 작업 화면

상단 리본의 **Modeling**에서 형상과 단면을 입력하고 **Analysis**에서 하중조합, 지반 영역, 허용값을 편집한다. 왼쪽 Project explorer에서 항목을 선택하면 오른쪽 Properties 표 또는 중앙 결과 화면이 바뀐다. 표 편집 후 Preview로 형상을 확인한다.

- Ctrl+O로 모델 열기, Ctrl+S로 모델 저장, F5로 전체 조합 해석을 실행한다.
- 일반 해석 후 **Postprocessing**이 열린다. 하단 결과표에서 조합을 클릭하면 그래프가 바뀐다. Soil Ry는 지반 반력 합계, Max S는 최대 침하량, Bearing은 지내력 판정이다.
- **Reference tests** 탭에서는 예제를 선택한 뒤 Load & run test를 누른다. 일반 조합표 대신 기준값 비교표가 표시된다.
- 개발자는 python check_workspace.py로 작업 트리, F5 해석, 조합 선택과 결과 초기화를 확인할 수 있다.

### 축과 하중 방향 확인하기

1. Windows에서 Start_GUI.bat을 실행하고 axes_demo.json을 연다.
2. Analysis → Show loads에서 Demo를 선택한다. C1의 하향 집중하중 8 kN, C2의 +X 수평력 5 kN, C3의 +Z 모멘트 8 kN·m, B3의 하향 등분포하중 8 kN/m를 확인한다.
3. Local을 선택하고 All members를 켜면 B1 중앙의 국부 −y 하중과 BETA 30° 회전을 확인할 수 있다. 전역축은 +Y가 위쪽이며 부재 x는 시작점에서 끝점 방향이다. BETA는 부재 x축 주위의 추가 회전각(도)이다.
4. Joint ID는 골조 절점, Node ID는 기초 메시 절점, Plate ID는 판 번호를 표시한다. Plate xyz는 선택한 판, All plate axes는 모든 판의 국부축을 표시한다. 판의 x는 i→j, z는 (i→j) × (i→n) 방향이다.
5. F5로 해석한다. Service 조합의 연직 지반반력 합계는 100 + 8 + 8 × 2 = 124 kN이다. Beta 조합은 100 + 5 × cos(30°) ≈ 104.330 kN이다. 이 예제에는 허용값을 지정하지 않았다.

JSON에서 FX, FY, FZ와 MX, MY, MZ는 전역 방향이다. 부재 하중의 Fx, Fy, Fz와 Mx, My, Mz는 국부 방향이다. 새 하중조건은 combinations에 계수를 지정해야 해당 조합의 해석에 반영된다. 해석기는 PyNite이며 STAAD.Pro와의 수치 및 부호 일치 여부는 별도 검증이 필요하다.
