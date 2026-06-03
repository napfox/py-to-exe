# 🚀 Python 转 EXE 工具

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![PyInstaller](https://img.shields.io/badge/PyInstaller-5.0+-orange.svg)](https://pyinstaller.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

基于 PyInstaller 的 Python 脚本转可执行文件（EXE）图形化工具。支持 GUI 和命令行两种模式。

---

## ✨ 特性

| 特性 | 说明 |
|------|------|
| 🖥️ **GUI 模式** | PyQt5 深色/浅色主题图形界面，所见即所得 |
| 💻 **CLI 模式** | 命令行参数，适合自动化/CI 流程 |
| ⚡ **后台转换** | 独立线程运行 PyInstaller，界面不卡顿 |
| 📋 **实时日志** | 内置控制台，实时显示 PyInstaller 输出（带颜色） |
| 📊 **真实进度** | 解析 PyInstaller 输出，显示真实转换进度 |
| 📦 **多文件** | 一次选择多个 .py 文件，依次批量转换 |
| 🔧 **高级选项** | `--hidden-import`, `--add-data`, `--clean`, UPX 开关 |
| 💾 **配置预设** | 记住上次使用的配置 |
| 📜 **转换历史** | 自动记录每次转换的时间、文件、结果 |
| ✅ **智能检测** | 自动检测 PyInstaller 安装状态，一键安装 |
| 🎨 **主题切换** | 深色 / 浅色主题，保护眼睛 |
| ↩️ **可取消** | 转换过程中可随时取消 |

---

## 🔧 环境要求

| 依赖 | 说明 |
|------|------|
| **Python 3.8+** | 必需的运行环境 |
| **PyInstaller 5.0+** | 转换引擎（`pip install pyinstaller`） |
| **PyQt5** | GUI 模式需要（`pip install PyQt5`），CLI 模式不需要 |

---

## 📦 安装

```bash
# 1. 克隆仓库
git clone https://github.com/napfox/py-to-exe.git
cd py-to-exe

# 2. 安装依赖
pip install -r requirements.txt

# 3. 确保 PyInstaller 已安装
pip install pyinstaller
```

---

## 🚀 使用方式

### 方式一：GUI 模式（推荐）

```bash
# 启动图形界面
python py_to_exe.py --gui

# 或不带参数直接运行
python py_to_exe.py
```

**操作流程：**
1. 点击「浏览」选择 .py 文件
2. 选择输出目录、图标（可选）
3. 勾选需要的选项（单文件、隐藏控制台等）
4. 点击「🚀 开始转换」
5. 在输出日志区查看实时进度
6. 转换完成！EXE 文件在输出目录中

### 方式二：CLI 模式（脚本/自动化）

```bash
# 最简单的转换
python py_to_exe.py app.py

# 指定输出目录和图标
python py_to_exe.py app.py -o ./release --icon app.ico

# GUI 程序（无命令行窗口）
python py_to_exe.py app.py --name "我的应用" --noconsole

# 添加隐藏导入（解决打包后 import 报错）
python py_to_exe.py app.py --hidden-import pandas,numpy,scipy

# 打包附加数据文件
python py_to_exe.py app.py --add-data "data/;data/;config.ini;."

# 目录模式（非单文件）
python py_to_exe.py app.py --onedir

# 清理缓存 + 调试模式
python py_to_exe.py app.py --clean --debug
```

---

## 📖 CLI 完整参数

```
usage: py_to_exe.py [file] [options]

位置参数:
  file                  Python 文件路径

可选参数:
  -o, --output PATH     输出目录（默认 ./dist）
  --icon PATH           自定义图标 (.ico)
  --name NAME           EXE 文件名（默认与 .py 同名）
  --noconsole           隐藏控制台窗口（GUI 程序推荐）
  --onedir              目录模式（默认单文件 --onefile）
  --clean               清理缓存后构建
  --noupx               禁用 UPX 压缩
  --debug               调试模式
  --hidden-import IMP   隐藏导入，逗号分隔
  --add-data DATA       附加数据，格式: src;dest
  --gui                 强制启动 GUI 模式
  -v, --version         显示版本号
  -h, --help            显示帮助信息
```

---

## 🔍 常见场景

### 场景 1：打包一个简单的脚本

```bash
python py_to_exe.py hello.py
# → dist/hello.exe
```

### 场景 2：打包带界面的程序

```bash
python py_to_exe.py gui_app.py --noconsole --icon logo.ico --name "客户管理系统"
```

### 场景 3：打包依赖复杂的项目

```bash
python py_to_exe.py main.py \
    --hidden-import pandas,openpyxl,matplotlib \
    --add-data "resources/;resources/;config.json;." \
    --clean
```

### 场景 4：调试打包问题

```bash
# 先调试模式看日志
python py_to_exe.py app.py --debug --onedir

# 问题解决后切回单文件
python py_to_exe.py app.py --clean
```

---

## ❓ 常见问题

<details>
<summary><b>Q: 打包后的 EXE 运行报错 ModuleNotFoundError？</b></summary>

某些库 PyInstaller 无法自动检测到，需要手动指定 `--hidden-import`。
例如：`--hidden-import pandas,openpyxl,sklearn`

在 GUI 中，在「高级选项 → 隐藏导入」中填写。
</details>

<details>
<summary><b>Q: EXE 文件太大了怎么办？</b></summary>

1. 使用虚拟环境（只装必要的包）再打包
2. 使用 `--onedir` 模式（比单文件小）
3. 确保启用了 UPX（默认启用）
4. 用 `--exclude-module` 排除不需要的模块
</details>

<details>
<summary><b>Q: 打包后打开闪退？</b></summary>

1. **GUI 程序**：确保勾选了「隐藏控制台」
2. **CLI 程序**：不要勾选隐藏控制台，先从命令行运行看报错
3. 用 `--debug` 模式看详细日志
</details>

<details>
<summary><b>Q: 支持打包成 Mac/Linux 可执行文件吗？</b></summary>

PyInstaller 本身支持跨平台打包，但需要在目标平台上运行。在 Windows 上只能生成 Windows 的 EXE。在 macOS 上会生成 .app，在 Linux 上生成二进制文件。
</details>

<details>
<summary><b>Q: 图标 .ico 文件怎么制作？</b></summary>

可以用在线工具把 PNG 转成 ICO，推荐尺寸 256×256。搜索 "png to ico converter"。
</details>

---

## 📁 项目结构

```
py-to-exe/
├── py_to_exe.py          # 主程序（GUI + CLI）
├── README.md             # 说明文档
├── requirements.txt      # Python 依赖
└── .gitignore            # Git 忽略规则
```

---

## 🆚 与直接使用 PyInstaller 的区别

| | 直接 PyInstaller CLI | 本工具 |
|---|---|---|
| 使用方式 | 记命令行参数 | GUI 图形界面 + CLI |
| 实时日志 | 终端输出 | 带颜色高亮的日志区 |
| 转换进度 | 无 | 实时进度条 |
| 配置保存 | 无 | 自动记住配置 |
| 历史记录 | 无 | 50 条转换历史 |
| 错误诊断 | 手动排查 | 智能提示 + 一键安装 |

---

## 🤝 贡献

欢迎提 Issue 和 Pull Request！

---

## 📄 许可证

[MIT License](LICENSE)

---

## ⭐ Star

如果这个工具帮到了你，请给个 Star ⭐ 支持一下！
