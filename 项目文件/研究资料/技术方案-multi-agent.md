# 毕设技术方案 · Multi-Agent 合同合规审查系统

> **题目**：基于多 Agent 协作的合同合规审查系统设计与实现（23 字 ✅）
> **类型**：毕业设计（≥10000 字 + 源码 + 说明书 + 演示视频）
> **学院**：广州华商学院 · 人工智能学院 · 计算机科学与技术
> **届数**：2027 届
> **作者**：b30179
> **日期**：2026-10-17（周六）
> **状态**：✅ 方案敲定，待查重 + 录入系统（10/18 24:00 前专业审核截止）

---

## 1. 题目

### 推荐题目
> **基于多 Agent 协作的合同合规审查系统设计与实现**（23 字）

### 备选
- 基于多 Agent 协作的智能合同审查系统设计与实现（22 字）
- 基于多 Agent 协作的合同风险识别系统设计与实现（23 字）

### 句式分析
- 句式：基于 X 的 Y 系统设计与实现（第 6 种）
- 中心词：系统
- 核心：多 Agent 协作 + 合同合规审查
- 字数 23 ≤ 25 ✅

---

## 2. 课题主要内容（150-400 字，按 6 要素规范）

本课题设计并实现一个**基于多 Agent 协作的合同合规审查系统**，采用 2026 业界主流的 **Supervisor（主管）+ N 个 Specialist（专家）** 多智能体架构，支持**个人免登录模式**与**注册登录模式**双模式运行：

- **Supervisor 主管 Agent** 负责任务规划、子 Agent 调度、结果汇总与人机协作路由
- **3 个 Specialist Agent** 各司其职：
  - **ClauseExtractor**（条款抽取 Agent）：基于 PDF 解析 + 行业术语 RAG，从合同中精准抽取关键条款
  - **ComplianceChecker**（合规校验 Agent）：基于法规 RAG + 行业规则库，对照法规校验条款合规性
  - **ReportGenerator**（报告生成 Agent）：基于风险评级模型，生成结构化合规报告与修改建议
- **LangGraph 0.5 状态图**实现多 Agent 编排：Planner → Dispatcher → Workers → Aggregator
- **Web 应用**形态：Gradio 4 前端 + FastAPI 后端，支持个人免登录（即用即焚）与注册登录（个人历史合同库）双模式
- **数据来源**：5 份公开合同模板（百度文库）+ 50 份 CUAD 公开数据集（评估测试）+ 500-1000 条公开法规
- **演示场景**：现场接收合同 PDF → 多 Agent 并行审查 → 2 分钟内输出合规报告；现场修改合同关键数字（如赔偿比例、提前通知期）→ 系统实时标红

本人基于 13 个月 Yuki/OpenClaw multi-agent runtime 实战经验（60+ skills 跨平台智能体开发），将该 2026 主流架构落地为可直接演示的毕业设计系统。

---

## 3. 关键问题

| 序号 | 关键问题 | 研究价值 |
|------|----------|----------|
| 1 | 复杂合同审查任务如何自动拆解为可执行的子任务序列 | Plan-and-Execute 模式 |
| 2 | Supervisor 如何调度、监控、重试 Specialist Agent | Orchestrator-Worker 模式 |
| 3 | 多个 Specialist Agent 之间如何共享状态与结果 | LangGraph State 管理 |
| 4 | 法规知识库 RAG 如何保证准确性与时效性 | ChromaDB + 行业规则库 |
| 5 | 合同 PDF 解析如何应对格式多样性与版面复杂 | pdfplumber + 行业术语抽取 |
| 6 | 多 Agent 系统的质量评估基建如何设计 | Trace + Cost + Evaluation dashboard |

---

## 4. 研究方法

- **文献调研**（1-2 周）：arXiv 2026 Multi-Agent 综述、LangGraph / CrewAI / AutoGen 框架对比、VendorGuard / 幂律智能 MeCheck Agent 业界对标
- **架构设计**（1-2 周）：Supervisor + 3 Specialist 架构、LangGraph 状态图设计、双模式 UI 设计
- **原型实现**（4-5 周）：3 个 Specialist Agent + LangGraph 编排 + Gradio 前端 + FastAPI 后端
- **数据准备**（1 周）：5 份合同模板下载 + CUAD 50 份 + 法规 RAG 库构建
- **实验验证**（1-2 周）：50 份评估测试集，准确率/响应时间/成本指标
- **文档撰写**（1-2 周）：≥10000 字技术文档 + 5 分钟答辩脚本 + 演示视频

