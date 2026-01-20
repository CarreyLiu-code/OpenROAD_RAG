#!/usr/bin/env python3
"""
Entity Accuracy 评估脚本
通过关键实体匹配来评估答案质量（不依赖 LLM API）
"""

import json
import re
import argparse
from pathlib import Path
from typing import Dict, List, Set
from collections import defaultdict
from dataclasses import dataclass

@dataclass
class EvalResult:
    qid: str
    query_type: str
    question: str
    reference: str
    prediction: str
    entity_precision: float
    entity_recall: float
    entity_f1: float
    is_substantive: bool
    is_correct_direction: bool

def extract_entities(text: str) -> Set[str]:
    """提取关键实体"""
    entities = set()
    text = text.lower()
    
    # 1. 提取数字值 (包括科学计数法)
    numbers = re.findall(r'(?<![a-z])[-+]?\d*\.?\d+(?:e[-+]?\d+)?(?![a-z])', text)
    for n in numbers:
        entities.add(n)
    
    # 2. 提取参数名 (以 - 开头)
    params = re.findall(r'-[a-z_]+', text)
    for p in params:
        entities.add(p)
    
    # 3. 提取命令名
    commands = re.findall(r'(?:^|\s)([a-z_]+(?:_[a-z_]+)+)(?:\s|$)', text)
    for c in commands:
        entities.add(c)
    
    # 4. 提取 [min, max] 范围
    ranges = re.findall(r'\[([^]]+)\]', text)
    for r in ranges:
        entities.add(f"[{r}]")
    
    # 5. 提取特定值
    special_values = ['ground', 'power', 'true', 'false', 'yes', 'no', 'max_int']
    for v in special_values:
        if v in text:
            entities.add(v)
    
    return entities

def is_refusal(text: str) -> bool:
    """判断是否是拒绝回答"""
    refusal_patterns = [
        "unable to answer",
        "insufficient_evidence", 
        "cannot be answered",
        "no information",
        "not available"
    ]
    text_lower = text.lower()
    return any(p in text_lower for p in refusal_patterns) or len(text.strip()) < 10

def has_substantive_content(text: str) -> bool:
    """判断回答是否有实质性内容"""
    # 去掉"not explicitly stated"等免责声明后，是否还有内容
    exclusion_patterns = [
        "not explicitly stated",
        "not mentioned in the provided",
        "not provided in the evidence",
        "however,",
        "based on common"
    ]
    clean_text = text.lower()
    for p in exclusion_patterns:
        clean_text = clean_text.replace(p, "")
    
    # 如果剩余内容还有足够的实质性信息
    return len(clean_text.strip()) > 50

def evaluate_answer(reference: str, prediction: str) -> Dict:
    """评估单个答案"""
    if is_refusal(prediction):
        return {
            "entity_precision": 0,
            "entity_recall": 0,
            "entity_f1": 0,
            "is_substantive": False,
            "is_correct_direction": False
        }
    
    ref_entities = extract_entities(reference)
    pred_entities = extract_entities(prediction)
    
    if not ref_entities:
        return {
            "entity_precision": 1.0 if pred_entities else 0,
            "entity_recall": 1.0,
            "entity_f1": 1.0,
            "is_substantive": True,
            "is_correct_direction": True
        }
    
    # 计算 entity 匹配
    overlap = ref_entities & pred_entities
    precision = len(overlap) / len(pred_entities) if pred_entities else 0
    recall = len(overlap) / len(ref_entities)
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
    
    # 判断方向是否正确（检查关键词）
    is_correct = recall > 0.3 or (len(overlap) >= 1 and has_substantive_content(prediction))
    
    return {
        "entity_precision": precision,
        "entity_recall": recall,
        "entity_f1": f1,
        "is_substantive": has_substantive_content(prediction),
        "is_correct_direction": is_correct
    }


def load_predictions(filepath: str) -> List[Dict]:
    """加载预测结果"""
    samples = []
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                samples.append(json.loads(line))
    return samples


