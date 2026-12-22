# Monet Music · 莫奈音乐

> 《数据科学与人工智能》结课作品 · 单人项目
> 一个用 Python 写的**电脑端本地音乐播放器**：左侧导航 + 主内容区 + 底部常驻播放条的桌面布局；**主题色由专辑封面实时提取（莫奈取色）**；支持**网页上传无损音乐**（FLAC / WAV / AIFF / ALAC / APE / WavPack）并直接播放；并带 **AI 精选电台** 与 **听歌报告**。

![预览](preview/board.png)

## 预览图

| 文件 | 说明 |
|---|---|
| `preview/board.png` / `board.html` | 视觉总览板（六张桌面端实机截图 + 三套封面取色；HTML 图片已内联，可直接双击打开） |
| `preview/home.png` | 首页 · 莫奈取色（琥珀亮色） |
| `preview/player.png` | 播放页 · 莫奈取色（青黛深色） |
| `preview/flip-front.png` / `flip-back.png` | 播放页封面翻面：正面封面 / 背面播放记录（“看不见的背面”） |
| `preview/library.png` | 资料库 · 无损音乐上传区与曲目表 |
| `preview/report.png` | 听歌报告 · 莫奈取色（罗兰亮色） |
| `preview/ai.png` | AI 电台 |

## 快速开始（Windows）

```bat
python -m pip install -r requirements.txt
run.bat
```

或手动启动：`python run.py`（与双击 `run.bat` 等价，服务就绪后自动打开浏览器；支持 `--port 8010` 换端口、`--no-browser` 不开浏览器；端口被别的程序占用会给出提示）。
也可直接用 uvicorn：`python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`，再打开 <http://127.0.0.1:8000>。
首次启动若发现曲库为空会自动补齐演示数据，**无需联网、无需 API Key 也能完整演示**。

运行测试：`python -m pytest -q`（共 22 项）。重新导出预览板：`python scripts/export_preview.py` 生成 `preview/board.html`，再用浏览器整页截图即可（仓库已附带 `preview/board.png`；`preview/*.png` 为 1440px 宽桌面端实机截图）。

## 上传无损音乐（网页，推荐）

打开 **资料库**（`/library`）→ 点右上角 **「上传无损音乐」**，或把文件拖进虚线框（支持一次多选/多文件）：

| 格式 | 处理方式 | 说明 |
|---|---|---|
| FLAC / WAV | 原样保存到 `data/music/` | 浏览器原生可直接播放，不转码 |
| ALAC（.m4a） | 无损转为 FLAC | 先校验编码确实是 `alac`，AAC 等有损 m4a 会被拒绝 |
| AIFF / APE / WavPack | 无损转为 FLAC | 浏览器不原生支持这些容器，转成 FLAC 后可直接播放 |

- 单文件上限 300 MB；上传后自动读取标签（标题 / 歌手 / 专辑 / 流派 / BPM）、抽取内嵌封面（没有则生成抽象渐变封面）、推断氛围标签、写入 SQLite，并**为该曲重算莫奈调色板、重写 `static/css/themes.css`**，立刻出现在曲库并可用于 AI 电台。
- 无损转码依赖 ffmpeg：优先用环境变量 `MONET_FFMPEG` 或 PATH 里的 `ffmpeg`，没有就用 `imageio-ffmpeg` 自带的二进制（已写进 `requirements.txt`）。只上传 FLAC / WAV 时完全不需要 ffmpeg。
- 同名同内容重复上传 = 更新元数据（保留播放记录与收藏）；同名不同内容 = 新文件加短哈希后缀，不覆盖旧文件。
- 上传完成自动刷新页面，并把每个文件的结果（新增 / 已更新 / 失败原因）显示在上传区下方。
- 文件只存在本机 `data/music/`，不上传云端；`data/music` 通过 `/media` 静态挂载播放（支持 Range 拖动进度）。

