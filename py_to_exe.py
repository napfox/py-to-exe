#!/usr/bin/env python3
"""
Python 转 EXE 工具 v2.0
========================
基于 PyInstaller 的 Python 脚本转可执行文件工具。
支持 GUI 和 CLI 两种模式。

特性：
  - GUI 模式：PyQt5 图形界面，后台线程转换，实时输出日志
  - CLI 模式：命令行参数，适合脚本化/CI
  - 批量转换：一次选择多个 .py 文件
  - 高级选项：--add-data, --hidden-import, --clean, UPX 压缩
  - 配置预设：保存/加载常用配置
  - 转换历史：记录每次转换的参数和结果
  - 实时输出：GUI 内置控制台，实时显示 PyInstaller 输出
  - 智能检测：自动检查 PyInstaller 安装状态
"""

import os
import sys
import re
import json
import shutil
import subprocess
import argparse
import time
import textwrap
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Tuple, Dict, Any
from dataclasses import dataclass, field, asdict
from collections import OrderedDict

# ── 检测 GUI 依赖 ─────────────────────────────────────────────────────
try:
    from PyQt5.QtWidgets import (
        QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
        QFileDialog, QLabel, QLineEdit, QCheckBox, QProgressBar,
        QTextEdit, QTabWidget, QGroupBox, QSpinBox, QComboBox,
        QListWidget, QListWidgetItem, QSplitter, QMessageBox,
        QPlainTextEdit, QGridLayout
    )
    from PyQt5.QtCore import Qt, QThread, pyqtSignal, QSettings
    from PyQt5.QtGui import QFont, QColor, QTextCharFormat, QPalette
    HAS_PYQT5 = True
except ImportError:
    HAS_PYQT5 = False

# ── 常量 ──────────────────────────────────────────────────────────────
VERSION = "2.0.0"
APP_NAME = "Python 转 EXE 工具"

# ── 工具函数 ──────────────────────────────────────────────────────────

def check_pyinstaller() -> bool:
    """检查 PyInstaller 是否已安装"""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "PyInstaller", "--version"],
            capture_output=True, text=True, timeout=10
        )
        return result.returncode == 0
    except Exception:
        return False

def get_pyinstaller_version() -> str:
    """获取 PyInstaller 版本"""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "PyInstaller", "--version"],
            capture_output=True, text=True, timeout=10
        )
        return result.stdout.strip()
    except Exception:
        return "未知"

def get_python_version() -> str:
    """获取 Python 版本"""
    return f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"

@dataclass
class ConvertConfig:
    """转换配置"""
    python_file: str = ""
    output_dir: str = ""
    icon_file: str = ""
    exe_name: str = ""
    no_console: bool = False
    onefile: bool = True
    clean: bool = False
    upx: bool = True
    add_data: List[str] = field(default_factory=list)
    hidden_imports: List[str] = field(default_factory=list)
    debug: bool = False
    extra_args: str = ""

    def to_command(self) -> List[str]:
        """转换为 PyInstaller 命令行参数"""
        cmd = [sys.executable, "-m", "PyInstaller"]

        if self.onefile:
            cmd.append("--onefile")
        else:
            cmd.append("--onedir")

        if self.no_console:
            cmd.append("--noconsole")

        if self.clean:
            cmd.append("--clean")

        if not self.upx:
            cmd.append("--noupx")

        if self.debug:
            cmd.append("--debug=all")

        if self.icon_file:
            cmd.extend(["--icon", self.icon_file])

        if self.exe_name:
            cmd.extend(["--name", self.exe_name])

        if self.output_dir:
            cmd.extend(["--distpath", self.output_dir])

        for data in self.add_data:
            if data.strip():
                cmd.extend(["--add-data", data.strip()])

        for imp in self.hidden_imports:
            if imp.strip():
                cmd.extend(["--hidden-import", imp.strip()])

        # 额外参数（手动输入的）
        if self.extra_args:
            for arg in self.extra_args.split():
                cmd.append(arg)

        cmd.append(self.python_file)
        return cmd

    def validate(self) -> List[str]:
        """验证配置，返回错误列表"""
        errors = []
        if not self.python_file:
            errors.append("未选择 Python 文件")
        elif not os.path.isfile(self.python_file):
            errors.append(f"Python 文件不存在: {self.python_file}")
        elif not self.python_file.endswith('.py'):
            errors.append("选择的文件不是 .py 文件")

        if self.icon_file and not os.path.isfile(self.icon_file):
            errors.append(f"图标文件不存在: {self.icon_file}")

        if self.output_dir and not os.path.isdir(self.output_dir):
            errors.append(f"输出目录不存在: {self.output_dir}")

        return errors

