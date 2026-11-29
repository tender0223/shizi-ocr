# 拾字 OCR (ShiZi OCR)

> 🖥️ 小而美的中文屏幕文字识别工具 —— 快捷键唤起、拖拽框选、离线高精度 OCR、即识即复制、双模式翻译

一款「小而美」的 Windows 桌面取字工具：按下全局热键 → 拖拽框选屏幕任意区域 → 本地高精度识别中文 → 结果自动进入剪贴板，全程 1~2 秒完成。**纯离线识别，截图永不出网。**

![License](https://img.shields.io/badge/license-MIT-green) ![Platform](https://img.shields.io/badge/platform-Windows%207%20SP1%2B-blue) ![Engine](https://img.shields.io/badge/engine-RapidOCR%20(PP--OCRv4)-orange)

---

## ✨ 功能特性

| 特性 | 说明 |
|---|---|
| 📷 截屏框选识别 | 全局热键唤起半透明遮罩，拖拽框选，松开即识别 |
| 🧠 高准确率中文 OCR | RapidOCR（ONNX 化 PP-OCRv4 mobile 模型），本地 CPU 推理 |
| 🔒 纯离线识别 | 截图与识别永远在本机完成，不做任何网络请求 |
| 📋 即识即复制 | 识别结果自动复制，托盘气泡轻提示（可配置是否弹窗） |
| 🌐 双模式翻译 | 离线 ECDICT 词典查词 + 可选在线多引擎（默认关闭，开启才联网） |
| ⌨️ 自定义全局热键 | 可视化录制任意组合，原生 RegisterHotKey 实现，冲突明确报错 |
| 🖥️ 托盘常驻 | 最小化/关闭进托盘，开机自启可静默运行 |
| 🪟 Win7 SP1+ 兼容 | 嵌入式 Python 运行时，绿色免安装目录，拷贝即用 |

## 📦 下载与使用

前往 [Releases](../../releases) 页面下载 `shizi-poc-win7.zip`（约 74MB，含全部运行时与模型）：

1. 解压到任意目录；
2. 双击 `run_app.bat` 启动（无控制台窗口）；
3. 程序进入托盘，按 **热键** 即可开始框选识别。

> 当前为 POC 体验版（POC 识别链为简化口径；正式版将采用完整 DB 检测后处理，验收目标字符准确率 ≥98%）。

## ⌨️ 默认热键

| 功能 | 热键 | 说明 |
|---|---|---|
| 截屏框选识别 | `Alt+W` | 任意界面唤起，拖拽框选，ESC 取消 |
| 翻译剪贴板 | `Alt+Z` | 翻译复制到的文字 |

- 热键可在 **⚙ 设置** 中录制自定义组合（原生 RegisterHotKey，被占用时明确提示）；
- 离线识别不受任何影响，**翻译**动作遵循「双模式」隐私设计：离线词典查词完全本地；在线引擎（bing / youdao / sogou 免费接口）需在设置中显式开启，开启后才联网。

## 🧩 从源码运行（二次开发）

### 环境要求

- Windows 7 SP1+（64 位）与 Python 3.8（3.8 是官方支持 Win7 的最后版本）
- 依赖：`onnxruntime==1.15.1`、`numpy`、`Pillow`、`pystray`、`pywin32`、`translators` 等（见下方安装命令）

### 模型下载

PP-OCRv4 mobile ONNX 模型（约 15MB）来自 [RapidOCR @ ModelScope](https://modelscope.cn/models/RapidAI/RapidOCR)：

```
onnx/PP-OCRv4/det/ch_PP-OCRv4_det_mobile.onnx
onnx/PP-OCRv4/rec/ch_PP-OCRv4_rec_mobile.onnx
paddle/PP-OCRv4/rec/ch_PP-OCRv4_rec_mobile/ppocr_keys_v1.txt
```

将三个文件放入 `models/` 目录（与本 README 中文件名一致）。

### 安装与启动

```bash
python -m pip install onnxruntime==1.15.1 numpy Pillow pystray pywin32 translators -i https://pypi.tuna.tsinghua.edu.cn/simple
python src/shizi_poc_app.py
```

### 代码结构

```
src/
├── poc_ocr.py         # OCR 推理核心：BMP 解析、det/rec 预处理、CTC 解码、耗时/内存打点
├── shizi_poc_app.py   # 主程序：UI、托盘、热键（RegisterHotKey）、设置、单实例互斥
├── translator.py      # 翻译模块：在线多引擎（translators）+ 离线 ECDICT 词典
├── probes/            # 诊断脚本：热键占用探测、翻译接口探测等
├── gen_testimages.ps1 # 生成中文测试图集
└── build_poc_package.ps1 # 打包零安装分发目录
```

**架构要点**

- 识别引擎单例常驻，无降级链（故障 = 重启会话重试 + 明确报错）
- 跨线程事件全部收敛为「标志位 + 主线程轮询」（Tkinter 非线程安全）
- 全局热键使用 Windows 原生 `RegisterHotKey`（注册被占用时明确报错，不静默失效）
- 预处理克制原则：默认仅灰度 + 按需放大/反色，不默认二值化（保留抗锯齿灰度信息）

## 🗺 Roadmap

- [ ] C++ / Qt 5.15 原生正式版（单文件 exe、完整 DB 检测后处理）
- [ ] 混合 DPI 精细化、双栏版式还原、表格输出 Markdown
- [ ] 识别历史面板、窗口智能吸附

## ⚠️ 已知限制（POC 阶段）

- 识别行采用简化投影切分，复杂背景多栏场景建议框选单行；
- 免费在线翻译为网页接口（非官方承诺），已做三引擎冗余，接口变动后请更新 `translators` 库；
- 64 位构建，32 位系统暂不支持。

## 📄 License

本项目基于 [MIT License](LICENSE) 开源——欢迎下载、修改、二次开发与再分发。

OCR 模型版权归 PaddlePaddle / RapidOCR 项目所有（Apache-2.0）。
