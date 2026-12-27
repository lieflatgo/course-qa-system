# 墨阶 · 面向课程的知识问答和检索

把一门课的课件、讲义和习题放进来，就能对着原文提问、定位和复习。每门课有独立的资料、对话和引用；回答只依据你勾选的资料，并标注出处页码，点引用编号即可回到原文核对。

不接任何模型也能用：本地检索会找出相关原文摘录。接入 OpenAI 兼容的对话模型后可以生成完整回答，接入 Embedding 模型后检索升级为语义检索。

界面采用编辑排版风格：米白纸面、墨黑文字、深红强调，宋体标题配等宽编号，四栏像书页的四列——课程资料与历史对话、文件预览、课程问答、学习工具。窄屏会自动切换为标签页布局。

![墨阶工作区：资料、原文预览、带引用问答与学习工具](docs/images/workspace.png)

![课程空间：目录式课程列表](docs/images/library.png)

![学习工具：按所选资料生成的思维导图](docs/images/mindmap.png)

## 功能一览

- **课程空间**：新建、重命名、删除、搜索课程；每门课的资料和对话互不干扰。首次运行附一门可删除的“软件工程”示例课。
- **资料导入**：PDF、PPT/PPTX、DOC/DOCX、TXT、Markdown，点击添加或拖拽到左栏。勾选框决定问答、检索和导图的数据范围，单份上限 80 MB。
- **原文预览**：按原页渲染，支持页码跳转、缩放和展开；Office 文档先转成 PDF 再定位，引用以转换后的预览为准。
- **带引用问答**：问题只在勾选资料内检索，最多取 8 个相关片段。无模型时显示原文摘录；接入对话模型后生成带引用编号的回答，点击编号跳回出处页。
- **资料定位**：关键词精确查找，或启用 Embedding 后的语义检索；结果按页合并，点击跳页并高亮命中词。
- **思维导图**：按所选资料或指定主题生成横向树形导图，可缩放、下载 SVG；也可勾选本地提纲离线生成。
- **模型设置**：对话模型与 Embedding 模型分开配置。先测试连接并拉取模型列表，选好模型后再实际调用一次验证，成功才启用。密钥只保存在本机服务内存中，重启后需重新验证。

## Docker 一键部署（推荐）

