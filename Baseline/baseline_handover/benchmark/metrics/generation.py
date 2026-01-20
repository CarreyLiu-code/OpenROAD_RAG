"""
Generation quality evaluation metrics for EDADocEval-QA benchmark.

Metrics:
- LLM-Score: GPT-4o based evaluation (0-100)
- ROUGE-L: Text similarity
- Entity-F1: EDA entity matching
"""

from __future__ import annotations

import re
from typing import Dict, List, Any, Optional
import numpy as np


# ============================================================================
# EDA Entity Extraction
# ============================================================================

def extract_eda_entities(text: str) -> Dict[str, List[str]]:
    """Extract EDA-specific entities from text.
    
    Entity types:
    - commands: snake_case commands like global_placement, clock_tree_synthesis
    - parameters: -param style options
    - files: .lef, .def, .sdc, .tcl files
    - values: numeric values with units
    """
    entities = {
        "commands": [],
        "parameters": [],
        "files": [],
        "values": [],
    }
    
    # Commands: snake_case patterns
    cmd_pattern = re.compile(r'\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\b')
    entities["commands"] = list(set(cmd_pattern.findall(text.lower())))
    
    # Parameters: -param style
    param_pattern = re.compile(r'(-[a-zA-Z][a-zA-Z0-9_]*)')
    entities["parameters"] = list(set(param_pattern.findall(text)))
    
    # Files: common EDA file extensions
    file_pattern = re.compile(r'\b(\w+\.(?:lef|def|sdc|tcl|spef|lib|v|sv|gds|odb|db))\b', re.I)
    entities["files"] = list(set(file_pattern.findall(text)))
    
    # Values: numbers with optional units
    value_pattern = re.compile(r'\b(\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s*(?:um|nm|ps|ns|MHz|GHz|%)?', re.I)
    entities["values"] = list(set(value_pattern.findall(text)))
    
    return entities


def compute_entity_f1(prediction: str, reference: str) -> float:
    """Compute Entity-F1 between prediction and reference.
    
    Args:
        prediction: Generated answer text
        reference: Reference answer text
    
    Returns:
        F1 score (0.0 to 1.0)
    """
    pred_entities = extract_eda_entities(prediction)
    ref_entities = extract_eda_entities(reference)
    
    # Flatten all entities
    pred_all = set()
    ref_all = set()
    
    for entity_type in ["commands", "parameters", "files"]:
        pred_all.update(e.lower() for e in pred_entities.get(entity_type, []))
        ref_all.update(e.lower() for e in ref_entities.get(entity_type, []))
    
    if not ref_all:
        return 1.0 if not pred_all else 0.0
    if not pred_all:
        return 0.0
    
    # Compute precision, recall, F1
    true_positives = len(pred_all & ref_all)
    precision = true_positives / len(pred_all) if pred_all else 0.0
    recall = true_positives / len(ref_all) if ref_all else 0.0
    
    if precision + recall == 0:
        return 0.0
    
    f1 = 2 * precision * recall / (precision + recall)
    return f1


def compute_command_accuracy(prediction: str, reference: str) -> float:
    """Compute command accuracy between prediction and reference.
    
    Args:
        prediction: Generated answer text
        reference: Reference answer text
    
    Returns:
        Accuracy score (0.0 to 1.0)
    """
    pred_entities = extract_eda_entities(prediction)
    ref_entities = extract_eda_entities(reference)
    
    pred_cmds = set(c.lower() for c in pred_entities.get("commands", []))
    ref_cmds = set(c.lower() for c in ref_entities.get("commands", []))
    
    if not ref_cmds:
        return 1.0
    
    return len(pred_cmds & ref_cmds) / len(ref_cmds)


# ============================================================================
# ROUGE-L
# ============================================================================

def _lcs_length(x: List[str], y: List[str]) -> int:
    """Compute length of Longest Common Subsequence."""
    m, n = len(x), len(y)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if x[i-1] == y[j-1]:
                dp[i][j] = dp[i-1][j-1] + 1
            else:
                dp[i][j] = max(dp[i-1][j], dp[i][j-1])
    
    return dp[m][n]


