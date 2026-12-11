# 결과보고서 모드 (개별 교육 A4 결과보고서)

교육 1건(또는 한 교육의 여러 회차·섹션)의 설문 결과를 **A4 인쇄·PDF용 3~4쪽 보고서**로 만든다. 심층 분석 보고서(공감맵·페르소나·HMW 전체·권고)와 별개이며, 교육 간 비교는 넣지 않는다.

## 쪽 구성 (build_brief.py가 자동 배치)
1. 머리말(기관·교육명) → 교육 개요 표 → 핵심 결과 숫자 4개(참여 인원, 응답 수·응답률, 지표 2개의 5점 평균) → 한 줄 요약(`summary`)
2. 응답자 구성(신분 + 선택형 문항 최대 2개) → 교육 만족도 → 교육 효과 → (기타 평가 문항) → 난이도
3. 서술형 요약(`comment_summary`) → 근거와 개선 질문(`hmw`) → 시사점(`insights`)·후속 조치(`next_steps`)

교육 내용·첨부·현장 사진·장소·강사 등은 meta.json에 적은 경우에만 나온다(기본은 생략).

## 문항 분류 규칙
- 원문항 문구가 아니라 **표준분석항목ID**로 분류한다. 문구가 바뀌어도 대시보드가 같은 ID로 연결하면 같은 자리에 들어간다.
- 교육 만족도: overall_satisfaction, content_usefulness, content_satisfaction, instructor_delivery, instructor_satisfaction, instruction_composition, delivery_method_satisfaction, class_duration_satisfaction, schedule_satisfaction, program_period_satisfaction, promotion_application_appropriateness
- 교육 효과: goal_attainment, perceived_practical_help, participation_goal_achievement_help, learning_effect_ai_ethics, helpful_content_detail, recommendation_intent, split_find_content
- 난이도: difficulty_level(v2, 3=적절), difficulty_appropriateness(구 척도, 평균은 참고)
- 목록에 없는 새 ID는 이름으로 추정(satisfaction·appropriateness → 만족도, effect·help·attain·intent → 효과)하고, 그래도 모르면 **기타 평가 문항**에 넣는다. 새 지표가 생기면 `build_brief.py` 맨 위 SATISFACTION/OUTCOME 목록과 SHORT(짧은 이름)에 추가한다.
- 한 교육에 같은 지표 문항이 2개 이상이면(예: 핵심역량 문항 2개) 문항별로 따로 보여 준다(합산 금지).

## 표기 규칙
- 점수는 **5점 만점 평균**(소수 둘째 자리)으로 쓴다. 백분율은 응답률에만 쓴다.
- 막대는 5~1점 인원 누적. 구 척도 난이도는 평균 옆에 ‘참고 · 척도 방향 미검증’.
- 응답 10명 미만이면 머리말 기준 줄에 해석 주의 문구가 자동으로 붙는다.

## content.json 작성 (Claude가 씀)
`--facts`로 만든 작성 자료(facts.md)의 수치와 서술형 원문만 근거로 쓴다. 원문에 없는 의견·원인을 만들지 않는다.

| 키 | 내용 | 원칙 |
|---|---|---|
| `summary` | 핵심 결과 1~2문장 | 가장 높은/낮은 지표 + 서술형의 주된 보완 의견 |
| `comment_summary` | 서술형 문항별 주제 요약 `[{question, label, groups:[{theme, count, summary, quote}]}]` | `question`은 facts.md의 ### 제목 그대로. 문항당 주제 2~5개, `count`는 해당 응답 수(한 응답이 여러 주제 가능), `quote`는 원문에서 짧게 발췌(선택, 바꿔 쓰지 않음). 긍정·보완·요청을 고르게 |
| `hmw` | 근거와 개선 질문 `[{pain, evidence[], hmw}]` 2~3개(응답 10명 미만이면 1~2개) | `pain`은 관찰(사실), `evidence`는 칩으로 보일 짧은 근거(“교육 시간 4.36점”, “서술형 2건”), `hmw`는 “어떻게 하면 …할 수 있을까?” — 해결책을 미리 정하지 않는 열린 질문 |
| `insights` | 시사점 2~4개 | 점수 + 서술형 근거를 함께. 단독 응답·소표본 차이는 단정하지 않음 |
| `next_steps` | 후속 조치 2~4개 | 실행 가능한 운영 조치, 끝에 “— HMW n”으로 연결 |

## meta.json (선택, 담당자 정보)
`kicker`(머리말 배지), `subtitle`, `time`, `method`, `place`, `instructor`, `target`, `goal`, `materials`, `curriculum[{title, minutes}]`, `attachments[]`, `photos[{src, caption}]`, `report_date`, `contact`, `kpi`(핵심 숫자로 쓸 지표 ID 순서). 사용자가 알려 준 값만 넣고 지어내지 않는다.

## 검사
`build_brief.py`는 생성 시 경고를 출력한다: 서술형 문항 제목 불일치, 주제 건수 > 응답 수, TODO 남음, 백분율 표기, 소표본. 경고를 모두 확인하고 PDF를 열어 쪽 넘김(빈 쪽, 잘린 카드)을 눈으로 본다.
