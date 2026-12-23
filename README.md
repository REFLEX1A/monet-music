# 一 · 本地音乐播放器

> 《数据科学与人工智能》结课作品 · 单人项目
> 一个用 Python 写的**电脑端本地音乐播放器**：Apple HIG 语义色 + Liquid Glass 功能层（侧栏 / 悬浮播放坞）的桌面界面；**强调色由专辑封面实时提取（封面取色）并自动保证 WCAG 对比度 ≥ 4.5:1**；支持**上传任意格式音乐**（MP3 / FLAC / WAV / M4A / AAC / OGG / Opus / AIFF / APE / WavPack / WMA 等，浏览器不能直接播放的自动转成 FLAC）；内置**一首演示曲《無能》**，并带 **AI 精选电台** 与 **听歌报告**。

![预览](preview/board.png)

## 预览图

| 文件 | 说明 |
|---|---|
| `preview/board.png` / `board.html` | 视觉总览板（六张桌面端实机截图 + 《無能》封面取色的亮 / 暗两套强调色；HTML 图片已内联，可直接双击打开） |
| `preview/home.png` | 首页 · 现在就听（亮色，封面取色） |
| `preview/player.png` | 播放页 · 無能（亮色，封面取色主题） |
| `preview/flip-front.png` / `flip-back.png` | 播放页封面翻面：正面封面 / 背面播放记录（“看不见的背面”） |
| `preview/library.png` | 资料库 · 任意格式上传区与曲目表 |
| `preview/report.png` | 听歌报告 · 本周回顾 |
| `preview/ai.png` | AI 电台 |

## 快速开始（Windows）

```bat
python -m pip install -r requirements.txt
run.bat
```

或手动启动：`python run.py`（与双击 `run.bat` 等价，服务就绪后自动打开浏览器；支持 `--port 8010` 换端口、`--no-browser` 不开浏览器；端口被别的程序占用会给出提示）。
也可直接用 uvicorn：`python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`，再打开 <http://127.0.0.1:8000>。
首次启动若发现曲库为空会自动补齐演示数据，**无需联网、无需 API Key 也能完整演示**。

运行测试：`python -m pytest -q`（共 26 项）。重新导出预览板：`python scripts/export_preview.py` 生成 `preview/board.html`，再用浏览器整页截图即可（仓库已附带 `preview/board.png`；`preview/*.png` 为 1440px 宽桌面端实机截图）。

## 演示曲

| 项目 | 内容 |
|---|---|
| 曲目 | 《無能》 — österreich / 鎌野愛 |
| 文件 | `static/audio/wu-neng.mp3`（8.9 MB，320 kbps CBR / 44.1 kHz / 立体声，3 分 40 秒） |
| 封面 | MP3 内嵌封面（900×900）缩裁为 `static/covers/wu-neng.jpg`（600×600） |
| 元数据 | 读自 MP3 的 ID3 标签；流派无标签时记为「未分类」，BPM 无标签按默认 90，氛围标签「夜晚 / 氛围」由规则推断 |
| 演示记录 | `scripts/seed_demo.py` 生成 12.14–12.20 一周的播放事件（77 次 / 4 小时 42 分 / 环比 +17%）；单曲历史累计 143 次、8 小时 44 分、已收藏 |
| 版权 | 版权归原作者所有，仅用于本课程作品演示；如需公开传播请替换为你拥有授权的音频 |

站点与界面已统一命名为 **「一」**（副标题“一首歌，一种颜色”）。旧的 6 首程序合成演示曲目与封面已全部移除，曲库里只保留这一首演示曲。

## 上传任意格式音乐（网页，推荐）

打开 **资料库**（`/library`）→ 点右上角 **「上传音乐」**，或把文件拖进虚线框（支持一次多选/多文件）。**不再按扩展名白名单拒绝**，而是按文件内容判断路线：

