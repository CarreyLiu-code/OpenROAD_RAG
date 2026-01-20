#!/usr/bin/env python3
"""
Evidence-ROUGE 评估脚本
基于 ChipMind 的 Atomic-ROUGE 思想，评估答案的事实覆盖度

核心思想：
1. 将参考答案分解为原子事实 (Atomic Facts)
2. 将生成答案分解为原子事实
3. 使用 LLM 判断语义等价性
4. 计算 Precision / Recall / F1
"""

import json
import argparse
import asyncio
import aiohttp
import re
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from collections import defaultdict
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============================================================================
# Prompts
# ============================================================================

DECOMPOSE_PROMPT = """你是一个事实提取专家。请将以下文本分解为最小的、独立的"原子事实"。

每个原子事实应该：
1. 是一个完整的、可验证的陈述
2. 不依赖其他事实就能理解
3. 尽可能简短但信息完整

## 输入文本
{text}

## 输出要求
输出 JSON 格式的原子事实列表，例如：
["fact1", "fact2", "fact3"]

如果文本是空的、无意义的、或者表示无法回答，返回空列表：[]

直接输出 JSON，不要用 markdown 代码块。"""

MATCH_PROMPT = """你是一个语义匹配专家。请判断以下两个陈述是否表达相同或等价的意思。

## 陈述 A (生成的)
{fact_gen}

## 陈述 B (参考的)
{fact_ref}

## 判断标准
- 如果两者表达的核心信息相同（即使措辞不同），返回 "YES"
- 如果两者表达的信息有实质性差异，返回 "NO"
- 数值、参数名、命令名等关键信息必须完全匹配

只输出 YES 或 NO，不要解释。"""


# ============================================================================
# LLM Client
# ============================================================================

@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    model: str = "qwen2.5-72b"
    temperature: float = 0.1
    max_tokens: int = 1024
    timeout: int = 60


class EvidenceLLMClient:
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
        """Call LLM API"""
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
# Evidence-ROUGE Calculator
# ============================================================================

@dataclass
class EvidenceRougeResult:
    qid: str
    query_type: str
    question: str
    reference: str
    prediction: str
    ref_facts: List[str] = field(default_factory=list)
    gen_facts: List[str] = field(default_factory=list)
    matched_facts: List[Tuple[str, str]] = field(default_factory=list)
    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0
    is_valid: bool = False