def compute_rouge_l(prediction: str, reference: str) -> float:
    """Compute ROUGE-L F1 score.
    
    Args:
        prediction: Generated answer text
        reference: Reference answer text
    
    Returns:
        ROUGE-L F1 score (0.0 to 1.0)
    """
    # Tokenize (simple word-level)
    pred_tokens = prediction.lower().split()
    ref_tokens = reference.lower().split()
    
    if not ref_tokens:
        return 1.0 if not pred_tokens else 0.0
    if not pred_tokens:
        return 0.0
    
    lcs_len = _lcs_length(pred_tokens, ref_tokens)
    
    precision = lcs_len / len(pred_tokens)
    recall = lcs_len / len(ref_tokens)
    
    if precision + recall == 0:
        return 0.0
    
    f1 = 2 * precision * recall / (precision + recall)
    return f1


# ============================================================================
# LLM-Score (placeholder for API-based evaluation)
# ============================================================================

LLM_JUDGE_PROMPT = """You are an EDA expert evaluating QA system answers.

## Question:
{question}

## Reference Answer:
{reference}

## Generated Answer:
{prediction}

## Evaluation Criteria:
1. **Correctness** (0-40): Is the answer factually correct?
2. **Completeness** (0-30): Does it cover all key points?
3. **Usefulness** (0-30): Can the user solve their problem with this answer?

## Output Format:
Return a JSON object with scores and brief reasoning:
{{
    "correctness": <0-40>,
    "completeness": <0-30>,
    "usefulness": <0-30>,
    "total": <0-100>,
    "reasoning": "<brief explanation>"
}}

Evaluate the generated answer:"""


async def compute_llm_score(
    question: str,
    prediction: str,
    reference: str,
    llm_client: Any,
) -> Dict[str, Any]:
    """Compute LLM-based evaluation score.
    
    Args:
        question: Original question
        prediction: Generated answer
        reference: Reference answer
        llm_client: LLM client for API calls
    
    Returns:
        Dict with scores and reasoning
    """
    from eda_hyperkg.llm_client import request_llm_json
    
    prompt = LLM_JUDGE_PROMPT.format(
        question=question,
        reference=reference,
        prediction=prediction,
    )
    
    try:
        result = await request_llm_json(llm_client, prompt)
        return result
    except Exception as e:
        return {
            "correctness": 0,
            "completeness": 0,
            "usefulness": 0,
            "total": 0,
            "reasoning": f"Evaluation failed: {e}",
        }


# ============================================================================
# Aggregate metrics
# ============================================================================

def compute_generation_metrics(
    results: List[Dict[str, Any]],
) -> Dict[str, float]:
    """Compute all generation metrics on a list of results.
    
    Args:
        results: List of result dicts, each containing:
            - prediction: Generated answer
            - reference: Reference answer
            - llm_score: Optional pre-computed LLM score
    
    Returns:
        Dict of metric name -> average score
    """
    rouge_l_scores = []
    entity_f1_scores = []
    cmd_acc_scores = []
    llm_scores = []
    
    for r in results:
        pred = r.get("prediction", "")
        ref = r.get("reference", r.get("answer", ""))
        
        # ROUGE-L
        rouge_l = compute_rouge_l(pred, ref)
        rouge_l_scores.append(rouge_l)
        
        # Entity-F1
        entity_f1 = compute_entity_f1(pred, ref)
        entity_f1_scores.append(entity_f1)
        
        # Command Accuracy
        cmd_acc = compute_command_accuracy(pred, ref)
        cmd_acc_scores.append(cmd_acc)
        
        # LLM Score (if available)
        if "llm_score" in r:
            score = r["llm_score"]
            if isinstance(score, dict):
                llm_scores.append(score.get("total", 0))
            else:
                llm_scores.append(score)
    
    metrics = {
        "ROUGE-L": np.mean(rouge_l_scores) if rouge_l_scores else 0.0,
        "Entity-F1": np.mean(entity_f1_scores) if entity_f1_scores else 0.0,
        "Cmd-Acc": np.mean(cmd_acc_scores) if cmd_acc_scores else 0.0,
    }
    
    if llm_scores:
        metrics["LLM-Score"] = np.mean(llm_scores)
    
    return metrics
