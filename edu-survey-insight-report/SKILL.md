---
name: edu-survey-insight-report
description: "ERICA 학술정보관 학술정보교육 설문 데이터셋(옛 이름 'AI 분석 패키지', education_analysis_*.zip, manifest.json·question_answers.csv·qualitative.csv 포함 — 전체 교육 또는 담당자가 고른 교육만 담은 것)을 받아 특정 교육/교육군(예 월간 AI 한입 세션, 릴레이 특강, 첫걸음 가이드)의 정량·정성 통합분석을 하고, 공감맵·페르소나·Pain Point·HMW·개선 권고와 필터·차트·근거 조회가 있는 독립형 인터랙티브 HTML 보고서를 만든다. 교육 1건의 결과보고서(A4 인쇄·PDF, 3~4쪽)도 만든다. 교육 설문 결과 분석, 만족도·주관식 종합, 차기 교육 기획 근거, 교육 개선 보고서, 교육 결과보고서·결과보고 PDF를 요청받으면 데이터셋 이름을 말하지 않아도 이 스킬을 사용한다."
---

# 학술정보교육 정량·정성 통합분석 보고서

입력: **설문 데이터셋 ZIP + 대상 교육명(또는 교육군·교육ID) + 분석 목적**. 선택 교육 데이터셋이면 대상 교육명은 생략할 수 있다.
산출: 검증된 독립형 HTML 보고서 1개 + 채팅 요약(핵심 답변, 데이터 버전, 검증 결과).

이 스킬의 목적은 "전체 교육의 공통 요구와 대상 교육의 특화 요구를 근거로, 다음 교육에서 무엇을 유지·개선할지"에 답하는 것이다. 수치는 모두 스크립트로 계산하고 공식 집계표와 맞춰 보며, 해석은 사실과 분리해 쓴다. 이전 분석의 수치나 결론을 재사용하지 않는다 — 매번 새 패키지에서 다시 계산한다.

## 모드 — 먼저 고른다
| 요청 | 모드 | 산출 |
|---|---|---|
| “○○ 교육 **결과보고서**”, “결과보고용”, “A4/PDF로 보고”, 교육 1건(또는 한 교육의 회차 묶음) 보고 | **결과보고서 모드** → 아래 ‘결과보고서 모드’ 절차만 | A4 3~4쪽 HTML + PDF |
| 분석·개선안·차기 기획 근거·여러 교육 비교·심층 분석 | **심층 분석 모드** → 기존 절차 1~8 | 인터랙티브 HTML |
애매하면 결과보고서인지 심층 분석인지 한 번 묻는다. 둘 다 원하면 결과보고서를 먼저 만든다.

## 결과보고서 모드
규칙·쪽 구성·작성 원칙: `references/result_report.md`(반드시 먼저 읽는다). 예시: `examples/brief_content_example.json`, `examples/brief_meta_example.json`.
1. 패키지 점검 — `python3 $SKILL/scripts/inspect_package.py <zip> --work $W` (범위·데이터 특성 확인)
2. 대상 확정 — `python3 $SKILL/scripts/find_target.py --work $W --query "<교육명>"`로 교육ID를 찾는다. 회차·섹션을 묶을지 사용자에게 확인한다(묶으면 ID를 쉼표로).
3. 작성 자료 — `python3 $SKILL/scripts/build_brief.py --package <zip> --ids <ID> --facts $W/brief_facts.md` → `brief_facts.md`를 전부 읽는다. 같은 폴더에 `content_skeleton.json`이 생긴다.
4. 내용 작성 — 스켈레톤을 `$W/brief_content.json`으로 채운다: `summary`, `comment_summary`(서술형 주제 요약), `hmw`(근거와 개선 질문 2~3개), `insights`, `next_steps`. 사용자가 시간·장소·강사·사진 등을 알려 주면 `$W/brief_meta.json`에 넣는다(모르면 비움, 지어내지 않음).
5. 생성 — `python3 $SKILL/scripts/build_brief.py --package <zip> --ids <ID> [--meta $W/brief_meta.json] --content $W/brief_content.json --out $W/<교육명>_결과보고서.html --pdf $W/<교육명>_결과보고서.pdf` (크롬·엣지가 없으면 HTML만 만들고, 브라우저에서 ‘PDF로 저장’을 안내). 출력된 경고를 모두 처리한다.
6. 확인 — PDF를 이미지로 열어 쪽 넘김·잘림을 본다(`pdftoppm -r 60 -png`).
7. 전달 — PDF와 HTML을 보내고, 채팅에는 대상 교육(ID·응답 수), 데이터 버전, 핵심 결과 2~3줄, 확인이 필요한 점(소표본, 빈 행정 정보)만 쓴다.

## 데이터셋 범위 — 먼저 확인
데이터 허브는 두 가지로 내보낸다. `manifest.json`의 `export_scope`로 구분한다(1단계에서 자동 출력).