---

## 5. 预期成果

- ✅ **完整源码**（Python / FastAPI / LangGraph / Gradio，GitHub 公开）
- ✅ **可运行 Web 应用**（双模式：免登录 + 注册登录）
- ✅ **技术文档** ≥10000 字（含架构设计、关键算法、测试报告）
- ✅ **5 分钟答辩视频** + 20 分钟完整演示视频
- ✅ **实验数据**：合规审查准确率 ≥ 85%、响应时间 ≤ 30s、单份合同成本 ≤ ¥0.5
- ✅ **业界对标报告**：与 VendorGuard / 幂律智能 MeCheck Agent 架构对比

---

## 6. 工作条件

| 类别 | 条件 |
|------|------|
| **语言** | Python 3.11 |
| **Agent 框架** | LangGraph 0.5（生产 38% 占比 ✅）|
| **LLM** | GPT-4o（主管用强模型）/ Qwen-Long / Claude 3.5 Sonnet |
| **Backend** | FastAPI + Python 3.11 |
| **Frontend** | Gradio 4 / Streamlit |
| **Database** | SQLite（合同数据）+ ChromaDB（法规 RAG）|
| **PDF 解析** | pdfplumber |
| **硬件** | RTX 2070 已够（LLM 走 API，不本地训练）|
| **数据** | CUAD 公开数据集 510 份 + 自建 5 份模板 + 公开法规 500-1000 条 |
| **工具** | Hindsight 实战经验（不直接接入，包装在文档"相关技术"章节）|

---

## 7. 实践条件

- ✅ **课题来源**：**生产**（50% 概率要求）✅
- ✅ **是否在社会实践中完成**：**是**（50% 概率要求）✅
- ✅ **实践占比 50-80%** ✅
- ✅ **一人一题** ✅
- ✅ **不得与近 3 年本学院已完成题目重复**（待查重）⚠️

---

## 8. 技术栈总览

| 层 | 选型 | 包装简历项目 |
|----|------|--------------|
| **Agent 框架** | LangGraph 0.5（生产 38% 占比）| ① Yuki runtime 13 个月 |
| **LLM** | GPT-4o / Qwen-Long | - |
| **Backend** | FastAPI + Python 3.11 | - |
| **Frontend** | Gradio 4 | - |
| **Database** | SQLite + ChromaDB | ⑦ Hindsight 实战（设计理念）|
| **PDF 解析** | pdfplumber | - |
| **评估** | LangSmith + 自研 eval | - |
| **部署** | Docker Compose | - |
| ~~Hindsight 完整 12 万节点~~ | ❌ 不直接接入 | 包装在文档"相关技术"章节 |
| ~~5 个 Specialist~~ | ❌ 改为 3 个 | 业务合理性（MIT 数据 3-5 个是甜区）|
| ~~Memory 完整系统~~ | ❌ 单 session 够用 | 避免过度工程化 |

---

## 9. 架构图（双模式 + Supervisor + 3 Specialist）

