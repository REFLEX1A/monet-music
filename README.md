# 一 · 本地音乐播放器

> 《数据科学与人工智能》结课作品 · 单人项目
> 一个用 Python 写的**电脑端本地音乐播放器**：**深色玻璃（Dark Glass）桌面界面**——黑场 + 悬浮玻璃胶囊顶栏与播放坞 + **3D 封面扇面选歌台**；**强调色与整站辉光由专辑封面实时提取（莫奈取色）**，并自动保证 WCAG 对比度 ≥ 4.5:1；支持**上传任意格式音乐**（MP3 / FLAC / WAV / M4A / AAC / OGG / Opus / AIFF / APE / WavPack / WMA 等，浏览器不能直接播放的自动转成 FLAC）；内置**一首演示曲《無能》**；选歌台点选封面即进**全屏歌词玻璃舞台**（左侧封面扇面 + 右侧歌词玻璃窗，按 LRC 时间戳把每句歌词排成大字逐行去模糊入场，无设置面板；严格跟歌同步，前奏阶段首句以暗淡虚焦的等待态预显在窗里、到点再高亮入场；单击底部播放坞里的歌曲同样进歌词）；点居中封面进歌词时卡片先短暂悬浮，换页后自动飞向左侧叠放的封面卡面落位；歌词舞台与选歌台的发光配色同样由封面取色推导（与舞台同源的 +38° 邻近色相，换一首歌换一套光），**没有歌词的曲目显示「纯音乐请欣赏」**；另有**歌词页内的 AI 翻译字幕**（中文 / English / 日本語 / 한국어，默认预设 DeepSeek `deepseek-flash`，与歌曲分析共用 API 配置，逐句对齐并缓存）、**站内 SPA 导航（切页不断播）**、**可接入 API 的 AI 歌曲分析** 与 **听歌报告**。

![预览](preview/board.png)

## 预览图

| 文件 | 说明 |
|---|---|
| `preview/board.png` / `board.html` | 视觉总览板（八张桌面端实机截图 + 《無能》封面取色的亮 / 暗两套强调色；HTML 图片已内联，可直接双击打开） |
| `preview/home.png` | 选歌台（深色玻璃：3D 封面扇面、选中卡按封面着色发光、居中卡底部写曲名与艺人；曲目少时镜像补位） |
| `preview/player.png` | 播放页 · 無能（深色玻璃，封面翻面卡 + 播放记录） |
| `preview/lyrics.png` | 全屏歌词玻璃舞台（左侧封面扇面 + 右侧歌词玻璃窗 + 顶部退出 / 曲名徽标 / AI 翻译 + 底部玻璃播放坞） |
| `preview/flip-front.png` / `flip-back.png` | 播放页封面翻面：正面封面 / 背面播放记录（“看不见的背面”） |
| `preview/library.png` | 资料库 · 任意格式上传区与曲目表 |
| `preview/report.png` | 听歌报告 · 本周回顾 |
| `preview/ai.png` | 歌曲分析（AI，本地规则预览） |

## 快速开始（Windows）

```bat
python -m pip install -r requirements.txt
run.bat
```

或手动启动：`python run.py`（与双击 `run.bat` 等价，服务就绪后自动打开浏览器；支持 `--port 8010` 换端口、`--no-browser` 不开浏览器；端口被别的程序占用会给出提示）。
也可直接用 uvicorn：`python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`，再打开 <http://127.0.0.1:8000>。
首次启动若发现曲库为空会自动补齐演示数据，**无需联网、无需 API Key 也能完整演示**。

运行测试：`python -m pytest -q`（共 39 项）。`run.bat` 会按「`.venv` → PATH 里的 `python` → `py -3` → WorkBuddy 自带 Python → 常见安装目录」逐个探测，**优先选用依赖齐全的解释器**；一个都缺依赖时会对第一个可用的 Python 自动执行 `pip install -r requirements.txt` 再启动（避免选中没装 uvicorn 的系统 `py -3` 而报 `ModuleNotFoundError`）。重新导出预览板：`python scripts/export_preview.py` 生成 `preview/board.html`，再用浏览器整页截图即可（仓库已附带 `preview/board.png`；`preview/*.png` 为 1440px 宽桌面端实机截图）。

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

- 单文件上限 300 MB；上传后自动读取标签（标题 / 歌手 / 专辑 / 流派 / BPM；ID3、MP4、Vorbis、APEv2、ASF 等容器均支持）、抽取内嵌封面（没有则生成抽象渐变封面）、推断氛围标签、写入 SQLite，并**为该曲重算封面取色、重写 `static/css/themes.css`**，立刻出现在曲库并可用于 AI 歌曲分析。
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

默认只监听 `127.0.0.1`（仅本机）。想让同一 Wi-Fi 下的手机 / 平板打开同一页面，可双击 **`run-phone.bat`**（等价 `run.bat --lan`），按窗口打印的 `http://192.168.x.x:8000/` 访问。页面在 ≤900px 宽度下会自动收成单列（胶囊导航只留图标、播放坞贴底、选歌台改为纵向流式、歌词舞台改单栏），并保留 `manifest.json` 与图标。打不开时检查：是否同一 Wi-Fi（校园网常隔离设备）、Windows 防火墙是否放行 Python、或换端口 `run.bat --lan --port 8010`。

## 功能地图（多页面工程项目，非单页）

