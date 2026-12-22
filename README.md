# Monet Music · 莫奈音乐

> 《数据科学与人工智能》结课作品 · 单人项目
> 一个用 Python 写的本地音乐播放器：**前端按 Apple SwiftUI / iOS 设计语言实现**，**主题色由专辑封面实时提取（莫奈取色）**，并带 **AI 精选电台** 与 **听歌报告**。

![预览](preview/board.png)

## 预览图

| 文件 | 说明 |
|---|---|
| `preview/board.png` | 视觉总览板（首页 / 播放页 / 听歌报告 + 三套封面取色） |
| `preview/home.png` | 首页 · 莫奈取色（琥珀亮色） |
| `preview/player.png` | 播放页 · 莫奈取色（青黛深色） |
| `preview/flip-front.png` / `flip-back.png` | 播放页封面翻面：正面封面 / 背面播放记录（“看不见的背面”） |
| `preview/report.png` | 听歌报告 · 莫奈取色（罗兰亮色） |
| `preview/phone-home.png` | 手机视口（390×844）下的首页，全屏适配 |
| `preview/board.html` | 上述设计稿的独立 HTML（图片已内联，可直接双击打开） |

## 快速开始（Windows）

```bat
python -m pip install -r requirements.txt
python scripts/seed_demo.py
run.bat
```

或手动启动：`python run.py`（与双击 `run.bat` 等价，服务就绪后自动打开浏览器；支持 `--port 8010` 换端口、`--no-browser` 不开浏览器；端口被别的程序占用会给出提示）。
也可直接用 uvicorn：`python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`，再打开 <http://127.0.0.1:8000>。
首次启动若发现曲库为空会自动补齐演示数据，**无需联网、无需 API Key 也能完整演示**。

运行测试：`python -m pytest -q`。重新导出预览：`python scripts/export_preview.py` 生成 `preview/board.html`，再用浏览器整页截图即可（仓库已附带 `preview/board.png`）。

## 手机访问（同一 Wi-Fi，免安装）

手机是「显示端」，Python 服务仍跑在电脑上（不提供 APK）：

双击 **`run-phone.bat`**（等价于 `run.bat --lan`）；也可在命令行执行 `run.bat --lan`。

窗口会打印本机局域网地址（形如 `http://192.168.x.x:8000/`），手机连**同一个 Wi-Fi** 后用浏览器打开即可。
打不开时依次检查：手机与电脑是否同一 Wi-Fi（校园网常隔离设备，可改用手机热点让电脑连接）；首次启动 Windows 防火墙弹窗要点「允许访问」；或 `run.bat --lan --port 8010` 换端口。
页面已适配窄屏（≤480px 全屏），并带 `manifest.json` 与图标，可在手机浏览器里「添加到主屏幕」，从图标全屏打开。

## 导入本地音乐

把 mp3 / flac / m4a / ogg / wav 放进 `data/music/`（可建子目录），或在命令行指定任意目录：

```bat
python scripts/import_music.py                              :: 扫描 data/music
python scripts/import_music.py --dir "D:/Music/周杰伦"       :: 库外目录：先复制进 data/music 再登记
python scripts/import_music.py --moods "夜晚,放松"            :: 强制指定氛围标签（默认按流派+BPM 推断）
python scripts/import_music.py --dry-run                    :: 只预览，不写库
```

脚本做的事：`mutagen` 读标签（标题/歌手/专辑/流派/BPM/时长）→ 抽取内嵌封面，没有封面就按文件名哈希生成一张抽象渐变封面 → 推断氛围标签 → 写入 SQLite → 为新增曲目重算莫奈调色板并重写 `static/css/themes.css`。**同一文件重复导入只会更新元数据，保留播放记录与收藏**。音频不转码，由 `/media/<相对路径>` 直接挂载 `data/music` 提供播放；重启服务后新主题生效。

注意：`python scripts/seed_demo.py` 会清空曲库（包括已导入曲目）并恢复 6 首演示曲目；若要保留导入的音乐，重置后再跑一次 `import_music.py` 即可（元数据会从文件重新读取）。

## 功能地图（多页面工程项目，非单页）

| 路由 | 页面 | 关键能力 |
|---|---|---|
| `/` | 首页 | 大标题、搜索框、最近播放（横向专辑卡）、AI 精选推荐、迷你播放条、底部标签栏 |
| `/player/{id}` | 播放页 | 封面模糊氛围背景、大封面、进度条、上一首/下一首/随机/循环、歌词/设备/队列胶囊、**莫奈取色色板卡片**；**点封面翻面**看这首歌的背面（播放次数 / 第一次听 / 最近一次 / 累计时长 / 收藏，全部聚合自 `play_events`、`favorites`） |
| `/library` | 资料库 | 全部歌曲列表（风格 / BPM）、当前播放高亮 |
| `/ai` | AI 电台 | 自然语言 → 歌单（4 首 + 理由）；LLM 结构化输出，失败自动降级规则引擎 |
| `/report` | 听歌报告 | 周聆听时长与环比、7 日柱状图、最常听艺人、单曲循环、关键词、AI 小结 |

静态挂载：`/static`（界面资源与封面）、`/media`（`data/music` 下的本地音频）。

REST API：`GET /api/tracks`、`GET /api/tracks/{id}/palette`、`POST /api/player/play`、`POST /api/favorites/{id}`、`GET /api/report/weekly`、`POST /api/ai/playlist`、`GET /api/health`。

## 技术架构（框架）

