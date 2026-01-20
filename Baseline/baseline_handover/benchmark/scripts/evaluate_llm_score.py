#!/usr/bin/env python3
"""
LLM Score 评估脚本
基于 MM-GRADE 的评分思想，使用 LLM-as-Judge 多维度评估答案质量

评估维度：
1. 正确性 (Correctness): 答案是否事实正确
2. 完整性 (Completeness): 答案是否覆盖问题所有方面
3. 相关性 (Relevance): 答案是否切题，无冗余信息
4. 专业性 (Professionalism): EDA 术语使用是否准确专业
"""

import json
import argparse
import asyncio
import aiohttp
import re
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from collections import defaultdict
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============================================================================
# Prompts
# ============================================================================

LLM_SCORE_PROMPT = """你是一个 EDA (Electronic Design Automation) 领域的专家评估员。
请评估以下问答对的回答质量。

## 问题
{question}

## 参考答案 (Ground Truth)
{reference}

## 模型回答
{prediction}

## 评分标准 (每项 1-5 分)

**1. 正确性 (Correctness)**
- 5: 所有信息完全正确，参数值/命令名/语法等无误
- 4: 主要信息正确，有极小错误
- 3: 部分正确，有一些错误
- 2: 大部分错误，但方向对
- 1: 完全错误或拒绝回答

**2. 完整性 (Completeness)**
- 5: 完整覆盖问题所有方面
- 4: 覆盖主要方面，缺少次要细节
- 3: 覆盖约一半内容
- 2: 只覆盖少量内容
- 1: 几乎未回答问题

**3. 相关性 (Relevance)**
- 5: 完全切题，无冗余
- 4: 基本切题，略有偏离
- 3: 部分切题，有冗余信息
- 2: 偏离较多
- 1: 完全不相关

**4. 专业性 (Professionalism)**
- 5: 术语准确，表述专业规范
- 4: 术语基本准确
- 3: 有些术语不准确
- 2: 术语使用混乱
- 1: 完全不专业

## 输出要求
直接输出 JSON 格式（不要用 markdown 代码块）：
{{
    "correctness": <1-5>,
    "completeness": <1-5>,
    "relevance": <1-5>,
    "professionalism": <1-5>,
    "reasoning": "<简要评价，50字以内>"
}}"""

LLM_SCORE_MULTIMODAL_PROMPT = """你是一个 EDA (Electronic Design Automation) 领域的专家评估员。
这是一个多模态问题，涉及 GUI 界面或图像理解。

## 问题
{question}

## 参考答案 (Ground Truth)
{reference}

## 模型回答
{prediction}

## 特殊说明
由于这是多模态问题，评估时需要考虑：
- 模型可能无法看到图像，因此对图像相关内容的描述可能不准确
- 重点评估模型基于文本信息推理的能力
- GUI 操作步骤的准确性非常重要

## 评分标准 (每项 1-5 分)

**1. 正确性 (Correctness)**: 操作步骤是否正确
**2. 完整性 (Completeness)**: 步骤是否完整
**3. 相关性 (Relevance)**: 是否回答了问题
**4. 专业性 (Professionalism)**: GUI 术语是否准确

## 输出要求
直接输出 JSON 格式：
{{
    "correctness": <1-5>,
    "completeness": <1-5>,
    "relevance": <1-5>,
    "professionalism": <1-5>,
    "reasoning": "<简要评价>"
}}"""


# ============================================================================
# LLM Client
# ============================================================================

@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    model: str = "qwen2.5-72b"
    temperature: float = 0.1
    max_tokens: int = 512
    timeout: int = 60


class ScoreLLMClient:
    def __init__(self, config: LLMConfig):
        self.config = config
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, *args):
        if self.session:
            await self.session.close()
    
    async def complete(self, prompt: str) -> str:
        if not self.session:
            self.session = aiohttp.ClientSession()
        
        url = f"{self.config.base_url}/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.config.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
        }
        
        try:
            async with self.session.post(
                url, json=payload, headers=headers,
                timeout=aiohttp.ClientTimeout(total=self.config.timeout)
            ) as resp:
                if resp.status != 200:
                    text = await resp.text()
                    logger.warning(f"LLM API error {resp.status}: {text[:200]}")
                    return ""
                data = await resp.json()
                return data["choices"][0]["message"]["content"].strip()
        except Exception as e:
            logger.warning(f"LLM call failed: {e}")
            return ""


# ============================================================================
# LLM Score Calculator
# ============================================================================

@dataclass
class LLMScoreResult:
    qid: str
    query_type: str
    question: str
    reference: str
    prediction: str
    correctness: int = 1
    completeness: int = 1
    relevance: int = 1
    professionalism: int = 1
    reasoning: str = ""
    total: float = 0.0
    is_valid: bool = False
    error: str = ""


