"""Excel 模板、导入与考试结果导出（openpyxl）。"""
from __future__ import annotations

import datetime as dt
import os
import re
from typing import Any, Dict, List

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .storage import empty_state, normalize_state

HEADER_FILL = PatternFill("solid", fgColor="315B8A")
TITLE_FONT = Font(color="FFFFFF", bold=True, size=11)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
THIN = Side(style="thin", color="C9D3DE")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _style_sheet(ws, widths: List[int], freeze: str = "A2") -> None:
    for cell in ws[1]:
        if cell.value is not None:
            cell.fill = HEADER_FILL
            cell.font = TITLE_FONT
            cell.alignment = CENTER
            cell.border = BORDER
    ws.freeze_panes = freeze
    ws.row_dimensions[1].height = 28
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.border = BORDER
            cell.alignment = LEFT if isinstance(cell.value, str) and len(str(cell.value)) > 12 else CENTER


def _maps(state: Dict[str, Any]):
    return (
        {str(c["id"]): c for c in state.get("classes", [])},
        {str(s["id"]): s for s in state.get("subjects", [])},
        {str(r["id"]): r for r in state.get("rooms", [])},
        {str(t["id"]): t for t in state.get("slots", [])},
    )


def _slot_sort_key(slot: Dict[str, Any]):
    return (str(slot.get("date") or ""), str(slot.get("start") or ""), str(slot.get("period") or ""))


def _courses_of(teacher: Dict[str, Any]) -> List[str]:
    courses = teacher.get("courses") or []
    if isinstance(courses, str):
        courses = re.split(r"[,，、;；/]", courses)
    return [str(x).strip() for x in courses if str(x).strip()]


DAY_ALIASES = {
    "一": "周一", "1": "周一", "mon": "周一", "monday": "周一", "星期一": "周一", "周一": "周一",
    "二": "周二", "2": "周二", "tue": "周二", "tuesday": "周二", "星期二": "周二", "周二": "周二",
    "三": "周三", "3": "周三", "wed": "周三", "wednesday": "周三", "星期三": "周三", "周三": "周三",
    "四": "周四", "4": "周四", "thu": "周四", "thursday": "周四", "星期四": "周四", "周四": "周四",
    "五": "周五", "5": "周五", "fri": "周五", "friday": "周五", "星期五": "周五", "周五": "周五",
    "六": "周六", "6": "周六", "sat": "周六", "saturday": "周六", "星期六": "周六", "周六": "周六",
    "日": "周日", "天": "周日", "7": "周日", "0": "周日", "sun": "周日", "sunday": "周日",
    "星期日": "周日", "星期天": "周日", "周日": "周日", "周天": "周日",
}
DAY_ORDER = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _norm_day(raw: Any) -> str:
    text = _cell_text(raw).strip()
    if text in DAY_ALIASES:
        return DAY_ALIASES[text]
    key = text.lower().replace("星期", "").replace("周", "")
    return DAY_ALIASES.get(key, text)


def _ensure_subject(state: Dict[str, Any], name: str) -> str:
    for s in state["subjects"]:
        if str(s.get("name")) == name:
            return str(s["id"])
    new_id = "s%d" % (len(state["subjects"]) + 1)
    state["subjects"].append({"id": new_id, "name": name, "duration": 2, "color": "#5b8def"})
    return new_id


def _ensure_class(state: Dict[str, Any], name: str) -> str:
    for c in state["classes"]:
        if str(c.get("name")) == name:
            return str(c["id"])
    new_id = "c%d" % (len(state["classes"]) + 1)
    state["classes"].append({"id": new_id, "name": name, "grade": "", "count": 0})
    return new_id


def _ensure_teacher(state: Dict[str, Any], name: str, course: str = "") -> str:
    for t in state["teachers"]:
        if str(t.get("name")) == name:
            if course and course not in _courses_of(t):
                courses = _courses_of(t)
                courses.append(course)
                t["courses"] = courses
            return str(t["id"])
    new_id = "p%d" % (len(state["teachers"]) + 1)
    state["teachers"].append({"id": new_id, "name": name,
                              "courses": [course] if course else [], "note": ""})
    return new_id


# ---------------- 参照图样式：矩阵式教师个人课表 ----------------
# 目标样式：标题“课 程 表”、右上角“姓名(节数)”、左上斜线表头(星期/时间)、
# 周一~周六、第1~7节、左侧竖排“上午/下午”分组、单元格“科目\n(班级)”、楷体居中。

_KAI = "楷体"          # 参照图字体
_MATRIX_HEAD_FILL = PatternFill("solid", fgColor="DCE6F1")
_MATRIX_AMPM_FILL = PatternFill("solid", fgColor="F2F6FB")
_MATRIX_LINE = Side(style="thin", color="000000")
_MATRIX_BORDER = Border(left=_MATRIX_LINE, right=_MATRIX_LINE,
                        top=_MATRIX_LINE, bottom=_MATRIX_LINE)
_MATRIX_DIAG = Side(style="thin", color="000000")


def _period_num(p: Any) -> int:
    m = re.search(r"\d+", str(p or ""))
    return int(m.group()) if m else 99


