"""
Retrieval evaluation metrics for EDADocEval-QA benchmark.

Core metrics:
- TC@K (Type Coverage@K): Our key metric - measures if retrieved packs cover required node types
  - TC@K (core): Coverage of core_types (minimum required)
  - TC@K (full): Coverage of full_types (complete answer)
- Recall@K: Standard pack-level recall
- MRR: Mean Reciprocal Rank
"""

from __future__ import annotations

from typing import Dict, List, Set, Any, Literal
import numpy as np

# Type coverage evaluation modes
TCMode = Literal["core", "full", "legacy"]


def compute_recall_at_k(
    retrieved_pack_ids: List[str],
    gold_pack_ids: List[str],
    k: int = 5,
) -> float:
    """Compute Recall@K for pack-level retrieval.
    
    Args:
        retrieved_pack_ids: List of retrieved pack IDs (ranked)
        gold_pack_ids: List of ground truth pack IDs
        k: Top-K cutoff
    
    Returns:
        Recall@K score (0.0 to 1.0)
    """
    if not gold_pack_ids:
        return 0.0
    
    top_k = set(retrieved_pack_ids[:k])
    gold = set(gold_pack_ids)
    
    return len(top_k & gold) / len(gold)


def compute_type_coverage_at_k(
    retrieved_packs: List[Dict[str, Any]],
    required_types: List[str],
    k: int = 5,
) -> float:
    """Compute Type Coverage@K (TC@K) - our core metric.
    
    TC@K measures what fraction of required node types are covered
    by the retrieved packs.
    
    Args:
        retrieved_packs: List of pack dicts with 'node_types' field
        required_types: List of required node type names
        k: Top-K cutoff
    
    Returns:
        Type coverage score (0.0 to 1.0)
    """
    if not required_types:
        return 1.0  # No requirements means full coverage
    
    # Collect all node types from top-K packs
    covered_types: Set[str] = set()
    for pack in retrieved_packs[:k]:
        pack_types = pack.get("node_types", [])
        if isinstance(pack_types, list):
            covered_types.update(pack_types)
        elif isinstance(pack_types, dict):
            covered_types.update(pack_types.keys())
    
    required = set(required_types)
    
    return len(covered_types & required) / len(required)


def get_required_types(
    sample: Dict[str, Any],
    mode: TCMode = "core",
) -> List[str]:
    """Get required types from a sample based on evaluation mode.
    
    Args:
        sample: Benchmark sample dict
        mode: Evaluation mode
            - "core": Use core_types (minimum required)
            - "full": Use full_types (complete answer)
            - "legacy": Use y_types (backward compatible)
    
    Returns:
        List of required type names
    """
    if mode == "core":
        return sample.get("core_types", sample.get("y_types", []))
    elif mode == "full":
        return sample.get("full_types", sample.get("y_types", []))
    else:  # legacy
        return sample.get("y_types", [])


def compute_mrr(
    retrieved_pack_ids: List[str],
    gold_pack_ids: List[str],
) -> float:
    """Compute Mean Reciprocal Rank.
    
    Args:
        retrieved_pack_ids: List of retrieved pack IDs (ranked)
        gold_pack_ids: List of ground truth pack IDs
    
    Returns:
        Reciprocal rank (0.0 to 1.0)
    """
    gold = set(gold_pack_ids)
    
    for rank, pack_id in enumerate(retrieved_pack_ids, start=1):
        if pack_id in gold:
            return 1.0 / rank
    
    return 0.0


def compute_success_at_k(
    retrieved_pack_ids: List[str],
    gold_pack_ids: List[str],
    k: int = 5,
) -> float:
    """Compute Success@K (SR@K) - binary hit metric.
    
    Args:
        retrieved_pack_ids: List of retrieved pack IDs (ranked)
        gold_pack_ids: List of ground truth pack IDs
        k: Top-K cutoff
    
    Returns:
        1.0 if any gold pack in top-K, else 0.0
    """
    top_k = set(retrieved_pack_ids[:k])
    gold = set(gold_pack_ids)
    
    return 1.0 if (top_k & gold) else 0.0