def main():
    parser = argparse.ArgumentParser(description="Entity Accuracy Evaluation")
    parser.add_argument("--predictions", type=str, required=True,
                       help="Path to predictions JSONL file")
    parser.add_argument("--output", type=str, default=None,
                       help="Output path for results")
    args = parser.parse_args()
    
    # 加载预测结果
    print(f"Loading predictions from {args.predictions}...")
    samples = load_predictions(args.predictions)
    print(f"Loaded {len(samples)} samples")
    
    # 评估每个样本
    results = []
    for sample in samples:
        eval_result = evaluate_answer(
            sample.get("reference", ""),
            sample.get("prediction", "")
        )
        results.append(EvalResult(
            qid=sample["qid"],
            query_type=sample.get("query_type", ""),
            question=sample["question"],
            reference=sample.get("reference", ""),
            prediction=sample.get("prediction", ""),
            **eval_result
        ))
    
    # 计算总体指标
    substantive_count = sum(1 for r in results if r.is_substantive)
    correct_count = sum(1 for r in results if r.is_correct_direction)
    total = len(results)
    
    # Entity F1
    valid_f1s = [r.entity_f1 for r in results if r.is_substantive]
    avg_f1 = sum(valid_f1s) / len(valid_f1s) if valid_f1s else 0
    
    # 按问题类型统计
    by_type = defaultdict(lambda: {"substantive": 0, "correct": 0, "total": 0, "f1s": []})
    for r in results:
        by_type[r.query_type]["total"] += 1
        if r.is_substantive:
            by_type[r.query_type]["substantive"] += 1
            by_type[r.query_type]["f1s"].append(r.entity_f1)
        if r.is_correct_direction:
            by_type[r.query_type]["correct"] += 1
    
    # 输出结果
    print("\n" + "="*60)
    print("Entity Accuracy Evaluation Results")
    print("="*60)
    print(f"\n总样本数: {total}")
    print(f"实质性回答率: {substantive_count}/{total} ({substantive_count/total*100:.1f}%)")
    print(f"方向正确率: {correct_count}/{total} ({correct_count/total*100:.1f}%)")
    print(f"平均 Entity-F1: {avg_f1:.3f}")
    
    print("\n按问题类型:")
    print("-"*60)
    print(f"{'类型':<6} {'实质性回答':<15} {'方向正确':<15} {'Avg F1':<10}")
    print("-"*60)
    for qtype in sorted(by_type.keys()):
        data = by_type[qtype]
        sub_rate = data['substantive'] / data['total'] * 100
        cor_rate = data['correct'] / data['total'] * 100
        avg_type_f1 = sum(data['f1s']) / len(data['f1s']) if data['f1s'] else 0
        print(f"{qtype:<6} {data['substantive']}/{data['total']} ({sub_rate:.0f}%)        "
              f"{data['correct']}/{data['total']} ({cor_rate:.0f}%)        {avg_type_f1:.3f}")
    
    # 保存详细结果
    if args.output:
        output_path = args.output
    else:
        output_path = args.predictions.replace('.predictions.jsonl', '.entity_eval.json')
    
    output_data = {
        "metrics": {
            "total": total,
            "substantive_count": substantive_count,
            "substantive_rate": substantive_count / total,
            "correct_direction_count": correct_count,
            "correct_direction_rate": correct_count / total,
            "avg_entity_f1": avg_f1,
            "by_type": {
                qtype: {
                    "substantive_rate": data['substantive'] / data['total'],
                    "correct_rate": data['correct'] / data['total'],
                    "avg_f1": sum(data['f1s']) / len(data['f1s']) if data['f1s'] else 0,
                    "count": data['total']
                }
                for qtype, data in by_type.items()
            }
        },
        "details": [
            {
                "qid": r.qid,
                "query_type": r.query_type,
                "entity_f1": r.entity_f1,
                "is_substantive": r.is_substantive,
                "is_correct_direction": r.is_correct_direction
            }
            for r in results
        ]
    }
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)
    print(f"\n详细结果保存到: {output_path}")


if __name__ == "__main__":
    main()
