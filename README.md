# 3D_Analysis · 골조와 매트기초 통합해석

Python 3.12와 PyNiteFEA 3.4.0으로 검증한 명령행 프로그램이다. 기둥 하단과 기초판이 절점을 공유하며, 조합마다 새 모델에서 압축전용 Winkler 스프링의 접촉 상태를 반복 계산한다.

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
| mat | 원점에서 +X, +Z 방향으로 놓은 직사각형의 두 변 X, Z와 두께 thickness, 목표 요소 간격 mesh, 균일 지반반력계수 ks(kN/m³), 탄성계수 E(kPa), 포아송비 nu |
| frame | 골조 공통 E, nu, 단면적 A(m²), 두 단면2차모멘트 Iy, Iz 및 비틀림상수 J(m⁴). PyNite 기본 국부축 사용 |
| nodes | 절점명별 [X,Y,Z]. Y=0이면 기초 요소망에 해당 위치를 삽입해 강접한다. 교차부는 명시적으로 절점을 공유하도록 분할한다 |
| members | 부재명별 [시작 절점명, 끝 절점명] |
| loads | 하중조건별 [절점명, 전역 방향, 값]의 목록. FX, FY, FZ, MX, MY, MZ 지원. 하향력은 음의 FY |
| combinations | 조합명별 하중조건과 계수. 각 조합은 순하향력이 필요하다 |

**자중은 자동으로 포함하지 않는다.** 예제는 기둥 4개와 보 4개에 수직하중 합계 100 kN, 높이 3 m에서 횡하중 합계 0 또는 ±40 kN을 적용한다. 수평 강체운동 방지를 위해 기초 중심의 DX·DZ, Z=0 변 중앙의 DX를 구속한다. 이 구속은 실제 마찰·활동 저항을 모사하지 않으며 수평반력과 국부 응력에 영향을 준다.

## 결과 읽기

- results/report.json의 각 조합에서 summary는 수직반력 합계, 접촉면적 및 비율, 들림 절점 수와 면적, 최소·최대 접지압, 최대 침하량을 제공한다. residual은 원점 기준 힘과 모멘트의 평형 잔차(X,Y,Z 순)다.
- springs는 분담면적, 침하량(mm, 아래가 양), 반력 [FX,FY,FZ], 접지압과 들림 여부를 담는다. 절점 강성은 ks × 분담면적이다. 침하량 절댓값 1e-10 m 이내의 경계점은 접촉·들림 면적에서 모두 제외한다. 면적은 분담면적 합산 추정치로 요소 크기에 민감하다.
- nodes는 입력 절점의 [DX,DY,DZ,RX,RY,RZ]이며 변위 단위는 m다. members는 부재별 하위 구간 양단 국부력으로 각 끝의 [Fx,Fy,Fz,Mx,My,Mz] 순서다.
- plates는 Quad 중앙 국부 모멘트 [Mx,My,Mxy] (kN·m/m), 전단력 [Qx,Qy] (kN/m), 절점 순서를 담는다.
- results/report.png는 전체 조합에 같은 색상 범위를 사용한다. 흰색 ×는 들린 절점이다.

## 검증 및 남은 작업

4 m × 4 m 매트, 두께 0.6 m, 0.5 m 요소망에서 중력 시 접촉률 100%, 정·역풍 시 각 56.25%를 얻었다. 자동 테스트는 중력 축력, 지반반력, 정·역풍 대칭과 모멘트 평형, 단일 기둥 편심하중, 잘못된 지반계수와 순하향력 부재를 검사한다.

[1차 개발 계획](PHASE_1.md) 중 첫 통합해석 단계다. 선형 탄성 골조·판과 일방향 접촉에 한정한다. 다음 단계는 요소망 수렴성 및 독립 이론해 비교, 실제 수평 지지조건 입력, 접촉 경계 보간, 부등침하와 지내력 검토다. KDS 설계 및 실무 설계용 정확도 검증은 완료되지 않았다.
