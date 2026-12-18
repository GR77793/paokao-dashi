"""自动排考算法与冲突检测。

数据模型（state）：
{
  version: 1,
  projectName: str,
  classes:  [{id, name, grade, count}],
  subjects: [{id, name, duration, color}],
  rooms:    [{id, name, capacity}],
  slots:    [{id, date, period, start, end}],
  rules:    {maxExamsPerDay, minGapSlots, allowSameDay, buffer, seed},
  assignments: [{id, classId, subjectId, roomId, slotId, locked}]
}
"""
from __future__ import annotations

from collections import defaultdict
import random
from typing import Any, Dict, List, Tuple

DEFAULT_RULES: Dict[str, Any] = {
    "maxExamsPerDay": 2,
    "minGapSlots": 1,
    "allowSameDay": True,
    "buffer": 0,
    "seed": 7,
}


def get_rules(state: Dict[str, Any]) -> Dict[str, Any]:
    rules = dict(DEFAULT_RULES)
    rules.update(state.get("rules") or {})
    return rules


def _maps(state: Dict[str, Any]):
    classes = {str(c.get("id")): c for c in state.get("classes", [])}
    subjects = {str(s.get("id")): s for s in state.get("subjects", [])}
    rooms = {str(r.get("id")): r for r in state.get("rooms", [])}
    slots = {str(s.get("id")): s for s in state.get("slots", [])}
    slot_order = {str(s.get("id")): i for i, s in enumerate(state.get("slots", []))}
    return classes, subjects, rooms, slots, slot_order


def _name(item: Dict[str, Any] | None) -> str:
    if not item:
        return "未知"
    return str(item.get("name") or item.get("id") or "未命名")


def _valid_refs(a: Dict[str, Any], classes, rooms, slots, subjects) -> bool:
    return (
        str(a.get("classId")) in classes
        and str(a.get("subjectId")) in subjects
        and str(a.get("roomId")) in rooms
        and str(a.get("slotId")) in slots
    )