| 路由 | 页面 | 关键能力 |
|---|---|---|
| `/` | **选歌台**（主界面） | 3D 封面扇面：点击两侧卡片 / 方向键 / 左右滑动 / 两侧箭头翻动，点居中卡片 = 卡片先短暂抬起悬浮，换页后自动飞到歌词页左侧叠放的封面卡面落位并进入歌词、自动播放（转场层克隆选中卡的封面 / 序号 / 曲名与取色发光色，落位后与真实卡面交叉溶解）；曲目不足 7 首时重复几轮补满扇面（镜像卡片只是同一首歌）。选中卡的曲名 / 艺人写在封面底部 caption，翻到哪首就整页辉光与选中卡着色切到该封面的莫奈配色；右上保留搜索（跳资料库筛选）与上传入口 |
| `/player/{id}` | 播放页 | 大封面与**翻面卡**（播放次数 / 第一次听 / 最近一次 / 累计时长 / 收藏，聚合自 `play_events`、`favorites`）、可点击定位的进度条、上一首/下一首/收藏 |
| `/library` | 资料库 | **拖拽 / 点选上传任意格式音乐**（进度与逐文件结果）、曲目表（专辑 / 流派 / BPM / 时长 / 格式标签）、关键词筛选（`?q=`） |
| `/lyrics`、`/lyrics/{id}` | **全屏**歌词玻璃舞台（点选歌台居中封面、资料库歌曲行或底部播放坞歌曲即入） | 固定铺满视口的黑场玻璃舞台：左侧封面扇面（后排灰度卡 + 最前一张按封面取色着色的发光玻璃片）与「正在播放」信息卡（来源 / 格式 / 莫奈配色种子色），右侧歌词玻璃窗（LYRICS / 序号 n/总数 / 当前句大字 / 底部细进度）。左上「退出歌词」（或 Esc，先关配置面板再退出）回到进入前的页面、中间徽标显示「曲名 · 歌词来源」、右上**语言下拉 + AI 翻译**；读取内嵌 LRC / 同目录 `.lrc`：**第一句时间戳之前把首句以等待态预显**（`.is-wait`：暗淡、轻虚焦、发光竖条未亮，面板左下角提示“♪ 前奏 · 首句将在 0:10 亮起”），到点后首句原地点亮（抬亮 + 去虚焦 + 发光字晕 + 竖条展开），之后每句排成 1~3 行大字逐行去模糊入场、换句时旧句上移虚化退场；**AI 翻译**把当前句译文显示为带语种标签的玻璃字幕条（开关即时生效，语种可选中文 / English / 日本語 / 한국어，译文按曲目 + 语种缓存，未配置接口时在页内弹出居中玻璃面板填 Base URL / 模型 / API Key）；底部玻璃胶囊控制条含播放 / 标题 / 时间 / 进度（可点按定位）/ 上下首 / 播放页；**无歌词时歌词窗显示「纯音乐请欣赏」**（律动音柱 + 曲名说明，右上写「纯音乐 · INSTRUMENTAL」，顶部徽标写「曲名 · 纯音乐」，不出翻译入口）。无时间戳歌词按每行约 4 秒估算 |
| `/ai` | 歌曲分析（AI） | 选一首歌 → 读取元数据、BPM 与内嵌歌词 → 大模型输出结构化分析（风格 / 情绪 / 能量 / 主题 / 歌词解读 / 编曲听感 / 适合场景 / 亮点 / 风格参考），经 Pydantic 校验并缓存；未配置 API 或调用失败时自动降级本地规则；页面内「API 设置」可直接配置接口 |
| `/report` | 听歌报告 | 周聆听时长与环比、7 日柱状图、最常听艺人、单曲循环、关键词、AI 小结 |

全局：顶部固定**悬浮玻璃胶囊导航**（品牌「一」+ 选歌 / 资料库 / 歌曲分析 / 听歌报告 + 本地状态 / 上传入口；当前页以封面强调色点亮）+ 底部**悬浮玻璃播放坞**（封面 / 标题 / 上一首 / 播放暂停 / 下一首 / 可点击定位进度条 / 音量记忆；**单击播放坞里的歌曲进入它的全屏歌词**）；空格键播放/暂停，选歌台内 ← → 翻歌。界面固定为深色玻璃，不跟随系统明暗切换：每个页面的 `.app` 由模板把当前主题的**暗色强调色**写成内联 `--accent*`，切歌/切页后 `app.js` 再请求 `/api/tracks/{id}/palette`，只取其中 `dark` 方案覆盖到 `.app`（选歌台另取 `glass` 方案驱动本页 `--pick-*` 辉光），所以从歌词页切回选歌台、资料库、报告或歌曲分析时，强调色仍跟着**正在播放**的那张封面走；选歌台默认停在正在播放的那首（从歌词页返回时由 `initPicker` 对齐）。**站内导航全部走 SPA**（`app.js` 的 `navigate()`：`fetch` 新页面 → 用 `DOMParser` 取出新 `.app` 替换 `.app.innerHTML` → `pushState` → 重新绑定页面逻辑）：`<audio id="monet-audio">` 在 `.app` 之外从不重建，所以点顶栏、点歌曲、搜索、上传后刷新列表、上一首 / 下一首都不会打断正在播放的歌；页面数据从 `<script type="application/json" id="monet-data">` 读取，不 `eval`。播放状态同时挂在 `body` 与 `.screen` 的 `.is-playing` 上：主播放键、播放坞播放键、歌词舞台播放键统一在 ▶ / ❚❚ 间切换。进入全屏歌词时 `body.is-lyrics-view` 隐藏顶栏与播放坞，并把 `.main` 整体抬到最上层。首页与播放页不放「封面取色」色板卡，取色结果作为主题色、玻璃辉光与 `/api/tracks/{id}/palette` 数据保留。