class EvidenceRougeCalculator:
    def __init__(self, llm_client: EvidenceLLMClient):
        self.llm = llm_client
    
    async def decompose_to_facts(self, text: str) -> List[str]:
        """Decompose text into atomic facts"""
        if not text or len(text.strip()) < 5:
            return []
        
        # Check for refusal patterns
        refusal_patterns = ["Unable to answer", "INSUFFICIENT", "cannot be answered", 
                          "无法回答", "不能确定"]
        if any(p.lower() in text.lower() for p in refusal_patterns):
            return []
        
        prompt = DECOMPOSE_PROMPT.format(text=text)
        response = await self.llm.complete(prompt)
        
        try:
            # Parse JSON response
            response = response.strip()
            if response.startswith("```"):
                response = re.sub(r"```\w*\n?", "", response).strip()
            facts = json.loads(response)
            if isinstance(facts, list):
                return [str(f).strip() for f in facts if f and str(f).strip()]
        except json.JSONDecodeError:
            # Try to extract facts manually
            facts = []
            for line in response.split("\n"):
                line = line.strip()
                if line and not line.startswith("[") and not line.startswith("]"):
                    # Remove leading numbers, bullets, etc.
                    line = re.sub(r"^[\d\.\-\*\"\'\s]+", "", line)
                    line = re.sub(r"[\"\',\s]+$", "", line)
                    if line:
                        facts.append(line)
            return facts
        
        return []
    
    async def is_semantically_equivalent(self, fact_gen: str, fact_ref: str) -> bool:
        """Check if two facts are semantically equivalent"""
        prompt = MATCH_PROMPT.format(fact_gen=fact_gen, fact_ref=fact_ref)
        response = await self.llm.complete(prompt)
        return response.strip().upper().startswith("YES")
    
    async def calculate(
        self, 
        question: str,
        reference: str, 
        prediction: str,
        qid: str = "",
        query_type: str = ""
    ) -> EvidenceRougeResult:
        """Calculate Evidence-ROUGE metrics"""
        result = EvidenceRougeResult(
            qid=qid,
            query_type=query_type,
            question=question,
            reference=reference,
            prediction=prediction
        )
        
        # Decompose into facts
        result.ref_facts = await self.decompose_to_facts(reference)
        result.gen_facts = await self.decompose_to_facts(prediction)
        
        # Check validity
        result.is_valid = len(result.gen_facts) > 0
        
        if not result.ref_facts or not result.gen_facts:
            return result
        
        # Match facts
        matched_gen = set()
        for fact_gen in result.gen_facts:
            for fact_ref in result.ref_facts:
                if await self.is_semantically_equivalent(fact_gen, fact_ref):
                    result.matched_facts.append((fact_gen, fact_ref))
                    matched_gen.add(fact_gen)
                    break
        
        # Calculate metrics
        if result.gen_facts:
            result.precision = len(matched_gen) / len(result.gen_facts)
        if result.ref_facts:
            result.recall = len(matched_gen) / len(result.ref_facts)
        if result.precision + result.recall > 0:
            result.f1 = 2 * result.precision * result.recall / (result.precision + result.recall)
        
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
    query_types: Optional[List[str]] = None,
):
    """Run Evidence-ROUGE evaluation"""
    
    # Load benchmark for references
    with open(benchmark_path) as f:
        benchmark = {json.loads(l)["qid"]: json.loads(l) for l in f}
    
    # Load predictions
    with open(predictions_path) as f:
        predictions = [json.loads(l) for l in f]
    
    if max_samples:
        predictions = predictions[:max_samples]
    
    # Filter by query types if specified
    if query_types:
        predictions = [p for p in predictions if p.get("query_type") in query_types]
    
    logger.info(f"Evaluating {len(predictions)} samples")
    
    # Run evaluation
    results = []
    type_results = defaultdict(list)
    
    async with EvidenceLLMClient(llm_config) as llm:
        calculator = EvidenceRougeCalculator(llm)
        
        for i, pred in enumerate(predictions):
            qid = pred.get("qid", "")
            query_type = pred.get("query_type", "")
            question = pred.get("question", "")
            prediction = pred.get("prediction", "")
            
            # Get reference from benchmark
            reference = benchmark.get(qid, {}).get("answer", pred.get("reference", ""))
            
            logger.info(f"[{i+1}/{len(predictions)}] Processing {qid} ({query_type})")
            
            result = await calculator.calculate(
                question=question,
                reference=reference,
                prediction=prediction,
                qid=qid,
                query_type=query_type
            )
            
            results.append(result)
            type_results[query_type].append(result)
            
            logger.info(f"  Facts: ref={len(result.ref_facts)}, gen={len(result.gen_facts)}, matched={len(result.matched_facts)}")
            logger.info(f"  Scores: P={result.precision:.3f}, R={result.recall:.3f}, F1={result.f1:.3f}")
    
    # Aggregate metrics
    def aggregate(results_list):
        valid = [r for r in results_list if r.is_valid]
        if not valid:
            return {"count": 0, "valid": 0, "precision": 0, "recall": 0, "f1": 0}
        return {
            "count": len(results_list),
            "valid": len(valid),
            "valid_rate": len(valid) / len(results_list),
            "precision": sum(r.precision for r in valid) / len(valid),
            "recall": sum(r.recall for r in valid) / len(valid),
            "f1": sum(r.f1 for r in valid) / len(valid),
        }
    
    overall = aggregate(results)
    by_type = {t: aggregate(rs) for t, rs in type_results.items()}
    
    # Save results
    output = {
        "config": {
            "predictions_path": predictions_path,
            "benchmark_path": benchmark_path,
            "model": llm_config.model,
            "num_samples": len(predictions),
        },
        "overall": overall,
        "by_type": by_type,
        "details": [
            {
                "qid": r.qid,
                "query_type": r.query_type,
                "is_valid": r.is_valid,
                "ref_facts": r.ref_facts,
                "gen_facts": r.gen_facts,
                "matched_facts": r.matched_facts,
                "precision": r.precision,
                "recall": r.recall,
                "f1": r.f1,
            }
            for r in results
        ]
    }
    
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    
    # Print summary
    print("\n" + "=" * 70)
    print(" Evidence-ROUGE Evaluation Results")
    print("=" * 70)
    print(f"\n📊 Overall ({overall['valid']}/{overall['count']} valid samples):")
    print(f"   Precision: {overall['precision']:.4f}")
    print(f"   Recall:    {overall['recall']:.4f}")
    print(f"   F1:        {overall['f1']:.4f}")
    
    print(f"\n📈 By Query Type:")
    print("-" * 50)
    print(f"{'Type':<8} {'Valid':>8} {'Precision':>10} {'Recall':>10} {'F1':>10}")
    print("-" * 50)
    for t in sorted(by_type.keys()):
        m = by_type[t]
        print(f"{t:<8} {m['valid']:>8} {m['precision']:>10.4f} {m['recall']:>10.4f} {m['f1']:>10.4f}")
    print("-" * 50)
    
    logger.info(f"Results saved to {output_path}")
    return output


def main():
    parser = argparse.ArgumentParser(description="Evidence-ROUGE Evaluation")
    parser.add_argument("--predictions", required=True, help="Path to predictions JSONL")
    parser.add_argument("--benchmark", default="benchmark/data/edadoceval_qa_v2.jsonl")
    parser.add_argument("--base-url", required=True, help="LLM API base URL")
    parser.add_argument("--api-key", default=None, help="API key (or use INF_API_KEY env)")
    parser.add_argument("--model", default="qwen2.5-72b")
    parser.add_argument("--output", required=True, help="Output JSON path")
    parser.add_argument("--max-samples", type=int, default=None)
    parser.add_argument("--query-types", nargs="+", default=None, 
                       help="Filter by query types (e.g., PL SR DC PS)")
    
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
        query_types=args.query_types,
    ))


if __name__ == "__main__":
    main()
