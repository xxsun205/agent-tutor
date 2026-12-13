# 初识智能体学习助手

用课堂版《第一章 初识智能体》回答初学者的概念问题。可以直接查原文，也可以让 DeepSeek 给出通俗解释、自拟例子和学习建议，最后按 PDF 页码展开原文核对。网页还支持关联追问和可续做的校园情境练习。

[界面预览](#界面预览) · [安装与启动](#安装与启动) · [五项测试](#五项测试) · [实测记录](docs/test-records.md) · [教材来源](docs/materials_manifest.json) · [人工核对](docs/manual-checklist.md)

## 界面预览

![教材问答首页，可切换智能讲解与只查教材，左侧可回看最近提问、切换学习档案或进入情境练习](docs/screenshots/home.png)

下面是本地运行时的截图。点击标题展开查看，或按[无密钥试用](#无密钥试用)在自己的电脑上查教材、做练习。

<details>
<summary><strong>智能讲解</strong> · 行动和观察有什么区别？能用校园生活解释吗？</summary>

小明提交空教室查询请求是行动，看到“3 楼 301 有空位”是观察。讲解先用自拟例子说明两者的区别，再给出学习建议。文末的教材依据可对照 [PDF 第 7、8 页的引文](docs/inspection/cli-checks/T01-answer.txt)。

![讲解页用小明找自习室的例子区分行动和观察，并给出学习建议](docs/screenshots/explanation.png)

</details>

<details>
<summary><strong>查教材与追问</strong> · 观察一定要等到行动之后才出现吗？</summary>

先在“只查教材”模式下提问“智能体的观察是什么？”匹配片段按文字相似度排序，可打开 PDF 原页核对上下文。

![只查教材模式展示匹配片段、PDF 页码和相关追问入口](docs/screenshots/textbook-search.png)

点击“追问”，用“智能讲解”继续问“它一定要等到智能体做完动作后才出现吗？”助手结合上一问理解“它”指的是观察，并解释用户最初发出的指令也可以成为观察。

![追问页保留上一问，结合手机地图的例子解释初始指令和行动后的反馈](docs/screenshots/follow-up.png)

</details>

<details>
<summary><strong>情境练习与纠错</strong> · 空教室查询助手发出请求、收到结果，各属于什么？</summary>

图中两项都选了“观察”。助手逐项说明第一项为什么需要订正、第二项为什么正确。学生可以领取提示，对照教材第 7 页修改后再提交。

![空教室查询助手练习首次作答后的逐项反馈、提示入口和再次提交按钮](docs/screenshots/practice-feedback.png)

</details>

<details>
<summary><strong>教材范围</strong> · 查不到充分依据时，助手怎样回答？</summary>

这张截图记录了人工核对前的回答。对于黑洞霍金辐射温度的计算问题，补查全章文字后，助手提示“当前尚未找到充分依据”，并建议核对原 PDF 中的图表。

![人工核对前，助手提示依据不足并建议对照原 PDF 确认范围](docs/screenshots/insufficient-evidence.png)

后来，项目作者核对了完整教材，并保存了[范围核对记录](data/curated/scope_reviews.json)。现在使用同一版教材，独立提出完全相同的问题时，助手会显示“教材未覆盖”。

</details>

## 安装与启动

在项目根目录打开 Windows PowerShell。准备 Python 3.12，首次安装需要联网获取依赖。本机验证环境为 Windows、Python 3.12.4。依赖及版本以 [pyproject.toml](pyproject.toml) 为准。项目使用独立的 `.venv`，无需 CUDA、前端构建工具或本地大模型。

已有 uv 时执行以下命令。uv 在这里负责创建虚拟环境并安装 Python 依赖。

```powershell
python --version
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

没有 uv 时可以改用 Python 自带的 venv 和 pip。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

安装完成后运行以下两条命令。第一条检查教材版本并生成检索文件，第二条启动网页。

```powershell
.\.venv\Scripts\python.exe -m agent_tutor index
.\.venv\Scripts\python.exe -m agent_tutor web
```

应显示已提取 **19 页**，随后打开 [本机问答页](http://127.0.0.1:8765/)。以后可直接双击 [启动学习助手.cmd](启动学习助手.cmd)。保留启动窗口，用完按 Ctrl+C。端口占用时执行 `.\.venv\Scripts\python.exe -m agent_tutor web --port 8766 --no-browser`，再访问 [备用地址](http://127.0.0.1:8766/)。

### 无密钥试用

1. 在网页选“只查教材”，输入“行动和观察有什么区别”。首条应命中第 7 页。点开原文链接可对照课堂版 PDF。按 Enter 发送，Shift + Enter 换行。
2. 打开“情境练习”，以空教室查询助手为主体，分别判断发出请求和收到结果。可以领取两级提示。选“观察、行动”体验纠错，再选“行动、观察”完成订正。
3. 重启后选择同一学习档案，再点“情境练习”。应能看到原题、两次作答、已给提示和下一步。未提交的临时选择不会保留。

也可以直接使用命令行检查提取和检索。`--full-pages` 会额外打印生成讲解前读回的整页文字。

```powershell
.\.venv\Scripts\python.exe -m agent_tutor view 7
.\.venv\Scripts\python.exe -m agent_tutor search "行动和观察有什么区别"
.\.venv\Scripts\python.exe -m agent_tutor search "行动和观察有什么区别" --top-k 4 --chunk-size 600 --full-pages
```

### 配置真实讲解

仅在本机 `.env` 的 `DEEPSEEK_API_KEY=` 后填写密钥。不要修改待共享的 [.env.example](.env.example) 密钥栏。下方命令保留已有的 `.env`。

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

服务地址、模型名、超时与重试参数见配置模板。环境变量优先于 `.env`，后者优先于模板。选择网页“智能讲解”，或运行以下命令。

```powershell
.\.venv\Scripts\python.exe -m agent_tutor ask "行动和观察有什么区别？能用校园生活解释吗？"
```

- 智能讲解会向 DeepSeek 发送本次问题、提示词与教材文字，并消耗 API 额度。点击历史记录的“追问”后，输入框上方会显示关联问题。发送时最多带上所选分支最近两轮问题和讲解节选。点击“取消关联”或“新提问”可以独立提问。
- 在练习中点“请 AI 讲解这次作答”，确认发送后才附带原题与该次作答。基础判题、提示、查询教材和回看旧记录在本机完成。
- 问答记录存入 `workspace/runs/`。命令行 `ask` 加 `--show-log` 可显示文件路径。记录含实际发送的材料、模型原始返回、引用、耗时和用量。日志可能包含私人问题，请勿提交整个目录。

## 五项测试

[详细记录](docs/test-records.md) 保留输入、预期、实际结果、异常分析和测试边界。下面的真实模型输出是历史实测样本，重新调用可能改变措辞。

| 编号 | 操作或输入 | 预期与实测 | 可查证的文件 |
| --- | --- | --- | --- |
| T01 正常讲解 | 行动和观察有什么区别？能用校园生活解释吗？ | 真实 DeepSeek 先解释再举例，标出自拟情境和第 7、8 页 | [实际回答](docs/inspection/cli-checks/T01-answer.txt) |
| T02 章节未覆盖 | 如何用广义相对论计算黑洞霍金辐射温度 | 原先真实模型补查全章，程序提示依据不足。人工核对后，同版教材、完全相同的独立问题可直接返回“教材未覆盖” | [原始测试摘要](docs/inspection/web-checks.json) · [范围核对](data/curated/scope_reviews.json) |
| T03 PDF 异常 | 临时副本建索引后移走原件，另测损坏、版本变化与恢复 | 分别给出缺失、读取失败、版本不符提示。恢复指定原件后可继续 | [离线记录](docs/inspection/offline-checks.json) · [测试源码](tests/test_corpus_retrieval.py) |
| T04 重启续学 | 进程 A 领提示、提交反选后退出，进程 B 读回并订正 | 原题、提示和错答保持一致。重放操作不新增记录，订正保留两次答案 | [双进程实测](docs/inspection/restart-check.json) |
| T05 同章新任务 | 判断空教室查询助手发出请求和收到结果的类型 | 本机规则和真实模型均将两项模拟错答纠正为行动、观察。可对照第 7、8 页 | [真实 AI 点评](docs/inspection/practice-ai.json) |

### 重跑离线检查

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe .\scripts\check_local.py
```

pytest 测试中的模型响应均为模拟，T04 和 T05 的学生选择也采用模拟输入。`check_local.py` 在临时目录中使用真实教材副本，强制清空子进程密钥。详见 `tmp/cli-checks/`。两条命令都不会调用付费模型，也不会改动已归档的测试证据。

## 实现与文件位置

| 路径 | 用途 |
| --- | --- |
| [data/source/chapter1.pdf](data/source/chapter1.pdf) | 唯一教材，页码从第一张开始计为 1。文件 SHA-256 数字指纹与 [材料清单](docs/materials_manifest.json) 比较，防止页码指向不同版本 |
| [src/agent_tutor/corpus.py](src/agent_tutor/corpus.py) · [retrieval.py](src/agent_tutor/retrieval.py) | pypdf 保留逐页原文。字符 TF-IDF 根据问题和片段共享的 2—4 字符组合排序，默认选 4 段，再读回整页和邻页。相似度只用于排序 |
| [service.py](src/agent_tutor/service.py) · [model.py](src/agent_tutor/model.py) · [schema.py](src/agent_tutor/schema.py) | 组合教材与 [提示词](prompts/)，调用 DeepSeek，用 Pydantic 核对返回栏目、资料编号和引文。程序映射页码，引文匹配后仍需判断原文能否支持回答 |
| [web.py](src/agent_tutor/web.py) · [static/](src/agent_tutor/static/) · [cli.py](src/agent_tutor/cli.py) | Flask 连接浏览器与 Python 程序。网页和命令行共用检索与讲解逻辑 |
| [history.py](src/agent_tutor/history.py) · [audit.py](src/agent_tutor/audit.py) | 网页查询和问答按档案保存在 `workspace/runs/` 中。同一问题可以切换历史版本。命令行 `ask` 使用默认档案，`search` 只作即时检查 |
| [study.py](src/agent_tutor/study.py) | SQLite 在本机 `workspace/study.sqlite3` 中保存档案、完整原题、作答、提示、反馈和进度。当前每个档案一份自拟情境 |

**档案仅供本机分类。** 侧栏可新建或切换昵称。多个窗口能选择不同档案，同一档案的过期修改会被拒绝。同机使用者可切换任何档案，共用一份 API 配置与额度。没有跨设备同步或密码保护。

## 常见问题

| 状态 | 处理方法 |
| --- | --- |
| `PDF_MISSING` / `PDF_READ_ERROR` | 恢复可读的原 PDF。旧历史可回看，新讲解暂停。检索文件可重新生成 |
| `PDF_VERSION_MISMATCH` | 核对教材来源并恢复指定版本。缺失材料可通过 `.\.venv\Scripts\python.exe scripts/download_materials.py` 从固定提交下载，脚本不会覆盖内容不同的已有文件 |
| `insufficient_evidence` / `not_covered` | 找不到充分依据时最多补查全章一次。明确未覆盖需要与原题和教材版本匹配的人工核对记录 |
| `MISSING_KEY` / `CONFIG_ERROR` | 检查本机密钥、模型名和 HTTPS 地址。初次使用可先试“只查教材” |
| `MODEL_NETWORK_ERROR` / `MODEL_TEMPORARY_ERROR` | 暂时故障默认额外重试一次，最多两次。额度不足、配置类请求错误不重试 |
| `MODEL_FORMAT_ERROR` | 返回栏目或引文校验失败，自动修复一次仍未通过。查看本机诊断记录 |

## 来源与 AI 使用说明

教材来自[课程期末项目](https://github.com/jjyaoao/hands-on-llm-apps/tree/713867e71699494b924f1bede1a8b9f2049f9598/final-project)随附的 19 页课堂版，源自 [Datawhale Hello-Agents](https://github.com/datawhalechina/hello-agents)，按 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) 提供。保留原 PDF，第 3、6 页的[表格转录](data/curated/README.md)沿用相同来源和许可。当前仅检索可提取文字，图片和转录表格没有接入问答。作业说明与空白模板只供核对要求。

作者确定功能与技术方案，试用后调整讲解顺序、提出查询历史和追问需求，并完成人工核对。Codex 辅助整理材料、编写代码和测试、转录表格。DeepSeek 用于讲解及练习点评。通过课堂原文、实际输入输出、临时文件异常测试和两个独立进程进行核验。项目没有复用课程其他代码。

接口实现参考 DeepSeek 的[对话补全](https://api-docs.deepseek.com/api/create-chat-completion)、[JSON 输出](https://api-docs.deepseek.com/guides/json_mode/)和[错误码](https://api-docs.deepseek.com/quick_start/error_codes/)说明。项目范围与后续安排见[需求对照](docs/requirements.md)和[开发进度](docs/progress.md)。