def _ampm_group(period: Any) -> str:
    """第1~4节=上午，第5节起=下午；无数字时按上半/下半分。"""
    n = _period_num(period)
    if n == 99:
        return ""
    return "上午" if n <= 4 else "下午"


def _matrix_cell_text(subject: str, klass: str) -> str:
    return "%s\n(%s)" % (subject, klass) if klass else subject


def write_teacher_matrix_sheet(wb: Workbook, teacher_name: str,
                               lessons: List[Dict[str, str]],
                               sheet_title: str = "") -> None:
    """按参照图样式写一间教师个人课表工作表。

    lessons: [{"day": "周一", "period": "第1节", "text": "语文(307财经)"}]
    """
    ws = wb.create_sheet(sheet_title or teacher_name)

    # 节次自适应，按数字排序；星期按固定顺序出现
    periods = sorted({str(l.get("period") or "") for l in lessons if l.get("period")},
                     key=_period_num)
    days = [d for d in DAY_ORDER if any(str(l.get("day")) == d for l in lessons)]
    if not periods:
        periods = ["第1节"]
    if not days:
        days = DAY_ORDER[:6]

    last_col = 2 + len(days)          # A=分组 B=节次 C..=星期
    last_letter = get_column_letter(last_col)

    # 标题：课 程 表（拉开字距，仿参照图）
    ws.merge_cells("A1:%s1" % last_letter)
    c = ws.cell(1, 1, "课　程　表")
    c.font = Font(name=_KAI, size=20, bold=False, color="000000")
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 34

    # 右上角：教师姓名(总节数)
    ws.merge_cells(start_row=2, start_column=max(3, last_col - 2),
                   end_row=2, end_column=last_col)
    t = ws.cell(2, max(3, last_col - 2), "%s(%d节)" % (teacher_name, len(lessons)))
    t.font = Font(name=_KAI, size=12, color="000000")
    t.alignment = Alignment(horizontal="right", vertical="center")
    ws.row_dimensions[2].height = 22

    # 表头行 3：A3 斜线表头，B3 空/“节次”，C3..星期
    head = ws.cell(3, 1, "星期\n时间")
    head.fill = _MATRIX_HEAD_FILL
    head.font = Font(name=_KAI, size=11, color="000000")
    head.alignment = Alignment(horizontal="left", vertical="top", wrap_text=False, indent=1)
    head.border = Border(left=_MATRIX_LINE, right=_MATRIX_LINE,
                         top=_MATRIX_LINE, bottom=_MATRIX_LINE,
                         diagonal=_MATRIX_DIAG, diagonalDown=True)
    b3 = ws.cell(3, 2, "节次")
    b3.fill = _MATRIX_HEAD_FILL
    b3.font = Font(name=_KAI, size=11, bold=True, color="000000")
    b3.alignment = CENTER
    b3.border = _MATRIX_BORDER
    for i, day in enumerate(days):
        cell = ws.cell(3, 3 + i, day)
        cell.fill = _MATRIX_HEAD_FILL
        cell.font = Font(name=_KAI, size=11, bold=True, color="000000")
        cell.alignment = CENTER
        cell.border = _MATRIX_BORDER
    ws.row_dimensions[3].height = 30

    # 数据行：合并“上午/下午”竖排分组
    group_ranges: Dict[str, List[int]] = {}
    for r, period in enumerate(periods, start=4):
        g = _ampm_group(period)
        if g:
            group_ranges.setdefault(g, []).append(r)
        pc = ws.cell(r, 2, period)
        pc.font = Font(name=_KAI, size=11, bold=True, color="000000")
        pc.alignment = CENTER
        pc.border = _MATRIX_BORDER
        # 课程单元格
        for i, day in enumerate(days):
            texts = [l.get("text", "") for l in lessons
                     if str(l.get("day")) == day and str(l.get("period")) == period]
            val = "\n".join(texts)
            cc = ws.cell(r, 3 + i, val if val else None)
            cc.font = Font(name=_KAI, size=11, color="000000")
            cc.alignment = CENTER
            cc.border = _MATRIX_BORDER
            if val:
                cc.comment = Comment(val.replace("\n", " "), "排考大师")
        ws.row_dimensions[r].height = 46

    for g, rows in group_ranges.items():
        if len(rows) >= 2:
            ws.merge_cells(start_row=rows[0], start_column=1,
                           end_row=rows[-1], end_column=1)
        cell = ws.cell(rows[0], 1, "\n".join(g))   # 竖排：上\n午
        cell.fill = _MATRIX_AMPM_FILL
        cell.font = Font(name=_KAI, size=11, bold=True, color="000000")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _MATRIX_BORDER

    # 连续补边框给未合并的分组单元格
    for r in range(4, 4 + len(periods)):
        ws.cell(r, 1).border = _MATRIX_BORDER

    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 11
    for i in range(len(days)):
        ws.column_dimensions[get_column_letter(3 + i)].width = 16
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "C4"


