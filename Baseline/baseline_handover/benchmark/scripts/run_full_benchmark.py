#!/usr/bin/env python3
"""
统一评测框架
自动分离单模态/多模态问题，运行完整的评测流程

评测指标：
1. Evidence-ROUGE (Atomic-ROUGE style)
2. LLM Score (MM-GRADE style)
3. 传统指标 (ROUGE-L, Entity-F1)

使用方法：
    python run_full_benchmark.py \
        --predictions results/hoteda_full_100.predictions.jsonl \
        --benchmark benchmark/data/edadoceval_qa_v2.jsonl \
        --base-url https://your-llm-api.com \
        --output-dir results/eval_hoteda/
"""

import json
import argparse
import asyncio
import os
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from collections import defaultdict
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Import evaluation modules
try:
    from rouge_score import rouge_scorer
    HAS_ROUGE = True
except ImportError:
    HAS_ROUGE = False
    logger.warning("rouge_score not installed, ROUGE-L will be skipped")


# ============================================================================
# Constants
# ============================================================================

MULTIMODAL_QUERY_TYPES = {"VI"}  # Visual/Interface questions
SINGLE_MODAL_QUERY_TYPES = {"PL", "SR", "DC", "PS"}  # Parameter, Syntax, Debug, Procedure


# ============================================================================
# Traditional Metrics
# ============================================================================

def compute_traditional_metrics(predictions: List[Dict], benchmark: Dict) -> Dict:
    """Compute ROUGE-L, Entity-F1, and EAR"""
    from benchmark.scripts.evaluate_entity_accuracy import extract_entities
    
    if HAS_ROUGE:
        scorer = rouge_scorer.RougeScorer(['rougeL'], use_stemmer=True)
    
    results = {
        "all": {"total": 0, "valid": 0, "rouge_l": [], "entity_f1": []},
        "single_modal": {"total": 0, "valid": 0, "rouge_l": [], "entity_f1": []},
        "multi_modal": {"total": 0, "valid": 0, "rouge_l": [], "entity_f1": []},
        "by_type": defaultdict(lambda: {"total": 0, "valid": 0, "rouge_l": [], "entity_f1": []})
    }
    
    for pred in predictions:
        qid = pred.get("qid", "")
        query_type = pred.get("query_type", "")
        prediction = pred.get("prediction", "")
        reference = benchmark.get(qid, {}).get("answer", pred.get("reference", ""))
        
        is_multimodal = query_type in MULTIMODAL_QUERY_TYPES
        category = "multi_modal" if is_multimodal else "single_modal"
        
        # Check validity
        is_valid = bool(prediction) and "Unable to answer" not in prediction and "INSUFFICIENT" not in prediction
        
        # Update counts
        results["all"]["total"] += 1
        results[category]["total"] += 1
        results["by_type"][query_type]["total"] += 1
        
        if is_valid:
            results["all"]["valid"] += 1
            results[category]["valid"] += 1
            results["by_type"][query_type]["valid"] += 1
            
            # ROUGE-L
            if HAS_ROUGE and reference:
                score = scorer.score(reference, prediction)
                rouge_val = score['rougeL'].fmeasure
                results["all"]["rouge_l"].append(rouge_val)
                results[category]["rouge_l"].append(rouge_val)
                results["by_type"][query_type]["rouge_l"].append(rouge_val)
            
            # Entity-F1
            if reference:
                pred_entities = extract_entities(prediction)
                ref_entities = extract_entities(reference)
                
                if pred_entities and ref_entities:
                    matched = pred_entities & ref_entities
                    precision = len(matched) / len(pred_entities) if pred_entities else 0
                    recall = len(matched) / len(ref_entities) if ref_entities else 0
                    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
                    
                    results["all"]["entity_f1"].append(f1)
                    results[category]["entity_f1"].append(f1)
                    results["by_type"][query_type]["entity_f1"].append(f1)
    
    # Aggregate
    def aggregate(d):
        ear = d["valid"] / d["total"] if d["total"] > 0 else 0
        rouge_l = sum(d["rouge_l"]) / len(d["rouge_l"]) if d["rouge_l"] else 0
        entity_f1 = sum(d["entity_f1"]) / len(d["entity_f1"]) if d["entity_f1"] else 0
        return {
            "total": d["total"],
            "valid": d["valid"],
            "ear": ear,
            "rouge_l": rouge_l,
            "entity_f1": entity_f1,
        }
    
    return {
        "all": aggregate(results["all"]),
        "single_modal": aggregate(results["single_modal"]),
        "multi_modal": aggregate(results["multi_modal"]),
        "by_type": {t: aggregate(d) for t, d in results["by_type"].items()},
    }


# ============================================================================
# Main Runner
# ============================================================================

