---
id: co-6472cabd
source: correction
source_id: 6472cabd-ba89-4804-998f-e2f513dd57d2
source_status: reviewing
entity_type: academy
entity_key: "15712"
entity_name: 대치올스터디
reported_at: 2026-12-29
reason: claim
# ↓ 상태 기계. 에이전트·사람이 바꾼다. 엔진은 요약·감사에만 읽는다.
status: open              # open → triaged → fixed → verified → closed | declined
category:                 # relevance | branch | subject | merge | claim | score | coverage | data_lag | display | other
resolution: []            # post | wiki | rule | code | fixture | data | none
fixture:                  # tests/cases/<id>.yaml — 고친 것은 반드시 픽스처가 된다
landed_in:                # 화면이 바뀐 데이터 커밋 sha (verified 로 갈 때)
---
# 대치올스터디 — 관계자 확인

## 신고
<!-- auto:report -->
- 요청자: 유예지/ 직원
- 내용:
  > 대표 번호 수정 필요 
  > 1555-5055
<!-- /auto:report -->

## 진단
(case-triage 가 쓴다 — 어느 종류인지, 왜 그렇게 봤는지, 근거는 `파일:줄`·실측 수치·원문 URL 로. 판단 절차는 .claude/agents/case-triage.md)

## 조치
(담당 gate-* 에이전트가 쓴다 — 무엇을 어느 층(판정·위키·규칙·코드)에 바꿨는지, 같은 원인의 다른 학원은 몇 곳인지, 픽스처 경로)

## 확인
(pipeline-verifier 가 쓴다 — 테스트·`--from-cache` 수치·데이터 커밋. 캐시 수치로 '해결됐다' 고 적지 않는다)