def teacher_matrix_groups(state: Dict[str, Any]) -> Dict[str, List[Dict[str, str]]]:
    """把 state['timetable'] 按教师分组为参照图所需的 lessons 结构。"""
    classes, subjects = _maps(state)[0], _maps(state)[1]
    teachers = {str(t["id"]): t for t in state.get("teachers", [])}
    groups: Dict[str, List[Dict[str, str]]] = {}
    for w in state.get("timetable", []):
        tid = str(w.get("teacherId") or "")
        teacher = teachers.get(tid)
        name = str(teacher.get("name") or "") if teacher else "未指定教师"
        cls = classes.get(str(w.get("classId")), {}).get("name", "")
        sub = subjects.get(str(w.get("subjectId")), {}).get("name", "")
        groups.setdefault(name, []).append({
            "day": str(w.get("day") or ""),
            "period": str(w.get("period") or ""),
            "text": _matrix_cell_text(sub, cls),
        })
    return groups


def export_excel(state: Dict[str, Any], path: str) -> str:
    """导出考试安排为多工作表 xlsx。"""
    classes, subjects, rooms, slots = _maps(state)
    assignments = state.get("assignments", []) or []
    wb = Workbook()

    # 1. 考试安排总表
    ws = wb.active
    ws.title = "考试安排总表"
    ws.append(["序号", "日期", "时间段", "开始", "结束", "考场", "班级", "年级", "人数", "科目", "状态"])
    ordered = sorted(
        assignments,
        key=lambda a: (_slot_sort_key(slots.get(str(a.get("slotId")), {})),
                       str(rooms.get(str(a.get("roomId")), {}).get("name") or ""),
                       str(classes.get(str(a.get("classId")), {}).get("name") or "")),
    )
    for i, a in enumerate(ordered, start=1):
        slot = slots.get(str(a.get("slotId")), {})
        room = rooms.get(str(a.get("roomId")), {})
        cls = classes.get(str(a.get("classId")), {})
        sub = subjects.get(str(a.get("subjectId")), {})
        ws.append([i, slot.get("date", ""), slot.get("period", ""), slot.get("start", ""),
                   slot.get("end", ""), room.get("name", ""), cls.get("name", ""),
                   cls.get("grade", ""), cls.get("count", ""), sub.get("name", ""),
                   "已锁定" if a.get("locked") else "正常"])
    _style_sheet(ws, [7, 13, 18, 9, 9, 16, 14, 9, 8, 10, 10])

    # 2. 班级考试表
    ws2 = wb.create_sheet("班级考试表")
    sub_list = state.get("subjects", [])
    ws2.append(["班级", "年级", "人数"] + [s.get("name", "") for s in sub_list])
    for cls in state.get("classes", []):
        row = [cls.get("name", ""), cls.get("grade", ""), cls.get("count", "")]
        for sub in sub_list:
            match = next((a for a in assignments
                          if str(a.get("classId")) == str(cls.get("id"))
                          and str(a.get("subjectId")) == str(sub.get("id"))), None)
            if match:
                slot = slots.get(str(match.get("slotId")), {})
                room = rooms.get(str(match.get("roomId")), {})
                row.append("%s %s\n%s" % (slot.get("date", ""), slot.get("period", ""), room.get("name", "")))
            else:
                row.append("未安排")
        ws2.append(row)
    _style_sheet(ws2, [16, 9, 8] + [24] * len(sub_list))

    # 3. 考场安排表
    ws3 = wb.create_sheet("考场安排表")
    slot_list = state.get("slots", [])
    ws3.append(["考场", "容量"] + ["%s\n%s" % (t.get("date", ""), t.get("period", "")) for t in slot_list])
    for room in state.get("rooms", []):
        row = [room.get("name", ""), room.get("capacity", "")]
        for slot in slot_list:
            matches = [a for a in assignments
                       if str(a.get("roomId")) == str(room.get("id"))
                       and str(a.get("slotId")) == str(slot.get("id"))]
            row.append("\n".join("%s-%s" % (
                classes.get(str(a.get("classId")), {}).get("name", ""),
                subjects.get(str(a.get("subjectId")), {}).get("name", "")) for a in matches))
        ws3.append(row)
    _style_sheet(ws3, [16, 8] + [22] * len(slot_list))

    # 4. 教师任课表
    ws_teacher = wb.create_sheet("教师任课表")
    ws_teacher.append(["教师姓名", "任教科目", "备注"])
    for teacher in state.get("teachers", []):
        ws_teacher.append([teacher.get("name", ""), "、".join(_courses_of(teacher)),
                           teacher.get("note", "")])
    _style_sheet(ws_teacher, [18, 42, 24])

    # 5. 周课表：每位教师一张参照图样式的矩阵课表（主）
    groups = teacher_matrix_groups(state)
    for name in sorted(groups):
        sheet_name = re.sub(r"[\\/*?:\[\]]", "", name)[:31] or "课表"
        write_teacher_matrix_sheet(wb, name, groups[name], sheet_name)

    # 5b. 周课表流水表（兼容导入、便于数据核对）
    ws_t = wb.create_sheet("周课表(流水)")
    ws_t.append(["星期", "节次", "班级", "科目", "教师", "教室"])
    tt_order = {"周一": 0, "周二": 1, "周三": 2, "周四": 3, "周五": 4, "周六": 5, "周日": 6}
    ordered_tt = sorted(
        state.get("timetable", []),
        key=lambda w: (tt_order.get(str(w.get("day")), 99), _period_num(w.get("period")),
                       str(classes.get(str(w.get("classId")), {}).get("name") or "")))
    for w in ordered_tt:
        ws_t.append([
            w.get("day", ""), w.get("period", ""),
            classes.get(str(w.get("classId")), {}).get("name", ""),
            subjects.get(str(w.get("subjectId")), {}).get("name", ""),
            next((t.get("name", "") for t in state.get("teachers", [])
                  if str(t.get("id")) == str(w.get("teacherId"))), ""),
            w.get("room", ""),
        ])
    _style_sheet(ws_t, [10, 12, 16, 12, 12, 14])

    # 6. 基础数据
    ws4 = wb.create_sheet("基础数据")
    ws4.append(["类别", "名称", "字段1", "字段2"])
    for cls in state.get("classes", []):
        ws4.append(["班级", cls.get("name", ""), cls.get("grade", ""), cls.get("count", "")])
    for sub in state.get("subjects", []):
        ws4.append(["科目", sub.get("name", ""), sub.get("duration", ""), ""])
    for teacher in state.get("teachers", []):
        ws4.append(["教师", teacher.get("name", ""), "、".join(_courses_of(teacher)),
                    teacher.get("note", "")])
    for room in state.get("rooms", []):
        ws4.append(["考场", room.get("name", ""), room.get("capacity", ""), ""])
    for slot in state.get("slots", []):
        ws4.append(["时间段", "%s %s" % (slot.get("date", ""), slot.get("period", "")),
                    "%s-%s" % (slot.get("start", ""), slot.get("end", "")), ""])
    _style_sheet(ws4, [12, 26, 22, 12])

    wb.save(path)
    return path