## 命令行导入本地音乐（可选）

把 mp3 / flac / m4a / ogg / wav 放进 `data/music/`（可建子目录），或在命令行指定任意目录：

```bat
python scripts/import_music.py                              :: 扫描 data/music
python scripts/import_music.py --dir "D:/Music/周杰伦"       :: 库外目录：先复制进 data/music 再登记
python scripts/import_music.py --moods "夜晚,放松"            :: 强制指定氛围标签（默认按流派+BPM 推断）
python scripts/import_music.py --dry-run                    :: 只预览，不写库
```

核心逻辑在 `app/services/importer.py`（与网页上传共用 `register_track`）：`mutagen` 读标签 → 抽/生成封面 → 推断氛围 → 写库 → 重算调色板并重写 `static/css/themes.css`。**同一文件重复导入只更新元数据，保留播放记录与收藏**。命令行导入不转码，音频由 `/media/<相对路径>` 直接提供；mp3/ogg/m4a 能否播放取决于浏览器。

注意：`python scripts/seed_demo.py` 会清空曲库（包括上传与导入的曲目）并恢复 6 首演示曲目；重置后重新上传 / 导入即可（元数据从文件重新读取）。

## 局域网其他设备访问（可选）

默认只监听 `127.0.0.1`（仅本机）。想让同一 Wi-Fi 下的手机 / 平板打开同一页面，可双击 **`run-phone.bat`**（等价 `run.bat --lan`），按窗口打印的 `http://192.168.x.x:8000/` 访问。页面在 ≤900px 宽度下会自动收成单列，并保留 `manifest.json` 与图标。打不开时检查：是否同一 Wi-Fi（校园网常隔离设备）、Windows 防火墙是否放行 Python、或换端口 `run.bat --lan --port 8010`。

## 功能地图（多页面工程项目，非单页）

| 路由 | 页面 | 关键能力 |
|---|---|---|
| `/` | 首页 | 大标题、搜索框（跳到资料库筛选）、最近播放、AI 精选推荐、莫奈取色色板卡、当前播放卡、无损上传入口 |
| `/player/{id}` | 播放页 | 封面模糊氛围背景（深色主题）、大封面与**翻面卡**（播放次数 / 第一次听 / 最近一次 / 累计时长 / 收藏，聚合自 `play_events`、`favorites`）、可点击定位的进度条、上一首/下一首/收藏、**莫奈取色色板卡片** |
| `/library` | 资料库 | **拖拽 / 点选上传无损音乐**（进度与逐文件结果）、曲目表（专辑 / 流派 / BPM / 时长 / 格式标签）、关键词筛选（`?q=`） |
| `/ai` | AI 电台 | 自然语言 → 歌单（4 首 + 理由）；LLM 结构化输出，失败自动降级规则引擎 |
| `/report` | 听歌报告 | 周聆听时长与环比、7 日柱状图、最常听艺人、单曲循环、关键词、AI 小结 |

全局：左侧导航（当前页高亮）+ 底部**常驻播放条**（封面 / 标题 / 上一首 / 播放暂停 / 下一首 / 可点击定位进度条 / 音量记忆）；空格键播放/暂停。播放页的 `theme-{slug}` 类挂在 `.app` 根节点，整屏（含侧栏与播放条）一起切换到该封面的深色调色板。

静态挂载：`/static`（界面资源与封面）、`/media`（`data/music` 下的本地音频，Starlette FileResponse 支持 Range → 206）。

REST API：`GET /api/tracks`、`POST /api/tracks/upload`（multipart，字段名 `files`）、`GET /api/tracks/{id}/palette`、`POST /api/player/play`、`POST /api/favorites/{id}`、`GET /api/report/weekly`、`POST /api/ai/playlist`、`GET /api/health`。

## 技术架构（框架）

