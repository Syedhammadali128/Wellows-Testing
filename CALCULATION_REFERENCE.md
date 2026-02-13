# Performance History Export - Calculation Reference

This document provides all formulas and context needed to calculate and verify performance history export data from MongoDB JSON.

## Input Data Structure (MongoDB JSON)

Each document in the JSON array represents a query with citations:

```json
{
  "query": "string - the search query text",
  "topic": "string - topic category",
  "intent": "string - I (Informational), T (Transactional), C (Commercial), N (Navigational)",
  "date": "YYYY-MM-DD",
  "region": "string - e.g., 'us'",
  "usid": "integer - user site id",
  "citations": {
    "llm_provider_name": {
      "citations": [
        {
          "url": "string",
          "domain": "string",
          "position": "integer (1-10)",
          "title": "string or null",
          "implicit_mention_brands": ["array of domain strings"]
        }
      ]
    }
  }
}
```

---

## Constants

### Position Weights
```python
POSITION_WEIGHTS = {
    1: 1.0, 2: 0.9, 3: 0.8, 4: 0.7, 5: 0.6,
    6: 0.5, 7: 0.4, 8: 0.3, 9: 0.2, 10: 0.1
}
# For positions > 10, use 0.1
```

### LLM Weights
```python
LLM_WEIGHTS = {
    "openai": 0.3,
    "google_ai_overview": 0.25,
    "perplexity": 0.2,
    "gemini": 0.15,
    "google_ai_mode": 0.10,
    "claude": 0.0,
    "grok": 0.0,
}
```

### Other Constants
```python
IMPLICIT_MULTIPLIER = 0.5  # Weight multiplier for implicit mentions
```

---

## Domain Normalization

Before comparing domains:
```python
def normalize_domain(domain):
    if not domain:
        return ""
    domain = domain.lower().strip()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain
```

---

## Mention Detection

For each citation, determine if the target domain is mentioned:

1. **Explicit Mention**: `normalize_domain(citation.domain) == target_domain`
   - `mention_weight = 1.0`

2. **Implicit Mention**: `target_domain in citation.implicit_mention_brands`
   - `mention_weight = 0.5` (IMPLICIT_MULTIPLIER)

3. **No Mention**: Neither condition is true
   - `mention_weight = 0.0`

---

## Adjusted LLM Weights Calculation

When only some LLMs are available for a query, redistribute unavailable weights:

```python
def get_adjusted_llm_weights(available_llms):
    # Only consider LLMs with non-zero weights
    all_llms_with_weights = [llm for llm in LLM_WEIGHTS if LLM_WEIGHTS[llm] > 0]
    
    # Start with base weights for available LLMs
    adjusted_weights = {llm: LLM_WEIGHTS[llm] for llm in available_llms if llm in LLM_WEIGHTS}
    
    # Find unavailable LLMs and their total weight
    unavailable_llms = [llm for llm in all_llms_with_weights if llm not in available_llms]
    unavailable_weight = sum(LLM_WEIGHTS[llm] for llm in unavailable_llms)
    
    # Distribute equally among available LLMs
    if adjusted_weights and unavailable_weight > 0:
        bonus_per_llm = unavailable_weight / len(adjusted_weights)
        for llm in adjusted_weights:
            adjusted_weights[llm] += bonus_per_llm
    
    return adjusted_weights
```

---

## Max Citation Score (per query)

```python
max_citation_score = sum(adjusted_weights.values()) * sum(POSITION_WEIGHTS[i] for i in range(1, 6))
                   = llm_weight_sum * 4.0  # (1.0 + 0.9 + 0.8 + 0.7 + 0.6 = 4.0)
```

---

## Per-Query Citation Score Calculation

```python
query_raw_score = 0.0

for llm_provider, llm_data in citations.items():
    llm_weight = adjusted_weights.get(llm_provider, 0.0)
    
    for citation in llm_data["citations"]:
        # Determine mention weight
        if normalize_domain(citation["domain"]) == target_domain:
            mention_weight = 1.0  # Explicit
        elif target_domain in citation.get("implicit_mention_brands", []):
            mention_weight = 0.5  # Implicit
        else:
            mention_weight = 0.0  # No mention
        
        position_weight = POSITION_WEIGHTS.get(citation["position"], 0.1)
        
        # Citation contribution
        query_raw_score += mention_weight * position_weight * llm_weight

# Normalized score (0-1 range)
normalized_citation_score = query_raw_score / max_citation_score
```

---

## Total Citation Score (per date) - IMPORTANT

The total citation score for a date uses this specific formula:

```python
total_citation_score = 0.0

for query in queries_for_date:
    # ... calculate normalized_citation_score and max_citation_score for query ...
    
    # THIS IS THE KEY FORMULA (from line 236 in performance_history_service.py)
    total_citation_score += normalized_citation_score / max_citation_score
```

**Note**: This divides the already-normalized score by max_citation_score again.

---

## Summary Metrics (Overview Sheet)

For each date:

| Metric | Calculation |
|--------|-------------|
| `tracked_queries` | Count of unique queries |
| `your_citation` | Count of citations where target domain is mentioned (explicit OR implicit) |
| `total_citation` | Total count of all citations across all queries and LLMs |
| `citation_score` | `Σ (normalized_citation_score / max_citation_score)` for all queries |

---

## Per-Query Metrics (Overview_Queries Sheet)

| Field | Calculation |
|-------|-------------|
| `citations_total` | Count of citations for this query across all LLMs |
| `citation_score` | `normalized_citation_score` (query_raw_score / max_citation_score) |
| `position` | Position of first mention (explicit or implicit), or null if no mention |
| `mention_type` | "Explicit", "Implicit", "Explicit / Implicit", or empty |

---

## Citation Details (Citation_Details Sheet)

| Field | Source |
|-------|--------|
| `rank` | `citation.position` |
| `brand_mentioned` | "Mentioned" if explicit or implicit, else "Not Mentioned" |
| `mention_type` | "explicit", "implicit", or null |
| `country` | `document.region` |

---

## Example Calculation

For a query with 2 LLMs (openai, google_ai_overview) and target domain "bolt.new":

1. **Adjusted weights**: 
   - Available: openai (0.3), google_ai_overview (0.25)
   - Unavailable: perplexity (0.2), gemini (0.15), google_ai_mode (0.10) = 0.45
   - Bonus per LLM: 0.45 / 2 = 0.225
   - Final: openai = 0.525, google_ai_overview = 0.475

2. **Max citation score**: (0.525 + 0.475) × 4.0 = 4.0

3. **If bolt.new appears at position 3 in openai (explicit)**:
   - Contribution = 1.0 × 0.8 × 0.525 = 0.42

4. **Normalized score**: 0.42 / 4.0 = 0.105

5. **Contribution to total_citation_score**: 0.105 / 4.0 = 0.02625