```
monet-music/
├── app/
│   ├── main.py                 # FastAPI 入口、5 个页面路由、模板上下文
│   ├── api/routes.py           # REST API（Pydantic 请求校验）
│   ├── core/
│   │   ├── config.py           # 路径 + .env（AI 接口配置）
│   │   └── database.py         # SQLite 建表与连接（标准库 sqlite3）
│   ├── services/
│   │   ├── palette.py          # ★ 莫奈取色：封面 → 种子色 → 明/暗两套色调 → CSS 变量
│   │   ├── demo_assets.py      # Pillow 绘制原创封面 + wave 合成示例音频
│   │   ├── seed.py             # 演示数据：曲库、播放事件、收藏
│   │   ├── library.py          # 曲目查询 / 最近播放 / 播放事件 / 收藏
│   │   ├── analytics.py        # 听歌报告：周聚合、环比、关键词、AI 小结
│   │   └── ai_dj.py            # AI 电台：LLM（Pydantic 校验）+ 规则引擎兜底
│   └── templates/              # Jinja2 多页面模板（pages / screens / partials）
├── static/
│   ├── css/ios.css             # SwiftUI 风格设计系统（材质 / 圆角 / 字号 / 组件）
│   ├── css/themes.css          # 自动生成：每个封面主题的明/暗 CSS 变量
│   ├── js/app.js               # 播放内核、收藏、AI 电台请求与渲染
│   ├── covers/  audio/         # 程序生成的封面与示例音频
├── scripts/                    # seed_demo.py（初始化）/ import_music.py（导入本地音乐）/ export_preview.py（预览板）
├── tests/                      # test_core.py（取色/推荐/报告/冒烟）+ test_import_music.py（导入脚本）
├── preview/                    # 预览图与设计板
└── data/                       # SQLite、palettes.json、music/（导入的音频）
```

### 1) 莫奈取色（`app/services/palette.py`）

1. 封面缩放至 96×96，Pillow **中位切分量化**聚成 12 色；
2. 选种子色：`0.55×饱和度 + 0.25×占比 + 0.20×明度适中性`（近灰 / 近黑 / 近白降权）；
3. 由种子色相生成**亮色 / 暗色两套语义色调**（primary、primary-container、surface、surface-high、tertiary…）；
4. 输出 `static/css/themes.css` 的 `.theme-{slug}` 与 `.theme-{slug}.scheme-dark`，页面根部换类名即可整屏换肤；播放页同时展示本次提取的 5 个色值与种子色。

### 2) SwiftUI 风格前端（`static/css/ios.css`）

- 排版：33px 大标题、层级字重、次级文字用 `on-surface-variant`；
- 布局：分组内嵌卡片、22–24px 连续圆角、20px 边距、底栏 4 个标签页；
- 材质：标签栏 / 迷你播放条 / 胶囊按钮使用半透明 + `backdrop-filter` 毛玻璃；
- 播放页：封面高斯模糊作氛围背景、深色调色板、底部色板说明卡片；封面 3D 翻面（`library.track_stats` + CSS `rotateY` + `data-flip`），背面是一张用真实播放记录生成的数据卡，不新增表、不写死数字，`prefers-reduced-motion` 下关闭过渡。

### 3) AI 电台（`app/services/ai_dj.py`）

- 配置 `.env` 后调用 OpenAI 兼容大模型，要求返回严格 JSON，经 **Pydantic**（`AIPlaylist`）校验、过滤不存在的曲目 id；
- 未配置 / 超时 / 解析失败 → 自动降级本地规则引擎（氛围标签 3 分 + BPM 区间 2 分 + 关键词 1 分），离线可演示；
- 选型理由：热量/节奏等「算数」交给规则与公式，非结构化理解与推荐文案交给 LLM，各司其职。

### 4) 听歌报告（`app/services/analytics.py`）

按上一个完整自然周聚合 `play_events`：总时长、环比、峰值日、每日分布、最常听艺人、单曲循环、关键词与规则化 AI 小结。

## 对照任务书

| 要求 | 本项目 |
|---|---|
| 使用 Python、完整工程项目 | FastAPI + SQLite + Jinja2 + 服务分层 + 测试 + 一键启动 |
| 场景真实 | 个人日常听歌 + 本地曲库管理 + 听歌数据回顾 |
| AI 模型/平台选型 | LLM 歌单生成 + 规则兜底；Pillow 取色算法；讲清“为什么不用 AI 算数” |
| 数据来源与合规 | 播放事件为演示生成（已脱敏，无个人信息）；封面/音频原创程序生成，无版权素材 |
| 可本地运行 | `run.bat` 一键启动；断网/无 Key 正常演示 |
| AIGC 声明 | 封面为程序绘制、示例音频为程序合成；文档/说明按“部分 AI 生成”标注 |

## 已知边界（后续可做）

- 演示曲库为 6 首程序生成曲目；真实曲库用 `scripts/import_music.py` 导入（已实现：标签、内嵌封面、BPM、氛围推断与调色板联动）。BPM 只读标签值，无标签时按 90 处理，未做音频节拍分析。
- AI 电台默认走规则引擎；配置 `.env` 后可切换 LLM，需按提供方文档确认模型名与网络。
- 歌词/设备/队列按钮目前为展示性入口（界面预留），未接真实功能。
- 示例音频为 16 秒程序合成片段，时长标签为演示元数据。

## 数据与声明

- 原创性：代码、界面、封面、音频均为本项目原创生成，未使用第三方受版权保护的素材。
- 合规性：未收集任何真实个人信息；演示播放事件为脚本生成的虚构记录。
- 真实性：预览图由实际页面渲染截图得到，非手绘效果图。
- AI 使用：开发过程使用 AI 助手辅助编码，界面素材由程序绘制，不属于 AIGC 图片；文档与说明按课程要求标注。