def compute_retrieval_metrics(
    results: List[Dict[str, Any]],
    k_values: List[int] = [1, 3, 5],
    tc_modes: List[TCMode] = ["core", "full"],
) -> Dict[str, float]:
    """Compute all retrieval metrics on a list of results.
    
    Args:
        results: List of result dicts, each containing:
            - retrieved_pack_ids: List[str]
            - gold_pack_ids: List[str]
            - retrieved_packs: List[Dict] (with node_types)
            - core_types: List[str] (core required types)
            - full_types: List[str] (full required types)
            - y_types: List[str] (legacy, optional)
        k_values: List of K values to compute metrics for
        tc_modes: List of TC evaluation modes ("core", "full", "legacy")
    
    Returns:
        Dict of metric name -> average score
        
    Note:
        TC@K metrics are reported for each mode:
        - TC@K(core): Type coverage for core_types (minimum required)
        - TC@K(full): Type coverage for full_types (complete answer)
    """
    metrics = {}
    
    for k in k_values:
        recall_scores = []
        sr_scores = []
        tc_scores_by_mode: Dict[str, List[float]] = {mode: [] for mode in tc_modes}
        
        for r in results:
            # Recall@K
            recall = compute_recall_at_k(
                r["retrieved_pack_ids"],
                r["gold_pack_ids"],
                k=k,
            )
            recall_scores.append(recall)
            
            # TC@K for each mode
            for mode in tc_modes:
                required_types = get_required_types(r, mode)
                tc = compute_type_coverage_at_k(
                    r.get("retrieved_packs", []),
                    required_types,
                    k=k,
                )
                tc_scores_by_mode[mode].append(tc)
            
            # SR@K
            sr = compute_success_at_k(
                r["retrieved_pack_ids"],
                r["gold_pack_ids"],
                k=k,
            )
            sr_scores.append(sr)
        
        metrics[f"Recall@{k}"] = np.mean(recall_scores) if recall_scores else 0.0
        metrics[f"SR@{k}"] = np.mean(sr_scores) if sr_scores else 0.0
        
        # Report TC@K for each mode
        for mode in tc_modes:
            scores = tc_scores_by_mode[mode]
            suffix = f"({mode})" if len(tc_modes) > 1 else ""
            metrics[f"TC@{k}{suffix}"] = np.mean(scores) if scores else 0.0
    
    # MRR (no K parameter)
    mrr_scores = []
    for r in results:
        mrr = compute_mrr(r["retrieved_pack_ids"], r["gold_pack_ids"])
        mrr_scores.append(mrr)
    metrics["MRR"] = np.mean(mrr_scores) if mrr_scores else 0.0
    
    return metrics


def compute_metrics_by_query_type(
    results: List[Dict[str, Any]],
    k_values: List[int] = [1, 3, 5],
    tc_modes: List[TCMode] = ["core", "full"],
) -> Dict[str, Dict[str, float]]:
    """Compute retrieval metrics grouped by query type.
    
    Args:
        results: List of result dicts with 'query_type' field
        k_values: List of K values
        tc_modes: List of TC evaluation modes
    
    Returns:
        Dict of query_type -> metrics dict
    """
    # Group by query type
    by_type: Dict[str, List[Dict]] = {}
    for r in results:
        qt = r.get("query_type", "unknown")
        if qt not in by_type:
            by_type[qt] = []
        by_type[qt].append(r)
    
    # Compute metrics for each type
    type_metrics = {}
    for qt, type_results in by_type.items():
        type_metrics[qt] = compute_retrieval_metrics(type_results, k_values, tc_modes)
    
    return type_metrics


def compute_type_precision_at_k(
    retrieved_packs: List[Dict[str, Any]],
    target_types: List[str],
    k: int = 5,
) -> float:
    """Compute Type Precision@K - measures retrieval precision for target types.
    
    This metric measures what fraction of retrieved node types are actually
    in the target types set. Higher precision means less "noise" types.
    
    Args:
        retrieved_packs: List of pack dicts with 'node_types' field
        target_types: List of target node type names
        k: Top-K cutoff
    
    Returns:
        Type precision score (0.0 to 1.0)
    """
    if not target_types:
        return 1.0  # No target means any retrieval is fine
    
    # Collect all node types from top-K packs
    retrieved_types: Set[str] = set()
    for pack in retrieved_packs[:k]:
        pack_types = pack.get("node_types", [])
        if isinstance(pack_types, list):
            retrieved_types.update(pack_types)
        elif isinstance(pack_types, dict):
            retrieved_types.update(pack_types.keys())
    
    if not retrieved_types:
        return 0.0
    
    target = set(target_types)
    
    return len(retrieved_types & target) / len(retrieved_types)
