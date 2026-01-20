#  Schema

## Nodes schema
```json
{ 
  "node_id": "<string> (全局唯一ID, e.g. n_source_file_id_01)",
  "node_type": "<enum> (见下文11类)",
  "modality": "<enum> [text, code, image, table, internal_link, hyperlink]",
  "content": "<string> (原始内容：文本/代码串/图片路径/内部链接/超链接)", // 文本/代码串填入原文，图片路径/内部链接填入相对路径，超链接填入原链接，
  
  // 元数据：保留必要的上下文索引信息
  "metadata": {
    "source_file_id": "<string>", // 源markdown文件名
    "heading_name": "<string>", // 示例： "# Chip-level Connections ## Commands ### Place IO Terminals #### Options" （即给出该node隶属的heading）
    "score": "<int> (0, 100] indicating extraction certainty"
  }
}
```
| node_type | 语义说明 | 典型 Modality |
| :--- | :--- | :--- |
| `codeblock` | 成段代码块/脚本 | code |
| `inline_symbol` | 行内符号/短参数 | text / code |
| `command_mention` | 命令提及 (如 write_spef) | text |
| `table` | 结构化表格 | table / text |
| `procedure_steps` | 步骤说明 (Step 1, 2...) | text |
| `error_message` | 报错信息 (ORD-0031) | text |
| `file_artifact` | 文件工件 (.def, .lef) | text |
| `gui_operation` | GUI 操作描述 | text / image |
| `metrics` | 量化指标 (WNS, TNS) | text |
| `constraints` | 约束规则 (SDC) | code / text |
| `figure` | 图示/流程图 | image |

## Hyperedge schema
```json
{
  "pack_id": "<string> (全局唯一ID, e.g. pack_001)",
  
  // 核心字段summary：由大模型生成，将所关联的证据节点做总结
  // 要求：50-300 token，清晰描述这组 Node 共同构成了什么知识点
  // 示例："本组证据描述了 drt 工具中 'check_drc' 命令的用法。包含了一个 Tcl 代码块展示调用方式，以及一个表格列出了该命令支持的 -verbose 和 -limit 参数，并给出了一个具体的输出日志示例。"
  "summary": "<string>", 

  // 关联的证据节点列表
  "node_ids": ["n_source_file_id_01", "n_source_file_id_02"],

  // 辅助检索的标签（可选，从 nodes 中聚合而来）
  "meta_tags": {
    "tools": ["<string>"], // 证据包描述的工具/操作，同一工具/操作命名保持统一
    "keywords": ["drc", "check_drc", "violation"]  // 关键词，由LLM提取
  }
}
```

## pack_to_typebag.json
统计每个证据包内nodes类型：
```json
{
  "pack_001": {
    // 特征指纹：告诉 Router 这个包“长什么样”
    // e.g. 这是一个“有代码、有参数说明”的包 -> 可能是操作指南
    "composition": {
      "codeblock": 1,
      "table": 1,
      "command_mention": 1
    },
    // 关键词索引
    "tools": ["drt"],
    "primary_entities": ["check_drc"]
  },
  "pack_002": {
    // e.g. 这是一个“有图、有报错信息”的包 -> 可能是排障指南
    "composition": {
      "figure": 1,
      "error_message": 1,
      "procedure_steps": 1
    },
    "tools": ["rsz"],
    "primary_entities": ["ORD-0031"]
  }
}
```
## qa.json
```json
{
  "q_id": "<string>",
  "question": "<string>",
  "answer": "<string>",
  "type": "<enum>(见下表)",
  "gold_pack_ids": ["pack_001", "pack_012"]
}
```
| 问题类型 (Intent Type) | 用户意图 | 典型问题示例 (User Query) | 可能关联的 Node 类型 | Hyperedge Summary 生成策略 (Prompt侧重点) |
| :--- | :--- | :--- | :--- | :--- |
| 1. 操作流程类(Procedural / Workflow) | 询问步骤、全流程指南、特定阶段的操作顺序。 | “How do I run the full RTL-to-GDS flow?”<br>“Steps to perform detailed routing after CTS?” | - `procedure_steps`<br>- `codeblock`<br>- `command_mention` | 侧重顺序性与依赖：需明确描述“先决条件”、“执行步骤（Step 1, 2...）”以及“后续动作”。 |
| 2. 命令查阅类(Command Reference) | 询问具体命令的语法、参数含义及使用选项。 | “Options for repair_design?”<br>“How to use -slew_margin?”<br>“Syntax for define_pdn_grid.” | - `command_mention`<br>- `inline_symbol` (参数)<br>- `table` (参数表)<br>- `codeblock` (调用示例) | 侧重功能定义与参数解析：需解释“该命令做什么”、“参数X的作用”以及“典型的调用方式”。 |
| 3. 排障诊断类(Diagnostic / Debug) | 询问报错原因、违例修复方法。 | “What does error [ORD-0031] mean?”<br>“How to fix setup violations in resizer?”<br>“Why is routing failing?” | - `error_message`<br>- `metrics`<br>- `constraints`<br>- `procedure_steps` (修复) | 侧重“现象-原因-对策”三段式：Summary 必须包含：1. 错误含义；2. 可能原因；3. 建议的修复步骤。 |
| 4. 开发接口类(API Usage / Dev) | 询问 Python/C++ 接口、脚本编写方法、类定义。 | “Iterate instances in Python?”<br>“Methods of dbInst class?”<br>“Create custom Tcl callback?” | - `codeblock` (API示例)<br>- `inline_symbol` (类/方法名)<br>- `table` (成员列表) | 侧重编程上下文：需描述“对象类型”、“输入参数”、“返回值”以及“所属的类层级关系”。 |
| 5. 概念原理类(Conceptual) | 询问术语定义、算法原理、架构设计。 | “Global vs Detailed placement difference?”<br>“Explain TritonRoute algorithm.”<br>“What is a tapcell?” | - `figure` (原理图)<br>- `raw_text` (定义) | 侧重定义与定位：需解释“这是什么（Definition）”、“它在 Flow 中的位置”以及“核心作用”。 |
| 6. 数据工件类(Artifact / File Format) | 询问输入输出文件、格式规范、数据依赖。 | “Inputs required for global_route?”<br>“Format of .spef file?”<br>“How to read multi-corner libs?” | - `file_artifact`<br>- `command_mention`<br>- `raw_text` | 侧重 I/O 关系：需描述“该文件由工具A生成”、“作为工具B的输入”以及“文件内容的结构”。 |