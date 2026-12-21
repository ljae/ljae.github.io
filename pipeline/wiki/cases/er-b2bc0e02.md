---
id: er-b2bc0e02
source: evidence_report
source_id: b2bc0e02-b172-4cee-9e70-a2513ee44915
source_status: queued
entity_type: academy
entity_key: "3000035513"
entity_name: 윤수학교습소
reported_at: 2026-12-21
reason: other_academy
url_hash: 58f37658130e1fda6013ff798091316d
# ↓ 상태 기계. 에이전트·사람이 바꾼다. 엔진은 요약·감사에만 읽는다.
status: open              # open → triaged → fixed → verified → closed | declined
category:                 # relevance | branch | subject | merge | claim | score | coverage | data_lag | display | other
resolution: []            # post | wiki | rule | code | fixture | data | none
fixture:                  # tests/cases/<id>.yaml — 고친 것은 반드시 픽스처가 된다
landed_in:                # 화면이 바뀐 데이터 커밋 sha (verified 로 갈 때)
---
# 윤수학교습소 — 다른 학원 이야기

## 신고
<!-- auto:report -->
- 제목: 더윤수학 시간표 [24.09.06. 기준]
- 원문: https://blog.naver.com/the_yoon_math/223502499534
- 내용:
  > 대전 둔산동 더윤수학의 글입니다. 서울 목동 윤수학교습소의 후기 근거에서 제외해 주세요. 원문: https://blog.naver.com/the_yoon_math/223502499534
<!-- /auto:report -->

## 진단
(case-triage 가 쓴다 — 어느 종류인지, 왜 그렇게 봤는지, 근거는 `파일:줄`·실측 수치·원문 URL 로. 판단 절차는 .claude/agents/case-triage.md)

## 조치
(담당 gate-* 에이전트가 쓴다 — 무엇을 어느 층(판정·위키·규칙·코드)에 바꿨는지, 같은 원인의 다른 학원은 몇 곳인지, 픽스처 경로)

## 확인
(pipeline-verifier 가 쓴다 — 테스트·`--from-cache` 수치·데이터 커밋. 캐시 수치로 '해결됐다' 고 적지 않는다)