```
┌──────────────────────────────────────────────────────────┐
│        Frontend (Gradio 4) — Web 浏览器                  │
│  ┌──────────┬──────────┬──────────┬──────────┐           │
│  │ 模式切换 │ 任务输入  │ Trace看板│ 结果展示  │           │
│  │(免登/注册)│(合同PDF) │(Agent协作)│(报告)   │           │
│  └──────────┴──────────┴──────────┴──────────┘           │
└──────────────────────┬───────────────────────────────────┘
                       │ HTTP/WS
┌──────────────────────▼───────────────────────────────────┐
│   Auth Layer（双模式）                                    │
│   ┌─────────────────┐    ┌──────────────────┐             │
│   │ 免登录模式       │    │ 注册登录模式      │             │
│   │ - 无 session    │    │ - JWT token      │             │
│   │ - 用完即焚      │    │ - 个人历史合同库  │             │
│   └─────────────────┘    └──────────────────┘             │
└──────────────────────┬───────────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────────┐
│   Orchestrator（FastAPI 路由 + LangGraph Supervisor）   │
│   ┌──────────┬──────────────┬──────────┐                  │
│   │ Planner  │  Dispatcher  │ Aggregator│                 │
│   └──────────┴──────────────┴──────────┘                  │
└──┬────────────┬────────────┬─────────────────────────────┘
   │            │            │
┌──▼──────┐ ┌───▼──────┐ ┌───▼──────────┐
│Clause   │ │Compliance│ │Report        │
│Extractor│ │Checker   │ │Generator     │
│         │ │          │ │              │
│工具：   │ │工具：    │ │工具：        │
│- PDF 解析│ │- 法规 RAG│ │- 风险评级    │
│- 行业术语│ │- 行业规则│ │- 改写建议    │
│  RAG    │ │  库      │ │              │
└─────────┘ └──────────┘ └──────────────┘
                       │
┌──────────────────────▼───────────────────────────────────┐
│   Tool Layer                                              │
│   ┌──────┬──────┬──────┬──────┐                          │
│   │PDF解析│法规RAG│规则库 │LLM API│                       │
│   └──────┴──────┴──────┴──────┘                          │
└──────────────────────┬───────────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────────┐
│   Data Layer                                              │
│   ┌──────┬──────────┬──────────┐                          │
│   │SQLite│ ChromaDB │合同模板  │                          │
│   │(合同) │(法规)    │(5份)    │                          │
│   └──────┴──────────┴──────────┘                          │
└───────────────────────────────────────────────────────────┘
```

---

## 10. 关键代码（核心 Supervisor）

```python
# backend/agents/supervisor.py
from typing import TypedDict, List
from langgraph.graph import StateGraph
from langchain_openai import ChatOpenAI

class ContractState(TypedDict):
    """合同审查多 Agent 系统的共享状态"""
    contract_text: str
    extracted_clauses: List[dict]
    compliance_results: List[dict]
    risk_report: str
    needs_human_review: bool
    trace: List[dict]

class SupervisorAgent:
    def __init__(self):
        self.llm = ChatOpenAI(model="gpt-4o", temperature=0.1)
        self.workflow = self._build_workflow()
    
    def _build_workflow(self):
        graph = StateGraph(ContractState)
        # 三个 Specialist Agent
        graph.add_node("clause_extractor", self.run_clause_extractor)
        graph.add_node("compliance_checker", self.run_compliance_checker)
        graph.add_node("report_generator", self.run_report_generator)
        # Supervisor 路由
        graph.set_entry_point("clause_extractor")
        graph.add_edge("clause_extractor", "compliance_checker")
        graph.add_edge("compliance_checker", "report_generator")
        graph.set_finish_point("report_generator")
        return graph.compile()
    
    def run_clause_extractor(self, state: ContractState) -> ContractState:
        """条款抽取 Specialist"""
        from agents.clause_extractor import ClauseExtractorAgent
        extractor = ClauseExtractorAgent()
        state["extracted_clauses"] = extractor.extract(state["contract_text"])
        return state
    
    def run_compliance_checker(self, state: ContractState) -> ContractState:
        """合规校验 Specialist"""
        from agents.compliance_checker import ComplianceCheckerAgent
        checker = ComplianceCheckerAgent()
        state["compliance_results"] = checker.check(state["extracted_clauses"])
        return state
    
    def run_report_generator(self, state: ContractState) -> ContractState:
        """报告生成 Specialist"""
        from agents.report_generator import ReportGeneratorAgent
        generator = ReportGeneratorAgent()
        state["risk_report"] = generator.generate(
            state["extracted_clauses"], 
            state["compliance_results"]
        )
        return state
    
    def run(self, contract_text: str) -> str:
        result = self.workflow.invoke({"contract_text": contract_text})
        return result["risk_report"]
```

---

## 11. 时间计划（10 周）