静态挂载：`/static`（界面资源、演示曲与封面）、`/media`（`data/music` 下的本地音频，Starlette FileResponse 支持 Range → 206）。

REST API：`GET /api/tracks`、`POST /api/tracks/upload`（multipart，字段名 `files`）、`GET /api/tracks/{id}/palette`、`POST /api/player/play`、`POST /api/favorites/{id}`、`GET /api/report/weekly`、`POST /api/ai/analyze`（`{track_id, force?}`）、`GET /api/ai/analysis/{track_id}`、`POST /api/lyrics/translate`（`{track_id, lang, force?}`；未配置接口返回 400 `not_configured`）、`GET|POST /api/ai/config`、`GET /api/health`。

## 技术架构（框架）

```
monet-music/
├── app/
│   ├── main.py                 # FastAPI 入口、6 个页面路由、模板上下文与过滤器
│   ├── api/routes.py           # REST API（Pydantic 校验 + 任意格式上传接口）
│   ├── core/
│   │   ├── config.py           # 路径 + .env + 页面保存的 AI 接口配置（data/ai_config.json）
│   │   └── database.py         # SQLite 建表与连接（标准库 sqlite3）
│   ├── services/
│   │   ├── palette.py          # ★ 封面取色：封面 → 种子色 → 明/暗语义色 + 强调色（含 WCAG 对比度拟合）
│   │   ├── demo_assets.py      # 演示曲清单（《無能》音频 / 封面路径与元数据）
│   │   ├── seed.py             # 演示数据：曲库、播放事件、收藏（单曲演示库）
│   │   ├── library.py          # 曲目查询 / 最近播放 / 播放事件 / 收藏 / 翻面卡聚合
│   │   ├── analytics.py        # 听歌报告：周聚合、环比、关键词、AI 小结
│   │   ├── lyrics.py           # 歌词：读取内嵌 / 同目录 .lrc → 解析时间戳（多时间戳展开、跳过署名行）
│   │   ├── translation.py      # AI 歌词翻译：去重逐句 → LLM 返回等长 JSON 译文 → 行数校验 / 重试 → SQLite 缓存
│   │   ├── song_analysis.py    # AI 歌曲分析：读歌词/特征 → LLM（Pydantic 校验）+ 本地规则兜底 + SQLite 缓存
│   │   ├── importer.py         # 导入核心：读标签 / 封面 / 氛围推断 / 内容判定 / ffmpeg 转 FLAC / register_track
│   │   └── uploads.py          # 网页上传：任意格式 → 原生直存或转 FLAC → 登记
│   └── templates/              # Jinja2 多页面模板（pages / screens / partials）
├── static/
│   ├── css/desktop.css         # Dark Glass 设计系统（黑场 + 玻璃 + 固定深色 token）+ 选歌台 / 歌词舞台 + 主题强调色变量
│   ├── css/themes.css          # 自动生成：每个封面主题的亮色块 + 暗色媒体查询块
│   ├── js/app.js               # SPA 导航（换 .app 不重建 audio）、选歌台 3D 扇面、播放内核、播放条、进度拖动、音量、收藏、翻面、歌词玻璃舞台排版/同步、AI 译文字幕与配置面板、歌曲分析、上传
│   ├── audio/wu-neng.mp3       # 演示曲《無能》
│   ├── covers/wu-neng.jpg      # 《無能》封面（取自 MP3 内嵌封面）
│   ├── icons/  manifest.json   # 图标（黑底白字“一”）与 PWA 清单
├── scripts/                    # seed_demo.py / import_music.py（命令行入口）/ export_preview.py（预览板）
├── tests/                      # test_core / test_import_music / test_upload / test_run
├── preview/                    # 桌面端截图与视觉预览板
└── data/                       # SQLite、palettes.json、ai_config.json（本机 API 配置）、music/（上传/导入的音频）
```

### 1) 封面取色（`app/services/palette.py`）