async def run_full_benchmark(
    predictions_path: str,
    benchmark_path: str,
    base_url: str,
    api_key: str,
    model: str,
    output_dir: str,
    max_samples: Optional[int] = None,
    skip_llm_eval: bool = False,
):
    """Run full benchmark evaluation"""
    
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Load data
    logger.info(f"Loading benchmark: {benchmark_path}")
    with open(benchmark_path) as f:
        benchmark = {json.loads(l)["qid"]: json.loads(l) for l in f}
    
    logger.info(f"Loading predictions: {predictions_path}")
    with open(predictions_path) as f:
        predictions = [json.loads(l) for l in f]
    
    if max_samples:
        predictions = predictions[:max_samples]
    
    # Separate by modality
    single_modal = [p for p in predictions if p.get("query_type") not in MULTIMODAL_QUERY_TYPES]
    multi_modal = [p for p in predictions if p.get("query_type") in MULTIMODAL_QUERY_TYPES]
    
    logger.info(f"Total: {len(predictions)}, Single-modal: {len(single_modal)}, Multi-modal: {len(multi_modal)}")
    
    # ========================================
    # 1. Traditional Metrics
    # ========================================
    logger.info("Computing traditional metrics...")
    traditional = compute_traditional_metrics(predictions, benchmark)
    
    with open(output_dir / "traditional_metrics.json", "w") as f:
        json.dump(traditional, f, indent=2)
    
    # ========================================
    # 2. Evidence-ROUGE (if LLM available)
    # ========================================
    evidence_rouge = None
    if not skip_llm_eval:
        logger.info("Running Evidence-ROUGE evaluation...")
        try:
            from benchmark.scripts.evaluate_evidence_rouge import run_evaluation as run_evidence_rouge, LLMConfig
            
            evidence_rouge = await run_evidence_rouge(
                predictions_path=predictions_path,
                benchmark_path=benchmark_path,
                llm_config=LLMConfig(base_url=base_url, api_key=api_key, model=model),
                output_path=str(output_dir / "evidence_rouge.json"),
                max_samples=max_samples,
            )
        except Exception as e:
            logger.error(f"Evidence-ROUGE failed: {e}")
    
    # ========================================
    # 3. LLM Score (if LLM available)
    # ========================================
    llm_score = None
    if not skip_llm_eval:
        logger.info("Running LLM Score evaluation...")
        try:
            from benchmark.scripts.evaluate_llm_score import run_evaluation as run_llm_score, LLMConfig
            
            llm_score = await run_llm_score(
                predictions_path=predictions_path,
                benchmark_path=benchmark_path,
                llm_config=LLMConfig(base_url=base_url, api_key=api_key, model=model),
                output_path=str(output_dir / "llm_score.json"),
                max_samples=max_samples,
            )
        except Exception as e:
            logger.error(f"LLM Score failed: {e}")
    
    # ========================================
    # Summary Report
    # ========================================
    summary = {
        "predictions_path": predictions_path,
        "benchmark_path": benchmark_path,
        "num_samples": len(predictions),
        "num_single_modal": len(single_modal),
        "num_multi_modal": len(multi_modal),
        "traditional_metrics": traditional,
        "evidence_rouge": evidence_rouge.get("overall") if evidence_rouge else None,
        "llm_score": llm_score.get("overall") if llm_score else None,
    }
    
    with open(output_dir / "summary.json", "w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    
    # Print report
    print("\n" + "=" * 80)
    print(" 📊 Full Benchmark Evaluation Report")
    print("=" * 80)
    
    print(f"\n📁 Predictions: {predictions_path}")
    print(f"   Total: {len(predictions)}, Single-modal: {len(single_modal)}, Multi-modal: {len(multi_modal)}")
    
    print("\n" + "-" * 80)
    print(" Traditional Metrics")
    print("-" * 80)
    print(f"\n{'Category':<15} {'EAR':>10} {'ROUGE-L':>10} {'Entity-F1':>12}")
    print("-" * 47)
    for cat in ["all", "single_modal", "multi_modal"]:
        m = traditional[cat]
        print(f"{cat:<15} {m['ear']*100:>9.1f}% {m['rouge_l']:>10.4f} {m['entity_f1']:>12.4f}")
    
    print(f"\n{'Type':<8} {'EAR':>10} {'ROUGE-L':>10} {'Entity-F1':>12}")
    print("-" * 40)
    for t in sorted(traditional["by_type"].keys()):
        m = traditional["by_type"][t]
        print(f"{t:<8} {m['ear']*100:>9.1f}% {m['rouge_l']:>10.4f} {m['entity_f1']:>12.4f}")
    
    if evidence_rouge:
        print("\n" + "-" * 80)
        print(" Evidence-ROUGE (Atomic Facts)")
        print("-" * 80)
        o = evidence_rouge["overall"]
        print(f"   Precision: {o['precision']:.4f}")
        print(f"   Recall:    {o['recall']:.4f}")
        print(f"   F1:        {o['f1']:.4f}")
    
    if llm_score:
        print("\n" + "-" * 80)
        print(" LLM Score (MM-GRADE Style)")
        print("-" * 80)
        o = llm_score["overall"]
        if o.get("valid", 0) > 0:
            print(f"   Correctness:     {o['correctness']:.2f}/5")
            print(f"   Completeness:    {o['completeness']:.2f}/5")
            print(f"   Relevance:       {o['relevance']:.2f}/5")
            print(f"   Professionalism: {o['professionalism']:.2f}/5")
            print(f"   Total:           {o['total']:.2f}/5")
    
    print("\n" + "=" * 80)
    print(f" Results saved to: {output_dir}")
    print("=" * 80)
    
    return summary


def main():
    parser = argparse.ArgumentParser(description="Full Benchmark Evaluation")
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--benchmark", default="benchmark/data/edadoceval_qa_v2.jsonl")
    parser.add_argument("--base-url", default="", help="LLM API base URL")
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--model", default="qwen2.5-72b")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--max-samples", type=int, default=None)
    parser.add_argument("--skip-llm-eval", action="store_true", help="Skip LLM-based evaluations")
    
    args = parser.parse_args()
    
    api_key = args.api_key or os.environ.get("INF_API_KEY", "")
    
    asyncio.run(run_full_benchmark(
        predictions_path=args.predictions,
        benchmark_path=args.benchmark,
        base_url=args.base_url,
        api_key=api_key,
        model=args.model,
        output_dir=args.output_dir,
        max_samples=args.max_samples,
        skip_llm_eval=args.skip_llm_eval,
    ))


if __name__ == "__main__":
    main()