| 周次 | 任务 | 交付物 |
|------|------|--------|
| **1-2** | 文献调研 + 架构设计 + 需求分析 | 调研报告 + 架构图 |
| **3** | 数据准备（5 份模板 + CUAD 50 份 + 法规 RAG 库）| 数据集 + RAG 库 |
| **4-5** | 3 个 Specialist Agent 实现 + Tool Layer | 3 个 Agent + 工具集 |
| **6-7** | LangGraph Supervisor 编排 + FastAPI 后端 | 完整后端 |
| **8** | Gradio 前端 + 双模式 UI | Web 应用 |
| **9** | 测试 + 评估 + 性能优化 | 测试报告 |
| **10** | 文档撰写 + 答辩准备 | ≥10000 字文档 + 演示视频 |

---

## 12. 5 分钟答辩脚本

| 时间 | 内容 | 演示动作 |
|------|------|----------|
| **0:00-0:30** | 自我介绍 + 业务问题 | 合同审核 4h → 15min |
| **0:30-1:00** | 系统架构概述 | Supervisor + 3 Specialist 架构图 |
| **1:00-2:00** | **现场收合同 PDF** | 拖入 → 2 分钟出报告 |
| **2:00-2:30** | **现场改数字演示** | "50%"→"80%"→系统标红 |
| **2:30-3:00** | 多 Agent 协作 trace | LangGraph dashboard |
| **3:00-3:30** | 双模式设计 | 免登录 + 注册切换 |
| **3:30-4:00** | **评委现场出题** | 主人现场改 + 系统识别 |
| **4:00-4:30** | 13 个月实战包装 | Yuki runtime 60+ skills |
| **4:30-5:00** | Q&A 准备 | "为什么 3 个不是 5 个" / "为什么不直接用 ChatGPT" |

---

## 13. 工作量评估（8-10 周）

| 模块 | 工作量 | 难度 |
|------|--------|------|
| 数据准备 | 1 周 | ⭐⭐ |
| 3 个 Specialist Agent | 2-3 周 | ⭐⭐⭐⭐ |
| LangGraph Supervisor | 1 周 | ⭐⭐⭐ |
| FastAPI 后端 | 1 周 | ⭐⭐ |
| Gradio 前端 | 1 周 | ⭐⭐ |
| 双模式 UI | 0.5 周 | ⭐⭐ |
| 测试 + 评估 | 1 周 | ⭐⭐⭐ |
| 文档撰写 | 1-2 周 | ⭐⭐ |
| **总计** | **8-10 周** | - |

---

## 14. 风险与应对

| 风险 | 应对 |
|------|------|
| LLM API 不稳定 | 备选方案：Qwen-Long / Claude 3.5 / 本地 Llama |
| 合同 PDF 格式太杂 | 限制 5 种常见格式 + 提供模板上传 |
| 法规更新滞后 | 标注法规版本号 + 提示用户人工复核 |
| 多 Agent 协调 overhead | 限制 3 个 Specialist（MIT 甜区）|
| 评委质疑 Hindsight 包装 | 明确说"包装在文档里" + "用 SQLite 替代实际运行" |

---

## 15. 查重方向（待执行）

- 华商 AI 学院近 3 年（2024-2026）毕设题库
- 兄弟院校：华工 / 广工 / 暨大 / 中大新华 / 广外 AI 学院近 3 年
- 关键词：合同 / 合规 / 审查 / 多 Agent / Multi-Agent
- 确认本题目**未撞车**后录入系统

---

## 16. 下一步行动

| 步骤 | 内容 | 截止时间 |
|------|------|----------|
| 1️⃣ | 查重（华商 + 兄弟院校近 3 年）| 10/18 12:00 |
| 2️⃣ | 找导师（带本方案）| 10/18 18:00 |
| 3️⃣ | 录入系统（http://lunwen.webvpn.gdhsc.edu.cn）| **10/18 24:00** ⏰ |
| 4️⃣ | 学院审核 | 10/19-20 |
| 5️⃣ | 全院公布 | 10/21 |
| 6️⃣ | 学生选题（师生双向选择）| 10/21-26 |

---

## 📌 决策记录

- **2026-10-17 14:50**：方案 C 拍板（真·双模式 8-10 周，包装最全）
- **2026-10-17 14:52**：题目 A 拍板（基于多 Agent 协作的合同合规审查系统设计与实现）
- **2026-10-17 15:27**：主人 AC 一起，Yuki 写完整方案存档
- **2026-10-17 13:09-15:27**：总耗时 2h18min，核心方向全部敲定