1. 封面缩放至 96×96，Pillow **中位切分量化**聚成 12 色；
2. 选种子色：`0.55×饱和度 + 0.25×占比 + 0.20×明度适中性`（近灰 / 近黑 / 近白降权）；《無能》封面提取到 `#B0AC8E`（色相 52.9° 枯叶橄榄）；
3. 由种子色相生成**亮色 / 暗色两套语义色调**（primary、surface、tertiary…），并额外生成界面强调色 `accent / accent-text / accent-fill / accent-on`；
4. **对比度保障**：`_fit_contrast()` 从给定 HSL 明度逐步调暗（亮色）或提亮（暗色），直到对**最坏情况底色**（`--fill-2` 叠页面/卡片底：亮 `#E3E3E9`、暗 `#323234`）达到 WCAG AA 4.6:1 以上，留出取整余量；白字对 `accent-fill` 同样 ≥ 4.6:1。当前《無能》主题：亮色 `accent-text #6D6424` 对填充底 4.70:1、白字对 `accent-fill #80762B` 4.62:1；暗色 `accent-text #D8D097` 对填充底 8.16:1、白字对 `accent-fill #807630` 4.61:1；
5. 输出 `static/css/themes.css`：每个主题一个 `.theme-{slug}` 亮色块 + `@media (prefers-color-scheme: dark)` 里的同名暗色块，只覆盖 5 个强调色变量，不碰中性语义色；上传或导入新歌时按封面重算并追加主题。
6. **歌词舞台与玻璃界面取色**：`stage_scheme(seed)` 由种子色相推导全屏歌词舞台的 16 个 `--ly-*` 变量（水彩色块 +38° 邻近色、线条与网点取互补色、画布低饱和压暗、浅色墨字对比度 ≥ 7:1）；`glass_scheme(seed)` 再推导一套 8 个发光变量 `glow / glow-hi / glow-deep / glow-soft / tint / edge / ink / mist`——发光色相同样取 +38° 邻近色相（与舞台同源），但把饱和度与明度拉高，用于黑底上的玻璃辉光、选中卡片着色与边缘高光（《無能》橄榄 → 嫩绿光，红橙封面 → 暖金光；`ink` 对黑底对比度 ≥ 7:1）。`build_palette()` 把 `stage` 与 `glass` 一并写入 `/api/tracks/{id}/palette`（以及重建后的 `palettes.json`）。模板把 `glass` 写成 `.ly-stage` 的 `--ly-glow*` 与选歌台的 `--pick-*` 内联变量；测试覆盖色相推导方向、发光色亮度、墨色对比度 ≥ 7:1 与确定性。

### 2) 桌面端界面（`static/css/desktop.css`，Dark Glass 设计语言）

- **固定深色玻璃**：近黑底（`#050706`）+ 封面取色辉光；顶栏、播放坞、歌词面板、AI 弹层都用 `backdrop-filter: blur(24~40px) saturate(150~175%)` 的半透明玻璃，配 1px 浅色描边、顶部内高光与分层阴影；不再跟随 `prefers-color-scheme`，确保黑底上的对比度与辉光是确定的；
- **设计 token**：`--accent / --accent-text / --accent-fill / --accent-on` 由封面取色覆盖，其余为固定深色语义色（`--bg-grouped #050706`、`--label #f2f5ee`、`--label-2 rgba(236,242,232,.66)`、玻璃 `--glass-bg / --glass-border / --glass-highlight`）；字号阶梯 `--text-large-title … --text-caption-2`（rem）、间距 4/8/12/16/20/24/32、圆角 12/16/24、动效 `cubic-bezier(0.22, 1, 0.36, 1)`；只用系统字体栈，离线可用；
- **顶栏与播放坞**：≥900px 时顶栏为三栏网格（品牌 / 居中胶囊导航 / 状态与上传），播放坞悬浮在底部（`left: 50%; width: min(calc(100% - 40px), 1260px)`）；≤900px 导航只留图标、播放坞 `position: fixed` 贴底并折成两行；
- **选歌台（`/`）**：`initPicker()` 把 `.fan-card` 按与居中卡的距离写成 `--x / --y / --z / --ry / --rz / --s / --o / --blur`，在 1500px 透视的 `.fan-stage` 里排成 3D 封面扇面；居中卡去灰度、叠封面取色的高饱和着色并点亮辉光，两侧卡灰度压暗，最远 4 层外淡出且不可点。选中信息只写在居中封面的 `.fan-caption`（曲名 / 艺人）与底部圆点分页 / 计数上，主界面不再有悬浮小信息卡；`layoutFan()` 在点击、方向键、左右滑动、窗口缩放时重排，`paintTile()` 同步圆点分页与计数并拉取 `/api/tracks/{id}/palette` 切换本页 `--pick-*` 辉光。点居中卡进歌词时：`navigate(href, {autoplay:true, morph:card})` → `startPickerMorph(card)` 把选中卡的内容克隆到一个固定在原位的转场层（`.pick-morph`，同时 `.picker.is-picking` 让其余卡片与控件退场），先抬起悬浮（`.is-lifting`：上移 18px、放大 1.055、辉光变亮，`MORPH_LIFT_MS` 280ms 后再停 200ms）；至少等 `MORPH_SWAP_MS`（480ms）后换页，新页挂上后 `reveal()` 量左侧 `.ly-stack .ly-sheet--1` 的实际位置 / 大小 / 圆角，转场卡切 `.is-flying` 用 560ms（`MORPH_FLY_MS`）飞到该卡面上（带 -2° 倾角并缩放到卡面实际尺寸，曲名与序号在飞行中淡出），同时给 `body` 挂 `is-lyrics-enter`（舞台淡入，歌词窗、顶栏、播放坞、信息卡与后排封面卡错峰落定，最前卡面先隐去）；到点时 `body` 加 `is-card-landed`，真实卡面淡入、转场层加 `is-revealing` 淡出，随后清理类名与节点；`prefers-reduced-motion` 时跳过转场直接换页；曲目不足 7 首时服务端重复 5 轮并在 JS 里按 `data-no` 还原原始曲目，点击镜像卡也能正确选中；
- **歌词舞台**：左侧 `.ly-stack` 五张封面玻璃片（后排灰度、最前一张按取色着色并发光）+ `.ly-info` 玻璃信息卡；右侧 `.ly-panel` 歌词玻璃窗（顶栏序号 + 逐行大字 + 首句等待态 + 底部进度 + 前奏胶囊）；顶部 `.ly-topbar`、底部 `.ly-dock`、AI 配置 `.ly-ai-panel` 全部为玻璃胶囊 / 弹层；
- **其他页面**：资料库、播放页、报告、歌曲分析保留原布局与 DOM 结构，统一套用深色玻璃语义 token；`.card` 改为玻璃材质，表格分隔线、按钮、输入框、标签在深色下自动适配；播放页封面 3D 翻面（`library.track_stats` + CSS `rotateY` + `data-flip`）不变，背面仍是真实播放记录；
- **响应式**：≤1120px 收紧歌词两栏；≤960px 歌词改为纵向（封面缩成横排小扇面 + 信息卡，在面板上方），歌词窗占满宽度；≤900px 选歌台改为纵向流式（扇面 314px 高、底部留出播放坞高度、底部说明栏隐藏）；≤560px 进一步压缩歌词字号与间距、隐藏顶部曲名徽标；
- **辅助功能**：响应 `prefers-reduced-motion`（扇面位移动画关闭、全局过渡压到近 0）、`prefers-reduced-transparency`（玻璃退化为实心 `#0c110e`）、`prefers-contrast: more`（提高次级文字与描边对比度、加深选中卡着色）；保留 `:focus-visible` 焦点环与 `.visually-hidden`。