| 情况 | 处理方式 | 说明 |
|---|---|---|
| MP3 / FLAC / WAV / OGG / Opus，以及编码为 AAC 的 M4A | 原样保存到 `data/music/` | 浏览器原生可直接播放，逐字节不转码 |
| ALAC（.m4a）、AIFF、APE、WavPack、WMA、MKA、AC-3、TTA 等 ffmpeg 能解码的格式 | 解码后无损封进 FLAC | 解码出的 PCM 逐位保留，不产生二次有损；产物按源文件内容哈希命名（`原名-<sha256[:8]>.flac`），重复上传天然幂等；内嵌封面用 mutagen 补写进 FLAC |
| 不是音频或文件损坏 | 返回失败原因 | 不写库、不留残留文件（含 `.uploading/*.part`） |

- 单文件上限 300 MB；上传后自动读取标签（标题 / 歌手 / 专辑 / 流派 / BPM；ID3、MP4、Vorbis、APEv2、ASF 等容器均支持）、抽取内嵌封面（没有则生成抽象渐变封面）、推断氛围标签、写入 SQLite，并**为该曲重算封面取色、重写 `static/css/themes.css`**，立刻出现在曲库并可用于 AI 电台。
- 转码依赖 ffmpeg：优先用环境变量 `MONET_FFMPEG` 或 PATH 里的 `ffmpeg`，没有就用 `imageio-ffmpeg` 自带的二进制（已写进 `requirements.txt`）。只上传浏览器原生格式时完全不需要 ffmpeg；需要转码却没有 ffmpeg 时会给出明确的失败原因。
- 原生格式：同名同内容重复上传 = 更新元数据（保留播放记录与收藏）；同名不同内容 = 新文件加短哈希后缀，不覆盖旧文件。
- 上传完成自动刷新页面，并把每个文件的结果（新增 / 已更新 / 失败原因）显示在上传区下方；转码的文件会标注“源格式 → FLAC（浏览器不能直接播放，已自动转码）”。
- 文件只存在本机 `data/music/`，不上传云端；`data/music` 通过 `/media` 静态挂载播放（支持 Range 拖动进度）。

## 命令行导入本地音乐（可选）

把任意格式音乐放进 `data/music/`（可建子目录），或在命令行指定任意目录：

```bat
python scripts/import_music.py                              :: 扫描 data/music
python scripts/import_music.py --dir "D:/Music/周杰伦"       :: 库外目录：先复制进 data/music 再登记
python scripts/import_music.py --moods "夜晚,放松"            :: 强制指定氛围标签（默认按流派+BPM 推断）
python scripts/import_music.py --dry-run                    :: 只预览，不写库
```

核心逻辑在 `app/services/importer.py`（与网页上传共用 `register_track` 与 `transcode_to_flac`）：`mutagen` 读标签（读不出时退回 ffmpeg 探测时长）→ 抽/生成封面 → 推断氛围 → 写库 → 重算调色板并重写 `static/css/themes.css`。**同一文件重复导入只更新元数据，保留播放记录与收藏**。命令行导入时，浏览器不能直接播放的格式同样会解码转成 FLAC 入库。

注意：`python scripts/seed_demo.py` 会清空曲库（包括上传与导入的曲目）并恢复演示曲目《無能》及一周演示播放记录；重置后重新上传 / 导入即可（元数据从文件重新读取）。

## 局域网其他设备访问（可选）

默认只监听 `127.0.0.1`（仅本机）。想让同一 Wi-Fi 下的手机 / 平板打开同一页面，可双击 **`run-phone.bat`**（等价 `run.bat --lan`），按窗口打印的 `http://192.168.x.x:8000/` 访问。页面在 ≤900px 宽度下会自动收成单列（侧栏变顶栏、播放坞贴底），并保留 `manifest.json` 与图标。打不开时检查：是否同一 Wi-Fi（校园网常隔离设备）、Windows 防火墙是否放行 Python、或换端口 `run.bat --lan --port 8010`。

## 功能地图（多页面工程项目，非单页）