| 범위 | 내용 | 보고서 |
|---|---|---|
| `ALL` 전체 교육(값이 없는 예전 데이터셋 포함) | 활성 데이터의 모든 교육 | 기존과 같음 — **2장 전체 교육 정량 탐색** 포함, 대상을 전체·유사 주제 교육과 비교 |
| `SELECTED` 선택 교육 | 담당자가 고른 교육만(`selected_education_ids`) | **전체 교육 장 없음.** 2장은 주관식 탐색이 되고, 비교는 함께 고른 교육(비교 교육) 안에서만 |

선택 교육 데이터셋 규칙:
- 사용자가 대상 교육을 말하면 그 교육이 대상, 나머지 선택 교육이 **비교 교육**이다. 말하지 않으면 고른 교육 전체가 대상이다(비교 교육 없음).
- 전체 교육의 경향·평균·주제 비율을 이 데이터로 말하지 않는다. "전체 교육", "전체 공통" 대신 "선택 교육", "선택 교육 공통", "비교 교육"으로 쓴다.
- 공식 집계 재현의 기준은 `quantitative_summary.csv`의 `집계수준`=`선택교육` 행이다.
- 데이터셋에 없는 교육과도 비교해 달라는 요청이 오면, 그 교육은 분석할 수 없다고 알리고 데이터 허브에서 그 교육까지 골라 다시 내보내도록 안내한다.

## 준비
```bash
SKILL=<이 SKILL.md가 있는 폴더>; W=<작업 폴더, 예: ./work_<대상>>
pip install pandas numpy scipy playwright --break-system-packages  # 없을 때만. scipy는 선택
```
패키지 ZIP은 사용자 업로드 원본이므로 작업 폴더로 풀어서 쓴다(원본 수정 금지).

## 절차 (작업 목록으로 만들어 진행 상황을 보여준다)

**1. 패키지 점검** — `python3 $SKILL/scripts/inspect_package.py <zip> --work $W`
데이터셋 범위(전체/선택), SHA·필수 파일·데이터 특성(설문 누락, 연도 불일치, 메타 공란, 응답률 가능 범위, 분할 운영 단위, 개선 이력, 코딩 상태)과 교육군 목록을 출력한다. 패키지 안의 `analysis_rules.md`도 읽어 `references/analysis_rules.md`와 다른 규칙이 있으면 패키지 규칙을 따르고 사용자에게 알린다.

**2. 대상 확정** — `python3 $SKILL/scripts/find_target.py --work $W --query "<교육명>" [--year 2026] [--label "표시명"] --similar "AI,GPT,…" --purpose "<분석 목적>"`
- 여러 교육군이 걸리거나 연도가 섞이면 목록을 보여주고 범위를 확인한다(`--ids`로 직접 지정 가능).
- 선택 교육 데이터셋에서 대상을 말하지 않았으면 `--query`·`--ids` 없이 실행한다(고른 교육 전체가 대상). 대상을 말했으면 그 교육만 `--query`나 `--ids`로 지정하고, 나머지는 자동으로 비교 교육이 된다.
- `--similar`는 유사 주제 비교군 키워드다. 대상 주제에서 2~5개를 고르고 무엇을 골랐는지 밝힌다.

**3. 정량분석** — `python3 $SKILL/scripts/quant.py --work $W` → `quant_results.json`, `quant_summary.md`
- 맨 위 "공식 집계 재현"이 모두(기존 패키지 7개, 2026-11 이후 최대 13개, 응답 0건 지표는 제외) 일치해야 진행한다. 선택 교육 데이터셋은 `선택교육` 행 기준이다. 불일치면 멈추고 원인을 보고한다.
- `quant_summary.md`를 전부 읽는다: 연도·유형·운영방식·신분·비교군(설문 행/추정 인원), 대상 교육별·문항별 결과, 대상 통합과 Kruskal-Wallis p, 신분별, 인지경로, **표준 설문 v2(v2 응답 수, v1·v2가 섞인 지표, 양극 난이도의 적절·쉬움·어려움 비율, 신청 정보별 결과)**, 이상 패턴(양극단·단독 1점·저점 응답), 분할 단위.
- 규칙과 해석 제한은 `references/analysis_rules.md`. 특히: 응답자 가중 vs 교육 동일가중 구분, 복수 문항 지표는 문항별로만, 구 척도 난이도는 분포만·v2 난이도는 적절 비율로만, v1·v2가 섞인 지표의 추세는 조건부(참고), 운영 방식 = `delivery_method_satisfaction`(v2 Q7), 핵심역량 ≠ 실제 역량, 분할 영상교육은 추정 인원 기준 병기, 유의성 미확인 차이는 단정 금지.
- 추가 계산이 필요하면 `scripts/common.py`의 `load/valid/integrated/agg_values`로 계산하고 그 값을 근거로 남긴다.

**4. 정성분석(전수)** — `python3 $SKILL/scripts/qual_prep.py --work $W`
→ `qual_review.md`를 **모두 읽고** `overrides.json`에 판단을 기록 → `python3 $SKILL/scripts/qual_finalize.py --work $W`
- 절차·판정 기준·인용 규칙: `references/qualitative_coding.md`. 코드북: `assets/codebook.json`.
- 같은 데이터 버전으로 이미 만든 overrides.json이 있으면 재사용하고 대상 교육 행만 다시 확인한다.
- 마스킹 기록을 확인한다(실명 오탐·누락).

