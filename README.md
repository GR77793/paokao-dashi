# 排考大师

一款面向学校的本地桌面排考软件，支持一键自动排考、手动拖拽调整、冲突检测，以及全校教师与周课表的 Excel 导入导出。

## 功能特性

- **排考看板**：一键生成初稿，卡片拖拽微调，冲突实时高亮；底部状态栏显示保存状态、数据概览、排考进度、冲突健康度与时钟。
- **基础数据**：班级、科目、教师（含任教科目）、周课表、考场、时间段的可视化维护。
- **规则设置**：每日考试上限、同日最小间隔、考场容量匹配等硬性规则。
- **Excel 导入导出**：基础数据模板、独立教师模板、矩阵式周课表模板；导出含总表、班级考试表、考场安排表、教师任课表、周课表及每位教师的矩阵课表。
- **本地保存**：数据自动保存到本机，不上传网络；支持 JSON 项目备份与恢复。

## 技术栈

- Python 3.13 + PySide6（原生窗口）
- QtWebEngine + QWebChannel（内嵌 HTML/CSS/JS 界面与前后端桥接）
- openpyxl（Excel 读写）
- PyInstaller（打包为单文件 exe）

## 运行方式

源码运行（需安装 Python 3.13 及依赖 PySide6、openpyxl）：

```bat
run.bat
```

重新打包 exe：

```bat
build.bat
```

生成的可执行文件位于 `dist/排考大师.exe`。

## 数据目录

本地自动保存路径：`%APPDATA%\排考大师\autosave.json`

## 目录结构

```
app.py              Qt 入口、桥接、文件对话框
backend/
  scheduler.py      排考算法与冲突检测
  storage.py        数据结构与本地保存
  excel_io.py       Excel 模板、导入、导出
ui/
  index.html        主界面结构
  styles.css        视觉样式
  app.js            前端状态与交互
run.bat / build.bat  运行与打包脚本
```