def check_conflicts(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    """返回冲突列表，每项 {type, level, message, assignmentIds}。"""
    classes, subjects, rooms, slots, slot_order = _maps(state)
    rules = get_rules(state)
    max_day = int(rules.get("maxExamsPerDay") or 99)
    min_gap = int(rules.get("minGapSlots") or 0)
    allow_same_day = bool(rules.get("allowSameDay", True))
    assignments = state.get("assignments", []) or []

    conflicts: List[Dict[str, Any]] = []

    def add(kind: str, message: str, ids: List[str], level: str = "error") -> None:
        conflicts.append({"type": kind, "level": level, "message": message,
                          "assignmentIds": [str(i) for i in ids]})

    valid: List[Dict[str, Any]] = []
    for a in assignments:
        if not _valid_refs(a, classes, rooms, slots, subjects):
            add("missing_ref", "安排引用了已删除的基础数据，请检查", [a.get("id", "")])
            continue
        valid.append(a)

    by_class_slot: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    by_room_slot: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    by_class_day: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    by_class: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for a in valid:
        cid, rid, sid = str(a["classId"]), str(a["roomId"]), str(a["slotId"])
        day = str(slots[sid].get("date") or "")
        by_class_slot[(cid, sid)].append(a)
        by_room_slot[(rid, sid)].append(a)
        by_class_day[(cid, day)].append(a)
        by_class[cid].append(a)

        cnt = int(classes[cid].get("count") or 0)
        cap = int(rooms[rid].get("capacity") or 0)
        if cnt > cap:
            add("capacity",
                "%s（%d人）超出 %s 容量（%d人）" % (_name(classes[cid]), cnt, _name(rooms[rid]), cap),
                [a.get("id", "")])

    for (cid, sid), arr in by_class_slot.items():
        if len(arr) > 1:
            names = "、".join(_name(subjects[str(x["subjectId"])]) for x in arr)
            add("class_slot", "%s 在同一时段安排了多科：%s" % (_name(classes[cid]), names),
                [x.get("id", "") for x in arr])

    for (rid, sid), arr in by_room_slot.items():
        if len(arr) > 1:
            names = "、".join("%s-%s" % (
                _name(classes[str(x["classId"])]), _name(subjects[str(x["subjectId"])])) for x in arr)
            add("room_slot", "%s 在同一时段被重复占用：%s" % (_name(rooms[rid]), names),
                [x.get("id", "") for x in arr])

    for (cid, day), arr in by_class_day.items():
        if day and len(arr) > max_day:
            add("daily_limit", "%s 在 %s 安排了 %d 科，超过每日上限 %d" %
                (_name(classes[cid]), day, len(arr), max_day), [x.get("id", "") for x in arr])

    if min_gap > 0 or not allow_same_day:
        for cid, arr in by_class.items():
            ordered = sorted(arr, key=lambda x: slot_order.get(str(x["slotId"]), 0))
            for left, right in zip(ordered, ordered[1:]):
                li = slot_order.get(str(left["slotId"]), 0)
                ri = slot_order.get(str(right["slotId"]), 0)
                gap = ri - li - 1
                ld = str(slots[str(left["slotId"])].get("date") or "")
                rd = str(slots[str(right["slotId"])].get("date") or "")
                same_date = bool(ld and rd and ld == rd)
                if not allow_same_day and ld and ld == rd:
                    add("same_day", "%s 同一天安排了多科（已关闭当天多考）" % _name(classes[cid]),
                        [left.get("id", ""), right.get("id", "")])
                elif min_gap > 0 and (same_date or not ld or not rd) and gap < min_gap:
                    # 跨天不要求间隔：昨天的最后一科与今天的第一科之间天然隔了一夜
                    add("gap", "%s 两科之间仅间隔 %d 个时段，少于要求的 %d 个" %
                        (_name(classes[cid]), max(gap, 0), min_gap),
                        [left.get("id", ""), right.get("id", "")])

    return conflicts


def auto_schedule(state: Dict[str, Any], attempts: int = 6) -> Dict[str, Any]:
    """生成排考方案。保留锁定安排，其余按约束与均衡评分分配。"""
    classes, subjects, rooms, slots, slot_order = _maps(state)
    rules = get_rules(state)
    max_day = max(1, int(rules.get("maxExamsPerDay") or 99))
    min_gap = max(0, int(rules.get("minGapSlots") or 0))
    allow_same_day = bool(rules.get("allowSameDay", True))
    base_seed = int(rules.get("seed") or 0)

    all_assignments = state.get("assignments", []) or []
    fixed = [a for a in all_assignments if a.get("locked") and
             _valid_refs(a, classes, rooms, slots, subjects)]

    if not classes or not subjects or not rooms or not slots:
        return {
            "assignments": [dict(a) for a in fixed],
            "unscheduled": [],
            "message": "请先补全班级、科目、考场和时间段基础数据。",
        }

    done_pairs = {(str(a["classId"]), str(a["subjectId"])) for a in fixed}
    pending: List[Tuple[Dict[str, Any], Dict[str, Any]]] = [
        (c, s) for c in classes.values() for s in subjects.values()
        if (str(c["id"]), str(s["id"])) not in done_pairs
    ]

    best = None
    best_score = None

    for attempt in range(attempts):
        rng = random.Random(base_seed + attempt * 101)
        order = list(pending)
        if attempt == 0:
            order.sort(key=lambda p: (
                -(int(p[0].get("count") or 0)),
                -(int(p[1].get("duration") or 0)),
                _name(p[0]), _name(p[1])))
        else:
            rng.shuffle(order)
            order.sort(key=lambda p: -(int(p[0].get("count") or 0)))

        assignments: List[Dict[str, Any]] = [dict(a) for a in fixed]
        occ_class_slot: set = set()
        occ_room_slot: set = set()
        slot_load: Dict[str, int] = defaultdict(int)
        day_load: Dict[str, int] = defaultdict(int)
        class_day_count: Dict[Tuple[str, str], int] = defaultdict(int)
        class_slot_idx_map: Dict[str, List[int]] = defaultdict(list)
        class_slot_ids: Dict[str, set] = defaultdict(set)
        unscheduled: List[Dict[str, Any]] = []

        for a in assignments:
            cid, rid, sid = str(a["classId"]), str(a["roomId"]), str(a["slotId"])
            occ_class_slot.add((cid, sid))
            occ_room_slot.add((rid, sid))
            slot_load[sid] += 1
            day = str(slots[sid].get("date") or "")
            day_load[day] += 1
            class_day_count[(cid, day)] += 1
            class_slot_idx_map[cid].append(slot_order.get(sid, 0))
            class_slot_ids[cid].add(sid)

        def gap_ok(cid: str, idx: int, day: str) -> bool:
            for other_sid in class_slot_ids.get(cid, set()):
                other_day = str(slots[other_sid].get("date") or "")
                # 仅在同一天内检查间隔；跨天视为天然隔离
                if (day and other_day and day == other_day) or not day or not other_day:
                    if abs(slot_order.get(other_sid, 0) - idx) - 1 < min_gap:
                        return False
                if not allow_same_day and day and other_day == day:
                    return False
            return True

        total_penalty = 0.0
        for cls, sub in order:
            cid, sid_sub = str(cls["id"]), str(sub["id"])
            cnt = int(cls.get("count") or 0)
            best_choice = None  # (penalty, slotId, roomId)
            class_blocked = 0
            room_blocked = 0

            for si, slot in enumerate(state.get("slots", [])):
                sid = str(slot.get("id"))
                day = str(slot.get("date") or "")
                if (cid, sid) in occ_class_slot:
                    class_blocked += 1
                    continue
                if day and class_day_count[(cid, day)] >= max_day:
                    class_blocked += 1
                    continue
                if not gap_ok(cid, si, day):
                    class_blocked += 1
                    continue

                for room in state.get("rooms", []):
                    rid = str(room.get("id"))
                    cap = int(room.get("capacity") or 0)
                    if cap < cnt:
                        room_blocked += 1
                        continue
                    if (rid, sid) in occ_room_slot:
                        room_blocked += 1
                        continue
                    penalty = (
                        slot_load[sid] * 12.0
                        + day_load[day] * 5.0
                        + (cap - cnt) * 0.35
                        + si * 0.25
                        + rng.random() * 0.6
                    )
                    if best_choice is None or penalty < best_choice[0]:
                        best_choice = (penalty, sid, rid)

            if best_choice is None:
                reason = "班级时间约束过紧（同段/每日上限/间隔）" if class_blocked else "可用考场不足（容量或被占用）"
                unscheduled.append({
                    "classId": cid, "className": _name(cls),
                    "subjectId": sid_sub, "subjectName": _name(sub), "reason": reason,
                })
                continue

            penalty, sid, rid = best_choice
            total_penalty += penalty
            a = {
                "id": "a_%s_%s" % (cid, sid_sub),
                "classId": cid, "subjectId": sid_sub, "roomId": rid, "slotId": sid,
                "locked": False,
            }
            assignments.append(a)
            occ_class_slot.add((cid, sid))
            occ_room_slot.add((rid, sid))
            slot_load[sid] += 1
            day = str(slots[sid].get("date") or "")
            day_load[day] += 1
            class_day_count[(cid, day)] += 1
            class_slot_idx_map[cid].append(slot_order.get(sid, 0))
            class_slot_ids[cid].add(sid)

        trial = {
            "assignments": assignments,
            "unscheduled": unscheduled,
            "conflicts": check_conflicts({**state, "assignments": assignments}),
        }
        score = (len(unscheduled), len(trial["conflicts"]), total_penalty)
        if best_score is None or score < best_score:
            best, best_score = trial, score
        if score[0] == 0 and score[1] == 0:
            break

    assert best is not None
    if best["unscheduled"]:
        msg = "已安排 %d 场，%d 场未能安排（可放宽规则或增加考场/时段）。" % (
            len(best["assignments"]), len(best["unscheduled"]))
    else:
        msg = "全部 %d 场考试已排完，无冲突。" % len(best["assignments"])
    best["message"] = msg
    return best
