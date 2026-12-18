/* 排考大师前端：状态管理、看板拖拽、冲突提示、基础数据编辑。 */
(function () {
  'use strict';

  let state = null;
  let appDir = '';
  let currentPage = 'board';
  let dataTab = 'classes';
  let ttView = 'teacher';        // 课程表视角：teacher=教师课表(默认) | class=班级课表
  let ttTeacherFilter = '';
  let ttClassFilter = '';
  let ttShowAll = false;         // 课程表明细是否全部展开（大数据量下默认折叠）
  let selectedId = null;
  let conflicts = [];
  let conflictIds = new Set();

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const esc = (v) => String(v === undefined || v === null ? '' : v).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[c]);
  const uid = (prefix) => prefix + '_' + Math.random().toString(36).slice(2, 9);
  const groupBy = (arr, keyFn) => arr.reduce((m, item) => {
    const k = keyFn(item);
    if (!m[k]) m[k] = [];
    m[k].push(item);
    return m;
  }, Object.create(null));

  function rules() {
    return Object.assign({ maxExamsPerDay: 2, minGapSlots: 1, allowSameDay: true, seed: 7 }, state.rules || {});
  }

  async function call(name) {
    const args = Array.prototype.slice.call(arguments, 1);
    if (!window.bridge || typeof window.bridge[name] !== 'function') throw new Error('本地后端未连接');
    const res = await window.bridge[name].apply(window.bridge, args);
    return typeof res === 'string' ? JSON.parse(res) : res;
  }

  function toast(message, type) {
    const el = document.createElement('div');
    el.className = 'toast ' + (type || '');
    el.textContent = message;
    $('#toastRoot').appendChild(el);
    setTimeout(() => { el.style.opacity = '0'; setTimeout(() => el.remove(), 220); }, 3600);
  }

  function emptyState() {
    return {
      version: 1, projectName: '未命名排考项目',
      classes: [], subjects: [], teachers: [], timetable: [], rooms: [], slots: [], assignments: [],
      rules: { maxExamsPerDay: 2, minGapSlots: 1, allowSameDay: true, seed: 7 }
    };
  }

  /* ---------- 预览模式（浏览器直接打开 index.html 时） ---------- */
  function mockSample() {
    const s = emptyState();
    s.projectName = '示例：2026 学年第一学期期中考试';
    s.classes = [
      { id: 'c1', name: '高一(1)班', grade: '高一', count: 45 },
      { id: 'c2', name: '高一(2)班', grade: '高一', count: 43 },
      { id: 'c3', name: '高一(3)班', grade: '高一', count: 46 },
      { id: 'c4', name: '高二(1)班', grade: '高二', count: 42 },
      { id: 'c5', name: '高二(2)班', grade: '高二', count: 44 },
      { id: 'c6', name: '高三(1)班', grade: '高三', count: 40 }
    ];
    s.subjects = [
      { id: 's1', name: '语文', duration: 2, color: '#e8615a' },
      { id: 's2', name: '数学', duration: 2, color: '#5b8def' },
      { id: 's3', name: '英语', duration: 2, color: '#43a884' },
      { id: 's4', name: '物理', duration: 1, color: '#b07cd6' }
    ];
    s.teachers = [
      { id: 'p1', name: '张明远', courses: ['语文'], note: '高一年级组' },
      { id: 'p2', name: '李文静', courses: ['语文', '英语'], note: '' },
      { id: 'p3', name: '王海涛', courses: ['数学'], note: '高二年级组' },
      { id: 'p4', name: '陈静怡', courses: ['数学', '物理'], note: '' },
      { id: 'p5', name: '刘思远', courses: ['英语'], note: '' },
      { id: 'p6', name: '赵敏', courses: ['物理'], note: '实验室负责人' }
    ];
    s.timetable = [
      { id: 'w1', day: '周一', period: '第1节', classId: 'c1', subjectId: 's1', teacherId: 'p1', room: '本班教室' },
      { id: 'w2', day: '周一', period: '第2节', classId: 'c1', subjectId: 's2', teacherId: 'p3', room: '本班教室' },
      { id: 'w3', day: '周一', period: '第3节', classId: 'c1', subjectId: 's3', teacherId: 'p5', room: '语音室' },
      { id: 'w4', day: '周二', period: '第1节', classId: 'c1', subjectId: 's4', teacherId: 'p6', room: '实验室' },
      { id: 'w5', day: '周二', period: '第2节', classId: 'c2', subjectId: 's1', teacherId: 'p2', room: '本班教室' },
      { id: 'w6', day: '周二', period: '第3节', classId: 'c2', subjectId: 's2', teacherId: 'p3', room: '本班教室' },
      { id: 'w7', day: '周三', period: '第1节', classId: 'c4', subjectId: 's3', teacherId: 'p5', room: '语音室' },
      { id: 'w8', day: '周三', period: '第2节', classId: 'c4', subjectId: 's4', teacherId: 'p4', room: '实验室' }
    ];
    s.rooms = [
      { id: 'r1', name: '教学楼 101', capacity: 50 },
      { id: 'r2', name: '教学楼 102', capacity: 50 },
      { id: 'r3', name: '教学楼 201', capacity: 48 },
      { id: 'r4', name: '教学楼 202', capacity: 48 }
    ];
    s.slots = [
      { id: 't1', date: '2026-12-21', period: '上午 第1-2节', start: '08:00', end: '09:40' },
      { id: 't2', date: '2026-12-21', period: '上午 第3-4节', start: '10:00', end: '11:40' },
      { id: 't3', date: '2026-12-21', period: '下午 第5-6节', start: '14:00', end: '15:40' },
      { id: 't4', date: '2026-12-22', period: '上午 第1-2节', start: '08:00', end: '09:40' },
      { id: 't5', date: '2026-12-22', period: '上午 第3-4节', start: '10:00', end: '11:40' },
      { id: 't6', date: '2026-12-22', period: '下午 第5-6节', start: '14:00', end: '15:40' },
      { id: 't7', date: '2026-12-23', period: '上午 第1-2节', start: '08:00', end: '09:40' },
      { id: 't8', date: '2026-12-23', period: '上午 第3-4节', start: '10:00', end: '11:40' },
      { id: 't9', date: '2026-12-23', period: '下午 第5-6节', start: '14:00', end: '15:40' }
    ];
    return s;
  }

  function installMock() {
    const KEY = 'paokao_preview_state';
    window.bridge = {
      getInitialState: async () => {
        let s = null;
        try { s = JSON.parse(localStorage.getItem(KEY)); } catch (e) { /* ignore */ }
        return JSON.stringify({ ok: true, state: s || mockSample(), appDir: '预览模式：数据仅保存在本浏览器' });
      },
      autosave: async (text) => { localStorage.setItem(KEY, text); return JSON.stringify({ ok: true }); },
      openProject: async () => JSON.stringify({ cancel: true }),
      saveProjectAs: async () => JSON.stringify({ ok: true, path: '预览模式' }),
      autoSchedule: async (text) => {
        const st = JSON.parse(text);
        const list = [];
        st.classes.forEach((c, ci) => st.subjects.forEach((sub, si) => {
          const slot = st.slots[(ci + si) % Math.max(st.slots.length, 1)];
          const room = st.rooms[(ci + si) % Math.max(st.rooms.length, 1)];
          if (!slot || !room) return;
          list.push({ id: 'a_' + c.id + '_' + sub.id, classId: c.id, subjectId: sub.id,
                      roomId: room.id, slotId: slot.id, locked: false });
        }));
        return JSON.stringify({ ok: true, assignments: list, unscheduled: [],
                                message: '预览模式：已生成示例安排（正式排考请在桌面程序中运行）' });
      },
      exportExcel: async () => JSON.stringify({ ok: false, error: '预览模式不支持导出 Excel' }),
      importExcel: async () => JSON.stringify({ cancel: true }),
      downloadTemplate: async () => JSON.stringify({ ok: false, error: '预览模式不支持下载模板' }),
      downloadTeacherTemplate: async () => JSON.stringify({ ok: false, error: '预览模式不支持下载模板' }),
      importTeachers: async () => JSON.stringify({ cancel: true }),
      downloadTimetableTemplate: async () => JSON.stringify({ ok: false, error: '预览模式不支持下载模板' }),
      importTimetable: async () => JSON.stringify({ cancel: true }),
      setStatus: async () => {},
      setTitle: async () => {},
      about: async () => {}
    };
  }

  /* ---------- 冲突检测（与后端规则保持一致） ---------- */
  function recompute() {
    conflicts = [];
    if (!state) return;
    const cls = Object.fromEntries(state.classes.map(x => [String(x.id), x]));
    const sub = Object.fromEntries(state.subjects.map(x => [String(x.id), x]));
    const room = Object.fromEntries(state.rooms.map(x => [String(x.id), x]));
    const slot = Object.fromEntries(state.slots.map(x => [String(x.id), x]));
    const slotIdx = Object.fromEntries(state.slots.map((x, i) => [String(x.id), i]));
    const r = rules();
    const maxDay = Number(r.maxExamsPerDay) || 99;
    const minGap = Number(r.minGapSlots) || 0;
    const sameDay = r.allowSameDay !== false;
    const valid = [];

    const add = (type, message, ids) => conflicts.push({ type, message, ids: ids.map(String) });

    state.assignments.forEach(a => {
      if (!cls[a.classId] || !sub[a.subjectId] || !room[a.roomId] || !slot[a.slotId]) {
        add('missing_ref', '有一条安排引用了已删除的基础数据', [a.id]);
        return;
      }
      valid.push(a);
      const c = cls[a.classId], rm = room[a.roomId];
      if (Number(c.count || 0) > Number(rm.capacity || 0)) {
        add('capacity', `${c.name}（${c.count}人）超出 ${rm.name} 容量（${rm.capacity}人）`, [a.id]);
      }
    });

    Object.values(groupBy(valid, a => a.classId + '|' + a.slotId)).forEach(arr => {
      if (arr.length > 1) add('class_slot', `${cls[arr[0].classId].name} 在同一时段安排了 ${arr.length} 科`, arr.map(a => a.id));
    });
    Object.values(groupBy(valid, a => a.roomId + '|' + a.slotId)).forEach(arr => {
      if (arr.length > 1) add('room_slot', `${room[arr[0].roomId].name} 在同一时段被重复占用（${arr.length} 场）`, arr.map(a => a.id));
    });
    Object.values(groupBy(valid, a => a.classId + '|' + (slot[a.slotId].date || ''))).forEach(arr => {
      if (slot[arr[0].slotId].date && arr.length > maxDay) {
        add('daily_limit', `${cls[arr[0].classId].name} 在 ${slot[arr[0].slotId].date} 安排了 ${arr.length} 科，超过每日上限 ${maxDay}`, arr.map(a => a.id));
      }
    });
    Object.values(groupBy(valid, a => a.classId)).forEach(arr => {
      const ordered = arr.slice().sort((x, y) => (slotIdx[x.slotId] || 0) - (slotIdx[y.slotId] || 0));
      for (let i = 1; i < ordered.length; i++) {
        const left = ordered[i - 1], right = ordered[i];
        const gap = (slotIdx[right.slotId] || 0) - (slotIdx[left.slotId] || 0) - 1;
        const ld = slot[left.slotId].date || '', rd = slot[right.slotId].date || '';
        const sameDate = Boolean(ld && rd && ld === rd);
        if (!sameDay && ld && ld === rd) {
          add('same_day', `${cls[left.classId].name} 同一天安排了多科（已关闭当天多考）`, [left.id, right.id]);
        } else if (minGap > 0 && (sameDate || !ld || !rd) && gap < minGap) {
          add('gap', `${cls[left.classId].name} 两科之间仅间隔 ${Math.max(gap, 0)} 个时段，少于要求的 ${minGap} 个`, [left.id, right.id]);
        }
      }
    });
    conflictIds = new Set();
    conflicts.forEach(c => c.ids.forEach(id => conflictIds.add(id)));
  }

  /* ---------- 渲染 ---------- */
  function renderAll() {
    $('#projectName').value = state.projectName || '';
    $('#appDir').textContent = appDir || '本地目录';
    recompute();
    renderStats();
    renderSide();
    renderConflicts();
    renderFilter();
    renderBoard();
    renderInspector();
    renderData();
    renderRules();
    renderStatusbar();
    markSaved();
  }

  function renderStatusbar() {
    const total = state.classes.length * state.subjects.length;
    const done = state.assignments.length;
    const pct = total ? Math.round(done / total * 100) : 0;
    $('#sbProject').textContent = state.projectName || '未命名项目';
    $('#sbStats').innerHTML = [
      ['班', state.classes.length], ['科', state.subjects.length],
      ['师', (state.teachers || []).length], ['课', (state.timetable || []).length],
      ['场', state.rooms.length], ['段', state.slots.length]
    ].map(([k, v]) => `<span class="sb-metric"><b>${v}</b>${k}</span>`).join('');
    $('#sbProgress').innerHTML = `<span class="sb-bar"><i style="width:${pct}%"></i></span><span class="sb-pct">${done}/${total} · ${pct}%</span>`;
    const health = $('#sbHealth');
    health.className = 'sb-health ' + (conflicts.length ? 'bad' : 'good');
    health.querySelector('span').textContent = conflicts.length ? (conflicts.length + ' 处冲突') : '无冲突';
  }

  function setSaveStatus(kind, text) {
    const el = $('#sbStatus');
    el.className = 'sb-status ' + kind;
    $('#sbStatusText').textContent = text;
  }

  function startClock() {
    const el = $('#sbClock');
    const tick = () => {
      const d = new Date();
      const p = (n) => String(n).padStart(2, '0');
      el.textContent = `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
    };
    tick();
    setInterval(tick, 1000);
  }

  function renderStats() {
    const total = state.classes.length * state.subjects.length;
    const done = state.assignments.length;
    $('#stats').innerHTML = [
      `<div class="stat"><div class="stat-value">${total}</div><div class="stat-label">应排场次（班级 × 科目）</div></div>`,
      `<div class="stat ok"><div class="stat-value">${done}</div><div class="stat-label">已安排</div></div>`,
      `<div class="stat ${conflicts.length ? 'alert' : 'ok'}"><div class="stat-value">${conflicts.length}</div><div class="stat-label">冲突</div></div>`,
      `<div class="stat"><div class="stat-value">${state.slots.length}</div><div class="stat-label">考试时段</div></div>`
    ].join('');
  }

  function renderSide() {
    const rows = [
      ['班级', state.classes.length], ['科目', state.subjects.length],
      ['教师', (state.teachers || []).length], ['周课表', (state.timetable || []).length],
      ['考场', state.rooms.length], ['时间段', state.slots.length], ['已安排', state.assignments.length]
    ];
    $('#sideSummary').innerHTML = rows.map(([k, v]) => `<div class="side-row"><span>${k}</span><b>${v}</b></div>`).join('');
  }

  function renderConflicts() {
    const box = $('#conflictPanel');
    if (!conflicts.length) { box.innerHTML = ''; return; }
    const shown = conflicts.slice(0, 8).map(c => `<div class="conflict-item">${esc(c.message)}</div>`).join('');
    box.innerHTML = `<div class="conflict-list"><h4>检测到 ${conflicts.length} 处冲突，请调整标红的安排</h4>${shown}${conflicts.length > 8 ? `<div class="conflict-item">……还有 ${conflicts.length - 8} 处</div>` : ''}</div>`;
  }

  function renderFilter() {
    const sel = $('#filterClass');
    const old = sel.value;
    sel.innerHTML = '<option value="">全部班级</option>' + state.classes.map(c =>
      `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join('');
    sel.value = old && state.classes.some(c => String(c.id) === old) ? old : '';
  }

  function renderBoard() {
    const box = $('#boardScroll');
    if (!state.rooms.length || !state.slots.length) {
      box.innerHTML = `<div class="table-empty">请先在“基础数据”中添加考场和时间段，再回到看板排考。</div>`;
      return;
    }
    const cls = Object.fromEntries(state.classes.map(x => [String(x.id), x]));
    const sub = Object.fromEntries(state.subjects.map(x => [String(x.id), x]));
    const filter = $('#filterClass').value;
    let html = `<div class="board-grid" style="--roomCount:${state.rooms.length}">`;
    html += '<div class="grid-corner">时段 / 考场</div>';
    state.rooms.forEach(r => {
      html += `<div class="room-head">${esc(r.name)}<small>容量 ${esc(r.capacity)}</small></div>`;
    });
    state.slots.forEach(s => {
      html += `<div class="slot-head"><strong>${esc(s.date)}</strong><span>${esc(s.period)}</span><small>${esc(s.start)} - ${esc(s.end)}</small></div>`;
      state.rooms.forEach(r => {
        const list = state.assignments.filter(a => String(a.slotId) === String(s.id) && String(a.roomId) === String(r.id));
        const bad = list.some(a => conflictIds.has(a.id));
        html += `<div class="board-cell ${bad ? 'has-conflict' : ''}" data-slot="${esc(s.id)}" data-room="${esc(r.id)}">`;
        list.forEach(a => {
          const c = cls[a.classId] || {}, sj = sub[a.subjectId] || {};
          const dim = filter && String(a.classId) !== filter ? 'dimmed' : '';
          html += `<div class="exam-card ${a.locked ? 'locked' : ''} ${conflictIds.has(a.id) ? 'conflict' : ''} ${selectedId === a.id ? 'selected' : ''} ${dim}" draggable="true" data-id="${esc(a.id)}" style="--accent:${esc(sj.color || '#5b8def')}">
            <div class="card-class">${esc(c.name || '未知班级')}</div>
            <div class="card-sub">${esc(sj.name || '未知科目')}</div>
            <div class="card-meta">${esc(c.count || '')} 人 · ${esc(sj.duration || '')} 节</div>
          </div>`;
        });
        html += `<button class="cell-add" data-slot="${esc(s.id)}" data-room="${esc(r.id)}" title="在此添加考试">+</button></div>`;
      });
    });
    html += '</div>';
    box.innerHTML = html;
  }

  function renderInspector() {
    const box = $('#inspector');
    const a = state.assignments.find(x => String(x.id) === String(selectedId));
    if (!a) {
      box.innerHTML = `<h3>考试详情</h3><div class="hint">点击看板中的考试卡片查看详情，拖拽卡片可更换时段与考场。点击空白格右下角的“+”可手动添加一场考试。</div>`;
      return;
    }
    const c = state.classes.find(x => String(x.id) === String(a.classId)) || {};
    const sj = state.subjects.find(x => String(x.id) === String(a.subjectId)) || {};
    const teachers = (state.teachers || []).filter(t => (t.courses || []).includes(sj.name)).map(t => t.name);
    const mine = conflicts.filter(x => x.ids.includes(a.id));
    box.innerHTML = `<h3>考试详情</h3>
      ${mine.length ? `<div class="conflict-badge">${esc(mine[0].message)}</div>` : ''}
      <div class="field-static">班级：${esc(c.name || '未知')}</div>
      <div class="field-static">科目：${esc(sj.name || '未知')}</div>
      ${teachers.length ? `<div class="field-static">任课教师：${esc(teachers.join('、'))}</div>` : ''}
      <div class="field-static">人数：${esc(c.count || 0)} 人</div>
      <div class="inspector-divider"></div>
      <div class="field"><label>考场</label><select data-inspector="room">${state.rooms.map(r => `<option value="${esc(r.id)}" ${String(r.id) === String(a.roomId) ? 'selected' : ''}>${esc(r.name)}（${esc(r.capacity)}人）</option>`).join('')}</select></div>
      <div class="field"><label>考试时段</label><select data-inspector="slot">${state.slots.map(t => `<option value="${esc(t.id)}" ${String(t.id) === String(a.slotId) ? 'selected' : ''}>${esc(t.date)} ${esc(t.period)}</option>`).join('')}</select></div>
      <div class="inspector-divider"></div>
      <div class="inspector-actions">
        <button class="btn ghost" data-inspector-action="lock">${a.locked ? '解除锁定' : '锁定此安排'}</button>
        <button class="btn ghost danger-text" data-inspector-action="delete">删除</button>
      </div>`;
  }

  const DATA_CONF = {
    classes: {
      title: '班级列表', key: 'classes', prefix: 'c',
      fields: [
        { key: 'name', label: '班级名称', type: 'text' },
        { key: 'grade', label: '年级', type: 'text' },
        { key: 'count', label: '人数', type: 'number' }
      ],
      defaults: { name: '新班级', grade: '', count: 45 }
    },
    subjects: {
      title: '科目列表', key: 'subjects', prefix: 's',
      fields: [
        { key: 'name', label: '科目名称', type: 'text' },
        { key: 'duration', label: '时长(节)', type: 'number' },
        { key: 'color', label: '标记颜色', type: 'color' }
      ],
      defaults: { name: '新科目', duration: 2, color: '#5b8def' }
    },
    teachers: {
      title: '教师列表（全校教师与任教科目）', key: 'teachers', prefix: 'p',
      fields: [
        { key: 'name', label: '教师姓名', type: 'text' },
        { key: 'courses', label: '任教科目（多个用顿号或逗号分隔）', type: 'courses' },
        { key: 'note', label: '备注', type: 'text' }
      ],
      defaults: { name: '新教师', courses: [], note: '' }
    },
    rooms: {
      title: '考场列表', key: 'rooms', prefix: 'r',
      fields: [
        { key: 'name', label: '考场名称', type: 'text' },
        { key: 'capacity', label: '容量', type: 'number' }
      ],
      defaults: { name: '新考场', capacity: 50 }
    },
    slots: {
      title: '考试时段列表', key: 'slots', prefix: 't',
      fields: [
        { key: 'date', label: '日期', type: 'text' },
        { key: 'period', label: '节次名称', type: 'text' },
        { key: 'start', label: '开始', type: 'text' },
        { key: 'end', label: '结束', type: 'text' }
      ],
      defaults: { date: '2026-12-21', period: '上午 第1-2节', start: '08:00', end: '09:40' }
    }
  };

  const TT_DAYS = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];
  const _periodNum = (p) => { const m = String(p || '').match(/\d+/); return m ? parseInt(m[0], 10) : 999; };
  const _daySort = (d) => { const i = TT_DAYS.indexOf(d); return i < 0 ? 99 : i; };

  function renderTimetable() {
    const cls = Object.fromEntries(state.classes.map(x => [String(x.id), x]));
    const sub = Object.fromEntries(state.subjects.map(x => [String(x.id), x]));
    const tea = Object.fromEntries((state.teachers || []).map(x => [String(x.id), x]));
    const list = state.timetable || [];

    const isTeacher = ttView === 'teacher';
    const arr = isTeacher ? (state.teachers || []) : state.classes;
    let rawFilter = isTeacher ? ttTeacherFilter : ttClassFilter;
    // 失效筛选重置（'__all__' 表示合并总览，保留）
    if (rawFilter && rawFilter !== '__all__' && !arr.some(x => String(x.id) === rawFilter)) rawFilter = '';
    // 默认展示单个教师/班级的一张课表（对齐参照图），未选择时取第一位
    const filterId = (!rawFilter && arr.length) ? String(arr[0].id) : rawFilter;
    const showAll = filterId === '__all__';
    const shown = (!filterId || showAll) ? list : list.filter(w => String(isTeacher ? w.teacherId : w.classId) === filterId);

    // 节次、星期完全按数据自适应
    const periods = Array.from(new Set(shown.map(w => String(w.period || '').trim()).filter(Boolean)))
      .sort((a, b) => _periodNum(a) - _periodNum(b) || a.localeCompare(b, 'zh'));
    const days = Array.from(new Set(shown.map(w => String(w.day || '').trim()).filter(Boolean)))
      .sort((a, b) => _daySort(a) - _daySort(b) || a.localeCompare(b, 'zh'));

    const viewTabs = `<div class="tt-view-switch">
      <button class="tt-view-btn ${isTeacher ? 'active' : ''}" data-tt-view="teacher">教师课表</button>
      <button class="tt-view-btn ${!isTeacher ? 'active' : ''}" data-tt-view="class">班级课表</button>
    </div>`;

    // 先列具体教师/班级（默认选中第一位），最后才是“合并总览”可选项
    let filterOptions = arr.map(x =>
        `<option value="${esc(x.id)}" ${String(filterId) === String(x.id) ? 'selected' : ''}>${esc(x.name)}</option>`).join('') +
      `<option value="__all__" ${showAll ? 'selected' : ''}>全部${isTeacher ? '教师' : '班级'}（合并总览）</option>`;

    // 标题：仿参照图“教师名(N节)”
    let titleText = isTeacher ? '教师课表' : '班级课表';
    if (filterId && filterId !== '__all__') {
      const picked = arr.find(x => String(x.id) === filterId);
      if (picked) titleText = `${picked.name}(${shown.length}节)`;
    } else if (showAll) {
      titleText = `全校${isTeacher ? '教师' : '班级'}课表（合并总览）`;
    }

    let html = `<div class="table-toolbar">
      <h3>${esc(titleText)}　<span style="color:var(--muted);font-weight:400;font-size:12px">全校共 ${list.length} 节</span></h3>
      <div class="tt-filter">
        ${viewTabs}
        <select id="${isTeacher ? 'ttTeacherFilter' : 'ttClassFilter'}" aria-label="筛选">${filterOptions}</select>
        <button class="btn primary" data-add-row="timetable">新增一节</button>
      </div>
    </div>`;
    html += '<p class="tt-edit-note">' +
      (isTeacher
        ? '默认展示一位教师的个人课表（仿学校纸质课表），单元格为“科目(班级)”。用上方下拉切换教师，或点“班级课表”看某个班；如需全校汇总可选“合并总览”。'
        : '默认展示一个班的课表，单元格为“科目 / 任课教师”。用上方下拉切换班级，或点“教师课表”看某位教师；如需全校汇总可选“合并总览”。') +
      ' 节次与星期按导入内容自动显示。</p>';

    if (!shown.length) {
      html += '<div class="table-empty">暂无课程表数据。点击“新增一节”录入，或到“导入导出”页下载课程表模板批量导入（支持学校常用的矩阵式课表）。</div>';
      $('#dataTable').innerHTML = html;
      return;
    }

    // 一次分组建索引：key = 节次||星期，避免每个单元格全量 filter（大数据量下极慢）
    const cellIndex = Object.create(null);
    for (const w of shown) {
      const key = String(w.period || '').trim() + '||' + w.day;
      (cellIndex[key] || (cellIndex[key] = [])).push(w);
    }
    html += '<table class="tt-matrix"><thead><tr><th style="width:92px">时间 / 节次</th>' +
      days.map(d => `<th>${esc(d)}</th>`).join('') + '</tr></thead><tbody>';
    periods.forEach(p => {
      html += `<tr><th>${esc(p)}</th>`;
      days.forEach(d => {
        const cells = cellIndex[String(p).trim() + '||' + d] || [];
        if (!cells.length) { html += '<td><div class="tt-cell tt-empty">·</div></td>'; return; }
        // 合并总览时每格可能十几条，限制显示条数并把表格高度锁死，避免撑爆/卡顿
        const MAX = showAll ? 3 : 6;
        const cellHtml = cells.slice(0, MAX).map(w => {
          const s = sub[String(w.subjectId)] || {}, t = tea[String(w.teacherId)] || {}, c = cls[String(w.classId)] || {};
          const color = s.color || '#5b8def';
          // 教师视角显示“科目(班级)”，班级视角显示“科目 / 教师”
          const second = isTeacher
            ? (c.name ? `(${c.name})` : '')
            : (t.name || '未指定教师');
          return `<div class="tt-cell" data-tt-edit="${esc(w.id)}" style="--accent:${esc(color)}">
            <span class="tt-sub">${esc(s.name || '未设科目')}</span>
            <span class="tt-teacher">${esc(second)}</span>
            ${w.room ? `<span class="tt-room">${esc(w.room)}</span>` : ''}
          </div>`;
        }).join('');
        const more = cells.length > MAX ? `<div class="tt-cell-more">+${cells.length - MAX} 节</div>` : '';
        html += `<td>${cellHtml}${more}</td>`;
      });
      html += '</tr>';
    });
    html += '</tbody></table>';

    // 明细编辑表：数据量大时默认只渲染前 60 条，可展开全部，避免一次性生成数万个下拉选项
    const LIMIT = 60;
    const visible = ttShowAll ? shown : shown.slice(0, LIMIT);
    const optCache = {};
    const optHtml = (key, arr) => {
      if (!optCache[key]) optCache[key] = arr.map(x => `<option value="${esc(x.id)}">${esc(x.name)}</option>`).join('');
      return optCache[key];
    };
    const selectWith = (htmlOpts, sel) => htmlOpts.replace(
      new RegExp('value="' + String(sel).replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '"'),
      m => m + ' selected');
    const dayOptsBase = TT_DAYS.map(d => `<option value="${esc(d)}">${esc(d)}</option>`).join('');
    const clsOpts = optHtml('c', state.classes), subOpts = optHtml('s', state.subjects), teaOpts = optHtml('t', state.teachers || []);

    html += '<div class="tt-legend">下面是可编辑的逐节明细（修改后自动保存），共 ' + shown.length + ' 节。' +
      (shown.length > LIMIT
        ? ` <button class="btn ghost" data-tt-expand="${ttShowAll ? 'less' : 'all'}">${ttShowAll ? '收起' : '显示全部 ' + shown.length + ' 节'}</button>`
        : '') + '</div>';
    html += '<table class="data-table" style="margin-top:8px"><thead><tr>' +
      ['星期', '节次', '班级', '科目', '教师', '教室', ''].map(h => `<th>${h}</th>`).join('') + '</tr></thead><tbody>';
    visible.forEach(w => {
      const daySel = `<option value="">未指定</option>` + selectWith(dayOptsBase, w.day);
      html += `<tr>
        <td><select class="cell-input" data-row="timetable" data-id="${esc(w.id)}" data-key="day">${daySel}</select></td>
        <td><input class="cell-input" data-row="timetable" data-id="${esc(w.id)}" data-key="period" value="${esc(w.period || '')}"></td>
        <td><select class="cell-input" data-row="timetable" data-id="${esc(w.id)}" data-key="classId"><option value="">未指定</option>${selectWith(clsOpts, w.classId)}</select></td>
        <td><select class="cell-input" data-row="timetable" data-id="${esc(w.id)}" data-key="subjectId">${selectWith(subOpts, w.subjectId)}</select></td>
        <td><select class="cell-input" data-row="timetable" data-id="${esc(w.id)}" data-key="teacherId"><option value="">未指定</option>${selectWith(teaOpts, w.teacherId)}</select></td>
        <td><input class="cell-input" data-row="timetable" data-id="${esc(w.id)}" data-key="room" value="${esc(w.room || '')}"></td>
        <td><button class="row-delete" data-delete-row="timetable" data-id="${esc(w.id)}" title="删除">删除</button></td>
      </tr>`;
    });
    if (!ttShowAll && shown.length > LIMIT) {
      html += `<tr><td colspan="7" style="text-align:center;color:var(--muted)">… 其余 ${shown.length - LIMIT} 节已折叠，点上方“显示全部”查看</td></tr>`;
    }
    html += '</tbody></table>';
    $('#dataTable').innerHTML = html;
  }

  function renderData() {
    $$('.tab').forEach(t => t.classList.toggle('active', t.dataset.tab === dataTab));
    if (dataTab === 'timetable') { renderTimetable(); return; }
    const conf = DATA_CONF[dataTab];
    const items = state[conf.key];
    let html = `<div class="table-toolbar"><h3>${conf.title}（${items.length} 条）</h3><button class="btn primary" data-add-row="${conf.key}">新增一行</button></div>`;
    if (!items.length) {
      html += '<div class="table-empty">暂无数据，点击“新增一行”开始录入。</div>';
    } else {
      html += '<table class="data-table"><thead><tr>' + conf.fields.map(f => `<th>${f.label}</th>`).join('') + '<th style="width:60px">操作</th></tr></thead><tbody>';
      items.forEach(item => {
        html += '<tr>';
        conf.fields.forEach(f => {
          let raw = item[f.key] === undefined ? '' : item[f.key];
          if (f.type === 'courses') raw = Array.isArray(raw) ? raw.join('、') : raw;
          const val = esc(raw);
          if (f.type === 'color') {
            html += `<td><input class="cell-input" type="color" style="width:52px;padding:2px;height:30px" data-row="${conf.key}" data-id="${esc(item.id)}" data-key="${f.key}" value="${val}"></td>`;
          } else {
            html += `<td><input class="cell-input" type="${f.type === 'courses' ? 'text' : f.type}" data-ftype="${f.type}" data-row="${conf.key}" data-id="${esc(item.id)}" data-key="${f.key}" value="${val}"></td>`;
          }
        });
        html += `<td><button class="row-delete" data-delete-row="${conf.key}" data-id="${esc(item.id)}" title="删除">删除</button></td></tr>`;
      });
      html += '</tbody></table>';
    }
    $('#dataTable').innerHTML = html;
  }

  function renderRules() {
    const r = rules();
    const rows = [
      { key: 'maxExamsPerDay', label: '每班每天最多考试科目', hint: '自动排考会严格控制同一班级一天内的考试数量。', control: `<input type="number" min="1" max="8" value="${r.maxExamsPerDay}" data-rule="maxExamsPerDay"> 科` },
      { key: 'minGapSlots', label: '同班两考最小间隔时段数', hint: '0 表示允许连考；1 表示两场考试之间至少空一个时段。', control: `<input type="number" min="0" max="10" value="${r.minGapSlots}" data-rule="minGapSlots"> 个时段` },
      { key: 'allowSameDay', label: '允许同一天多科', hint: '关闭后，同一班级每天最多只能安排一场考试（以上限为准）。', control: `<label class="switch"><input type="checkbox" data-rule="allowSameDay" ${r.allowSameDay ? 'checked' : ''}><span></span></label>` },
      { key: 'seed', label: '排考随机种子', hint: '相同种子与相同数据会得到相同结果；换一种排法会改变该值。', control: `<input type="number" min="0" value="${r.seed}" data-rule="seed">` }
    ];
    $('#rulesForm').innerHTML = rows.map(row => `<div class="rule-row">
      <div class="rule-main"><label>${row.label}</label><p>${row.hint}</p></div>
      <div class="rule-control">${row.control}</div></div>`).join('');
  }

  function markSaved() {
    const el = $('#saveIndicator');
    el.textContent = '已自动保存';
    el.className = 'save-indicator saved';
    setSaveStatus('saved', '本地已保存');
  }

  // 自动保存防抖：连续输入/拖动时合并为一次跨进程写盘，避免每一下都“慢半拍”
  let _saveTimer = null;
  let _saveToken = 0;
  function scheduleSave(immediate) {
    const token = ++_saveToken;
    const el = $('#saveIndicator');
    el.textContent = '保存中…';
    el.className = 'save-indicator saving';
    setSaveStatus('saving', '保存中…');
    const write = async () => {
      const snapshot = JSON.stringify(state);
      try {
        const res = await call('autosave', snapshot);
        if (token !== _saveToken) return; // 已有更新的改动，忽略这次过期结果
        if (!res.ok) throw new Error(res.error || '保存失败');
        markSaved();
      } catch (e) {
        if (token !== _saveToken) return;
        el.textContent = '保存失败';
        setSaveStatus('error', '保存失败');
        toast('自动保存失败：' + e.message, 'error');
      }
    };
    if (_saveTimer) clearTimeout(_saveTimer);
    if (immediate) write();
    else _saveTimer = setTimeout(write, 350);
  }

  async function commit(message, immediate) {
    renderAll();
    scheduleSave(!!immediate);
    if (message) toast(message, 'success');
  }

  /* ---------- 弹窗 ---------- */
  function openModal(title, bodyHtml, onOk) {
    const root = $('#modalRoot');
    root.innerHTML = `<div class="modal-backdrop"><div class="modal">
      <div class="modal-header">${esc(title)}</div>
      <div class="modal-body">${bodyHtml}</div>
      <div class="modal-footer"><button class="btn ghost" data-modal="cancel">取消</button><button class="btn primary" data-modal="ok">确定</button></div>
    </div></div>`;
    const close = () => { root.innerHTML = ''; };
    $('[data-modal="cancel"]', root).onclick = close;
    $('[data-modal="ok"]', root).onclick = () => { if (onOk(root) !== false) close(); };
    $('.modal-backdrop', root).onclick = (e) => { if (e.target.classList.contains('modal-backdrop')) close(); };
  }

  function quickAdd(slotId, roomId) {
    if (!state.classes.length || !state.subjects.length) {
      toast('请先添加班级和科目', 'error'); return;
    }
    const options = (arr) => arr.map(x => `<option value="${esc(x.id)}">${esc(x.name)}</option>`).join('');
    openModal('手动添加考试',
      `<div class="field"><label>班级</label><select id="qaClass">${options(state.classes)}</select></div>
       <div class="field"><label>科目</label><select id="qaSubject">${options(state.subjects)}</select></div>`,
      (root) => {
        const cid = $('#qaClass', root).value, sid = $('#qaSubject', root).value;
        const exists = state.assignments.some(a => String(a.classId) === String(cid) && String(a.subjectId) === String(sid));
        if (exists) { toast('该班级的这科考试已安排，请先删除原安排', 'error'); return false; }
        state.assignments.push({ id: uid('a'), classId: cid, subjectId: sid, roomId: roomId, slotId: slotId, locked: false });
        commit('已添加考试安排', true);
      });
  }

  /* ---------- 动作 ---------- */
  async function doAction(action) {
    try {
      switch (action) {
        case 'new':
          if (!confirm('新建项目会清空当前数据，确定继续吗？（建议先另存为备份）')) return;
          state = emptyState(); selectedId = null; commit('已新建空白项目', true); break;
        case 'open': {
          const res = await call('openProject');
          if (res.cancel) return;
          if (!res.ok) throw new Error(res.error || '打开失败');
          state = res.state; state.timetable = state.timetable || [];
          ttClassFilter = ''; ttTeacherFilter = '';
          selectedId = null; commit('已打开项目：' + state.projectName, true); break;
        }
        case 'saveAs': {
          const res = await call('saveProjectAs', JSON.stringify(state));
          if (res.cancel) return;
          if (!res.ok) throw new Error(res.error || '保存失败');
          toast('项目已保存到：' + res.path, 'success'); break;
        }
        case 'export': {
          const res = await call('exportExcel', JSON.stringify(state));
          if (res.cancel) return;
          if (!res.ok) throw new Error(res.error || '导出失败');
          toast('Excel 已导出：' + res.path, 'success'); break;
        }
        case 'template': {
          const res = await call('downloadTemplate');
          if (res.cancel) return;
          if (!res.ok) throw new Error(res.error || '下载失败');
          toast('模板已保存：' + res.path, 'success'); break;
        }
        case 'import': {
          const res = await call('importExcel');
          if (res.cancel) return;
          if (!res.ok) throw new Error(res.error || '导入失败');
          state.classes = res.state.classes;
          state.subjects = res.state.subjects;
          state.rooms = res.state.rooms;
          state.slots = res.state.slots;
          state.teachers = res.state.teachers || [];
          state.timetable = res.state.timetable || [];
          state.projectName = res.state.projectName;
          const ids = {
            classId: new Set(res.state.classes.map(x => String(x.id))),
            subjectId: new Set(res.state.subjects.map(x => String(x.id))),
            roomId: new Set(res.state.rooms.map(x => String(x.id))),
            slotId: new Set(res.state.slots.map(x => String(x.id)))
          };
          const before = state.assignments.length;
          state.assignments = state.assignments.filter(a =>
            ids.classId.has(String(a.classId)) && ids.subjectId.has(String(a.subjectId)) &&
            ids.roomId.has(String(a.roomId)) && ids.slotId.has(String(a.slotId)));
          selectedId = null;
          const dropped = before - state.assignments.length;
          commit(dropped ? `基础数据已导入，已清理 ${dropped} 条失效安排` : '基础数据已导入，请检查后重新排考', true); break;
        }
        case 'teacherTemplate': {
          const res = await call('downloadTeacherTemplate');
          if (res.cancel) return;
          if (!res.ok) throw new Error(res.error || '下载失败');
          toast('教师模板已保存：' + res.path, 'success'); break;
        }
        case 'timetableTemplate': {
          const res = await call('downloadTimetableTemplate');
          if (res.cancel) return;
          if (!res.ok) throw new Error(res.error || '下载失败');
          toast('课程表模板已保存：' + res.path, 'success'); break;
        }
        case 'importTeachers': {
          const res = await call('importTeachers', JSON.stringify(state));
          if (res.cancel) return;
          if (!res.ok) throw new Error(res.error || '导入教师失败');
          const beforeSubs = new Set(state.subjects.map(x => String(x.name)));
          state.teachers = res.state.teachers || [];
          state.subjects = res.state.subjects || [];
          const added = state.subjects.filter(s => !beforeSubs.has(String(s.name))).length;
          commit(`已导入 ${state.teachers.length} 位教师${added ? `，并补录 ${added} 个科目` : ''}`, true); break;
        }
        case 'importTimetable': {
          const res = await call('importTimetable', JSON.stringify(state));
          if (res.cancel) return;
          if (!res.ok) throw new Error(res.error || '导入课程表失败');
          const before = {
            classes: new Set(state.classes.map(x => String(x.name))),
            subjects: new Set(state.subjects.map(x => String(x.name))),
            teachers: new Set((state.teachers || []).map(x => String(x.name)))
          };
          state.timetable = res.state.timetable || [];
          state.classes = res.state.classes || [];
          state.subjects = res.state.subjects || [];
          state.teachers = res.state.teachers || [];
          const add = (beforeSet, arr) => arr.filter(x => !beforeSet.has(String(x.name))).length;
          const c = add(before.classes, state.classes), s = add(before.subjects, state.subjects), t = add(before.teachers, state.teachers);
          dataTab = 'timetable';
          commit(`已导入 ${state.timetable.length} 节课${(c || s || t) ? `，补录 ${c} 班 / ${s} 科 / ${t} 师` : ''}`, true); break;
        }
        case 'schedule': {
          if (!state.classes.length || !state.subjects.length || !state.rooms.length || !state.slots.length) {
            toast('请先补全班级、科目、考场、时间段数据', 'error'); return;
          }
          toast('正在排考…');
          const res = await call('autoSchedule', JSON.stringify(state));
          if (!res.ok) throw new Error(res.error || '排考失败');
          state.assignments = res.assignments;
          selectedId = null;
          commit(null, true);
          toast(res.message, res.unscheduled && res.unscheduled.length ? 'error' : 'success');
          break;
        }
        case 'check':
          recompute(); renderAll();
          toast(conflicts.length ? `检查完成：发现 ${conflicts.length} 处冲突` : '检查完成：没有冲突',
                conflicts.length ? 'error' : 'success');
          break;
        case 'clear':
          if (!confirm('确定清空所有考试安排吗？基础数据会保留。')) return;
          state.assignments = []; selectedId = null; commit('已清空考试安排', true); break;
        case 'clearSample':
          if (!confirm('确定清空所有基础数据和考试安排吗？此操作不可撤销。')) return;
          state.classes = []; state.subjects = []; state.teachers = []; state.timetable = [];
          state.rooms = []; state.slots = []; state.assignments = [];
          ttClassFilter = ''; ttTeacherFilter = ''; selectedId = null;
          commit('已清空全部数据', true); break;
        case 'reseed':
          state.rules.seed = (Number(rules().seed) || 0) + 1;
          commit('已更换随机种子，点击“一键自动排考”生成新方案', true); break;
        default: break;
      }
    } catch (e) {
      toast(e.message || '操作失败', 'error');
    }
  }
  window.appAction = doAction;

  /* ---------- 事件绑定 ---------- */
  function switchPage(page) {
    currentPage = page;
    $$('.nav-item').forEach(n => n.classList.toggle('active', n.dataset.page === page));
    ['board', 'data', 'rules', 'io'].forEach(p => $('#page-' + p).classList.toggle('hidden', p !== page));
  }

  function wireEvents() {
    document.addEventListener('click', (e) => {
      const actionBtn = e.target.closest('[data-action]');
      if (actionBtn) { doAction(actionBtn.dataset.action); return; }
      const nav = e.target.closest('.nav-item');
      if (nav) { switchPage(nav.dataset.page); return; }
      const tab = e.target.closest('.tab');
      if (tab) { dataTab = tab.dataset.tab; renderData(); return; }
      const viewBtn = e.target.closest('[data-tt-view]');
      if (viewBtn) { ttView = viewBtn.dataset.ttView; renderTimetable(); return; }
      const expandBtn = e.target.closest('[data-tt-expand]');
      if (expandBtn) { ttShowAll = expandBtn.dataset.ttExpand === 'all'; renderTimetable(); return; }
      const add = e.target.closest('[data-add-row]');
      if (add) {
        if (add.dataset.addRow === 'timetable') {
          if (!state.classes.length || !state.subjects.length) {
            toast('请先在“班级”和“科目”里添加数据', 'error'); return;
          }
          const cid = (ttClassFilter && ttClassFilter !== '__all__') ? ttClassFilter : state.classes[0].id;
          const tid = (ttTeacherFilter && ttTeacherFilter !== '__all__') ? ttTeacherFilter : ((state.teachers || [])[0]?.id || '');
          state.timetable = state.timetable || [];
          state.timetable.push({
            id: uid('w'), day: '周一', period: '第1节',
            classId: cid, subjectId: state.subjects[0].id, teacherId: tid, room: ''
          });
          commit('已新增一节课', true);
          return;
        }
        const conf = DATA_CONF[add.dataset.addRow];
        const item = Object.assign({ id: uid(conf.prefix) }, conf.defaults);
        state[conf.key].push(item);
        commit('已新增一行', true);
        return;
      }
      const del = e.target.closest('[data-delete-row]');
      if (del) {
        const key = del.dataset.deleteRow, id = del.dataset.id;
        if (key === 'timetable') {
          if (!confirm('确定删除这节课吗？')) return;
          state.timetable = state.timetable.filter(x => String(x.id) !== String(id));
          commit('已删除一节课', true);
          return;
        }
        if (!confirm('确定删除这一行吗？相关的考试安排也会一并删除。')) return;
        state[key] = state[key].filter(x => String(x.id) !== String(id));
        const field = { classes: 'classId', subjects: 'subjectId', rooms: 'roomId', slots: 'slotId' }[key];
        state.assignments = state.assignments.filter(a => String(a[field]) !== String(id));
        selectedId = null;
        commit('已删除', true);
      }
    });

    $('#projectName').addEventListener('change', (e) => {
      state.projectName = e.target.value.trim() || '未命名排考项目';
      call('setTitle', state.projectName).catch(() => {});
      commit();
    });

    $('#filterClass').addEventListener('change', renderBoard);

    $('#dataTable').addEventListener('change', (e) => {
      if (e.target.id === 'ttTeacherFilter') { ttTeacherFilter = e.target.value; renderTimetable(); return; }
      if (e.target.id === 'ttClassFilter') { ttClassFilter = e.target.value; renderTimetable(); return; }
      const input = e.target.closest('[data-row]');
      if (!input) return;
      const item = state[input.dataset.row].find(x => String(x.id) === String(input.dataset.id));
      if (!item) return;
      const key = input.dataset.key;
      if (input.dataset.ftype === 'courses') {
        item[key] = input.value.split(/[,，、;；/]/).map(x => x.trim()).filter(Boolean);
      } else {
        item[key] = input.type === 'number' ? Number(input.value) : input.value;
      }
      commit();
    });

    // 点击周课表矩阵中有课单元格：定位并高亮对应明细行
    $('#dataTable').addEventListener('click', (e) => {
      const cell = e.target.closest('[data-tt-edit]');
      if (!cell) return;
      const id = cell.dataset.ttEdit;
      const row = Array.from(document.querySelectorAll('#dataTable tr'))
        .find(tr => { const inp = tr.querySelector('[data-row="timetable"]'); return inp && String(inp.dataset.id) === String(id); });
      if (row) {
        row.scrollIntoView({ block: 'center', behavior: 'smooth' });
        row.style.background = '#fff6d9';
        setTimeout(() => { row.style.background = ''; }, 1600);
      }
    });

    $('#rulesForm').addEventListener('change', (e) => {
      const el = e.target.closest('[data-rule]');
      if (!el) return;
      const key = el.dataset.rule;
      state.rules[key] = el.type === 'checkbox' ? el.checked : Number(el.value);
      commit();
    });

    const board = $('#boardScroll');
    board.addEventListener('dragstart', (e) => {
      const card = e.target.closest('.exam-card');
      if (!card) return;
      e.dataTransfer.setData('text/plain', card.dataset.id);
      e.dataTransfer.effectAllowed = 'move';
    });
    board.addEventListener('dragover', (e) => {
      const cell = e.target.closest('.board-cell');
      if (!cell) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = 'move';
      cell.classList.add('drag-over');
    });
    board.addEventListener('dragleave', (e) => {
      const cell = e.target.closest('.board-cell');
      if (cell && (!e.relatedTarget || !cell.contains(e.relatedTarget))) cell.classList.remove('drag-over');
    });
    board.addEventListener('drop', (e) => {
      const cell = e.target.closest('.board-cell');
      if (!cell) return;
      e.preventDefault();
      cell.classList.remove('drag-over');
      const id = e.dataTransfer.getData('text/plain');
      const a = state.assignments.find(x => String(x.id) === String(id));
      if (!a) return;
      a.slotId = cell.dataset.slot;
      a.roomId = cell.dataset.room;
      selectedId = a.id;
      commit('已移动考试安排');
    });
    board.addEventListener('click', (e) => {
      const card = e.target.closest('.exam-card');
      if (card) { selectedId = card.dataset.id; renderBoard(); renderInspector(); return; }
      const add = e.target.closest('.cell-add');
      if (add) quickAdd(add.dataset.slot, add.dataset.room);
    });

    const inspector = $('#inspector');
    inspector.addEventListener('change', (e) => {
      const el = e.target.closest('[data-inspector]');
      if (!el) return;
      const a = state.assignments.find(x => String(x.id) === String(selectedId));
      if (!a) return;
      a[el.dataset.inspector] = el.value;
      commit('已更新考试安排');
    });
    inspector.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-inspector-action]');
      if (!btn) return;
      const a = state.assignments.find(x => String(x.id) === String(selectedId));
      if (!a) return;
      if (btn.dataset.inspectorAction === 'lock') {
        a.locked = !a.locked; selectedId = a.id; commit(a.locked ? '已锁定，自动排考不会改动' : '已解除锁定');
      } else if (btn.dataset.inspectorAction === 'delete') {
        if (!confirm('确定删除这场考试安排吗？')) return;
        state.assignments = state.assignments.filter(x => String(x.id) !== String(selectedId));
        selectedId = null; commit('已删除考试安排', true);
      }
    });

    document.addEventListener('keydown', (e) => {
      if (!e.ctrlKey && !e.metaKey) return;
      const key = e.key.toLowerCase();
      if (key === 's') { e.preventDefault(); doAction('saveAs'); }
      else if (key === 'o') { e.preventDefault(); doAction('open'); }
      else if (key === 'e') { e.preventDefault(); doAction('export'); }
    });
  }

  /* ---------- 启动 ---------- */
  async function start() {
    wireEvents();
    startClock();
    try {
      const res = await call('getInitialState');
      if (!res.ok) throw new Error(res.error || '读取初始数据失败');
      state = res.state;
      state.timetable = state.timetable || [];
      appDir = res.appDir || '';
      renderAll();
      toast('已载入项目：' + state.projectName, 'success');
    } catch (e) {
      state = emptyState();
      renderAll();
      toast('初始化失败：' + e.message, 'error');
    }
  }

  if (window.qt && window.qt.webChannelTransport && typeof QWebChannel !== 'undefined') {
    new QWebChannel(window.qt.webChannelTransport, (channel) => {
      window.bridge = channel.objects.bridge;
      start();
    });
  } else {
    installMock();
    start();
  }
})();