### 3) 任意格式上传链路（`app/services/uploads.py` + `importer.py`）

`POST /api/tracks/upload`（multipart，`files` 可多个）→ 逐个文件：
1. 只看内容不卡扩展名：大小上限 300 MB，文件名去路径与非法字符（保留中文）；
2. 流式写临时文件（`data/music/.uploading/*.part`）并同时算 SHA-256；
3. `importer.is_browser_playable()` 判断路线：`.mp3/.flac/.wav/.ogg/.oga/.opus` 原生可播；`.m4a` 用 mutagen 读 `info.codec`，`mp4a*`（AAC）可播、`alac` 不可播；
4. 原生：`read_meta()` 校验能读出时长后原样落盘（同内容复用、同名不同内容追加短哈希）；其余：先用 `read_meta()` 校验（坏文件在此拦下），再 `transcode_to_flac()` 用 ffmpeg `-map 0:a:0 -map_metadata 0 -vn -c:a flac -compression_level 5` 解码后无损封进 FLAC，并用 mutagen 补写封面；产物 `原名-<sha256[:8]>.flac`；
5. `importer.register_track()` 读标签 / 抽封面 / 写库 → `refresh_palettes()` 重写主题 CSS；
6. 返回每个文件的 `{file, status: added|updated|failed, title, artist, format, source_format, transcoded, track_id, error}`；失败的文件会清理落盘残留，不影响同批其他文件。

### 4) AI 歌曲分析（`app/services/song_analysis.py`）

**功能**：在「歌曲分析」页（`/ai`）选一首歌，读取它的元数据（歌名 / 艺人 / 专辑 / 流派 / BPM / 时长 / 氛围标签）与**内嵌歌词**（ID3 `USLT`、MP4 `©lyr`、Vorbis `LYRICS`、ASF `WM/Lyrics`；自动去掉 LRC 时间戳），交给大模型输出结构化解读：一句话总评、风格、情绪、能量值（1–10）、主题标签、歌词解读、编曲与听感、适合场景、亮点、风格参考；结果经 Pydantic（`SongAnalysis`）校验后写入 SQLite `track_analyses` 表缓存。

**接入 API（两种方式，任选其一）**：

1. **页面里配置（推荐，默认 DeepSeek）**：打开 `/ai` 右上角「API 设置」，或歌词页右上「AI 翻译」弹出的面板 → 点一下 **DeepSeek** 预设（自动填好 `https://api.deepseek.com` 与 `deepseek-flash`，另有 `DeepSeek Pro` = `deepseek-v4-pro`）→ 粘贴 API Key → 保存。配置写入本机 `data/ai_config.json`（已加入 `.gitignore` 不会进仓库）；API Key 不回显，留空保存表示保持原 Key；「清除配置」会删除该文件并回退环境变量。地址会自动规整（`/v1` 结尾的 DeepSeek 地址归一为 `https://api.deepseek.com`，模型留空自动补 `deepseek-flash`）。也支持任意 OpenAI 兼容的 `/chat/completions` 接口：

   | 平台 | Base URL | 模型示例 |
   |---|---|---|
   | **DeepSeek（默认预设）** | `https://api.deepseek.com` | `deepseek-flash`（另有 `deepseek-v4-pro`） |
   | 通义千问（DashScope 兼容模式） | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
   | 智谱开放平台 | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` |
   | 月之暗面 Kimi | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
   | 本地 Ollama | `http://127.0.0.1:11434/v1` | `qwen2.5:7b`（Key 随便填一个非空值即可） |

   **DeepSeek 专有适配**（只对 `*.deepseek.com` 生效，其他域名不加这两个字段以保持最大兼容）：请求体带 `thinking: {"type": "disabled"}` 关闭思考模式（关闭后 `temperature` 才生效，翻译与结构化输出更快更省），并带 `response_format: {"type": "json_object"}` 约束返回合法 JSON。

