# 课知 · 面向课程的知识问答和检索

适合在个人电脑上整理课件和习题。每门课有独立的资料、对话和引用。桌面工作区从左到右依次为课程资料与历史对话、文件预览、课程问答、学习工具。窄屏会显示切换栏。

## 本机启动

双击 **启动课知.cmd**。也可以在当前目录执行 `python run.py` 并打开 [本地工作区](http://127.0.0.1:8765/)。保留运行窗口，按 Ctrl+C 停止。服务只监听本机，面向本地单用户。

1. 通过左上角的课程空间创建或切换课程。初次运行附一门可删除的“软件工程”示例课。新建课程不会复制示例。
2. 点击添加资料，或将文件拖到左栏。点击文件名打开预览，勾选框控制问答、检索和导图的数据范围。输入页码并按回车可直接跳转。
3. 在中间输入问题，按 Enter 发送，Shift+Enter 换行。点击回答里的引用编号即可查看原文。未接入模型时，使用中文双字词、英文单词和 BM25 选取相关原文。
4. 在右栏的资料定位中输入关键词。结果按命中的页或段合并，最多展示前 100 条。点击结果跳页，能匹配原文字形的关键词会在页面上高亮。
5. 右栏的思维导图可指定主题，留空则根据所选资料绘制。使用 Mermaid 的横向树形图，支持缩放和下载 SVG。导图属于临时视图，切换资料或刷新前可下载保存。生成过程不写入对话。

## 模型连接

打开右上角的 **模型设置**，填写 Base URL、模型名和 API Key。先测试连接，再保存并启用。测试只发一条简短消息，服务商可能计费。保存后，提问和生成模型导图会将相关摘录发往指定服务。问答会附带当前问题和上一轮问题。课件原文件不会送给模型。勾选“仅使用本地提纲”可以离线生成导图。

| 提供方 | 设置 |
| --- | --- |
| OpenAI | Base URL 填 `https://api.openai.com/v1`，使用账号可用且支持 Chat Completions 的模型名。 |
| 校园平台或中转服务 | 使用平台提供的完整 API 根地址和模型名。可前往[宁波大学平台](https://token.nbu.edu.cn/)查询，平台首页地址不能直接当作已确认的 API 地址。 |
| 本机兼容服务 | 支持回环地址的 HTTP，例如 `http://127.0.0.1:8000/v1`。需要填写服务接受的密钥。 |

服务端在根地址后追加 `/chat/completions`，也接受已带这一段的完整 URL。发送非流式的 `model` 和 `messages`，读取 `choices[0].message.content`。参考 [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)。

界面输入的密钥仅保存在后端进程内存，重启后需重新填写。也可在启动前设置环境变量 `OPENAI_BASE_URL`、`OPENAI_MODEL`、`OPENAI_API_KEY`。只有同时提供模型名和密钥才自动启用。改变地址后需要重新输入密钥。请勿将密钥放进前端、课件或源代码。

## 格式与边界

- PDF 按原文件物理页序号定位，可能与印刷页码不同。纯图片可预览，暂未集成 OCR。复杂多栏排版、图表或特殊字体可能影响提取顺序和高亮。
- PPT、PPTX、DOC 和 DOCX 通过本地 LibreOffice 转为 PDF 后定位。字体替换可能影响分页，引用以转换后的预览为准。PPT 按幻灯片计数，转换时包含隐藏幻灯片。
- 未检测到 LibreOffice 时，PPTX 和 DOCX 可退回文字预览，Word 按段落分块。旧版 PPT 和 DOC 需安装 LibreOffice 或先导出 PDF。可用环境变量 `SOFFICE` 指向本机可执行文件。本工作区优先使用 `.runtime/libreoffice/program/soffice.exe`，无需改动已安装的 Office。
- TXT 和 MD 支持 UTF-8、GB18030，以段落定位。单份上限 80 MB、2,000 页或 600 万字符。只导入信任的资料。
- 问答只利用勾选范围内的相关摘录。模型最多收到 8 个相关片段。整课导图使用代表性页面，适合快速浏览，不保证覆盖全部内容。重要结论请点击引用核对。
- 数据在 `data/`，包括 SQLite 数据库、原件副本和预览。备份时停止服务并复制整个目录。删除课程会删除该课程在本机的副本和问答。移除单份资料会保留历史回答。页面位置与勾选偏好保存在当前浏览器。

## 从源码复现

本机已准备好 Python 环境、前端构建和 Office 转换组件。换电脑时可使用 Python 3.11 至 3.13、Node.js 22.12 以上和本机 LibreOffice。在 Windows PowerShell 执行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci
npm.cmd run build
.\.venv\Scripts\python.exe run.py
```

开发时运行 `python run.py --api`，另开终端运行 `npm.cmd run dev`。前端开发服务器将 API 转发至本机 8765 端口。修改前端后重新运行 `npm.cmd run build` 更新生产界面。可通过 `COURSE_PORT`、`COURSE_DATA` 指定端口和数据目录。首次初始化前设置 `COURSE_DEMO=0` 可跳过示例。

## 验证

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd run test:ui
```

后端测试使用临时数据库和本机模拟模型接口。安装 LibreOffice 时，也会验证新旧 Office 文件的实际转换。界面测试使用 Playwright 和系统 Edge，需要已启动本地模式的服务及示例课程。它会新建并清理一门测试课程，截图保存在 `tests/output/`。源代码中的 `samples/` 只含内置示例，个人课件留在本地数据目录。
