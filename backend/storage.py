"""本地 JSON 存储与项目文件读写。"""
from __future__ import annotations

import json
import os
import re
import tempfile
from typing import Any, Dict

APP_NAME = "排考大师"
APP_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), APP_NAME)
AUTOSAVE_PATH = os.path.join(APP_DIR, "autosave.json")


def empty_state() -> Dict[str, Any]:
    return {
        "version": 1,
        "projectName": "未命名排考项目",
        "classes": [],
        "subjects": [],
        "teachers": [],
        "timetable": [],
        "rooms": [],
        "slots": [],
        "rules": {
            "maxExamsPerDay": 2,
            "minGapSlots": 1,
            "allowSameDay": True,
            "buffer": 0,
            "seed": 7,
        },
        "assignments": [],
    }


def sample_state() -> Dict[str, Any]:
    """首次启动时展示的示例数据，点击“清空示例”即可移除。"""
    s = empty_state()
    s["projectName"] = "示例：2026 学年第一学期期中考试"
    s["classes"] = [
        {"id": "c1", "name": "高一(1)班", "grade": "高一", "count": 45},
        {"id": "c2", "name": "高一(2)班", "grade": "高一", "count": 43},
        {"id": "c3", "name": "高一(3)班", "grade": "高一", "count": 46},
        {"id": "c4", "name": "高二(1)班", "grade": "高二", "count": 42},
        {"id": "c5", "name": "高二(2)班", "grade": "高二", "count": 44},
        {"id": "c6", "name": "高三(1)班", "grade": "高三", "count": 40},
    ]
    s["subjects"] = [
        {"id": "s1", "name": "语文", "duration": 2, "color": "#e8615a"},
        {"id": "s2", "name": "数学", "duration": 2, "color": "#5b8def"},
        {"id": "s3", "name": "英语", "duration": 2, "color": "#43a884"},
        {"id": "s4", "name": "物理", "duration": 1, "color": "#b07cd6"},
    ]
    s["teachers"] = [
        {"id": "p1", "name": "张明远", "courses": ["语文"], "note": "高一年级组"},
        {"id": "p2", "name": "李文静", "courses": ["语文", "英语"], "note": ""},
        {"id": "p3", "name": "王海涛", "courses": ["数学"], "note": "高二年级组"},
        {"id": "p4", "name": "陈静怡", "courses": ["数学", "物理"], "note": ""},
        {"id": "p5", "name": "刘思远", "courses": ["英语"], "note": ""},
        {"id": "p6", "name": "赵敏", "courses": ["物理"], "note": "实验室负责人"},
    ]
    s["timetable"] = [
        {"id": "w1", "day": "周一", "period": "第1节", "classId": "c1", "subjectId": "s1", "teacherId": "p1", "room": "本班教室"},
        {"id": "w2", "day": "周一", "period": "第2节", "classId": "c1", "subjectId": "s2", "teacherId": "p3", "room": "本班教室"},
        {"id": "w3", "day": "周一", "period": "第3节", "classId": "c1", "subjectId": "s3", "teacherId": "p5", "room": "语音室"},
        {"id": "w4", "day": "周二", "period": "第1节", "classId": "c1", "subjectId": "s4", "teacherId": "p6", "room": "实验室"},
        {"id": "w5", "day": "周二", "period": "第2节", "classId": "c2", "subjectId": "s1", "teacherId": "p2", "room": "本班教室"},
        {"id": "w6", "day": "周二", "period": "第3节", "classId": "c2", "subjectId": "s2", "teacherId": "p3", "room": "本班教室"},
        {"id": "w7", "day": "周三", "period": "第1节", "classId": "c4", "subjectId": "s3", "teacherId": "p5", "room": "语音室"},
        {"id": "w8", "day": "周三", "period": "第2节", "classId": "c4", "subjectId": "s4", "teacherId": "p4", "room": "实验室"},
    ]
    s["rooms"] = [
        {"id": "r1", "name": "教学楼 101", "capacity": 50},
        {"id": "r2", "name": "教学楼 102", "capacity": 50},
        {"id": "r3", "name": "教学楼 201", "capacity": 48},
        {"id": "r4", "name": "教学楼 202", "capacity": 48},
    ]
    s["slots"] = [
        {"id": "t1", "date": "2026-12-21", "period": "上午 第1-2节", "start": "08:00", "end": "09:40"},
        {"id": "t2", "date": "2026-12-21", "period": "上午 第3-4节", "start": "10:00", "end": "11:40"},
        {"id": "t3", "date": "2026-12-21", "period": "下午 第5-6节", "start": "14:00", "end": "15:40"},
        {"id": "t4", "date": "2026-12-22", "period": "上午 第1-2节", "start": "08:00", "end": "09:40"},
        {"id": "t5", "date": "2026-12-22", "period": "上午 第3-4节", "start": "10:00", "end": "11:40"},
        {"id": "t6", "date": "2026-12-22", "period": "下午 第5-6节", "start": "14:00", "end": "15:40"},
        {"id": "t7", "date": "2026-12-23", "period": "上午 第1-2节", "start": "08:00", "end": "09:40"},
        {"id": "t8", "date": "2026-12-23", "period": "上午 第3-4节", "start": "10:00", "end": "11:40"},
        {"id": "t9", "date": "2026-12-23", "period": "下午 第5-6节", "start": "14:00", "end": "15:40"},
    ]
    return s


def normalize_state(raw: Any) -> Dict[str, Any]:
    """补全缺失字段，保证前端拿到的结构完整。"""
    base = empty_state()
    if not isinstance(raw, dict):
        return base
    for key in ("version", "projectName"):
        if key in raw:
            base[key] = raw[key]
    for key in ("classes", "subjects", "teachers", "timetable", "rooms", "slots", "assignments"):
        if isinstance(raw.get(key), list):
            base[key] = raw[key]
    if isinstance(raw.get("rules"), dict):
        base["rules"].update(raw["rules"])
    for teacher in base["teachers"]:
        if isinstance(teacher, dict) and isinstance(teacher.get("courses"), str):
            teacher["courses"] = [x.strip() for x in
                                  re.split(r"[,，、;；]", teacher["courses"]) if x.strip()]
        elif isinstance(teacher, dict) and not isinstance(teacher.get("courses"), list):
            teacher["courses"] = []
    return base


def _atomic_write(path: str, state: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmpexam_", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def load_autosave() -> Dict[str, Any]:
    if not os.path.exists(AUTOSAVE_PATH):
        return sample_state()
    try:
        with open(AUTOSAVE_PATH, "r", encoding="utf-8") as f:
            return normalize_state(json.load(f))
    except Exception:
        return sample_state()


def write_autosave(state: Dict[str, Any]) -> None:
    _atomic_write(AUTOSAVE_PATH, state)


def read_project(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return normalize_state(json.load(f))


def write_project(state: Dict[str, Any], path: str) -> None:
    _atomic_write(path, state)