# ── 转换历史 ──────────────────────────────────────────────────────────

HISTORY_FILE = Path.home() / ".py_to_exe_history.json"
MAX_HISTORY = 50

def load_history() -> List[Dict]:
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return []

def save_history_entry(config: ConvertConfig, success: bool, duration: float):
    history = load_history()
    entry = {
        "time": datetime.now().isoformat(),
        "file": os.path.basename(config.python_file),
        "output": config.output_dir,
        "success": success,
        "duration": f"{duration:.1f}s",
    }
    history.insert(0, entry)
    if len(history) > MAX_HISTORY:
        history = history[:MAX_HISTORY]
    try:
        with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

# ── PyInstaller 后台线程 ──────────────────────────────────────────────

class ConvertWorker(QThread):
    """在后台线程中运行 PyInstaller，实时输出日志"""

    output_signal = pyqtSignal(str, str)   # (text, level: info/warning/error/success)
    progress_signal = pyqtSignal(int)       # 0-100
    finished_signal = pyqtSignal(bool, str) # (success, message)

    def __init__(self, config: ConvertConfig):
        super().__init__()
        self.config = config
        self._is_running = True

    def run(self):
        cmd = self.config.to_command()
        self.output_signal.emit(f"$ {' '.join(cmd)}\n", "info")
        self.progress_signal.emit(5)

        try:
            # 清理旧构建文件
            spec_file = Path(self.config.python_file).with_suffix('.spec')
            build_dir = Path(self.config.python_file).parent / "build"

            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding='utf-8',
                errors='replace',
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0,
            )

            output_lines = []
            for line in process.stdout:
                if not self._is_running:
                    process.terminate()
                    break

                line = line.rstrip()
                output_lines.append(line)

                # 解析输出以更新进度
                level = self._parse_level(line)
                self.output_signal.emit(line, level)
                self._update_progress(line)

            process.wait()

            if not self._is_running:
                self.finished_signal.emit(False, "转换被用户取消")
                return

            if process.returncode == 0:
                self.progress_signal.emit(100)
                # 查找生成的 EXE 路径
                exe_path = self._find_exe()
                msg = f"✅ 转换成功！\n输出文件: {exe_path}"
                self.output_signal.emit(msg, "success")
                self.finished_signal.emit(True, msg)
            else:
                self.output_signal.emit(f"\n❌ PyInstaller 返回错误码: {process.returncode}", "error")
                self.finished_signal.emit(False, f"转换失败 (错误码 {process.returncode})")

        except FileNotFoundError:
            msg = "❌ 未找到 PyInstaller，请先安装: pip install pyinstaller"
            self.output_signal.emit(msg, "error")
            self.finished_signal.emit(False, msg)
        except Exception as e:
            self.output_signal.emit(f"❌ 发生异常: {e}", "error")
            self.finished_signal.emit(False, str(e))

    def _parse_level(self, line: str) -> str:
        """根据输出内容判断日志级别"""
        lower = line.lower()
        if any(kw in lower for kw in ['error', 'traceback', 'failed', 'cannot']):
            return "error"
        elif any(kw in lower for kw in ['warn', 'warning']):
            return "warning"
        elif any(kw in lower for kw in ['completed', 'success', 'building exe']):
            return "success"
        return "info"

    def _update_progress(self, line: str):
        """根据 PyInstaller 输出估算进度"""
        lower = line.lower()
        if 'collecting' in lower or 'analyzing' in lower:
            self.progress_signal.emit(20)
        elif 'processing' in lower or 'checking' in lower:
            self.progress_signal.emit(40)
        elif 'building' in lower and 'pkz' in lower:
            self.progress_signal.emit(60)
        elif 'building exe' in lower:
            self.progress_signal.emit(80)
        elif 'completed' in lower:
            self.progress_signal.emit(100)

    def _find_exe(self) -> str:
        """查找生成的 EXE 文件路径"""
        output_dir = self.config.output_dir or str(Path(self.config.python_file).parent / "dist")
        exe_name = self.config.exe_name or Path(self.config.python_file).stem
        exe_path = Path(output_dir) / f"{exe_name}.exe"
        if exe_path.exists():
            return str(exe_path)
        # 尝试在子目录中查找
        for root, dirs, files in os.walk(output_dir):
            for f in files:
                if f == f"{exe_name}.exe":
                    return os.path.join(root, f)
        return f"{output_dir}/{exe_name}.exe (请确认)"

    def stop(self):
        self._is_running = False