不需要装 Python、Node 或 LibreOffice，镜像里都已包含。只需先装好 [Docker](https://docs.docker.com/get-docker/)（Windows / macOS 用 Docker Desktop，Linux 用 Docker Engine 并确认 `docker compose version` 可用）。

```bash
git clone https://github.com/lieflatgo/course-qa-system.git
cd course-qa-system
docker compose up -d --build
```

第一次构建会下载基础镜像、前端依赖和 LibreOffice，需要几分钟，之后再启动就是秒开。构建完成后打开：

**http://127.0.0.1:8765/**

看到“软件工程”示例课即部署成功。端口默认只发布到本机回环地址，局域网里的其他设备打不开，这是刻意的：本应用没有登录鉴权，面向本地单用户。

### 常用命令

```bash
docker compose ps            # 看容器是否在运行（healthy 表示已就绪）
docker compose logs -f       # 看日志，Ctrl+C 退出查看（不停止服务）
docker compose down          # 停止并移除容器，数据保留
docker compose up -d         # 再次启动
git pull && docker compose up -d --build   # 更新到最新代码并重建
```

### 数据、备份与卸载

课程、资料原件、预览、对话和向量索引都存在命名卷 `course-qa_course-data` 里，重建容器和升级镜像不会丢数据。

备份（先停服务，再把卷打包成一个文件）：

```bash
docker compose down
docker run --rm -v course-qa_course-data:/data -v "$PWD":/backup alpine \
  tar czf /backup/course-qa-backup.tar.gz -C /data .
docker compose up -d
```

彻底卸载并删除全部数据：

```bash
docker compose down -v
```

### 可调项

- **换端口**：`COURSE_PORT=9000 docker compose up -d`，然后打开 http://127.0.0.1:9000/ 。Windows PowerShell 先执行 `$env:COURSE_PORT=9000` 再运行 compose 命令。
- **不要示例课**：第一次启动前设 `COURSE_DEMO=0`，将从空白课程空间开始。只在数据卷首次初始化时生效。
- **不用 compose**：也可以手动构建运行，效果相同：

  ```bash
  docker build -t course-qa .
  docker run -d --name course-qa -p 127.0.0.1:8765:8765 -v course-data:/data course-qa
  ```

- **局域网访问（不推荐）**：应用没有登录鉴权，谁打开页面谁就能看和删你的资料。确有需要时，把 `compose.yaml` 里的 `127.0.0.1:` 去掉，并在环境变量中追加 `COURSE_ALLOWED_HOSTS=<你的局域网 IP>` 后重建容器。

## 使用说明

1. 在左上角课程空间创建或切换课程。新建课程不会复制示例资料。
2. 点击“添加资料”，或把文件拖到左栏。点击文件名打开预览，勾选框控制问答、检索和导图的数据范围；输入页码按回车可直接跳转。
3. 在中间输入问题，Enter 发送、Shift+Enter 换行。点击回答里的引用编号查看原文。
4. 右栏“资料定位”输入关键词，结果按命中的页或段合并，最多展示前 100 条；点击结果跳页，能匹配原文字形的关键词会在页面上高亮。
5. 右栏“思维导图”可指定主题，留空则根据所选资料绘制。导图是临时视图，切换资料或刷新前可先下载 SVG 保存；生成过程不写入对话。

## 模型连接

打开「模型设置」，大语言模型和 Embedding 向量模型可分别启用、停用或使用不同的服务。

1. 每栏填写 API 地址和 API Key。只填域名时自动补全 `/v1`，也可填写服务商提供的带路径的根地址。
2. 点击「测试连接并获取模型」，服务端调用 `GET /models`。从下拉框中选择模型；列表可能混合不同能力的模型。修改地址或密钥后需重新测试，测试结果有效期 10 分钟。
3. 点击「验证并启用」。系统用简短示例实际调用 `POST /chat/completions` 或 `POST /embeddings`，成功后才切换配置。向量服务需要支持批量文本和带 index 的浮点向量结果。验证可能计费。

| 服务 | API 地址 | 对话模型 | Embedding 模型 |
| --- | --- | --- | --- |
| 宁波大学 | `https://token.nbu.edu.cn` | `nbicc-DeepSeek-V4.1-Flash-1017` | `embeddinggemma:300m` |
| OpenAI | `https://api.openai.com/v1` | 从账号可用的对话模型中选择 | 从账号可用的向量模型中选择 |

配置只保存在本机服务进程中，重启后需要重新验证。密钥请勿写入代码。模型地址要求 HTTPS，本机回环地址允许 HTTP。

### 语义检索和问答

启用向量模型后，资料定位默认使用语义检索。主动检索、问答或按主题生成 AI 导图时，首次会分批发送勾选资料中的可提取文本及查询至向量服务。每段最多 620 字符，相邻段重叠 80 字符。索引保存在本机 SQLite，按服务、模型、维度和文件隔离；重复检索复用已有向量，删除资料会一并清除其向量。长文档首次索引可能耗时并产生费用，处理私密资料前请确认服务可信。

系统结合余弦相似度、原文命中及 BM25 排名，按页去重，返回最多 8 页。语义关联不保证原文包含问句，只有字面匹配时高亮；需要查全关键词时切换「原文精确查找」，该模式不请求向量服务。未启用向量模型时使用本地检索（中文双字词、英文单词与 BM25）。启用对话模型后，问题、上一轮问题和检索摘录会发送给对话服务；只开向量模型则显示原文摘录。整课导图使用代表页，勾选本地提纲可离线生成。

## 系统架构

![系统架构图](docs/images/architecture.svg)

整个系统就是一个 Docker 容器：FastAPI 同时托管构建好的前端静态文件并提供 API，文档解析、混合检索和模型接入都在同一进程内完成；LibreOffice 内置在镜像里负责 Office 转 PDF。数据只落在命名卷 `/data`（SQLite 数据库、资料原件、预览图和向量索引），浏览器与容器之间只走本机 HTTP。外部模型服务是可选的——不配置时完全离线可用，配置后也只在提问、语义检索和生成导图时把必要的摘录或分段文本发出去。

![功能模块图](docs/images/modules.svg)

模块划分与界面四栏对应：课程空间管隔离，资料导入与解析管“进得来”，原文预览管“看得见出处”，带引用问答是核心，学习工具做定位与导图，模型设置负责把外部能力安全地接进来。后端代码按职责拆在 `server/` 下：`app.py` 是 API 与静态托管，`documents.py` 做格式解析与转换，`retrieve.py` 与 `rag.py` 做本地检索、向量索引和重排，`models.py` 做模型连接的测试与验证。前端在 `src/` 下按面板拆分：`Workspace.tsx`（资料与历史）、`Preview.tsx`（原文预览）、`ChatPanel.tsx`（问答）、`Studio.tsx`（学习工具）。

## 格式与边界

- PDF 按原文件物理页序号定位，可能与印刷页码不同。纯图片可预览，暂未集成 OCR。复杂多栏排版、图表或特殊字体可能影响提取顺序和高亮。
- PPT、PPTX、DOC 和 DOCX 通过 LibreOffice 转为 PDF 后定位（Docker 镜像已内置；本机运行时需自备）。字体替换可能影响分页，引用以转换后的预览为准。PPT 按幻灯片计数，转换时包含隐藏幻灯片。
- 未检测到 LibreOffice 时，PPTX 和 DOCX 可退回文字预览，Word 按段落分块。旧版 PPT 和 DOC 需安装 LibreOffice 或先导出 PDF。可用环境变量 `SOFFICE` 指向本机可执行文件。
- TXT 和 MD 支持 UTF-8、GB18030，以段落定位。单份上限 80 MB、2,000 页或 600 万字符。只导入信任的资料。
- 问答只利用勾选范围内的相关摘录，模型最多收到 8 个相关片段。整课导图使用代表性页面，适合快速浏览，不保证覆盖全部内容。重要结论请点击引用核对。
- 本机运行时数据在 `data/`；Docker 运行时数据在命名卷里。删除课程会删除该课程的资料副本和问答；移除单份资料会保留历史回答。页面位置与勾选偏好保存在当前浏览器。

## 不用 Docker 时本机启动

Windows 可双击 **启动墨阶.cmd**。也可以在当前目录执行 `python run.py` 并打开 [本地工作区](http://127.0.0.1:8765/)，保留运行窗口，按 Ctrl+C 停止。服务只监听本机，面向本地单用户。首次运行若没有构建产物，脚本会自动安装前端依赖并构建。

从源码复现需要 Python 3.11 至 3.13、Node.js 22.12 以上，以及本机 LibreOffice（处理旧版 Office 格式时）。在 Windows PowerShell 执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci
npm.cmd run build
.\.venv\Scripts\python.exe run.py
```

开发时运行 `python run.py --api`，另开终端运行 `npm.cmd run dev`，前端开发服务器将 API 转发至本机 8765 端口。修改前端后重新运行 `npm.cmd run build` 更新生产界面。可通过 `COURSE_PORT`、`COURSE_DATA` 指定端口和数据目录，`COURSE_HOST` 指定监听地址（默认 `127.0.0.1`），首次初始化前设置 `COURSE_DEMO=0` 可跳过示例。

## 验证

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd run test:ui
```

后端测试使用临时数据库和本机模拟模型接口。安装 LibreOffice 时，也会验证新旧 Office 文件的实际转换。界面测试使用 Playwright 和系统 Edge，需要已启动本地模式的服务及示例课程；它会新建并清理一门测试课程，截图保存在 `tests/output/`。源代码中的 `samples/` 只含内置示例，个人课件留在本地数据目录或 Docker 数据卷中，不要提交进仓库。