def create_template(path: str) -> str:
    """生成基础数据导入模板。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "班级"
    ws.append(["班级名称", "年级", "人数"])
    ws.append(["高一(1)班", "高一", 45])
    ws.append(["高一(2)班", "高一", 43])
    _style_sheet(ws, [22, 12, 10])

    ws2 = wb.create_sheet("科目")
    ws2.append(["科目名称", "时长(节)"])
    ws2.append(["语文", 2])
    ws2.append(["数学", 2])
    _style_sheet(ws2, [22, 14])

    ws_teacher = wb.create_sheet("教师")
    ws_teacher.append(["教师姓名", "任教科目", "备注"])
    ws_teacher.append(["张明远", "语文", "高一年级组"])
    ws_teacher.append(["李文静", "语文、数学", ""])
    _style_sheet(ws_teacher, [18, 36, 24])

    ws3 = wb.create_sheet("考场")
    ws3.append(["考场名称", "容量"])
    ws3.append(["教学楼101", 50])
    _style_sheet(ws3, [24, 12])

    ws4 = wb.create_sheet("时间段")
    ws4.append(["日期", "节次名称", "开始时间", "结束时间"])
    ws4.append(["2026-12-21", "上午 第1-2节", "08:00", "09:40"])
    ws4.append(["2026-12-21", "上午 第3-4节", "10:00", "11:40"])
    _style_sheet(ws4, [16, 22, 14, 14])

    ws_tt = wb.create_sheet("课程表")
    ws_tt.append(["星期", "节次", "班级", "科目", "教师", "教室"])
    ws_tt.append(["周一", "第1节", "高一(1)班", "语文", "张明远", "本班教室"])
    ws_tt.append(["周一", "第2节", "高一(1)班", "数学", "王海涛", "本班教室"])
    ws_tt.append(["周二", "第1节", "高一(1)班", "英语", "刘思远", "语音室"])
    _style_sheet(ws_tt, [10, 12, 16, 12, 12, 14])

    ws5 = wb.create_sheet("说明")
    ws5.append(["导入说明"])
    notes = [
        "1. 请在对应工作表填写数据，第一行表头不要删除或修改。",
        "2. 日期格式建议写为 YYYY-MM-DD；时间写为 HH:MM。",
        "3. 任教科目可填多个，用顿号、逗号或分号分隔，例如：语文、数学。",
        "4. 教师任教科目中若出现科目表里没有的科目，会自动补充到科目列表中。",
        "5. 课程表可用两种格式：流水表（此处示例，一行一节课）或矩阵式（星期×节次、单元格填“科目(班级)”，见“全校课程表模板”）。",
        "6. 星期可写 周一/星期一/1 等；节次完全按填写内容自适应，如 第1节、第2节 等。",
        "7. 导入会覆盖当前项目中的对应基础数据，但不会覆盖考试安排。",
        "8. 导入后请先到“规则设置”检查排考规则，再点击“一键自动排考”。",
    ]
    for n in notes:
        ws5.append([n])
    ws5.column_dimensions["A"].width = 90
    wb.save(path)
    return path


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dt.datetime, dt.date)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _find_header(ws, keywords: List[str]) -> int:
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 6)):
        texts = [_cell_text(c.value) for c in row]
        if any(any(k in t for t in texts) for k in keywords):
            return row[0].row
    return 1


def _read_records(ws, header_row: int) -> List[Dict[str, str]]:
    headers = [_cell_text(c.value) for c in ws[header_row]]
    records = []
    for row in ws.iter_rows(min_row=header_row + 1):
        values = [_cell_text(c.value) for c in row]
        if not any(values):
            continue
        records.append({h: v for h, v in zip(headers, values) if h})
    return records


def _pick(rec: Dict[str, str], *keywords: str) -> str:
    for h, v in rec.items():
        if any(k in h for k in keywords):
            return v
    return ""


def _parse_timetable_sheet(ws, state: Dict[str, Any]) -> None:
    """读取“流水表”周课表（一行一节课），写入 state['timetable'] 并按名称补录班级/科目/教师。"""
    hr = _find_header(ws, ["星期", "节次", "班级", "科目", "教师", "周几"])
    for rec in _read_records(ws, hr):
        day = _norm_day(_pick(rec, "星期", "周几", "天", "day"))
        period = _pick(rec, "节次", "第几节", "课时", "period")
        class_name = _pick(rec, "班级名称", "班级", "class")
        subject_name = _pick(rec, "科目名称", "科目", "课程", "subject")
        teacher_name = _pick(rec, "教师姓名", "任课教师", "教师", "老师", "teacher")
        if not (day and class_name and subject_name):
            continue
        cid = _ensure_class(state, class_name)
        sid = _ensure_subject(state, subject_name)
        tid = _ensure_teacher(state, teacher_name, subject_name) if teacher_name else ""
        state["timetable"].append({
            "id": "w%d" % (len(state["timetable"]) + 1),
            "day": day, "period": period or "第1节",
            "classId": cid, "subjectId": sid, "teacherId": tid,
            "room": _pick(rec, "教室", "地点", "room"),
        })


# ---------- 矩阵式周课表（学校实际常用：星期 × 节次，单元格“科目(班级)”） ----------

_GROUP_LABELS = {"上午", "下午", "上 午", "下 午", "早读", "晚自习", "晚修"}


def _split_subject_class(text: Any) -> List[tuple]:
    """把单元格文本解析为 [(科目, 班级), ...]。支持“语文(307财经)”及参照图的
    “语文\\n(307财经)”换行写法；换行里只有“(班级)”时合并到上一行科目。"""
    raw = _cell_text(text).strip()
    if not raw:
        return []
    out = []
    for part in re.split(r"[\n\r;；]+", raw):
        part = part.strip()
        if not part or part in _GROUP_LABELS:
            continue
        # 续行只有“(班级)” -> 并入上一条
        only_class = re.match(r"^[\(（]([^()（）]+)[\)）]\s*$", part)
        if only_class and out:
            prev_subject, prev_class = out[-1]
            out[-1] = (prev_subject, only_class.group(1).strip() or prev_class)
            continue
        m = re.match(r"^(.+?)[\(（]([^()（）]+)[\)）]\s*$", part)
        if m:
            subject, klass = m.group(1).strip(), m.group(2).strip()
            if subject:
                out.append((subject, klass))
        else:
            out.append((part, ""))
    return out


def _matrix_layout(ws):
    """识别矩阵式课表，返回 (表头行, {列:星期}, 节次列)；不是矩阵返回 None。"""
    max_row = min(ws.max_row, 12)
    max_col = min(ws.max_column, 20)
    for r in range(1, max_row + 1):
        day_cols = {}
        for c in range(1, max_col + 1):
            value = _norm_day(ws.cell(r, c).value)
            if value in DAY_ORDER:
                day_cols[c] = value
        if len(day_cols) < 2:
            continue
        first_day_col = min(day_cols)
        # 节次列：在星期列左侧，挑选最像节次的一列（含“节”字或非空最多）
        period_col, best = 1, -1
        for c in range(1, first_day_col):
            count, has_jie = 0, False
            for rr in range(r + 1, min(ws.max_row, r + 16) + 1):
                v = _cell_text(ws.cell(rr, c).value)
                if not v or v in _GROUP_LABELS or _norm_day(v) in DAY_ORDER:
                    continue
                count += 1
                if "节" in v:
                    has_jie = True
            score = count + (5 if has_jie else 0)
            if score > best:
                best, period_col = score, c
        return r, day_cols, period_col
    return None


def _matrix_teacher(ws, default_name: str = "") -> str:
    """从标题（如“高平(20节)”）、“教师：高平”或工作表名提取教师姓名。"""
    for r in range(1, min(ws.max_row, 6) + 1):
        for c in range(1, min(ws.max_column, 20) + 1):
            v = _cell_text(ws.cell(r, c).value)
            m = re.match(r"^(.+?)[\(（](\d+)\s*节[\)）]$", v)
            if m and m.group(1).strip():
                return m.group(1).strip()
            m = re.match(r"^(?:任课)?教师\s*[:：]\s*(.+)$", v)
            if m and m.group(1).strip():
                return m.group(1).strip()
    name = str(ws.title or "").strip()
    if name and name not in ("课程表", "周课表", "课表", "Sheet1") and re.fullmatch(r"[\u4e00-\u9fa5·]{2,6}", name):
        return name
    return default_name or ""


def _sheet_role(ws) -> str:
    """判断工作表是教师课表还是班级课表。
    教师课表标题含“姓名(N节)”，其单元格下一行括号里是班级名；
    班级课表标题为班级名（无节数），括号里是教师名。
    """
    for r in range(1, min(ws.max_row, 6) + 1):
        for c in range(1, min(ws.max_column, 20) + 1):
            v = _cell_text(ws.cell(r, c).value)
            if re.match(r"^.+?[\(（]\d+\s*节[\)）]$", v):
                return "teacher"
    return "class"


def _add_unique(state: Dict[str, Any], seen: set, day: str, period: str,
                subject: str, klass: str, teacher: str) -> bool:
    """按 (星期,节次,班级,科目,教师) 去重写入 timetable，返回是否新增。"""
    if not subject:
        return False
    sid = _ensure_subject(state, subject)
    cid = _ensure_class(state, klass) if klass else ""
    tid = _ensure_teacher(state, teacher, subject) if teacher else ""
    key = (day, period, cid, sid, tid)
    if key in seen:
        return False
    seen.add(key)
    state["timetable"].append({
        "id": "w%d" % (len(state["timetable"]) + 1),
        "day": day, "period": period,
        "classId": cid, "subjectId": sid, "teacherId": tid, "room": "",
    })
    return True


def _parse_matrix_timetable(ws, state: Dict[str, Any], default_teacher: str = "",
                            seen: set = None) -> int:
    """读取矩阵式周课表，返回新增节数；节次完全按表格内容自适应。
    兼容两种单元格写法：
      1) 同一格内“科目\\n(班级)” —— 直接解析；
      2) 学校真实表：奇数行是“科目”，紧接下一行是“(教师名)”或“(班级名)”——跨行配对。
    角色由工作表标题判定：教师表括号里是班级，班级表括号里是教师。
    """
    layout = _matrix_layout(ws)
    if not layout:
        return 0
    if seen is None:
        seen = set()
    header_row, day_cols, period_col = layout
    first_day_col = min(day_cols)
    sheet_name = str(ws.title or "").strip()
    # 用已有实体判断该表的名字属于教师还是班级，纠正标题判别
    known_teachers = {str(t.get("name")) for t in state.get("teachers", [])}
    known_classes = {str(c.get("name")) for c in state.get("classes", [])}
    if sheet_name in known_teachers:
        role = "teacher"
    elif sheet_name in known_classes:
        role = "class"
    else:
        role = _sheet_role(ws)
    teacher_hint = _matrix_teacher(ws, default_teacher)

    added, last_period = 0, ""
    # 记录每列“上一行的科目”，用于与下一行括号配对
    pending: Dict[int, tuple] = {}

    def period_of(row: int) -> str:
        for c in range(first_day_col - 1, period_col - 1, -1):
            v = _cell_text(ws.cell(row, c).value)
            if not v or v in _GROUP_LABELS or _norm_day(v) in DAY_ORDER:
                continue
            return v
        return ""

    def emit(day: str, period: str, subject: str, bracket: str):
        nonlocal added
        if role == "teacher":
            # 教师表：教师=表名，括号里是班级
            ok = _add_unique(state, seen, day, period, subject, bracket, teacher_hint or sheet_name)
        else:
            # 班级表：班级=表名，括号里是教师
            ok = _add_unique(state, seen, day, period, subject, sheet_name, bracket)
        if ok:
            added += 1

    for r in range(header_row + 1, ws.max_row + 1):
        current = period_of(r)
        if current:
            last_period = current
        period = last_period
        if not period:
            continue
        row_pending: Dict[int, tuple] = {}
        for c, day in day_cols.items():
            raw = ws.cell(r, c).value
            text = _cell_text(raw).strip()
            if not text or text in _GROUP_LABELS:
                continue
            # 情形1：同一格内“科目(班级)”或“科目\n(班级)”
            inline = _split_subject_class(text)
            # 判断是否为“纯括号行”（上一行科目的续行）
            only_bracket = re.match(r"^[\(（]([^()（）]+)[\)）]$", text)
            if only_bracket:
                bracket = only_bracket.group(1).strip()
                prev = pending.get(c)
                if prev:
                    emit(day, prev[1], prev[0], bracket)
                continue
            # 纯科目文本（可能一行多个用分号分隔）
            for subject, klass in inline:
                if not subject:
                    continue
                # 同格括号内容：纯英文/数字缩写（如“人工智能(AI)”的 AI）是科目别名，
                # 不是班级也不是教师，忽略括号，把科目暂存等待下一行续行括号配对。
                alias_like = bool(klass) and re.fullmatch(r"[A-Za-z0-9\s]+", klass) is not None
                if klass and not alias_like:
                    # 同一格内直接带班级/教师：按角色决定
                    if role == "teacher":
                        emit(day, period, subject, klass)
                    else:
                        if _add_unique(state, seen, day, period, subject, sheet_name, klass):
                            added += 1
                else:
                    # 暂存，等待下一行括号配对；同一节次内有效
                    row_pending[c] = (subject, period)
        pending = {c: v for c, v in row_pending.items()}
    return added


def _parse_timetable_any(ws, state: Dict[str, Any], default_teacher: str = "",
                         seen: set = None) -> int:
    """自动识别矩阵式/流水表；返回新增节数。"""
    if _matrix_layout(ws):
        return _parse_matrix_timetable(ws, state, default_teacher, seen)
    before = len(state["timetable"])
    _parse_timetable_sheet(ws, state)
    return len(state["timetable"]) - before


def import_excel(path: str) -> Dict[str, Any]:
    """从模板 xlsx 读取基础数据。"""
    wb = load_workbook(path, data_only=True)
    state = empty_state()
    state["projectName"] = "导入：" + os.path.splitext(os.path.basename(path))[0]

    name_map = {"班级": "classes", "科目": "subjects", "考场": "rooms", "时间段": "slots"}
    for sheet_name, target in name_map.items():
        if sheet_name not in wb.sheetnames:
            continue
        ws = wb[sheet_name]
        hr = _find_header(ws, ["名称", "日期", "班级名称", "科目名称", "考场名称", "节次"])
        for rec in _read_records(ws, hr):
            if target == "classes":
                name = _pick(rec, "班级名称", "名称", "班级")
                if name:
                    state["classes"].append({
                        "id": "c%d" % (len(state["classes"]) + 1), "name": name,
                        "grade": _pick(rec, "年级"),
                        "count": int(float(_pick(rec, "人数") or 0)),
                    })
            elif target == "subjects":
                name = _pick(rec, "科目名称", "名称", "科目")
                if name:
                    state["subjects"].append({
                        "id": "s%d" % (len(state["subjects"]) + 1), "name": name,
                        "duration": int(float(_pick(rec, "时长", "节数") or 2)), "color": "#5b8def",
                    })
            elif target == "rooms":
                name = _pick(rec, "考场名称", "名称", "考场")
                if name:
                    state["rooms"].append({
                        "id": "r%d" % (len(state["rooms"]) + 1), "name": name,
                        "capacity": int(float(_pick(rec, "容量") or 0)),
                    })
            elif target == "slots":
                date = _pick(rec, "日期")
                if date:
                    state["slots"].append({
                        "id": "t%d" % (len(state["slots"]) + 1), "date": date,
                        "period": _pick(rec, "节次", "时间段", "名称"),
                        "start": _pick(rec, "开始"), "end": _pick(rec, "结束"),
                    })

    # 教师表在科目表之后解析：任教科目中未登记的课程会自动补进科目列表
    if "教师" in wb.sheetnames:
        ws = wb["教师"]
        hr = _find_header(ws, ["教师姓名", "任教科目", "姓名", "教师"])
        subject_ids = {str(s.get("name")): str(s.get("id")) for s in state["subjects"]}
        for rec in _read_records(ws, hr):
            name = _pick(rec, "教师姓名", "姓名", "教师")
            if not name:
                continue
            raw = _pick(rec, "任教科目", "任教课程", "科目", "课程")
            courses = [x.strip() for x in re.split(r"[,，、;；/]", raw) if x.strip()]
            for course in courses:
                if course not in subject_ids:
                    new_id = "s%d" % (len(state["subjects"]) + 1)
                    state["subjects"].append({
                        "id": new_id, "name": course, "duration": 2, "color": "#5b8def",
                    })
                    subject_ids[course] = new_id
            state["teachers"].append({
                "id": "p%d" % (len(state["teachers"]) + 1),
                "name": name, "courses": courses, "note": _pick(rec, "备注"),
            })

    # 课程表（周课表）：自动识别矩阵式 / 流水表，班级/科目/教师按名称补录
    for sheet_name in wb.sheetnames:
        if sheet_name in ("课程表", "周课表", "课表") or "课表" in sheet_name:
            _parse_timetable_any(wb[sheet_name], state)
    return normalize_state(state)


# ---------------- 专用模板：全校教师 / 全校课程表 ----------------

def create_teacher_template(path: str) -> str:
    """生成“全校教师”专用导入模板（仅教师工作表 + 说明）。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "教师"
    ws.append(["教师姓名", "任教科目", "备注"])
    ws.append(["张明远", "语文", "高一年级组"])
    ws.append(["李文静", "语文、数学", ""])
    ws.append(["王海涛", "数学", ""])
    _style_sheet(ws, [18, 36, 24])

    note = wb.create_sheet("填写说明")
    note.append(["全校教师导入说明"])
    lines = [
        "1. 第一行表头请勿删除或修改；从第二行起，一行一位教师。",
        "2. “教师姓名”必填；“任教科目”可填多个，用顿号、逗号或分号分隔，例如：语文、数学。",
        "3. 若任教科目中出现科目表里没有的课程，会自动补充到科目列表。",
        "4. 导入会整体覆盖当前项目中的教师名单（其他数据不变）。",
        "5. 如需同时导入班级、科目、考场、时间段和课程表，请使用“基础数据模板”。",
    ]
    for line in lines:
        note.append([line])
    note.column_dimensions["A"].width = 92
    wb.save(path)
    return path


