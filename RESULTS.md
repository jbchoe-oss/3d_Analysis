# 모델 편집과 결과표 사용법

## 입력과 해석

1. Modeling → Draft에서 XZ 평면과 고정 Y 좌표 또는 XY·ZY 수직면과 고정 좌표를 고른다. 기존 절점으로 스냅하려면 해당 절점 가까이에서 시작하거나 끝낸다. 빈 곳은 Snap 간격에 맞춰진다.
2. Draw member로 시작점부터 끝점까지 드래그한다. Box select로 절점을 둘러싼 뒤 ΔX·ΔY·ΔZ와 Move 또는 Copy geometry를 사용한다. 복사는 양 끝이 선택된 부재와 RC 단면 할당만 복제한다. 하중과 지점은 별도 지정한다. Undo는 편집기 안의 직전 형상 변경을 되돌린다. Apply는 형상 검사 후 적용한다.
3. Analysis → Show loads에서 하중조건별 힘의 방향과 크기를 확인한다. 집중력과 등분포력은 화살표, 절점모멘트는 문자로 표시한다. 화살표 길이는 가독성을 위해 정규화한다. 하중조건은 화살표 선택 상자에서, 해석 결과는 조합 선택 상자에서 바꾼다.
4. F5로 해석하고 Postprocessing에서 Diagrams, Forces, Reactions 등을 선택한다. Diagrams는 모델 위에 선택한 국부 성분의 부재별 표본 절댓값 최대 위치와 부호 있는 값을 표시한다. 주황색은 선택 부재다.

## Result tables

오른쪽 Result tables에서 표를 선택한다. All load combinations는 조합들을 함께 표시한다. 헤더로 정렬하고 필터로 검색한다. Expand table로 중앙 영역까지 확장하고 Restore view로 복귀한다. 행을 더블클릭하면 해당 조합 및 그래프 또는 위치로 이동한다. CSV에는 표시 중인 행만 저장되며 화면의 반올림 전 정밀도를 사용한다.

| 결과표 | 항목과 해석 방법 |
|---|---|
| Node Displacements | 전역 X, Y, Z 병진변위와 합성변위(mm), 회전(rad). 자동 생성 기초 절점은 mesh: 접두어로 구분 |
| Support Reactions | 지점과 지반 스프링의 전역 FX, FY, FZ(kN), MX, MY, MZ(kN·m), 위치(m). 고정과 스프링이 공존하는 절점은 총반력 |
| Beam End Forces | i·j 양단의 국부 단부력. 내부 절단면력과 양단 절점력의 부호는 다를 수 있음 |
| Beam Section Forces | 선택 부재 시작점부터 거리별 축력, 전단력 2성분, 비틀림, 휨모멘트 2성분. 숫자를 더블클릭하면 해당 성분의 구간 그래프에 위치선 표시 |
| Plate centers | 요소 중심 국부 휨·비틀림(kN·m/m) 및 횡전단(kN/m). 요소마다 국부축 확인 필요 |
| Base Pressure · global Y | 독립 수직 Winkler 스프링의 수직반력, 절점 평균 및 경계 최대 압력(kPa), 침하량(mm), 들림 여부 |
| Beam envelope | 모든 조합과 표본 위치에서 부재별 각 성분의 최솟값·최댓값과 지배 조합 및 거리 |
| Soil Bearing Capacity | 최대 접지압 발생점, 최대·최소·접촉 평균 압력, 허용값, D/C, 접촉·들림 및 수직반력 |
| Shear & Moment Min/Max | 각 조합의 부재별 Fy, Fz, My, Mz 표본 최솟값·최댓값과 거리. 연속함수의 정확한 극값과 차이가 날 수 있음 |

## 지내력 검토의 범위

사용자가 limits의 조합별 bearing_kPa에 지반조사보고서의 허용압을 입력한다. 최대 접지압을 허용압으로 나눈 비가 1을 넘으면 NG다. 허용값이 없거나 접촉면적이 0이면 NOT_CHECKED다. 극한지지력을 지반 물성으로부터 산정하지 않는다. 자중은 자동 포함되지 않는다. 순압력·총압력 및 사용하중 조합을 일치시켜야 한다.

## 공개 자료 대조 범위

Bentley Systems의 공개 OpenSTAAD 자료로 결과 성분과 순서를 대조했다.

- [OpenSTAADPy Output](https://github.com/BentleySystems/openstaadpy/blob/67a160c/openstaadpy/os_analytical/osoutput.py) — GetNodeDisplacements, GetSupportReactions, GetMemberEndForces, GetIntermediateMemberForcesAtDistance, GetBasePressures
- [Bentley STAAD Results](https://github.com/BentleySystems/openstaad-mcp/blob/faf8199/src/openstaad_mcp/staad_skills/staad-results/SKILL.md) — 기본 단위와 표시 단위, 전역 반력, 국부 부재력 및 극값

해석 엔진은 PyNite이며 표의 축과 부호는 PyNite 기준이다. Bentley 문서는 X·Y·Z 방향 기초압 조회를 설명한다. 이 모델은 수직 Y 접지압만 산정한다. D/C 표는 자체 검토 기능이다. 동일 입력의 STAAD.Pro 실행 결과와 교차 검증하지 않았다. 대조 시 좌표계, 부재 시작·끝, 단면 방향, 판 이론, 메시, 지점, 단위, 하중조합을 맞춘다.

검증은 가상환경에서 python check_post.py로 수행한다. GUI 해석, 표 9개, 반력 평형, CSV, 그림 전환, 부재 그리기와 복사 후 재해석을 확인한다.