**5. 해석 작성** — `python3 $SKILL/scripts/content_skeleton.py --work $W` → `$W/report_content.json`의 TODO를 채운다.
- 키별 설명·작성 원칙: `references/content_guide.md`. 핵심: 관찰→정량 근거→정성 근거→담당자 관점 해석→기획 시사점, 전체 공통(선택 교육 데이터셋은 선택 교육 공통) vs 대상 특화 구분, 신분만으로 페르소나 만들지 않기, 열린 HMW, 점수 없는 단계형 우선순위, 권고마다 차기 설문 평가 방법.
- 선택 교육 데이터셋에는 `explorer_interpretation`(전체 교육 탐색 해석)이 없다. 스켈레톤이 만들지 않고 검증도 요구하지 않는다. 검증이 "전체 교육/전체 공통" 표현을 경고하면 선택 교육 기준 표현으로 고친다.
- 모든 주요 문장에 `ev`(주관식ID·응답ID·교육ID·주제코드)를 연결한다.
- `python3 $SKILL/scripts/validate_content.py --work $W --content $W/report_content.json` — 오류 0이 될 때까지 고치고, 경고(정량 결과에서 못 찾은 수치)는 하나씩 확인한다.
- 사용자가 "먼저 분석 결과를 채팅으로 검토"를 원하면 여기서 멈추고 핵심 답변·인사이트·권고를 채팅으로 보여준 뒤 피드백을 반영한다.

**6. HTML 생성** — `python3 $SKILL/scripts/build_report.py --work $W --content $W/report_content.json --out $W/<파일명>.html`
템플릿 구조·디자인 규칙: `references/report_design.md`. 수치를 HTML에 직접 쓰지 않는다(브라우저가 원자료로 재계산).

**7. 브라우저 검증** — `python3 $SKILL/scripts/verify_report.py --work $W --html $W/<파일명>.html`
공식 집계 일치, (전체 교육 데이터셋) 필터·집계 기준·지표 전환 / (선택 교육 데이터셋) 전체 교육 장 숨김·범위 표시, 교육별 표 행 수, 드로어, 주관식 범위 수, 히트맵·셀 클릭, 민감도 토글, 근거 ID 해석, 모바일 가로 스크롤, 콘솔 오류, 인쇄(인쇄 버튼, 접힌 내용 전부 펼침, 필터·검색창·버튼 숨김, 라이트 테마, 인쇄 후 화면 복원), A4 인쇄 PDF 쪽수를 확인한다. 인쇄 PDF(`shots/print.pdf`)도 몇 쪽 열어 필터가 남거나 빈 쪽이 이어지지 않는지 본다(전체 교육 데이터셋은 보통 30~40쪽, 선택 교육 데이터셋은 더 짧다). FAIL이 있으면 고치고 다시 실행한다. `shots/`의 스크린샷(s0, s3, s4 등)을 직접 열어 겹침·잘림을 눈으로 확인한다.

**8. 전달** — HTML 파일을 사용자에게 보내고 채팅에는 다음만 짧게 쓴다.
- 데이터셋 범위(전체 교육 / 선택 교육 N개), 대상 교육(ID·교육 수·응답 수)과 비교 교육, 사용한 데이터 버전(dataset_version_id, 실행 ID)
- 핵심 답변(유지 / 개선 3~5줄)
- 검증 결과(공식 집계 일치 여부, 브라우저 검사 통과 수, 인쇄 쪽수)
- 해석 제한·확인이 필요한 사항(척도, 추정 인원, 표본)

## 판단이 필요한 지점
- 패키지 버전·열 이름이 `references/package_schema.md`와 다르면 열 대응을 확인한 뒤 `common.py`를 고친다.
- 분할 운영의 범위(어떤 운영방식을 분할로 볼지), 이상 응답의 민감도 제외 여부, 데이터에 없는 운영 제약(예산·공간)은 사용자에게 확인한다. 사용자가 없으면 가장 보수적인 선택을 하고 보고서 한계에 적는다.
- 대상 교육의 주관식이 매우 적으면(예: 10명 미만) 유형·공감맵을 무리하게 채우지 말고 한계를 쓴다.

## 파일
- `scripts/build_brief.py` 결과보고서(A4) 생성기 — `references/result_report.md`
- `scripts/common.py` 공통 규칙 · `inspect_package.py` · `find_target.py` · `quant.py` · `qual_prep.py` · `qual_finalize.py` · `content_skeleton.py` · `validate_content.py` · `build_report.py` · `verify_report.py`
- `assets/report_template.html` 보고서 템플릿 · `assets/codebook.json` 주관식 코드북
- `references/package_schema.md` 데이터 구조 · `analysis_rules.md` 계산 규칙 · `qualitative_coding.md` 코딩 절차 · `content_guide.md` 해석 작성 · `report_design.md` 보고서 구조
- `examples/report_content_example.json` 가상 작성 예시(형식 참고용 — 교육명·수치·인용은 모두 가상)
