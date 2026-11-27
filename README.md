# CNNIC 报告问答（RAG）

基于 5 份 CNNIC 公开报告的问答系统：只根据报告内容回答，每条结论标出引用卡片，可点开回查原文。

线上地址：https://cnnic-qa-355024-12-1314700338.sh.run.tcloudbase.com

- 能查报告里的统计数字，例如“2025 年 6 月中国网民规模是多少”。
- 资料里没有的内容直接回答“资料里没有”，不编造。
- 每条结论标 `[卡片 n]`，点开可看原文和来源文件。
- 可以上传自己的 PDF / Word / txt / md 一起检索，侧栏能一键清空上传资料。

![问答演示：问“2025 年 12 月网络视频用户规模”，答 10.93 亿人并列出 5 张引用卡片](docs/demo.png)

## 技术栈

| 环节 | 选型 |
|---|---|
| 回答模型 | qwen-plus（DashScope） |
| 向量模型 | text-embedding-v4，1024 维 |
| 向量库 | Chroma（本地持久化，cosine 距离） |
| 接口 / 页面 | FastAPI + Streamlit |
| 部署 | Docker + 腾讯云 CloudBase 云托管 |

## 架构

```mermaid
flowchart LR
    subgraph ING[离线建库]
        PDF[5 份 CNNIC 报告 PDF] --> EXT[extract_text 抽文字]
        TXT[用户上传 PDF / Word / txt / md] --> LDR[loader 解析]
        EXT --> SPL[splitter 清洗 + 300–500 字切片<br/>相邻重叠 100 字]
        LDR --> SPL
        SPL --> EM[text-embedding-v4 向量化]
        EM --> DB[(Chroma 向量库<br/>698 张卡片)]
    end
    subgraph ASK[在线问答]
        UI[Streamlit 页面 :8501] -->|POST /ask| API[FastAPI 接口 :8000]
        API --> RT[retriever 取最相关 5 张]
        RT --> DB
        RT --> LLM[qwen-plus 生成回答<br/>标注卡片编号]
        LLM -. 答“资料里没有”时放宽到 20 张再问一次 .-> RT
    end
    LLM -->|回答 + 引用卡片| UI
```

5 份报告按 300–500 字切片、相邻重叠 100 字，共 698 张卡片；每次检索取最相关的 5 张。只有模型答“资料里没有”时，才会放宽到 20 张重试一次。用户上传的资料进单独的 `uploads` 集合，检索时和报告一起查。

## 目录结构

```text
rag/          核心链路
  common.py       模型客户端（对话 / 向量化）
  loader.py       文件解析（PDF / Word / txt / md）
  splitter.py     文本清洗与切片
  search.py       向量库读取与检索
  answer.py       提示词与问答主流程
  extract_text.py PDF 抽文字 → txt
  build_chunks.py 清洗切片 → chunks.jsonl
  build_index.py  chunks.jsonl → Chroma
  eval.py / metrics.py / compare.py / query_rewrite.py / refusal.py
                  评测与对照实验
app/          服务层
  store.py        上传资料入库
  retriever.py    原文库 + 上传库合并检索
  answerer.py     回答（含拒答兜底）
  api.py          FastAPI 接口
  app.py          Streamlit 页面
  query_log.py    调用日志
  tests/          10 条自动测试
deploy/       serve.py：容器内同时拉起 API 和网页；make_package.ps1 打包部署目录
data/         切片、评测数据、报告文本（向量库和 PDF 不入库，可重建）
eval/         每轮评测报告与前后对比表
docs/         运行截图
Dockerfile / requirements.txt   云端镜像用
```

## 本地运行

环境：Windows，Python 3.12。

注意用 `py -3.12` 指定版本：直接敲 `python` 可能指到机器上另外装的旧版本。

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

复制 `.env.example` 为 `.env`，填入自己的密钥：

```
DASHSCOPE_API_KEY=你的key
```

仓库不含向量库（`data/vector_db` 17MB，且可由切片重建），首次运行先建索引：