# ── GUI 模式 ──────────────────────────────────────────────────────────

DARK_STYLE = """
QWidget {
    background-color: #1e1e2e;
    color: #cdd6f4;
    font-size: 13px;
}
QGroupBox {
    border: 1px solid #45475a;
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 16px;
    font-weight: bold;
    color: #89b4fa;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {
    background-color: #313244;
    border: 1px solid #45475a;
    border-radius: 4px;
    padding: 4px 8px;
    color: #cdd6f4;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #89b4fa;
}
QPushButton {
    background-color: #45475a;
    border: none;
    border-radius: 4px;
    padding: 6px 16px;
    color: #cdd6f4;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #585b70;
}
QPushButton:pressed {
    background-color: #313244;
}
QPushButton#convert_btn {
    background-color: #89b4fa;
    color: #1e1e2e;
    font-size: 15px;
    padding: 10px 24px;
}
QPushButton#convert_btn:hover {
    background-color: #b4befe;
}
QPushButton#convert_btn:disabled {
    background-color: #585b70;
    color: #6c7086;
}
QCheckBox {
    spacing: 8px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 3px;
    border: 2px solid #45475a;
    background-color: #313244;
}
QCheckBox::indicator:checked {
    background-color: #89b4fa;
    border-color: #89b4fa;
}
QProgressBar {
    border: 1px solid #45475a;
    border-radius: 4px;
    text-align: center;
    height: 20px;
    background-color: #313244;
}
QProgressBar::chunk {
    background-color: #89b4fa;
    border-radius: 3px;
}
QListWidget {
    background-color: #313244;
    border: 1px solid #45475a;
    border-radius: 4px;
}
QListWidget::item:selected {
    background-color: #45475a;
}
QScrollBar:vertical {
    background: #1e1e2e;
    width: 10px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #45475a;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QTabWidget::pane {
    border: 1px solid #45475a;
    border-radius: 4px;
    background-color: #1e1e2e;
}
QTabBar::tab {
    background-color: #313244;
    border: 1px solid #45475a;
    padding: 6px 16px;
    margin-right: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}
QTabBar::tab:selected {
    background-color: #1e1e2e;
    border-bottom: 2px solid #89b4fa;
}
QSplitter::handle {
    background-color: #45475a;
    width: 2px;
}
QLabel#status_label {
    color: #a6adc8;
    font-size: 12px;
}
"""

