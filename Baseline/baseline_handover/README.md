# EDA-DocQA Baseline 评测包

## 整体流程

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   OpenROADdoc/  │     │  edadoceval_qa  │     │   评测脚本      │
│   (33个md文件)  │     │   _v2.jsonl     │     │                 │
└────────┬────────┘     └────────┬────────┘     └────────┬────────┘
         │                       │                       │
         ▼                       ▼                       │
    ┌────────────────────────────────────┐               │
    │     你的方法                        │               │
    │   (ReAct / Search-o1 / GraphRAG)   │               │
    │                                    │               │
    │   输入: question                   │               │
    │   输出: prediction                 │               │
    └────────────────┬───────────────────┘               │
                     │                                   │
                     ▼                                   │
              predictions.jsonl  ────────────────────────┘
                     │
                     ▼
            ┌────────────────┐
            │  评测指标输出   │
            │  EAR/ROUGE-L/  │
            │  Entity-F1     │
            └────────────────┘
```

---

## 1. 文档来源

**路径**: `OpenROADdoc/`

包含 33 个 Markdown 文件，涵盖 OpenROAD EDA 工具的完整文档。

**使用方式**: 直接读取这些 md 文件作为知识库构建 RAG 索引。

---

## 2. QA 数据

**路径**: `benchmark/data/edadoceval_qa_v2.jsonl`

共 100 条问答对。

### 数据格式

```json
{
  "qid": "edadoc_PL_001",
  "question": "What is the default value of -or_seed in detailed_route?",
  "answer": "The default value of -or_seed is -1.",
  "query_type": "PL"
}
```

### 问题类型

| 类型 | 数量 | 说明 | 模态 |
|------|------|------|------|
| PL | 20 | 参数查询 (Parameter Lookup) | 单模态 |
| SR | 20 | 语法检索 (Syntax Reference) | 单模态 |
| DC | 20 | 调试配置 (Debug/Configuration) | 单模态 |
| PS | 20 | 操作步骤 (Procedure Steps) | 单模态 |
| VI | 20 | 界面操作 (Visual Interface) | 多模态 |

**单模态 baseline 可跳过 VI 类问题。**

---

## 3. 你需要做什么

### Step 1: 读取问题

```python
import json

with open("benchmark/data/edadoceval_qa_v2.jsonl") as f:
    samples = [json.loads(line) for line in f]

for sample in samples:
    question = sample["question"]
    reference = sample["answer"]
    # 用你的方法生成 prediction
```

### Step 2: 输出预测文件

格式为 JSONL，每行一个 JSON 对象：

```jsonl
{"qid": "edadoc_PL_001", "question": "What is the default value of -or_seed?", "prediction": "The default value is -1.", "reference": "The default value of -or_seed is -1."}
{"qid": "edadoc_PL_002", "question": "...", "prediction": "...", "reference": "..."}
...
```

**必填字段**:
- `qid`: 问题ID (从QA数据复制)
- `question`: 问题 (从QA数据复制)
- `prediction`: **你的方法生成的答案**
- `reference`: 参考答案 (从QA数据的 `answer` 字段复制)

### Step 3: 运行评测

```bash
# 安装依赖
pip install rouge_score

# 运行评测（无需 LLM API）
python benchmark/scripts/run_full_benchmark.py \
    --predictions your_predictions.jsonl \
    --benchmark benchmark/data/edadoceval_qa_v2.jsonl \
    --output-dir results/ \
    --skip-llm-eval
```

---

## 4. 评测指标

| 指标 | 说明 | 范围 |
|------|------|------|
| **EAR** | 有效回答率，排除 "Unable to answer" 等拒绝回答 | 0-100% |
| **ROUGE-L** | 最长公共子序列相似度 | 0-1 |
| **Entity-F1** | 关键实体（参数名、数值、命令名）匹配 F1 | 0-1 |

### 输出示例

```json
{
  "all": {"ear": 0.95, "rouge_l": 0.35, "entity_f1": 0.42},
  "single_modal": {"ear": 0.96, "rouge_l": 0.38, "entity_f1": 0.45},
  "by_type": {
    "PL": {"ear": 1.0, "rouge_l": 0.52},
    "SR": {"ear": 0.95, "rouge_l": 0.41},
    "DC": {"ear": 0.90, "rouge_l": 0.32},
    "PS": {"ear": 0.95, "rouge_l": 0.35}
  }
}
```

---

## 5. 文件结构

```
baseline_handover/
├── README.md                           # 本文件
├── OpenROADdoc/                        # 文档来源 (33个md文件)
│   ├── 1OpenROADUserGuide.md
│   ├── 10InitializeFloorplan.md
│   ├── ...
│   └── 33OpenROADMessagesGlossary.md
└── benchmark/
    ├── __init__.py
    ├── data/
    │   └── edadoceval_qa_v2.jsonl      # QA数据 (100条)
    ├── metrics/
    │   ├── __init__.py
    │   ├── generation.py
    │   └── retrieval.py
    └── scripts/
        ├── __init__.py
        ├── run_full_benchmark.py       # 主评测脚本
        ├── evaluate_entity_accuracy.py # Entity-F1 计算
        ├── evaluate_evidence_rouge.py  # Evidence-ROUGE (需LLM)
        └── evaluate_llm_score.py       # LLM Score (需LLM)
```

---

## 6. 常见问题

### Q: VI 类问题怎么处理？

VI 类问题涉及 GUI 截图，需要多模态能力。单模态 baseline 可以：
1. 跳过 VI 类问题，只报告单模态结果 (80条)
2. 或者尝试用问题文本推理，接受较低准确率

### Q: 如何只评测单模态问题？

评测脚本会自动分离单模态和多模态，输出中有 `single_modal` 字段。

### Q: 评测脚本依赖什么？

```bash
pip install rouge_score  # 必需
# 如果要用 LLM 评测指标，还需要:
pip install httpx aiohttp
```