```powershell
python rag\build_index.py
```

启动方式一（一条命令同时起 API 和页面）：

```powershell
.venv\Scripts\python.exe deploy\serve.py
```

启动方式二（两个终端）：

```powershell
.venv\Scripts\python.exe -m uvicorn api:app --app-dir app --port 8000
.venv\Scripts\python.exe -m streamlit run app\app.py
```

浏览器打开 `http://127.0.0.1:8501`。

## 测试

```powershell
pip install pytest
python -m pytest app\tests -q
```

共 10 条测试，覆盖切片、入库、拒答、引用编号等关键路径。前 9 条用假数据离线运行；第 10 条会真调一次接口验证拒答，整组约 5–10 秒。

## 评测结果

评测集：30 题（25 有答案 + 5 无答案），5 份 CNNIC 报告，模型 qwen-plus。

| 版本 | 改了什么 | 答对 | 检索命中 | 引用正确 | 正确拒答 | 平均耗时 | 单次成本 |
|---|---|---|---|---|---|---|---|
| v1（基线） | 切片 500–800 字 | 29/30 | 24/25 | 23/25 | 5/5 | 1.09 秒 | 0.001775 元 |
| v2（默认） | 切片 300–500 字 | 29/30 | 25/25 | 25/25 | 5/5 | 1.24 秒 | 0.001303 元 |
| v5（实验） | v2 + 问题改写 | 30/30 | 25/25 | 23/25 | 5/5 | 1.85 秒 | 0.001396 元 |

v2 把检索命中从 24/25 提到 25/25、引用正确从 23/25 提到 25/25，单次成本降 26.6%，只慢 0.15 秒。v5 答对题数更多，但引用准确率下降（一处多余引用、一处主引用错）；产品承诺“每条结论都能回查原文”，所以默认用引用更稳的 v2，v5 保留为实验分支。

线上版本在 v2 上加了误拒兜底：模型答“资料里没有”时，自动放宽到前 20 张卡片再问一次。用 20 个口语化问题压测，修复前 18/20；“手机上网用户有多少”“城镇和农村网民各有多少”两题的关键卡片分别排在第 8—9 名和第 16 名，被前 5 张截掉，加上保底后分别答出 11.21 亿人和城镇 8.12 亿 / 农村 3.14 亿人。同一套 20 题在公网复测 20/20 通过，其中 3 道无答案题仍稳定拒答。代价只落在拒答类问题：每次多约 2 秒、约 0.007 元；有答案的问题仍只用 5 张卡片，成本不变。上表的评测数字是加保底之前测的。

每轮实验的完整报告、结果 CSV 和对比表在 `eval/` 与 `data/` 下。

## 云端部署

`Dockerfile` 负责构建镜像；`deploy/serve.py` 在同一个容器里同时拉起 API（仅容器内可访问）和网页（对外 8501）。向量库随镜像打包，启动时不用重新向量化。密钥只配在云托管控制台的环境变量里，不写进镜像和仓库。

```powershell
powershell -ExecutionPolicy Bypass -File deploy\make_package.ps1
cd build\deploy
tcb cloudrun deploy --env-id 你的环境ID --service-name cnnic-qa --source . --port 8501 --min-num 0 --max-num 1 --open-access-types PUBLIC
```

## 已知限制

- 历史记录写在容器内 `data/local/history.json`，重启即丢。
- 免费体验版最小实例为 0，冷启动第一问要等 30–60 秒。
- 评测只有 30 题、5 份公开资料，结论仅适用于这个小集合。
- 上传只支持 PDF / Word / txt / md，单个文件不超过 20MB；扫描版 PDF（纯图片）提取不到文字，需要先做 OCR。
- 回答依赖检索到的卡片，问题和报告用词差太远时可能答不准。

## 安全说明

- `.env`、上传文件、历史记录、运行日志都在 `.gitignore` 中，不进仓库。
- 密钥只通过环境变量注入；如密钥曾在日志中出现，应立即在控制台轮换。

## License

MIT