2. **`.env` / 环境变量**：在项目根目录 `.env` 写入 `MONET_AI_BASE_URL`、`MONET_AI_API_KEY`、`MONET_AI_MODEL`（进程环境变量优先加载，`.env` 不覆盖已有环境变量）；只设置 `DEEPSEEK_API_KEY` 时自动使用 DeepSeek 默认地址与 `deepseek-flash`。页面保存的配置优先于 `.env`。

**两级策略**：

- 配置了接口 → 调用大模型（`temperature 0.4`、超时 40s），提示词要求只输出 JSON 且“资料不足时明确说明，不编造发行时间、奖项、销量、榜单”；`_extract_json()` 去掉 markdown 代码块，`_coerce()` 宽松清洗（截断超长字段、夹紧能量值、把字符串标签拆成列表）后再用 `SongAnalysis` 严格校验；返回 `engine: "llm"` 与模型名；
- 未配置 / 超时 / 非 JSON / 校验失败 → **任何异常都降级**为本地规则分析（`engine: "local"`，`fallback_reason: "llm_unavailable"`）：只依据 BPM 分档能量、氛围标签、时长与歌词表层统计（行数、语种、重复句、感叹/疑问句数），**不做语义编造**，页面明确标注“本地规则”。

**缓存与隐私**：

- 缓存键是曲目特征指纹 `signature`（标题 / 艺人 / 专辑 / 流派 / BPM / 时长 / 氛围标签 / 歌词哈希）；曲目信息或歌词变化后旧缓存自动失效；`POST /api/ai/analyze {force: true}` 强制重新分析；
- 页面首屏：有缓存显示缓存，没有缓存就即时算一份本地规则预览（不落库、不调用 API，不产生费用）；点击「用 API 分析 / 重新分析」才真正请求接口。已缓存 LLM 结果时，未配置 API 也会直接读缓存；
- 发给模型的只有**文本特征**（元数据 + 内嵌歌词），**不发送音频文件**；API Key 只存在本机，`GET /api/ai/config` 只返回 `has_api_key` 布尔值。

**选型理由**：取色、BPM、时长、播放次数等「算数」交给规则与公式；歌词意象、风格情绪这类非结构化理解交给 LLM，并校验结构、记录 `engine/model/fallback_reason`，让“这次是不是 AI”写得明明白白。大模型接口默认预设 DeepSeek（`https://api.deepseek.com` · `deepseek-flash`）：OpenAI 兼容、国内可直连，关闭思考模式后翻译与结构化输出稳定且省 token；同时保留任意兼容接口的切换入口。

### 5) 动态歌词（`app/services/lyrics.py` + 歌词玻璃舞台）

**入口**：选歌台点居中封面（`navigate(..., {autoplay:true, morph:card})`，带卡片悬浮后飞向左侧卡面的转场、进入即播）、资料库曲目行，以及**底部播放坞里的歌曲**都进 `/lyrics/{id}`；顶栏不设歌词入口，播放页也不放「看歌词」按钮。点进的如果是正在播的同一首，`setTrack()` 不重装音源，直接续播。

**全屏舞台**：歌词页的 `.screen.lyrics.is-stage` 固定铺满视口（`position: fixed; inset: 0; z-index: 90`），`body.is-lyrics-view` 隐藏顶栏与播放坞、把 `.main` 抬到最上层。舞台分三层：`.ly-ambient` 黑场 + 三团封面取色辉光（`.ly-blob`）+ 弧线与星点（`.ly-doodle` / `.ly-stars`）→ `.ly-layout` 两栏（左侧 `.ly-visual` 封面扇面与信息卡，右侧 `.ly-panel` 歌词玻璃窗）→ `.ly-topbar` / `.ly-dock` / `.ly-ai-panel` 浮层。左上「退出歌词」（`data-ly-back`，有来路 `history.back()`，直接打开回 `/library`；Esc 先关配置面板再退出）、中间是「曲名 · 歌词来源」徽标、右上是语言下拉与 AI 翻译；回到选歌台时 `initPicker` 会自动把选中卡对齐到正在播放的那首。

**取词顺序**：音频同目录、同文件名的 `.lrc`（UTF-8 / GB18030 自动识别）优先 → 音频内嵌歌词（ID3 `USLT`、MP4 `©lyr`、Vorbis `LYRICS`、ASF `WM/Lyrics`）→ 都没有时进入**纯音乐状态**：歌词窗显示五根音柱的律动条 + 大字「纯音乐请欣赏」+「《曲名》没有歌词，请随着旋律安静地听」，面板右上写「纯音乐 · INSTRUMENTAL」，顶部徽标写「曲名 · 纯音乐」，不出现 AI 翻译入口。`parse_lrc()` 支持 `[mm:ss.xx]` / `[mm:ss:xx]` / `[mm:ss]`，一行多个时间戳展开成多行；`[ti:]/[ar:]` 等元数据标签、空文本的间奏时间戳，以及带时间戳的「作词 / 作曲 : 某某」署名行都不算歌词。没有时间戳的纯文本歌词按每行约 4 秒估算推进，不假装精确同步。