class LLMScoreCalculator:
    def __init__(self, llm_client: ScoreLLMClient):
        self.llm = llm_client
    
    async def calculate(
        self,
        question: str,
        reference: str,
        prediction: str,
        qid: str = "",
        query_type: str = "",
        is_multimodal: bool = False,
    ) -> LLMScoreResult:
        """Calculate LLM Score"""
        result = LLMScoreResult(
            qid=qid,
            query_type=query_type,
            question=question,
            reference=reference,
            prediction=prediction,
        )
        
        # Check for empty/refusal
        if not prediction or len(prediction.strip()) < 10:
            result.reasoning = "Empty or too short prediction"
            return result
        
        refusal_patterns = ["Unable to answer", "INSUFFICIENT", "cannot be answered"]
        if any(p.lower() in prediction.lower() for p in refusal_patterns):
            result.reasoning = "Refusal to answer"
            return result
        
        # Select prompt
        prompt_template = LLM_SCORE_MULTIMODAL_PROMPT if is_multimodal else LLM_SCORE_PROMPT
        prompt = prompt_template.format(
            question=question,
            reference=reference,
            prediction=prediction
        )
        
        response = await self.llm.complete(prompt)
        
        try:
            # Parse JSON response
            response = response.strip()
            if response.startswith("```"):
                response = re.sub(r"```\w*\n?", "", response).strip()
            
            scores = json.loads(response)
            result.correctness = int(scores.get("correctness", 1))
            result.completeness = int(scores.get("completeness", 1))
            result.relevance = int(scores.get("relevance", 1))
            result.professionalism = int(scores.get("professionalism", 1))
            result.reasoning = scores.get("reasoning", "")
            
            # Calculate total (weighted average)
            result.total = (
                result.correctness * 0.4 +
                result.completeness * 0.3 +
                result.relevance * 0.2 +
                result.professionalism * 0.1
            )
            result.is_valid = True
            
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            result.error = f"Parse error: {e}"
            logger.warning(f"Failed to parse LLM response: {response[:200]}")
        
        return result


# ============================================================================
# Evaluation Runner
# ============================================================================