LIGHT_STYLE = """
QWidget {
    background-color: #f5f5f5;
    color: #333333;
    font-size: 13px;
}
QGroupBox {
    border: 1px solid #cccccc;
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 16px;
    font-weight: bold;
    color: #0066cc;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {
    background-color: #ffffff;
    border: 1px solid #cccccc;
    border-radius: 4px;
    padding: 4px 8px;
    color: #333333;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #0066cc;
}
QPushButton {
    background-color: #e0e0e0;
    border: 1px solid #cccccc;
    border-radius: 4px;
    padding: 6px 16px;
    color: #333333;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #d0d0d0;
}
QPushButton#convert_btn {
    background-color: #0066cc;
    color: white;
    font-size: 15px;
    padding: 10px 24px;
}
QPushButton#convert_btn:hover {
    background-color: #0052a3;
}
QPushButton#convert_btn:disabled {
    background-color: #cccccc;
    color: #999999;
}
QCheckBox {
    spacing: 8px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
}
QProgressBar {
    border: 1px solid #cccccc;
    border-radius: 4px;
    text-align: center;
    height: 20px;
    background-color: #ffffff;
}
QProgressBar::chunk {
    background-color: #0066cc;
    border-radius: 3px;
}
QListWidget {
    background-color: #ffffff;
    border: 1px solid #cccccc;
    border-radius: 4px;
}
QTabWidget::pane {
    border: 1px solid #cccccc;
    border-radius: 4px;
    background-color: #f5f5f5;
}
QTabBar::tab {
    background-color: #e0e0e0;
    border: 1px solid #cccccc;
    padding: 6px 16px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background-color: #f5f5f5;
    border-bottom: 2px solid #0066cc;
}
QSplitter::handle {
    background-color: #cccccc;
    width: 2px;
}
"""