**逐句动画与同步**：不做样式 / 参数设置面板，版式由算法现算。`indexAt()` 二分查找「时间戳 ≤ 当前播放时间」的最后一句，**第一句之前返回 -1**（《無能》首句 9.96s，0:00–0:09 不抢拍出高亮句：首句以 `.ly-phrase.is-wait` 等待态预显在窗里——暗淡 0.34、轻虚焦、发光竖条收着，歌词窗左下角写“♪ 前奏 · 首句将在 0:10 亮起”；到点 `showPhrase(0)` 复用这个元素，去掉 `is-wait` 加 `is-in` 即高亮显现；拖回前奏 / 重播会回到等待态）。`wrapLyric()` 把一句排成 1~3 行：≤9 字保持整行；含空格的西文按词换行；无空格的中日文在不超过 9 字且两侧至少 3 字的前提下，优先在助词 / 标点（てをはがにでの、。！？等）后断开并选最靠近中点的一处；没有合适断点或超过 18 字则按字数均分，避免「叩い / て」这类把词尾切开的断法。每行 `.ly-row` 以 `--d` 错峰入场：`translateY(26px) + scale(.985) + blur(10px)` → 正常，单行步长 0.07–0.16s；高亮态再叠 46px 的取色发光字晕；换句时旧 `.ly-phrase` 加 `.is-leaving` 上移虚化退场，新句接替。`.ly-rows` 左侧有一根取色发光竖条（`::before` 用 `scaleY(0)` 收起，`.is-in` 时展开），`data-ly-count` 显示当前句序号，`data-ly-bar` 在面板底部同步播放进度。播放时 `requestAnimationFrame` 每帧 `tick()` 比对时间戳；**从别的页面 SPA 切进歌词页时若歌已在播，初始化后立即启动 rAF 循环**（不等下一次 `play` 事件）。

**画面质感**：舞台固定近黑（`#050706`），配色随封面现算——模板把 `stage` 写成 `.ly-stage` 的内联 `--ly-*` 变量，把 `glass` 写成 `--ly-glow / --ly-glow-hi / --ly-glow-deep / --ly-glow-soft / --ly-tint / --ly-edge`。`.ly-ambient` 的 `radial-gradient` 用这些变量叠出左上 / 右下两团大辉光，`.ly-blob` 是三团慢速漂移的模糊光斑，`.ly-doodle` 是两条取色弧线与一个发光圆点，`.ly-stars` 是稀疏星点，`.ly-grain` 提供极轻的胶片颗粒。左侧 `.ly-stack` 的五张 `.ly-sheet` 共用 `--sheet-cover`：后四张灰度压暗、按角度错开，最前一张 `.ly-sheet--1` 用 `::after` 叠上从 `--ly-glow` 到 `--ly-glow-deep` 的取色玻璃着色并点亮辉光；`.ly-info` 玻璃信息卡显示曲名 / 艺人 / 来源 / 格式 / 「莫奈配色 #种子色」。右侧 `.ly-panel` 为 36px 圆角深色玻璃窗（顶部高光发丝线、右上与左下取色内晕、`blur(34px)` 背板）；歌词是 800 字重的大字，字幕 `.ly-sub` 是带语种标签的玻璃条。`prefers-reduced-motion` 下全局规则把动画时长压到近 0。

**播放控制**：底部玻璃胶囊（`.ly-play` 播放键、标题 / 时间、`[data-seek]` 进度条、上下首、播放页）全部复用全局播放内核：`[data-player-toggle]` 由 `body.is-playing` 切换 ▶ / ❚❚ 与 `aria-label`，`[data-seek]` 点击定位后经 `updateProgress()` 回调 `onLyricsTick`（即 `tick`）立刻重排到新句；播放时 `rAF` 循环推进进度与换句，暂停即停。

**AI 翻译字幕（`app/services/translation.py`）**：

- **入口与交互**：右上 `.ly-ai` 玻璃胶囊 = 语言下拉（中文 / English / 日本語 / 한국어；日文等歌词默认译入中文，中文歌词默认译入 English）+「AI 翻译」开关。第一次点按请求 `POST /api/lyrics/translate`；拿到译文后按钮变为取色渐变的「隐藏译文」，再点可随时关 / 开字幕；切换语种若该语种未缓存会自动请求；上次选的语种记在 `localStorage`（`monet-lyrics-lang`）。译文作为字幕条（`.ly-sub`：取色语种标签 + 译文）贴在当前句大字下方，随句子一起入场 / 退场；开关、换语种、翻译返回时由 `refreshTrans()` 立即补到当前句上。
- **接口复用**：与「歌曲分析」共用同一套 OpenAI 兼容配置（页面「API 设置」或 `.env`）。没配置时点翻译不会报错退出，而是在歌词舞台中央弹出 `.ly-ai-panel` 玻璃面板填 Base URL / 模型 / API Key（保存到本机 `data/ai_config.json`，Key 不回显），保存后自动开始翻译；Esc 先关面板、再按才退出歌词。
- **翻译流程**：读取整首歌词 → `detect_language()` 判断语种 → **重复句（副歌 / 多时间戳展开的行）先去重**只送一次模型，每批最多 40 句 → 提示词要求只输出 `{"translations": [...]}`（`temperature 0.2`、超时 90s；DeepSeek 地址自动关闭思考模式并启用 JSON 输出）→ `_parse_translations()` 去掉代码块后解析并**严格校验译文条数 = 输入句数**（不符或空行先重试一次，仍不符就报错）→ 按原文映射回每一句，相同原文译文一致。
- **不编造**：与歌曲分析不同，翻译没有本地规则可降级——未配置接口返回 400 `not_configured`（前端弹配置面板），调用失败 / 行数不符返回 502 并显示错误提示，绝不凑一份假译文。
- **缓存**：成功结果写入 SQLite `lyrics_translations(track_id, lang, engine, model, signature, result, created_at)`，主键 `(track_id, lang)`；`signature` 是去重后歌词文本的 SHA-1 指纹，歌词变化后旧译文自动失效；页面渲染时把该曲所有语种的有效缓存写进 `#monet-data` 的 `translations`，刷新后直接显示、不重复请求；演示曲不预置译文，需配置接口后点翻译生成。