```
monet-music/
├── app/
│   ├── main.py                 # FastAPI 入口、5 个页面路由、模板上下文与过滤器
│   ├── api/routes.py           # REST API（Pydantic 校验 + 无损上传接口）
│   ├── core/
│   │   ├── config.py           # 路径 + .env（AI 接口配置）
│   │   └── database.py         # SQLite 建表与连接（标准库 sqlite3）
│   ├── services/
│   │   ├── palette.py          # ★ 莫奈取色：封面 → 种子色 → 明/暗两套色调 → CSS 变量
│   │   ├── demo_assets.py      # Pillow 绘制原创封面 + wave 合成示例音频
│   │   ├── seed.py             # 演示数据：曲库、播放事件、收藏
│   │   ├── library.py          # 曲目查询 / 最近播放 / 播放事件 / 收藏 / 翻面卡聚合
│   │   ├── analytics.py        # 听歌报告：周聚合、环比、关键词、AI 小结
│   │   ├── ai_dj.py            # AI 电台：LLM（Pydantic 校验）+ 规则引擎兜底
│   │   ├── importer.py         # 导入核心：读标签 / 封面 / 氛围推断 / register_track
│   │   └── uploads.py          # 网页上传：格式校验 / 落盘 / ffmpeg 无损转 FLAC
│   └── templates/              # Jinja2 多页面模板（pages / screens / partials）
├── static/
│   ├── css/desktop.css         # 桌面端设计系统（侧栏 / 播放条 / 卡片 / 上传区 / 报告网格）
│   ├── css/themes.css          # 自动生成：每个封面主题的明/暗 CSS 变量
│   ├── js/app.js               # 播放内核、播放条、进度拖动、音量、收藏、翻面、AI、上传
│   ├── covers/  audio/         # 程序生成的封面与示例音频
│   ├── icons/  manifest.json   # 图标与 PWA 清单
├── scripts/                    # seed_demo.py / import_music.py（命令行入口）/ export_preview.py（预览板）
├── tests/                      # test_core / test_import_music / test_upload / test_run
├── preview/                    # 桌面端截图与视觉预览板
└── data/                       # SQLite、palettes.json、music/（上传/导入的音频）
```

### 1) 莫奈取色（`app/services/palette.py`）

1. 封面缩放至 96×96，Pillow **中位切分量化**聚成 12 色；
2. 选种子色：`0.55×饱和度 + 0.25×占比 + 0.20×明度适中性`（近灰 / 近黑 / 近白降权）；
3. 由种子色相生成**亮色 / 暗色两套语义色调**（primary、primary-container、surface、surface-high、tertiary…）；
4. 输出 `static/css/themes.css` 的 `.theme-{slug}` 与 `.theme-{slug}.scheme-dark`，页面根部换类名即可整屏换肤；上传或导入新歌时按封面重算并追加主题。

### 2) 桌面端前端（`static/css/desktop.css`）

- 布局：左侧固定导航（品牌 / 4 个页面 / 莫奈取色说明）+ 主内容滚动区 + 底部 86px 常驻播放条；内容最大宽度 1240px；
- 卡片与材质：18–22px 圆角、`surface-container` 分层、半透明播放条 + `backdrop-filter`；
- 播放页：封面高斯模糊做氛围背景，左封面右信息两栏；封面 3D 翻面（`library.track_stats` + CSS `rotateY` + `data-flip`），背面是真实播放记录生成的数据卡，不新增表、不写死数字，`prefers-reduced-motion` 关闭过渡；
- 上传区：虚线拖拽区 + 进度条 + 逐文件结果列表（刷新页面后仍保留结果），支持键盘操作与 `aria-live`。

### 3) 无损上传链路（`app/services/uploads.py`）