def create_timetable_template(path: str) -> str:
    """生成“全校课程表”专用模板：参照图矩阵式为主，流水表为备选。

    参照图样式：课 程 表标题、姓名(节数)、斜线表头、上午/下午分组、
    科目(班级)单元格。解析逻辑兼容多种变体（见 _parse_matrix_timetable）。
    """
    wb = Workbook()
    # 移除默认表，用参照图样式重建“课程表”
    wb.remove(wb.active)
    sample_lessons = [
        {"day": "周一", "period": "第1节", "text": "语文\n(307财经)"},
        {"day": "周三", "period": "第1节", "text": "语文\n(303)"},
        {"day": "周五", "period": "第1节", "text": "语文\n(307财经)"},
        {"day": "周二", "period": "第2节", "text": "语文\n(307财经)"},
        {"day": "周五", "period": "第2节", "text": "语文\n(308)"},
        {"day": "周六", "period": "第2节", "text": "语文\n(307财经)"},
        {"day": "周三", "period": "第3节", "text": "语文\n(308)"},
        {"day": "周四", "period": "第3节", "text": "语文\n(307财经)"},
        {"day": "周一", "period": "第4节", "text": "语文\n(308)"},
        {"day": "周三", "period": "第4节", "text": "语文\n(307财经)"},
        {"day": "周四", "period": "第4节", "text": "语文\n(307财经)"},
        {"day": "周五", "period": "第4节", "text": "语文\n(303)"},
        {"day": "周二", "period": "第5节", "text": "语文\n(308)"},
        {"day": "周四", "period": "第5节", "text": "语文\n(303)"},
        {"day": "周五", "period": "第5节", "text": "语文\n(303)"},
        {"day": "周二", "period": "第6节", "text": "语文\n(308)"},
        {"day": "周四", "period": "第6节", "text": "语文\n(303)"},
        {"day": "周一", "period": "第7节", "text": "语文\n(308)"},
        {"day": "周二", "period": "第7节", "text": "语文\n(303)"},
        {"day": "周三", "period": "第7节", "text": "语文\n(308)"},
    ]
    # 直接用参照图样式写，标题写“课程表”以便识别，教师名示例“高平(20节)”
    write_teacher_matrix_sheet(wb, "高平", sample_lessons, "课程表")
    # 把标题单元格改成“课 程 表”已由函数处理；补教师名到右上角（函数已写20节，这里节数按示例实际条数）
    ws = wb["课程表"]
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, str) and cell.value.startswith("高平("):
                cell.value = "高平(20节)"  # 与参照图一致；教师名“高平”会被识别

    # 备选：流水表
    ws2 = wb.create_sheet("流水表(备选)")
    ws2.append(["星期", "节次", "班级", "科目", "教师", "教室"])
    _style_sheet(ws2, [10, 12, 16, 12, 12, 14])

    note = wb.create_sheet("填写说明")
    note.append(["全校课程表导入说明（参照学校常用课表样式）"])
    lines = [
        "【推荐】矩阵式：在“课程表”工作表填写，一位教师一张表（可复制工作表填多位教师，或直接用软件导出的课表改）。",
        "  1) 最上方“课　程　表”是标题；右上角“高平(20节)”中的姓名会被自动识别为该表教师。",
        "  2) 表头是斜线格（星期/时间），第一行填 周一~周六（支持 星期一、1、一 等写法）。",
        "  3) 左侧“上午/下午”是分组，B列填节次（第1节、第2节…）；填几节就识别几节，名称可改。",
        "  4) 单元格填“科目(班级)”，如 语文(307财经)；参照图的“语文”换行“(307财经)”写法同样支持。",
        "  5) 同一科目/班级/教师若未登记，导入时会自动补充到基础数据。",
        "【备选】流水表：一行一节课，按“星期/节次/班级/科目/教师/教室”填写；两种格式可同时存在。",
        "导入会整体覆盖当前周课表，班级、科目、教师等基础数据会保留并按需补充。",
    ]
    for line in lines:
        note.append([line])
    note.column_dimensions["A"].width = 100
    wb.save(path)
    return path


