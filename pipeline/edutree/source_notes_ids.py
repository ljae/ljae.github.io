"""출처 카드가 흡수된 등록 id 를 가리키면 대표 학원 id 로 옮긴다.

2026-11-24: 관 통합으로 서초4관(3000040159)이 흡수 등록이 되자, 손으로 적은
출처 카드가 옛 id 를 들고 있어 배포 단계의 앱 시험이 실패했다. 야간 회귀
시험은 새 데이터를 만들기 **전에** 돌아 이것을 못 잡는다.

옮기는 데 판단할 것이 없다 — 옛 id 가 정확히 한 학원의 registrationIds 에
있으면 그 학원이다(URL 별칭 검사와 같은 규칙). 주인이 둘 이상이거나 없으면
그대로 두고 알린다. 카드의 내용(출처·주의 문구)은 건드리지 않는다.
"""
from __future__ import annotations

import json
from pathlib import Path


def remap(notes_path: Path, data_dir: Path) -> dict[str, str]:
    if not notes_path.exists():
        return {}
    entities = []
    for name in ("academies.json", "registry.json"):
        try:
            entities += json.loads((data_dir / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    ids = {str(a["id"]) for a in entities}
    owners: dict[str, set[str]] = {}
    for a in entities:
        for rid in a.get("registrationIds") or []:
            if str(rid) != str(a["id"]):
                owners.setdefault(str(rid), set()).add(str(a["id"]))
    notes = json.loads(notes_path.read_text(encoding="utf-8"))
    moved, taken = {}, {str(n.get("academyId")) for n in notes}
    for n in notes:
        old = str(n.get("academyId"))
        if old in ids:
            continue
        found = owners.get(old) or set()
        new = next(iter(found)) if len(found) == 1 else None
        if new is None or new in taken:
            # 주인을 모르거나 대표 학원에 이미 카드가 있으면 합칠지는 사람이 정한다.
            print(f"  ! 출처 카드 {old}({n.get('name')}): 현재 학원 id 가 아닙니다 — 확인 필요")
            continue
        n["academyId"] = new
        taken.add(new)
        moved[old] = new
    if moved:
        notes_path.write_text(json.dumps(notes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  출처 카드 id 이관 {len(moved)}건(흡수 등록 → 대표 학원): {moved}")
    return moved