| 路由 | 页面 | 关键能力 |
|---|---|---|
| `/` | 首页 | 大标题、搜索框（跳到资料库筛选）、最近播放、为你推荐（AI 精选）、封面取色色板卡、当前播放卡、上传音乐入口 |
| `/player/{id}` | 播放页 | 大封面与**翻面卡**（播放次数 / 第一次听 / 最近一次 / 累计时长 / 收藏，聚合自 `play_events`、`favorites`）、可点击定位的进度条、上一首/下一首/收藏、**封面取色色板卡片** |
| `/library` | 资料库 | **拖拽 / 点选上传任意格式音乐**（进度与逐文件结果）、曲目表（专辑 / 流派 / BPM / 时长 / 格式标签）、关键词筛选（`?q=`） |
| `/ai` | AI 电台 | 自然语言 → 歌单（最多 4 首 + 理由；单曲演示库时返回 1 首）；LLM 结构化输出，失败自动降级规则引擎 |
| `/report` | 听歌报告 | 周聆听时长与环比、7 日柱状图、最常听艺人、单曲循环、关键词、AI 小结 |

全局：左侧玻璃侧栏（当前页高亮）+ 底部**悬浮玻璃播放坞**（封面 / 标题 / 上一首 / 播放暂停 / 下一首 / 可点击定位进度条 / 音量记忆）；空格键播放/暂停。`theme-{slug}` 类挂在 `.app` 根节点，整屏（含侧栏与播放坞）一起切换到该封面的强调色；中性色始终使用 Apple 语义色板，明暗外观跟随系统（`prefers-color-scheme`），不提供应用内明暗开关。

静态挂载：`/static`（界面资源、演示曲与封面）、`/media`（`data/music` 下的本地音频，Starlette FileResponse 支持 Range → 206）。

REST API：`GET /api/tracks`、`POST /api/tracks/upload`（multipart，字段名 `files`）、`GET /api/tracks/{id}/palette`、`POST /api/player/play`、`POST /api/favorites/{id}`、`GET /api/report/weekly`、`POST /api/ai/playlist`、`GET /api/health`。

## 技术架构（框架）

```
monet-music/
├── app/
│   ├── main.py                 # FastAPI 入口、5 个页面路由、模板上下文与过滤器
│   ├── api/routes.py           # REST API（Pydantic 校验 + 任意格式上传接口）
│   ├── core/
│   │   ├── config.py           # 路径 + .env（AI 接口配置）
│   │   └── database.py         # SQLite 建表与连接（标准库 sqlite3）
│   ├── services/
│   │   ├── palette.py          # ★ 封面取色：封面 → 种子色 → 明/暗语义色 + 强调色（含 WCAG 对比度拟合）
│   │   ├── demo_assets.py      # 演示曲清单（《無能》音频 / 封面路径与元数据）
│   │   ├── seed.py             # 演示数据：曲库、播放事件、收藏（单曲演示库）
│   │   ├── library.py          # 曲目查询 / 最近播放 / 播放事件 / 收藏 / 翻面卡聚合
│   │   ├── analytics.py        # 听歌报告：周聚合、环比、关键词、AI 小结
│   │   ├── ai_dj.py            # AI 电台：LLM（Pydantic 校验）+ 规则引擎兜底
│   │   ├── importer.py         # 导入核心：读标签 / 封面 / 氛围推断 / 内容判定 / ffmpeg 转 FLAC / register_track
│   │   └── uploads.py          # 网页上传：任意格式 → 原生直存或转 FLAC → 登记
│   └── templates/              # Jinja2 多页面模板（pages / screens / partials）
├── static/
│   ├── css/desktop.css         # Apple HIG 语义色 + Liquid Glass 功能层 + 莫奈强调色覆盖变量
│   ├── css/themes.css          # 自动生成：每个封面主题的亮色块 + 暗色媒体查询块
│   ├── js/app.js               # 播放内核、播放条、进度拖动、音量、收藏、翻面、AI、上传
│   ├── audio/wu-neng.mp3       # 演示曲《無能》
│   ├── covers/wu-neng.jpg      # 《無能》封面（取自 MP3 内嵌封面）
│   ├── icons/  manifest.json   # 图标（黑底白字“一”）与 PWA 清单
├── scripts/                    # seed_demo.py / import_music.py（命令行入口）/ export_preview.py（预览板）
├── tests/                      # test_core / test_import_music / test_upload / test_run
├── preview/                    # 桌面端截图与视觉预览板
└── data/                       # SQLite、palettes.json、music/（上传/导入的音频）
```

### 1) 封面取色（`app/services/palette.py`）

