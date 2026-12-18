"""排考大师 V1.4 —— PySide6 桌面窗口 + 内嵌 Web 界面。"""
from __future__ import annotations

import json
import os
import sys
import traceback
from typing import Any

# 部分 Windows 环境下 QtWebEngine 的 GPU 沙箱初始化会失败，导致内嵌页面白屏；
# 这里统一使用软件渲染，保证界面稳定加载（不影响功能）。
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")

from PySide6.QtCore import QObject, Qt, QUrl, Slot
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend import excel_io, scheduler, storage  # noqa: E402

APP_TITLE = "排考大师 V1.4"


def resource_path(relative: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


def jdump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


class Bridge(QObject):
    """前端通过 QWebChannel 调用本机能力。"""

    def __init__(self, window: QMainWindow, view: QWebEngineView):
        super().__init__()
        self.window = window
        self.view = view

    @Slot(result=str)
    def getInitialState(self) -> str:
        return jdump({"ok": True, "state": storage.load_autosave(),
                      "appDir": storage.APP_DIR})

    @Slot(str, result=str)
    def autosave(self, json_str: str) -> str:
        try:
            storage.write_autosave(storage.normalize_state(json.loads(json_str)))
            return jdump({"ok": True})
        except Exception as exc:
            return jdump({"ok": False, "error": str(exc)})

    @Slot(result=str)
    def openProject(self) -> str:
        try:
            path, _ = QFileDialog.getOpenFileName(
                self.window, "打开排考项目", storage.APP_DIR,
                "排考项目 (*.json);;所有文件 (*.*)")
            if not path:
                return jdump({"cancel": True})
            return jdump({"ok": True, "state": storage.read_project(path), "path": path})
        except Exception as exc:
            return jdump({"ok": False, "error": str(exc)})

    @Slot(str, result=str)
    def saveProjectAs(self, json_str: str) -> str:
        try:
            path, _ = QFileDialog.getSaveFileName(
                self.window, "另存项目文件", os.path.join(storage.APP_DIR, "排考项目.json"),
                "排考项目 (*.json)")
            if not path:
                return jdump({"cancel": True})
            if not path.lower().endswith(".json"):
                path += ".json"
            storage.write_project(storage.normalize_state(json.loads(json_str)), path)
            return jdump({"ok": True, "path": path})
        except Exception as exc:
            return jdump({"ok": False, "error": str(exc)})

    @Slot(str, result=str)
    def autoSchedule(self, json_str: str) -> str:
        try:
            state = storage.normalize_state(json.loads(json_str))
            result = scheduler.auto_schedule(state)
            return jdump({"ok": True, **result})
        except Exception as exc:
            traceback.print_exc()
            return jdump({"ok": False, "error": str(exc)})

    @Slot(str, result=str)
    def exportExcel(self, json_str: str) -> str:
        try:
            state = storage.normalize_state(json.loads(json_str))
            default = os.path.join(storage.APP_DIR, "%s-考试安排.xlsx" % state.get("projectName", "排考"))
            path, _ = QFileDialog.getSaveFileName(self.window, "导出考试安排", default,
                                                  "Excel 工作簿 (*.xlsx)")
            if not path:
                return jdump({"cancel": True})
            if not path.lower().endswith(".xlsx"):
                path += ".xlsx"
            excel_io.export_excel(state, path)
            return jdump({"ok": True, "path": path})
        except Exception as exc:
            traceback.print_exc()
            return jdump({"ok": False, "error": str(exc)})

    @Slot(result=str)
    def importExcel(self) -> str:
        try:
            path, _ = QFileDialog.getOpenFileName(
                self.window, "导入基础数据", storage.APP_DIR, "Excel 工作簿 (*.xlsx)")
            if not path:
                return jdump({"cancel": True})
            return jdump({"ok": True, "state": excel_io.import_excel(path), "path": path})
        except Exception as exc:
            traceback.print_exc()
            return jdump({"ok": False, "error": str(exc)})

    @Slot(result=str)
    def downloadTemplate(self) -> str:
        try:
            path, _ = QFileDialog.getSaveFileName(
                self.window, "保存导入模板", os.path.join(storage.APP_DIR, "排考基础数据模板.xlsx"),
                "Excel 工作簿 (*.xlsx)")
            if not path:
                return jdump({"cancel": True})
            if not path.lower().endswith(".xlsx"):
                path += ".xlsx"
            excel_io.create_template(path)
            return jdump({"ok": True, "path": path})
        except Exception as exc:
            return jdump({"ok": False, "error": str(exc)})

    @Slot(result=str)
    def downloadTeacherTemplate(self) -> str:
        try:
            path, _ = QFileDialog.getSaveFileName(
                self.window, "保存全校教师模板",
                os.path.join(storage.APP_DIR, "全校教师导入模板.xlsx"),
                "Excel 工作簿 (*.xlsx)")
            if not path:
                return jdump({"cancel": True})
            if not path.lower().endswith(".xlsx"):
                path += ".xlsx"
            excel_io.create_teacher_template(path)
            return jdump({"ok": True, "path": path})
        except Exception as exc:
            return jdump({"ok": False, "error": str(exc)})

    @Slot(str, result=str)
    def importTeachers(self, json_str: str) -> str:
        try:
            path, _ = QFileDialog.getOpenFileName(
                self.window, "导入全校教师", storage.APP_DIR, "Excel 工作簿 (*.xlsx)")
            if not path:
                return jdump({"cancel": True})
            base = storage.normalize_state(json.loads(json_str))
            result = excel_io.import_teachers(path, base)
            return jdump({"ok": True, "state": result, "path": path})
        except Exception as exc:
            traceback.print_exc()
            return jdump({"ok": False, "error": str(exc)})

    @Slot(result=str)
    def downloadTimetableTemplate(self) -> str:
        try:
            path, _ = QFileDialog.getSaveFileName(
                self.window, "保存全校课程表模板", os.path.join(storage.APP_DIR, "全校课程表模板.xlsx"),
                "Excel 工作簿 (*.xlsx)")
            if not path:
                return jdump({"cancel": True})
            if not path.lower().endswith(".xlsx"):
                path += ".xlsx"
            excel_io.create_timetable_template(path)
            return jdump({"ok": True, "path": path})
        except Exception as exc:
            return jdump({"ok": False, "error": str(exc)})

    @Slot(str, result=str)
    def importTimetable(self, json_str: str) -> str:
        try:
            path, _ = QFileDialog.getOpenFileName(
                self.window, "导入全校课程表", storage.APP_DIR, "Excel 工作簿 (*.xlsx)")
            if not path:
                return jdump({"cancel": True})
            base = storage.normalize_state(json.loads(json_str))
            result = excel_io.import_timetable(path, base)
            return jdump({"ok": True, "state": result, "path": path})
        except Exception as exc:
            traceback.print_exc()
            return jdump({"ok": False, "error": str(exc)})

    @Slot(str)
    def setStatus(self, message: str) -> None:
        self.window.statusBar().showMessage(message)

    @Slot(str)
    def setTitle(self, title: str) -> None:
        self.window.setWindowTitle("%s - %s" % (title or "未命名项目", APP_TITLE))

    @Slot()
    def about(self) -> None:
        QMessageBox.information(
            self.window, "关于 " + APP_TITLE,
            "排考大师 V1.4\n\n"
            "支持班级/科目/考场/时间段管理、一键自动排考、拖拽微调、冲突检测、"
            "Excel 导入导出。\n\n"
            "数据自动保存在本地：\n%s" % storage.APP_DIR)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1480, 940)
        self.setMinimumSize(1100, 700)

        self.view = QWebEngineView()
        self.setCentralWidget(self.view)

        self.channel = QWebChannel()
        self.bridge = Bridge(self, self.view)
        self.channel.registerObject("bridge", self.bridge)
        self.view.page().setWebChannel(self.channel)

        menubar = self.menuBar()
        file_menu = menubar.addMenu("文件")
        file_menu.addAction("新建项目", lambda: self.js("appAction('new')"))
        file_menu.addAction("打开项目…", lambda: self.js("appAction('open')"))
        file_menu.addSeparator()
        file_menu.addAction("另存为…", lambda: self.js("appAction('saveAs')"))
        file_menu.addAction("导出 Excel…", lambda: self.js("appAction('export')"))
        file_menu.addSeparator()
        file_menu.addAction("退出", self.close)
        edit_menu = menubar.addMenu("操作")
        edit_menu.addAction("一键自动排考", lambda: self.js("appAction('schedule')"))
        edit_menu.addAction("检查冲突", lambda: self.js("appAction('check')"))
        help_menu = menubar.addMenu("帮助")
        help_menu.addAction("关于", self.bridge.about)

        self.statusBar().showMessage("就绪")
        html_path = resource_path(os.path.join("ui", "index.html"))
        self.view.load(QUrl.fromLocalFile(html_path))

    def js(self, code: str) -> None:
        self.view.page().runJavaScript(
            "if (typeof window.appAction === 'function') { %s }" % code)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setStyle("Fusion")
    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
