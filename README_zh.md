# LiveTranslate

[English](README.md) | **中文**

Windows 实时音频翻译工具。捕获系统音频（WASAPI loopback）和可选的麦克风输入，语音识别后调用 LLM API 翻译，结果显示在透明悬浮字幕窗口上。

适用于看外语视频、直播、语音对话等场景——无需修改播放器，全局音频捕获即开即用。

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue)
![Windows](https://img.shields.io/badge/Platform-Windows-0078d4)
![License](https://img.shields.io/badge/License-MIT-green)

## 截图

![Fluent 浅色桌面工作台](screenshot/fluent-light.png)

![Fluent 深色桌面工作台](screenshot/fluent-dark.png)

## 安装视频

[![安装演示](https://img.shields.io/badge/Bilibili-安装演示-00A1D6?logo=bilibili)](https://www.bilibili.com/video/BV1K2Awz6Euw) 适用于看外语视频、直播、ASMR等场景，也可以语音输入实时并行翻译多种语音

## 功能特性

- **实时翻译管线**：系统音频 → VAD → ASR → LLM 翻译 → 字幕显示
- **多 ASR 引擎**：faster-whisper、SenseVoice、FunASR Nano、Anime-Whisper
- **远程 ASR**：通过 HTTP 把语音识别放到 GPU 机器上跑 —— 见 [REMOTE_ASR.md](REMOTE_ASR.md)
- **兼容任意 OpenAI 格式 API**：DeepSeek、Grok、Qwen、GPT、Ollama、vLLM 等
- **流式翻译显示**：翻译结果逐字实时显示
- **模型独立配置**：流式传输、结构化输出(JSON)、上下文历史、禁用思考
- **麦克风混音**：可选将麦克风输入混合到系统音频一起识别
- **低延迟 VAD**：32ms 音频块 + Silero VAD，自适应静音检测
- **透明悬浮窗**：始终置顶、鼠标穿透、可拖拽，14 种配色主题
- **CUDA 加速**：ASR 模型 GPU 推理
- **模型自动管理**：首次启动向导，支持 ModelScope / HuggingFace 双源
- **内置基准测试**：对比翻译模型速度和质量

## 更新日志

查看 [中文更新日志](i18n/CHANGELOG_zh.md) | [English Changelog](i18n/CHANGELOG_en.md)

## 系统要求

- **操作系统**：Windows 10/11
- **Python**：3.10–3.12（绿色版免装）
- **GPU**（推荐）：NVIDIA 显卡 + CUDA 12.6（RTX 50 系列等 Blackwell 架构需要 CUDA 12.8）
- **网络**：需要访问翻译 API

## 快速开始

### 绿色版（免装 Python，推荐新手）

从 [Releases](https://github.com/TheDeathDragon/LiveTranslate/releases) 下载 `LiveTranslate-portable-*.zip`，解压后双击 **`LiveTranslate.exe`** 即可。首次运行会自动下载便携版 Python 3.12 并按显卡安装依赖，无需预装任何 Python。

### 从源码安装

```bash
git clone https://github.com/TheDeathDragon/LiveTranslate.git
cd LiveTranslate
```

双击 **`install.bat`** 一键安装——脚本会自动：
1. 检测 Python 3.10–3.12（未安装则通过 winget 自动安装）
2. 创建虚拟环境
3. 检测 NVIDIA 显卡，选择 CUDA / CPU 版 PyTorch
4. 安装全部依赖

安装完成后双击 **`LiveTranslate.exe`** 启动。

更新时双击 **`update.bat`**——自动拉取最新代码并更新依赖（未安装 Git 会通过 winget 自动安装）。

<details>
<summary>手动安装</summary>

```bash
python -m venv .venv
.venv\Scripts\activate

# PyTorch（三选一）
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu126  # CUDA
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128  # CUDA（RTX 50 系列）
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu    # 仅 CPU

# 依赖
pip install -r requirements.txt

# 启动
.venv\Scripts\python.exe main.py
```

</details>

## 首次使用

1. 弹出设置向导——选择下载源（ModelScope 适合国内，HuggingFace 适合海外）和缓存路径
2. 自动下载 Silero VAD + SenseVoice 模型（约 1GB）
3. 下载完成后进入主界面

## 桌面启动入口

安装完成后双击 **LiveTranslate.exe**，正常启动不显示 CMD / PowerShell 黑框。首次安装的便携版会显示图形化进度与安装日志；启动失败会弹出提示。源码安装依然通过 `install.bat` 完成。

- 如果更新前没有 exe，运行一次 `powershell -ExecutionPolicy Bypass -File build_launcher.ps1`；安装与更新脚本也会自动构建它。
- exe 是无控制台的桌面启动器，不是独立冻结打包的程序；请保留同目录源码、模型及 `.venv`。可以创建桌面快捷方式，但不要只复制 exe。
- `start.bat` 只保留作兼容入口，可能短暂闪现命令行；推荐直接使用 exe。
- 日志在 `logs/`：`startup_*.log` 记录早期启动错误，`setup_*.log` 记录便携版安装，`livetrans_*.log` 记录流水线运行。
- 关闭主窗口可能只是收至托盘。更新代码后，通过软件的“退出”完全结束，再重新打开。

## 本地 ASR 启动与停止

在 **模型与音频 → VAD / ASR** 选择本地引擎、模型和设备，然后使用实时翻译页或运行状态页的独立开关：

1. **启动本地 ASR**：加载当前所选模型，加载中禁用重复操作；这一步不采集音频。
2. **开始翻译**：在模型就绪后启动音频采集、识别和翻译。确认选中了翻译模型及正确的目标语言。
3. **停止本地 ASR**：暂停流水线，丢弃未完成上下文并释放 worker / 模型内存，不退出软件。之后需再次启动 ASR 和翻译。

开关跟随实际模型状态，不是“开机自启”设置；原有软件启动时自动加载模型的行为保留。手动停止后，当前运行期间修改其他设置不会自动重新加载；显式启动或本地“重新连接”可恢复。远程 Whisper 模式不显示本地开关。

无 NVIDIA GPU 时，可优先尝试 **FunASR → SenseVoice Small → cpu**，适合中、英、日、韩、粤语；更多语言可选 Whisper Small，CPU 使用 int8。速度因硬件、语音长度和背景声而异；总字幕延迟还包括 VAD 等待和翻译。SenseVoice 缓存必须有 `config.yaml` 与非空 `model.pt`，仅有 `.mdl` 标记的目录不再算完整缓存，会尝试另一下载源已有的完整模型。

## 识别／翻译无输出排查

- **没有音频活动**：确认系统声音正在所选输出设备播放；若只用麦克风，需要启用麦克风输入。
- **ASR 尚未就绪**：先启动本地 ASR，查看运行状态；模型首次加载可能需要数秒至数十秒。
- **健康检查成功但没有识别**：远程“测试连接”只访问 `/health`，不验证 `/transcribe` 推理。识别超时需查服务器推理日志、排队及资源负载，详见 [远程 ASR 文档](REMOTE_ASR.md)。
- **有原文但没有译文**：确认场景的翻译模型引用有效、API 可用，且目标语言不是不期望的语言；查看翻译错误日志。

## 桌面工作台与场景

启动后进入桌面主窗口，选择场景并点击 **开始** 才会采集音频。左侧导航集中管理实时翻译、场景、模型与音频、字幕与外观，以及应用设置。

- **自定义场景**：保存音频来源、识别配置、翻译模型引用、语言、提示词与字幕输出偏好；旧设置迁移为默认场景。
- **独立输出**：主窗口、悬浮窗和 OBS 字幕使用同一条流水线，可按需开启输出窗口。
- **记录**：主窗口保留最近 50 条消息；导出可见记录不等于完整会话。完整转录可在设置中启用并打开目录。
- **分享**：场景导出不包含 API 凭据、服务地址、音频设备标识和本机路径；导入后需要重新映射本地模型与设备。导出自定义名称和提示词前请检查是否包含私人内容。
- **窗口行为**：关闭主窗口默认收至托盘；通过“退出”结束程序。支持浅色、深色和跟随系统主题，字幕样式独立保存。
- **运行状态**：ASR 连接失败在状态页显示，不反复弹出提示框。可直接进入配置、测试当前填写的远程地址、重新连接；测试只访问 `/health`，不发送音频，也不自动保存或启用配置。本地 ASR 使用模型缓存与就绪检查。

## 配置翻译 API

模型与音频 → 翻译标签页：

| 参数 | 示例 |
|------|------|
| API Base | `https://api.deepseek.com/v1` |
| API Key | 你的密钥 |
| Model | `deepseek-chat` |
| 代理 | `none` / `system` / 自定义地址 |

## 架构

```
Audio (WASAPI 32ms) → VAD (Silero) → ASR → LLM Translation → Overlay
         ↑ 可选麦克风混音
```

```
main.py                 主入口，管线编排
├── audio_capture.py    WASAPI loopback + 麦克风混音
├── vad_processor.py    Silero VAD
├── asr_engine.py       faster-whisper 后端
├── asr_funasr.py       统一 FunASR 模型选择后端
├── asr_sensevoice.py   SenseVoice 后端
├── asr_funasr_nano.py  FunASR Nano 后端
├── asr_anime_whisper.py Anime-Whisper 后端 (日语动画/Galgame)
├── asr_remote.py        远程 Whisper 客户端 (→ asr_server.py, 见 REMOTE_ASR.md)
├── translator.py       OpenAI 兼容翻译客户端 (流式/JSON/上下文)
├── model_manager.py    模型下载与缓存管理
├── subtitle_overlay.py PyQt6 透明悬浮窗
├── control_panel.py    设置面板 UI (7 个标签页)
├── dialogs.py          设置向导、下载、模型配置对话框
└── benchmark.py        翻译基准测试
```

## 致谢

- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — 基于 CTranslate2 的 Whisper 推理
- [FunASR](https://github.com/modelscope/FunASR) — SenseVoice / Fun-ASR-Nano
- [Anime-Whisper](https://huggingface.co/litagin/anime-whisper) — 日语动画/Galgame 专用 ASR
- [Silero VAD](https://github.com/snakers4/silero-vad) — 语音活动检测

## Star History

<a href="https://www.star-history.com/?repos=TheDeathDragon%2FLiveTranslate&type=date&legend=top-left">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/image?repos=TheDeathDragon/LiveTranslate&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/image?repos=TheDeathDragon/LiveTranslate&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/image?repos=TheDeathDragon/LiveTranslate&type=date&legend=top-left" />
 </picture>
</a>

## 许可证

[MIT License](LICENSE)