1. 封面缩放至 96×96，Pillow **中位切分量化**聚成 12 色；
2. 选种子色：`0.55×饱和度 + 0.25×占比 + 0.20×明度适中性`（近灰 / 近黑 / 近白降权）；《無能》封面提取到 `#B0AC8E`（色相 52.9° 枯叶橄榄）；
3. 由种子色相生成**亮色 / 暗色两套语义色调**（primary、surface、tertiary…），并额外生成界面强调色 `accent / accent-text / accent-fill / accent-on`；
4. **对比度保障**：`_fit_contrast()` 从给定 HSL 明度逐步调暗（亮色）或提亮（暗色），直到对**最坏情况底色**（`--fill-2` 叠页面/卡片底：亮 `#E3E3E9`、暗 `#323234`）达到 WCAG AA 4.6:1 以上，留出取整余量；白字对 `accent-fill` 同样 ≥ 4.6:1。当前《無能》主题：亮色 `accent-text #6D6424` 对填充底 4.70:1、白字对 `accent-fill #80762B` 4.62:1；暗色 `accent-text #D8D097` 对填充底 8.16:1、白字对 `accent-fill #807630` 4.61:1；
5. 输出 `static/css/themes.css`：每个主题一个 `.theme-{slug}` 亮色块 + `@media (prefers-color-scheme: dark)` 里的同名暗色块，只覆盖 5 个强调色变量，不碰中性语义色；上传或导入新歌时按封面重算并追加主题。

### 2) 桌面端界面（`static/css/desktop.css`，依据 apple-design skill）

- **两层结构**：功能层（侧栏、播放坞、封面上的提示条）用 Liquid Glass 近似材质（`backdrop-filter: blur(24px) saturate(180%)`、0.5px 描边、顶部内高光）；内容层（卡片、列表、报告）用不透明 Apple 语义色（`--bg-grouped` / `--bg-cell`），不堆玻璃与重阴影；
- **设计 token**：HIG 字号阶梯（`--text-large-title` … `--text-caption-2`，rem 随浏览器字号缩放）、间距 4/8/12/16/20/24/32、圆角 10/14/22、动效 0.3–0.4s `cubic-bezier(0.32, 0.72, 0, 1)`、可点击目标 ≥ 44×44px、只用系统字体栈；
- **明暗跟随系统**：`prefers-color-scheme` 切换整套语义色；同时响应 `prefers-reduced-motion`、`prefers-reduced-transparency`（玻璃退化为实心 `--bg-elevated`）、`prefers-contrast: more`；
- **布局**：≥900px 时内容列从固定侧栏（260px）右侧的模糊玻璃下滑过，内容最大宽度 1120px；≤900px 侧栏变顶栏、播放坞 `position: fixed` 贴底、各页收为单列；
- **播放页**：左封面右信息两栏；封面 3D 翻面（`library.track_stats` + CSS `rotateY` + `data-flip`），背面是真实播放记录生成的数据卡，不新增表、不写死数字；
- **上传区**：虚线拖拽区 + 进度条 + 逐文件结果列表（刷新页面后仍保留结果），支持键盘操作与 `aria-live`。

### 3) 任意格式上传链路（`app/services/uploads.py` + `importer.py`）

`POST /api/tracks/upload`（multipart，`files` 可多个）→ 逐个文件：
1. 只看内容不卡扩展名：大小上限 300 MB，文件名去路径与非法字符（保留中文）；
2. 流式写临时文件（`data/music/.uploading/*.part`）并同时算 SHA-256；
3. `importer.is_browser_playable()` 判断路线：`.mp3/.flac/.wav/.ogg/.oga/.opus` 原生可播；`.m4a` 用 mutagen 读 `info.codec`，`mp4a*`（AAC）可播、`alac` 不可播；
4. 原生：`read_meta()` 校验能读出时长后原样落盘（同内容复用、同名不同内容追加短哈希）；其余：先用 `read_meta()` 校验（坏文件在此拦下），再 `transcode_to_flac()` 用 ffmpeg `-map 0:a:0 -map_metadata 0 -vn -c:a flac -compression_level 5` 解码后无损封进 FLAC，并用 mutagen 补写封面；产物 `原名-<sha256[:8]>.flac`；
5. `importer.register_track()` 读标签 / 抽封面 / 写库 → `refresh_palettes()` 重写主题 CSS；
6. 返回每个文件的 `{file, status: added|updated|failed, title, artist, format, source_format, transcoded, track_id, error}`；失败的文件会清理落盘残留，不影响同批其他文件。