`POST /api/tracks/upload`（multipart，`files` 可多个）→ 逐个文件：
1. 只接受 `.flac / .wav / .aiff / .aif / .m4a / .ape / .wv`，大小上限 300 MB，文件名去路径与非法字符（保留中文）；
2. 流式写临时文件（`data/music/.uploading/*.part`）并同时算 SHA-256；
3. FLAC / WAV 直接落盘；其余格式用 ffmpeg 以 `-c:a flac` **无损转码**（`.m4a` 先校验编码为 `alac`，AAC 拒绝），封面用 mutagen 补写进 FLAC；
4. 同名同内容复用旧文件（幂等更新），同名不同内容追加短哈希；
5. `importer.register_track()` 读标签 / 抽封面 / 写库 → `refresh_palettes()` 重写主题 CSS；
6. 返回每个文件的 `{file, status: added|updated|failed, title, artist, format, transcoded, error}`；失败的文件会清理落盘残留，不影响同批其他文件。

### 4) AI 电台（`app/services/ai_dj.py`）

- 配置 `.env` 后调用 OpenAI 兼容大模型，要求返回严格 JSON，经 **Pydantic**（`AIPlaylist`）校验、过滤不存在的曲目 id；
- 未配置 / 超时 / 解析失败 → 自动降级本地规则引擎（氛围标签 3 分 + BPM 区间 2 分 + 关键词 1 分），离线可演示；
- 选型理由：取色、统计等「算数」交给规则与公式，非结构化理解与推荐文案交给 LLM，各司其职。

### 5) 听歌报告（`app/services/analytics.py`）

按上一个完整自然周聚合 `play_events`：总时长、环比、峰值日、每日分布、最常听艺人、单曲循环、关键词与规则化 AI 小结。

## 对照任务书

| 要求 | 本项目 |
|---|---|
| 使用 Python、完整工程项目 | FastAPI + SQLite + Jinja2 + 服务分层 + 测试 + 一键启动 |
| 场景真实 | 个人日常听歌 + 本地无损曲库管理 + 听歌数据回顾 |
| AI 模型/平台选型 | LLM 歌单生成 + 规则兜底；Pillow 取色算法；讲清“为什么不用 AI 算数” |
| 数据来源与合规 | 播放事件为演示生成（已脱敏，无个人信息）；封面/音频原创程序生成，无版权素材 |
| 可本地运行 | `run.bat` 一键启动；断网/无 Key 正常演示 |
| AIGC 声明 | 封面为程序绘制、示例音频为程序合成；文档/说明按“部分 AI 生成”标注 |

## 已知边界（后续可做）

- 演示曲库为 6 首程序生成曲目；真实曲库通过网页上传无损音乐（或命令行 `scripts/import_music.py`）接入。BPM 只读标签值，无标签时按 90 处理，未做音频节拍分析。
- 无损转码依赖 ffmpeg（`imageio-ffmpeg` 自带）；未安装时 ALAC/AIFF/APE/WavPack 会给出明确失败原因，FLAC / WAV 不受影响。上传为单请求内串行处理、单文件 ≤300 MB，不适合超大批量导入（大批量用命令行）。
- 应用没有登录与权限控制，设计为**本机单人使用**；不要直接暴露到公网。
- AI 电台默认走规则引擎；配置 `.env` 后可切换 LLM，需按提供方文档确认模型名与网络。
- 示例音频为 16 秒程序合成片段，演示曲目时长标签为演示元数据（播放页进度条按真实音频时长更新）；真实上传曲目时长与音频一致。
- 网页上传只接受无损格式；mp3/ogg 等有损格式仍可用命令行导入（是否可播放取决于浏览器）。

## 数据与声明

- 原创性：代码、界面、封面、音频均为本项目原创生成，未使用第三方受版权保护的素材。
- 合规性：未收集任何真实个人信息；演示播放事件为脚本生成的虚构记录。
- 真实性：预览图由实际页面渲染截图得到，非手绘效果图。
- AI 使用：开发过程使用 AI 助手辅助编码，界面素材由程序绘制，不属于 AIGC 图片；文档与说明按课程要求标注。