def import_teachers(path: str, base_state: Dict[str, Any]) -> Dict[str, Any]:
    """从教师专用模板导入，整体覆盖教师名单；按科目名称补录科目。"""
    wb = load_workbook(path, data_only=True)
    state = base_state
    if "教师" in wb.sheetnames:
        ws = wb["教师"]
        hr = _find_header(ws, ["教师姓名", "任教科目", "姓名", "教师"])
        subject_ids = {str(s.get("name")): str(s.get("id")) for s in state["subjects"]}
        teachers = []
        for rec in _read_records(ws, hr):
            name = _pick(rec, "教师姓名", "姓名", "教师")
            if not name:
                continue
            raw = _pick(rec, "任教科目", "任教课程", "科目", "课程")
            courses = [x.strip() for x in re.split(r"[,，、;；/]", raw) if x.strip()]
            for course in courses:
                if course not in subject_ids:
                    new_id = _ensure_subject(state, course)
                    subject_ids[course] = new_id
            teachers.append({
                "id": "p%d" % (len(teachers) + 1),
                "name": name, "courses": courses, "note": _pick(rec, "备注"),
            })
        state["teachers"] = teachers
    return normalize_state(state)


def import_timetable(path: str, base_state: Dict[str, Any]) -> Dict[str, Any]:
    """从课程表导入，整体覆盖周课表；自动识别矩阵式/流水表，可含多位教师（多工作表）。"""
    wb = load_workbook(path, data_only=True)
    state = base_state
    state["timetable"] = []
    parsed = 0
    seen = set()   # 跨工作表共享去重：班级表与教师表描述同一节课，只保留一条
    for sheet_name in wb.sheetnames:
        if "说明" in sheet_name:
            continue
        before = len(state["timetable"])
        _parse_timetable_any(wb[sheet_name], state, seen=seen)
        if len(state["timetable"]) > before:
            parsed += len(state["timetable"]) - before
    if not parsed:
        raise ValueError("未识别到课程表数据，请使用课程表模板，或检查星期/节次表头是否正确")
    return normalize_state(state)