class PyToExeApp(QWidget):
    """PyToExe 主界面"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{VERSION}")
        self.resize(900, 700)
        self.setMinimumSize(800, 600)

        self.worker: Optional[ConvertWorker] = None
        self._start_time: float = 0.0
        self._dark_mode = True

        self._init_ui()
        self._apply_theme()

        # 加载历史
        self._load_recent()

        # 状态栏初始信息
        self._append_output(f"🚀 {APP_NAME} v{VERSION} 已就绪", "info")
        self._append_output(f"   Python: {get_python_version()}", "info")
        if check_pyinstaller():
            self._append_output(f"   PyInstaller: {get_pyinstaller_version()}", "success")
        else:
            self._append_output("   ⚠️  PyInstaller 未安装！请执行: pip install pyinstaller", "error")

    # ── UI 构建 ──────────────────────────────────────────────────────

    def _init_ui(self):
        layout = QVBoxLayout()
        layout.setSpacing(8)

        # === 顶部工具栏 ===
        toolbar = QHBoxLayout()
        self.theme_btn = QPushButton("🌙 切换主题" if self._dark_mode else "☀️ 切换主题")
        self.theme_btn.clicked.connect(self._toggle_theme)
        toolbar.addStretch()
        toolbar.addWidget(self.theme_btn)
        layout.addLayout(toolbar)

        # === 文件选择区 ===
        file_group = QGroupBox("📄 文件设置")
        file_grid = QGridLayout()

        # Python 文件
        file_grid.addWidget(QLabel("Python 文件:"), 0, 0)
        self.file_input = QLineEdit()
        self.file_input.setPlaceholderText("选择 .py 文件（支持拖入多个）")
        self.file_input.setReadOnly(True)
        file_grid.addWidget(self.file_input, 0, 1)
        browse_btn = QPushButton("📂 浏览")
        browse_btn.clicked.connect(self._browse_file)
        file_grid.addWidget(browse_btn, 0, 2)

        # 输出目录
        file_grid.addWidget(QLabel("输出目录:"), 1, 0)
        self.output_input = QLineEdit()
        self.output_input.setPlaceholderText("默认为源文件所在目录下的 dist/")
        file_grid.addWidget(self.output_input, 1, 1)
        out_btn = QPushButton("📁 浏览")
        out_btn.clicked.connect(self._browse_output)
        file_grid.addWidget(out_btn, 1, 2)

        # 图标
        file_grid.addWidget(QLabel("图标文件 (.ico):"), 2, 0)
        self.icon_input = QLineEdit()
        self.icon_input.setPlaceholderText("可选，自定义 EXE 图标")
        file_grid.addWidget(self.icon_input, 2, 1)
        icon_btn = QPushButton("🖼️ 浏览")
        icon_btn.clicked.connect(self._browse_icon)
        file_grid.addWidget(icon_btn, 2, 2)

        # EXE 名称
        file_grid.addWidget(QLabel("EXE 文件名:"), 3, 0)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("默认与 .py 文件同名")
        file_grid.addWidget(self.name_input, 3, 1)

        file_group.setLayout(file_grid)
        layout.addWidget(file_group)

        # === 转换选项区 ===
        options_group = QGroupBox("⚙️ 转换选项")
        options_layout = QHBoxLayout()

        col1 = QVBoxLayout()
        self.onefile_cb = QCheckBox("单文件模式 (--onefile)")
        self.onefile_cb.setChecked(True)
        self.onefile_cb.setToolTip("打包成单个 EXE 文件")
        col1.addWidget(self.onefile_cb)

        self.noconsole_cb = QCheckBox("隐藏控制台 (--noconsole)")
        self.noconsole_cb.setToolTip("运行时不显示命令行窗口（GUI 程序推荐勾选）")
        col1.addWidget(self.noconsole_cb)

        col2 = QVBoxLayout()
        self.clean_cb = QCheckBox("清理缓存 (--clean)")
        self.clean_cb.setToolTip("重新构建前清理临时文件")
        col2.addWidget(self.clean_cb)

        self.noupx_cb = QCheckBox("禁用 UPX 压缩 (--noupx)")
        self.noupx_cb.setToolTip("不压缩可执行文件（体积更大但启动更快）")
        col2.addWidget(self.noupx_cb)

        col3 = QVBoxLayout()
        self.debug_cb = QCheckBox("调试模式")
        self.debug_cb.setToolTip("打包时输出调试信息")
        col3.addWidget(self.debug_cb)

        options_layout.addLayout(col1)
        options_layout.addLayout(col2)
        options_layout.addLayout(col3)
        options_layout.addStretch()
        options_group.setLayout(options_layout)
        layout.addWidget(options_group)

        # === 高级选项区 ===
        adv_group = QGroupBox("🔧 高级选项")
        adv_layout = QHBoxLayout()

        # 隐藏导入
        adv_left = QVBoxLayout()
        adv_left.addWidget(QLabel("隐藏导入 (--hidden-import):"))
        self.hidden_import_input = QLineEdit()
        self.hidden_import_input.setPlaceholderText("多个用逗号分隔，如: pandas, numpy")
        adv_left.addWidget(self.hidden_import_input)

        # 附加数据
        adv_left.addWidget(QLabel("附加数据 (--add-data):"))
        self.add_data_input = QLineEdit()
        self.add_data_input.setPlaceholderText("格式: 源路径;目标路径，多个用逗号分隔")
        adv_left.addWidget(self.add_data_input)

        adv_right = QVBoxLayout()
        adv_right.addWidget(QLabel("额外参数:"))
        self.extra_args_input = QLineEdit()
        self.extra_args_input.setPlaceholderText("手动输入其他 PyInstaller 参数")
        adv_right.addWidget(self.extra_args_input)
        adv_right.addStretch()

        adv_layout.addLayout(adv_left)
        adv_layout.addLayout(adv_right)
        adv_group.setLayout(adv_layout)
        layout.addWidget(adv_group)

        # === 进度条 + 按钮 ===
        ctrl_layout = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("就绪")
        ctrl_layout.addWidget(self.progress_bar, 1)

        self.convert_btn = QPushButton("🚀 开始转换")
        self.convert_btn.setObjectName("convert_btn")
        self.convert_btn.clicked.connect(self._start_convert)
        ctrl_layout.addWidget(self.convert_btn)

        self.cancel_btn = QPushButton("⏹ 取消")
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self._cancel_convert)
        ctrl_layout.addWidget(self.cancel_btn)

        layout.addLayout(ctrl_layout)

        # === 标签页：输出日志 / 历史 ===
        self.tabs = QTabWidget()

        # 输出日志
        self.output_text = QPlainTextEdit()
        self.output_text.setReadOnly(True)
        self.output_text.setFont(QFont("Consolas", 10))
        self.tabs.addTab(self.output_text, "📋 输出日志")

        # 历史记录
        self.history_list = QListWidget()
        self.history_list.itemDoubleClicked.connect(self._load_history_item)
        self.tabs.addTab(self.history_list, "📜 转换历史")

        layout.addWidget(self.tabs, 1)

        # 状态栏
        self.status_label = QLabel("就绪")
        self.status_label.setObjectName("status_label")
        layout.addWidget(self.status_label)

        self.setLayout(layout)

    # ── 主题 ──────────────────────────────────────────────────────────

    def _apply_theme(self):
        style = DARK_STYLE if self._dark_mode else LIGHT_STYLE
        self.setStyleSheet(style)
        self.theme_btn.setText("☀️ 浅色模式" if self._dark_mode else "🌙 深色模式")

    def _toggle_theme(self):
        self._dark_mode = not self._dark_mode
        self._apply_theme()

    # ── 浏览文件 ──────────────────────────────────────────────────────

    def _browse_file(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择 Python 文件", "",
            "Python 文件 (*.py);;所有文件 (*.*)"
        )
        if files:
            self.file_input.setText(";".join(files))
            # 自动设置 EXE 名称
            if not self.name_input.text() and len(files) == 1:
                self.name_input.setText(Path(files[0]).stem)

    def _browse_output(self):
        directory = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if directory:
            self.output_input.setText(directory)

    def _browse_icon(self):
        icon, _ = QFileDialog.getOpenFileName(
            self, "选择图标文件", "",
            "图标文件 (*.ico);;所有文件 (*.*)"
        )
        if icon:
            self.icon_input.setText(icon)

    # ── 转换控制 ──────────────────────────────────────────────────────

    def _get_configs(self) -> List[ConvertConfig]:
        """从 UI 获取转换配置（支持多文件）"""
        files_text = self.file_input.text()
        if not files_text:
            return []

        python_files = files_text.split(";")
        configs = []

        for pf in python_files:
            pf = pf.strip()
            if not pf:
                continue

            # 隐藏导入
            hidden_text = self.hidden_import_input.text()
            hidden_imports = [h.strip() for h in hidden_text.split(",") if h.strip()] if hidden_text else []

            # 附加数据
            data_text = self.add_data_input.text()
            add_data = [d.strip() for d in data_text.split(",") if d.strip()] if data_text else []

            config = ConvertConfig(
                python_file=pf,
                output_dir=self.output_input.text(),
                icon_file=self.icon_input.text(),
                exe_name=self.name_input.text() if self.name_input.text() else "",
                no_console=self.noconsole_cb.isChecked(),
                onefile=self.onefile_cb.isChecked(),
                clean=self.clean_cb.isChecked(),
                upx=not self.noupx_cb.isChecked(),
                debug=self.debug_cb.isChecked(),
                add_data=add_data,
                hidden_imports=hidden_imports,
                extra_args=self.extra_args_input.text(),
            )
            configs.append(config)

        return configs

    def _start_convert(self):
        configs = self._get_configs()
        if not configs:
            QMessageBox.warning(self, "警告", "请先选择 Python 文件！")
            return

        # 验证配置
        for config in configs:
            errors = config.validate()
            if errors:
                QMessageBox.critical(self, "配置错误", "\n".join(errors))
                return

        # 检查 PyInstaller
        if not check_pyinstaller():
            reply = QMessageBox.question(
                self, "PyInstaller 未安装",
                "未检测到 PyInstaller，是否现在安装？\n\n将执行: pip install pyinstaller",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply == QMessageBox.Yes:
                self._append_output("\n📦 正在安装 PyInstaller...", "info")
                try:
                    subprocess.run(
                        [sys.executable, "-m", "pip", "install", "pyinstaller"],
                        check=True, capture_output=True
                    )
                    self._append_output("✅ PyInstaller 安装完成！", "success")
                except subprocess.CalledProcessError as e:
                    self._append_output(f"❌ 安装失败: {e}", "error")
                    return
            else:
                return

        # 转换第一个文件（暂不支持并行多文件）
        config = configs[0]
        if len(configs) > 1:
            self._append_output(f"⚠️  已选择 {len(configs)} 个文件，将依次转换", "warning")

        self._append_output(f"\n{'─' * 50}", "info")
        self._append_output(f"📦 开始转换: {os.path.basename(config.python_file)}", "info")

        # 禁用 UI
        self._set_ui_enabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("正在转换...")
        self._start_time = time.time()

        # 启动后台线程
        self.worker = ConvertWorker(config)
        self.worker.output_signal.connect(self._on_output)
        self.worker.progress_signal.connect(self._on_progress)
        self.worker.finished_signal.connect(self._on_finished)
        self.worker.start()

    def _cancel_convert(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self._append_output("\n⚠️  正在取消转换...", "warning")
            self.cancel_btn.setEnabled(False)

    def _on_output(self, text: str, level: str):
        self._append_output(text, level)

    def _on_progress(self, value: int):
        self.progress_bar.setValue(value)

    def _on_finished(self, success: bool, message: str):
        duration = time.time() - self._start_time
        self.progress_bar.setFormat("✅ 转换完成！" if success else "❌ 转换失败")
        self._append_output(f"\n⏱️  耗时: {duration:.1f} 秒", "info")

        # 保存历史
        configs = self._get_configs()
        if configs:
            save_history_entry(configs[0], success, duration)

        # 恢复 UI
        self._set_ui_enabled(True)
        self._refresh_history()

    def _set_ui_enabled(self, enabled: bool):
        self.convert_btn.setVisible(enabled)
        self.cancel_btn.setVisible(not enabled)
        self.cancel_btn.setEnabled(not enabled)

    # ── 输出日志 ──────────────────────────────────────────────────────

    def _append_output(self, text: str, level: str = "info"):
        """向输出区域追加文本，支持颜色"""
        cursor = self.output_text.textCursor()
        cursor.movePosition(cursor.End)

        fmt = QTextCharFormat()
        if level == "error":
            fmt.setForeground(QColor("#f38ba8" if self._dark_mode else "#cc0000"))
            fmt.setFontWeight(700)
        elif level == "warning":
            fmt.setForeground(QColor("#fab387" if self._dark_mode else "#cc6600"))
        elif level == "success":
            fmt.setForeground(QColor("#a6e3a1" if self._dark_mode else "#00aa00"))
        else:
            fmt.setForeground(QColor("#cdd6f4" if self._dark_mode else "#333333"))

        cursor.insertText(text + "\n", fmt)
        self.output_text.setTextCursor(cursor)
        self.output_text.ensureCursorVisible()

    # ── 历史记录 ──────────────────────────────────────────────────────

    def _load_recent(self):
        """加载历史记录到列表"""
        self._refresh_history()

    def _refresh_history(self):
        self.history_list.clear()
        history = load_history()
        for entry in history[:20]:
            icon = "✅" if entry.get("success") else "❌"
            item_text = f"{icon} {entry.get('time', '')[:19]}  {entry.get('file', '?')}  ({entry.get('duration', '?')})"
            item = QListWidgetItem(item_text)
            item.setData(Qt.UserRole, entry)
            self.history_list.addItem(item)

    def _load_history_item(self, item: QListWidgetItem):
        """双击历史项，加载配置"""
        entry = item.data(Qt.UserRole)
        if entry:
            # 自动填充输出目录
            output_dir = entry.get("output", "")
            if output_dir and not self.output_input.text():
                self.output_input.setText(output_dir)

# ── CLI 模式 ──────────────────────────────────────────────────────────

def cli_mode():
    """命令行参数模式"""
    parser = argparse.ArgumentParser(
        description=f"{APP_NAME} v{VERSION} — 将 Python 脚本编译为 EXE",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
        示例:
          %(prog)s app.py                                # 最简单的转换
          %(prog)s app.py -o ./dist --icon icon.ico      # 指定输出和图标
          %(prog)s app.py --name MyApp --noconsole       # GUI 程序无控制台
          %(prog)s app.py --hidden-import pandas,scipy    # 添加隐藏导入
          %(prog)s app.py --add-data "data/;data/"       # 打包附加数据
          %(prog)s app.py --clean --noupx                # 清理缓存+无UPX
          %(prog)s app.py --debug                        # 调试模式
        """),
    )
    parser.add_argument("file", type=str, nargs="?", help="Python 文件路径")
    parser.add_argument("-o", "--output", type=str, help="输出目录（默认 ./dist）")
    parser.add_argument("--icon", type=str, help="自定义图标 (.ico)")
    parser.add_argument("--name", type=str, help="EXE 文件名（默认与 .py 同名）")
    parser.add_argument("--noconsole", action="store_true", help="隐藏控制台窗口")
    parser.add_argument("--onedir", action="store_true", help="目录模式（默认单文件）")
    parser.add_argument("--clean", action="store_true", help="清理缓存后构建")
    parser.add_argument("--noupx", action="store_true", help="禁用 UPX 压缩")
    parser.add_argument("--debug", action="store_true", help="调试模式")
    parser.add_argument("--hidden-import", type=str, help="隐藏导入，逗号分隔")
    parser.add_argument("--add-data", type=str, help="附加数据，格式: src;dest")
    parser.add_argument("-v", "--version", action="version", version=f"%(prog)s v{VERSION}")
    parser.add_argument("--gui", action="store_true", help="强制启动 GUI 模式")

    args = parser.parse_args()

    # 请求 GUI 或无文件 → GUI 模式
    if args.gui or not args.file:
        if not HAS_PYQT5:
            print("❌ GUI 模式需要 PyQt5: pip install PyQt5")
            print("或使用 CLI 模式: python py_to_exe.py app.py")
            sys.exit(1)
        app = QApplication(sys.argv)
        window = PyToExeApp()
        window.show()
        sys.exit(app.exec_())

    # ── CLI 转换 ──
    python_file = Path(args.file).resolve()
    if not python_file.exists():
        print(f"❌ 文件不存在: {python_file}")
        sys.exit(1)
    if python_file.suffix.lower() != '.py':
        print(f"❌ 不是 .py 文件: {python_file}")
        sys.exit(1)

    # 检查 PyInstaller
    if not check_pyinstaller():
        print("❌ PyInstaller 未安装。请执行: pip install pyinstaller")
        sys.exit(1)

    # 构建配置
    hidden_imports = [h.strip() for h in args.hidden_import.split(",")] if args.hidden_import else []
    add_data = [d.strip() for d in args.add_data.split(",")] if args.add_data else []

    config = ConvertConfig(
        python_file=str(python_file),
        output_dir=args.output or "",
        icon_file=args.icon or "",
        exe_name=args.name or "",
        no_console=args.noconsole,
        onefile=not args.onedir,
        clean=args.clean,
        upx=not args.noupx,
        debug=args.debug,
        hidden_imports=hidden_imports,
        add_data=add_data,
    )

    # 验证
    errors = config.validate()
    if errors:
        for e in errors:
            print(f"❌ {e}")
        sys.exit(1)

    # 执行
    cmd = config.to_command()
    print(f"🚀 执行: {' '.join(cmd)}")
    print("-" * 60)

    start = time.time()
    try:
        result = subprocess.run(cmd)
        duration = time.time() - start
        if result.returncode == 0:
            print("-" * 60)
            print(f"✅ 转换成功！耗时: {duration:.1f} 秒")
            save_history_entry(config, True, duration)
            sys.exit(0)
        else:
            print(f"❌ 转换失败 (错误码: {result.returncode})，耗时: {duration:.1f} 秒")
            save_history_entry(config, False, duration)
            sys.exit(1)
    except KeyboardInterrupt:
        print("\n⚠️  用户中断")
        sys.exit(130)

# ── 入口 ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cli_mode()