### 4) AI 电台（`app/services/ai_dj.py`）

- 配置 `.env` 后调用 OpenAI 兼容大模型，要求返回严格 JSON，经 **Pydantic**（`AIPlaylist`）校验、过滤不存在的曲目 id；
- 未配置 / 超时 / 解析失败 → 自动降级本地规则引擎（氛围标签 3 分 + BPM 区间 2 分 + 关键词 1 分），离线可演示；
- 选型理由：取色、统计等「算数」交给规则与公式，非结构化理解与推荐文案交给 LLM，各司其职。

### 5) 听歌报告（`app/services/analytics.py`）

按上一个完整自然周聚合 `play_events`：总时长、环比、峰值日、每日分布、最常听艺人、单曲循环、关键词与规则化 AI 小结。当前演示数据（12.14–12.20）：4 小时 42 分、环比 +17%、峰值周四 59 分钟、最常听 österreich / 鎌野愛、单曲循环《無能》77 次、关键词 夜晚 / 氛围、平均 90 BPM。

## 对照任务书

| 要求 | 本项目 |
|---|---|
| 使用 Python、完整工程项目 | FastAPI + SQLite + Jinja2 + 服务分层 + 测试 + 一键启动 |
| 场景真实 | 个人日常听歌 + 本地曲库管理 + 听歌数据回顾 |
| AI 模型/平台选型 | LLM 歌单生成 + 规则兜底；Pillow 取色算法；讲清“为什么不用 AI 算数” |
| 数据来源与合规 | 播放事件为演示生成（虚构、无个人信息）；演示曲《無能》为用户提供、仅作课程演示，版权归原作者；界面图标与默认封面由程序生成 |
| 可本地运行 | `run.bat` 一键启动；断网/无 Key 正常演示 |
| AIGC 声明 | 界面图标与默认封面为程序绘制；演示曲为真实音乐作品（非 AIGC）；文档/说明按“部分 AI 生成”标注 |

## 已知边界（后续可做）

- 演示曲库只有一首《無能》；真实曲库通过网页上传任意格式音乐（或命令行 `scripts/import_music.py`）接入。BPM 只读标签值，无标签时按 90 处理，未做音频节拍分析。
- 转码依赖 ffmpeg（`imageio-ffmpeg` 自带）；未安装时非原生格式（ALAC / AIFF / APE / WavPack / WMA 等）会给出明确失败原因，原生格式不受影响。上传为单请求内串行处理、单文件 ≤300 MB，不适合超大批量导入（大批量用命令行）。
- 转码只保留解码后的 PCM 与标签/封面，不保留原容器；有损格式（如 WMA）转成 FLAC 后体积会明显变大。
- 应用没有登录与权限控制，设计为**本机单人使用**；不要直接暴露到公网。
- AI 电台默认走规则引擎；配置 `.env` 后可切换 LLM，需按提供方文档确认模型名与网络；单曲演示库时 AI 电台只能推荐这 1 首。
- 演示播放记录为脚本生成的虚构数据（单曲 143 次、周 77 次），自己点播放或上传新歌后会继续变化。

## 数据与声明

- 原创性：代码、界面、图标与默认封面为本项目原创；演示曲《無能》（österreich / 鎌野愛）为用户提供的第三方音乐作品，版权归原作者所有，仅用于课程演示。
- 合规性：未收集任何真实个人信息；演示播放事件为脚本生成的虚构记录。
- 真实性：预览图由实际页面渲染截图得到，非手绘效果图；对比度数字由 `palette.contrast_ratio()` 与 apple-design skill 的 `scripts/contrast.mjs` 实测。
- AI 使用：开发过程使用 AI 助手辅助编码并按其安装的 apple-design skill 做界面评审与实现；界面素材由程序绘制，不属于 AIGC 图片；文档与说明按课程要求标注。