async def run_evaluation(
    predictions_path: str,
    benchmark_path: str,
    llm_config: LLMConfig,
    output_path: str,
    max_samples: Optional[int] = None,
    separate_multimodal: bool = True,
):
    """Run LLM Score evaluation"""
    
    # Load benchmark
    with open(benchmark_path) as f:
        benchmark = {json.loads(l)["qid"]: json.loads(l) for l in f}
    
    # Load predictions
    with open(predictions_path) as f:
        predictions = [json.loads(l) for l in f]
    
    if max_samples:
        predictions = predictions[:max_samples]
    
    logger.info(f"Evaluating {len(predictions)} samples")
    
    # Separate single-modal and multi-modal
    MULTIMODAL_TYPES = {"VI"}  # Visual/Interface questions
    
    single_modal_preds = [p for p in predictions if p.get("query_type") not in MULTIMODAL_TYPES]
    multi_modal_preds = [p for p in predictions if p.get("query_type") in MULTIMODAL_TYPES]
    
    logger.info(f"Single-modal: {len(single_modal_preds)}, Multi-modal: {len(multi_modal_preds)}")
    
    # Run evaluation
    all_results = []
    type_results = defaultdict(list)
    
    async with ScoreLLMClient(llm_config) as llm:
        calculator = LLMScoreCalculator(llm)
        
        for i, pred in enumerate(predictions):
            qid = pred.get("qid", "")
            query_type = pred.get("query_type", "")
            question = pred.get("question", "")
            prediction = pred.get("prediction", "")
            is_multimodal = query_type in MULTIMODAL_TYPES
            
            reference = benchmark.get(qid, {}).get("answer", pred.get("reference", ""))
            
            logger.info(f"[{i+1}/{len(predictions)}] {qid} ({query_type}) {'[MM]' if is_multimodal else ''}")
            
            result = await calculator.calculate(
                question=question,
                reference=reference,
                prediction=prediction,
                qid=qid,
                query_type=query_type,
                is_multimodal=is_multimodal,
            )
            
            all_results.append(result)
            type_results[query_type].append(result)
            
            if result.is_valid:
                logger.info(f"  Scores: C={result.correctness}, Cm={result.completeness}, "
                           f"R={result.relevance}, P={result.professionalism}, Total={result.total:.2f}")
    
    # Aggregate metrics
    def aggregate(results_list):
        valid = [r for r in results_list if r.is_valid]
        if not valid:
            return {"count": len(results_list), "valid": 0}
        return {
            "count": len(results_list),
            "valid": len(valid),
            "valid_rate": len(valid) / len(results_list),
            "correctness": sum(r.correctness for r in valid) / len(valid),
            "completeness": sum(r.completeness for r in valid) / len(valid),
            "relevance": sum(r.relevance for r in valid) / len(valid),
            "professionalism": sum(r.professionalism for r in valid) / len(valid),
            "total": sum(r.total for r in valid) / len(valid),
        }
    
    overall = aggregate(all_results)
    by_type = {t: aggregate(rs) for t, rs in type_results.items()}
    
    # Separate aggregations
    single_modal_results = [r for r in all_results if r.query_type not in MULTIMODAL_TYPES]
    multi_modal_results = [r for r in all_results if r.query_type in MULTIMODAL_TYPES]
    
    single_modal_agg = aggregate(single_modal_results)
    multi_modal_agg = aggregate(multi_modal_results)
    
    # Save results
    output = {
        "config": {
            "predictions_path": predictions_path,
            "benchmark_path": benchmark_path,
            "model": llm_config.model,
            "num_samples": len(predictions),
        },
        "overall": overall,
        "single_modal": single_modal_agg,
        "multi_modal": multi_modal_agg,
        "by_type": by_type,
        "details": [
            {
                "qid": r.qid,
                "query_type": r.query_type,
                "is_valid": r.is_valid,
                "correctness": r.correctness,
                "completeness": r.completeness,
                "relevance": r.relevance,
                "professionalism": r.professionalism,
                "total": r.total,
                "reasoning": r.reasoning,
            }
            for r in all_results
        ]
    }
    
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    
    # Print summary
    print("\n" + "=" * 70)
    print(" LLM Score Evaluation Results (MM-GRADE Style)")
    print("=" * 70)
    
    print(f"\n📊 Overall ({overall.get('valid', 0)}/{overall['count']} valid):")
    if overall.get('valid', 0) > 0:
        print(f"   Correctness:     {overall['correctness']:.2f}/5")
        print(f"   Completeness:    {overall['completeness']:.2f}/5")
        print(f"   Relevance:       {overall['relevance']:.2f}/5")
        print(f"   Professionalism: {overall['professionalism']:.2f}/5")
        print(f"   Total (加权):    {overall['total']:.2f}/5")
    
    print(f"\n📈 Single-Modal ({single_modal_agg.get('valid', 0)}/{single_modal_agg['count']}):")
    if single_modal_agg.get('valid', 0) > 0:
        print(f"   Total: {single_modal_agg['total']:.2f}/5")
    
    print(f"\n🖼️  Multi-Modal ({multi_modal_agg.get('valid', 0)}/{multi_modal_agg['count']}):")
    if multi_modal_agg.get('valid', 0) > 0:
        print(f"   Total: {multi_modal_agg['total']:.2f}/5")
    
    print(f"\n📈 By Query Type:")
    print("-" * 60)
    print(f"{'Type':<8} {'Valid':>6} {'Correct':>8} {'Complete':>9} {'Relevant':>9} {'Total':>8}")
    print("-" * 60)
    for t in sorted(by_type.keys()):
        m = by_type[t]
        if m.get('valid', 0) > 0:
            print(f"{t:<8} {m['valid']:>6} {m['correctness']:>8.2f} {m['completeness']:>9.2f} "
                  f"{m['relevance']:>9.2f} {m['total']:>8.2f}")
        else:
            print(f"{t:<8} {m.get('valid', 0):>6}      -         -         -        -")
    print("-" * 60)
    
    logger.info(f"Results saved to {output_path}")
    return output


def main():
    parser = argparse.ArgumentParser(description="LLM Score Evaluation (MM-GRADE Style)")
    parser.add_argument("--predictions", required=True, help="Path to predictions JSONL")
    parser.add_argument("--benchmark", default="benchmark/data/edadoceval_qa_v2.jsonl")
    parser.add_argument("--base-url", required=True, help="LLM API base URL")
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--model", default="qwen2.5-72b")
    parser.add_argument("--output", required=True, help="Output JSON path")
    parser.add_argument("--max-samples", type=int, default=None)
    
    args = parser.parse_args()
    
    import os
    api_key = args.api_key or os.environ.get("INF_API_KEY", "")
    
    llm_config = LLMConfig(
        base_url=args.base_url,
        api_key=api_key,
        model=args.model,
    )
    
    asyncio.run(run_evaluation(
        predictions_path=args.predictions,
        benchmark_path=args.benchmark,
        llm_config=llm_config,
        output_path=args.output,
        max_samples=args.max_samples,
    ))


if __name__ == "__main__":
    main()