### 6) 听歌报告（`app/services/analytics.py`）

按上一个完整自然周聚合 `play_events`：总时长、环比、峰值日、每日分布、最常听艺人、单曲循环、关键词与规则化 AI 小结。当前演示数据（12.14–12.20）：4 小时 42 分、环比 +17%、峰值周四 59 分钟、最常听 österreich / 鎌野愛、单曲循环《無能》77 次、关键词 夜晚 / 氛围、平均 90 BPM。

## 对照任务书

| 要求 | 本项目 |
|---|---|
| 使用 Python、完整工程项目 | FastAPI + SQLite + Jinja2 + 服务分层 + 测试 + 一键启动 |
| 场景真实 | 个人日常听歌 + 本地曲库管理 + 听歌数据回顾 |
| AI 模型/平台选型 | 歌曲分析：OpenAI 兼容 LLM 结构化输出 + 本地规则兜底；歌词翻译：同一接口的等长 JSON 逐句翻译 + 行数校验 / 重试 + 缓存（不编造译文）；Pillow 取色算法配对比度拟合；讲清“为什么不用 AI 算数” |
| 数据来源与合规 | 播放事件为演示生成（虚构、无个人信息）；演示曲《無能》为用户提供、仅作课程演示，版权归原作者；界面图标与默认封面由程序生成 |
| 可本地运行 | `run.bat` 一键启动；断网/无 Key 正常演示 |
| AIGC 声明 | 界面图标与默认封面为程序绘制；演示曲为真实音乐作品（非 AIGC）；歌曲分析在未配置 API 时使用本地规则，不调用任何大模型；歌词翻译只在用户配置并点击后调用大模型、界面标注“AI 翻译”，不预置任何译文；文档/说明按“部分 AI 生成”标注 |

## 已知边界（后续可做）

- 演示曲库只有一首《無能》；真实曲库通过网页上传任意格式音乐（或命令行 `scripts/import_music.py`）接入。BPM 只读标签值，无标签时按 90 处理，未做音频节拍分析。
- 转码依赖 ffmpeg（`imageio-ffmpeg` 自带）；未安装时非原生格式（ALAC / AIFF / APE / WavPack / WMA 等）会给出明确失败原因，原生格式不受影响。上传为单请求内串行处理、单文件 ≤300 MB，不适合超大批量导入（大批量用命令行）。
- 转码只保留解码后的 PCM 与标签/封面，不保留原容器；有损格式（如 WMA）转成 FLAC 后体积会明显变大。
- 应用没有登录与权限控制，设计为**本机单人使用**；不要直接暴露到公网。
- 歌曲分析默认走本地规则；在页面「API 设置」或 `.env` 配置 OpenAI 兼容接口（Base URL / API Key / 模型）后由大模型解读，需按提供方文档确认模型名与网络，调用费用由提供方按 token 计费；模型可能出错或产生不准确解读，结果仅供参考，页面同时保留本地规则结果可对照；分析质量受歌词是否内嵌与元数据完整度影响（《無能》内嵌日文歌词 38 行、无流派标签）。
- 演示播放记录为脚本生成的虚构数据（单曲 143 次、周 77 次），自己点播放或上传新歌后会继续变化。
- 歌词只读取音频内嵌或同目录 `.lrc`，不联网搜索歌词；没有时间戳的歌词只能按每行约 4 秒估算、整句切换，不做逐字对时；歌词断行由算法生成（按字数、空格与常见助词 / 标点切分），不保证每句断行都符合语义；选歌台的镜像卡片只是同一首歌的重复展示，曲目少于 7 首时两侧会出现同一封面的镜像。演示曲《無能》内嵌 38 行日文 LRC，去掉开头两行署名后 36 句歌词参与动画。
- AI 歌词翻译必须有可用的大模型接口：离线 / 无 Key 时只能看原文歌词，没有预置译文或本地机翻。译文质量取决于所选模型，机器翻译可能误译、漏译或语气不准，只作理解参考；长歌词按每批 40 句（去重后）分多次请求，耗时与费用随句数上升；译文缓存只存在本机 SQLite，`seed_demo.py` 重置数据时一并清空。

## 数据与声明

- 原创性：代码、界面、图标与默认封面为本项目原创；演示曲《無能》（österreich / 鎌野愛）为用户提供的第三方音乐作品，版权归原作者所有，仅用于课程演示。
- 合规性：未收集任何真实个人信息；演示播放事件为脚本生成的虚构记录。
- 真实性：预览图由实际页面渲染截图得到，非手绘效果图；对比度数字由 `palette.contrast_ratio()` 实测（`tests/test_core.py` 中覆盖 accent-text / accent-fill / 歌词墨色 / 玻璃发光配色）。
- AI 使用：开发过程使用 AI 助手辅助编码并按其安装的 apple-design skill 做界面评审与实现；界面素材由程序绘制，不属于 AIGC 图片；文档与说明按课程要求标注。
