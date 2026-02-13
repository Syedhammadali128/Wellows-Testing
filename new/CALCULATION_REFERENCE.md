# Performance History Export - Verification Reference

This document provides instructions to verify ALL data in the Performance History Excel export against MongoDB JSON source data.

---

## Quick Start

```bash
# Run verification
python verify_export.py <json_file> <target_domain> <excel_file> [region]

# Example
python verify_export.py project-1661.json bolt.new performance_history.xlsx us
```

---

## Files Required

1. **MongoDB JSON file** - Array of query citation documents
2. **Excel export file** - Performance history export with 3 sheets
3. **Target domain** - The domain being tracked (e.g., "bolt.new")
4. **Region** (optional) - Filter by region (e.g., "us")

---

## MongoDB JSON Data Structure

The JSON file must be an array of query citation documents with this structure:

```json
[
  {
    "_id": {"$oid": "..."},
    "query": "which ai no-code platform has better support for absolute beginners",
    "topic": "support and community",
    "intent": "commercial",
    "date": "2026-01-27",
    "region": "us",
    "usid": 1661,
    "citations": {
      "openai": {
        "citations": [
          {
            "url": "https://example.com/page1",
            "domain": "example.com",
            "position": 1,
            "title": "Page Title",
            "implicit_mention_brands": ["bolt.new", "other-brand.com"]
          },
          {
            "url": "https://bolt.new/features",
            "domain": "bolt.new",
            "position": 2,
            "title": "Bolt Features",
            "implicit_mention_brands": []
          }
        ]
      },
      "google_ai_overview": {
        "citations": [
          {
            "url": "https://another-site.com",
            "domain": "another-site.com",
            "position": 1,
            "title": "Another Page",
            "implicit_mention_brands": []
          }
        ]
      }
    }
  }
]
```

### Key Fields:
| Field | Type | Description |
|-------|------|-------------|
| `query` | string | The search query text |
| `topic` | string | Topic category |
| `intent` | string | Intent type (commercial, informational, transactional, navigational) |
| `date` | string | Date in YYYY-MM-DD format |
| `region` | string | Region code (e.g., "us", "uk") |
| `usid` | number | Project/user site ID |
| `citations` | object | Nested object with LLM providers as keys |
| `citations.<llm>.citations` | array | Array of citation objects for each LLM |
| `citation.url` | string | Full URL of the cited page |
| `citation.domain` | string | Domain of the cited page |
| `citation.position` | number | Rank position (1-10) |
| `citation.title` | string | Page title or snippet |
| `citation.implicit_mention_brands` | array | List of domains implicitly mentioned in the content |

### Mention Detection:
- **Explicit mention**: `citation.domain` matches target domain (after normalization)
- **Implicit mention**: Target domain appears in `citation.implicit_mention_brands` array

---

## Excel Sheet Structure

### Sheet 1: Overview (1 row per date)
| Column | Description | Verification |
|--------|-------------|--------------|
| project | Project name | Static value |
| period_date | Date (YYYY-MM-DD) | From JSON `date` field |
| tracked_queries | Count of queries | Count unique queries for date+region |
| your_citation | Count of mentions | Count citations where brand is mentioned |
| total_citation | Total citation count | Sum all citations across all LLMs |
| citation_score | Aggregated score | **CRITICAL FORMULA** (see below) |
| topics_filter | All topics | Comma-separated list |
| intents_filter | All intents | Comma-separated list |
| mention_types_filter | All mention types | Comma-separated list |
| sentiment_filter | All sentiments | Comma-separated list |
| LLM_1, LLM_2, ... | Available LLMs | From citation providers |
| country_1 | Region | From JSON `region` field |

### Sheet 2: Overview_Queries (1 row per query per date)
| Column | Description | Verification |
|--------|-------------|--------------|
| period_date | Date | From JSON `date` field |
| query | Query text | From JSON `query` field |
| topic | Topic | From JSON `topic` field |
| intent | Intent initial | First char of JSON `intent` (uppercase) |
| mention_type | Mention type | "Explicit", "Implicit", "Explicit / Implicit", or empty |
| position | First mention position | First position where brand is mentioned |
| citations_total | Total citations | Sum citations across all LLMs for this query |
| citation_score | Normalized score | `query_raw_score / max_citation_score` |
| mention_status_lost | Lost mentions | Count of mentions in older date but not newer |
| mention_status_new | New mentions | Count of mentions in newer date but not older |
| mention_status_repeated | Repeated mentions | Count of mentions in both dates |

### Sheet 3: Citation_Details (1 row per citation)
| Column | Description | Verification |
|--------|-------------|--------------|
| project_staorage_date | Date | From JSON `date` field |
| query | Query text | From JSON `query` field |
| platform | LLM provider | From JSON citation key (e.g., "openai") |
| rank | Position | From JSON `citation.position` |
| mention_position | Position change | "Up", "Down", "No change" |
| mention_status | Status | "New", "lost", "repeated" |
| page_url | URL | From JSON `citation.url` |
| page_title_or_snippet | Title | From JSON `citation.title` |
| all_mentions | LLMs mentioning URL | Pipe-separated list |
| brand_mentioned | Brand status | "Mentioned" or "Not Mentioned" |
| sentiment | Sentiment | "-" (default) |
| mention_type | Type | "explicit", "implicit", or empty |
| country | Region | From JSON `region` field |

---

## Constants

### Position Weights
```python
POSITION_WEIGHTS = {1: 1.0, 2: 0.9, 3: 0.8, 4: 0.7, 5: 0.6, 6: 0.5, 7: 0.4, 8: 0.3, 9: 0.2, 10: 0.1}
```

### LLM Weights
```python
LLM_WEIGHTS = {
    "openai": 0.3, "google_ai_overview": 0.25, "perplexity": 0.2,
    "gemini": 0.15, "google_ai_mode": 0.10, "claude": 0.0, "grok": 0.0
}
```

### Implicit Multiplier
```python
IMPLICIT_MULTIPLIER = 0.5
```

---

## Critical Formulas

### 1. Domain Normalization
```python
def normalize_domain(domain):
    if not domain: return ""
    domain = domain.lower().strip()
    if domain.startswith("www."): domain = domain[4:]
    return domain
```

### 2. Mention Detection
```python
if normalize_domain(citation.domain) == target_domain:
    mention_type = "explicit"
    mention_weight = 1.0
elif target_domain in citation.implicit_mention_brands:
    mention_type = "implicit"
    mention_weight = 0.5
else:
    mention_type = None
    mention_weight = 0.0
```

### 3. Adjusted LLM Weights
When only some LLMs are available, redistribute unavailable weights:
```python
available_weight = sum(LLM_WEIGHTS[llm] for llm in available_llms)
unavailable_weight = 1.0 - available_weight
bonus_per_llm = unavailable_weight / len(available_llms)
adjusted_weights = {llm: LLM_WEIGHTS[llm] + bonus_per_llm for llm in available_llms}
```

### 4. Max Citation Score
```python
max_citation_score = sum(adjusted_weights.values()) * 4.0  # (1.0+0.9+0.8+0.7+0.6)
```

### 5. Query Citation Score (for Sheet 2)
```python
query_raw_score = 0.0
for llm_provider in citations:
    llm_weight = adjusted_weights.get(llm_provider, 0.0)
    for citation in citations[llm_provider]:
        mention_weight = get_mention_weight(citation)  # 1.0, 0.5, or 0.0
        position_weight = POSITION_WEIGHTS.get(position, 0.1)
        query_raw_score += mention_weight * position_weight * llm_weight

normalized_score = query_raw_score / max_citation_score  # This goes in Sheet 2
```

### 6. Total Citation Score (for Sheet 1) - CRITICAL
```python
# THIS IS THE KEY FORMULA - divides by max_citation_score TWICE
total_citation_score = 0.0
for query in queries_for_date:
    normalized_score = query_raw_score / max_citation_score
    total_citation_score += normalized_score / max_citation_score  # SECOND division!
```

**⚠️ IMPORTANT:** The total_citation_score in Sheet 1 divides by max_citation_score twice!

---

## Date Ordering Logic

When there are 2 dates in the export:
- **secondary_date** = OLDER date (e.g., 2026-01-27)
- **primary_date** = NEWER date (e.g., 2026-01-28)

The code swaps primary/secondary at lines 426-428 of `performance_history_service.py`.

---

## Mention Status Logic

### For Sheet 2 (Overview_Queries):
- **mention_status_lost**: Count of mentions that existed in OLDER date but NOT in NEWER date
- **mention_status_new**: Count of mentions that exist in NEWER date but NOT in OLDER date
- **mention_status_repeated**: Count of mentions that exist in BOTH dates

### For Sheet 3 (Citation_Details):
- **lost**: URL existed in older date but not in newer date (for older date citations)
- **New**: URL exists in newer date but not in older date (for newer date citations)
- **repeated**: URL exists in both dates

---

## Mention Position Logic (Sheet 3)

Compares rank/position between two dates for the SAME URL:

```python
if url_exists_in_both_dates:
    if new_rank > old_rank:
        mention_position = "Down"   # Moved down in ranking
    elif new_rank < old_rank:
        mention_position = "Up"     # Moved up in ranking
    else:
        mention_position = "No change"
else:
    mention_position = "No change"
```

---

## Verification Checklist

### Pre-Verification
- [ ] JSON file loaded and filtered by region
- [ ] Excel file loaded with all 3 sheets
- [ ] Target domain identified
- [ ] Dates identified (older = secondary, newer = primary)

### Sheet 1: Overview
For each date row:
- [ ] `tracked_queries` = count of unique queries
- [ ] `your_citation` = count of mentions (explicit + implicit)
- [ ] `total_citation` = sum of all citations across all LLMs
- [ ] `citation_score` = Σ(normalized_score / max_citation_score) **double division**

### Sheet 2: Overview_Queries
For each query row:
- [ ] `citations_total` = sum of citations for this query
- [ ] `citation_score` = normalized_score (single division)
- [ ] `position` = first mention position or null
- [ ] `mention_type` = "Explicit", "Implicit", "Explicit / Implicit", or empty
- [ ] `mention_status_lost` = count of lost mentions (for older date)
- [ ] `mention_status_new` = count of new mentions (for newer date)
- [ ] `mention_status_repeated` = count of repeated mentions

### Sheet 3: Citation_Details
For each citation row:
- [ ] `rank` = citation.position
- [ ] `brand_mentioned` = "Mentioned" or "Not Mentioned"
- [ ] `mention_type` = "explicit", "implicit", or empty
- [ ] `mention_status` = "New", "lost", or "repeated"
- [ ] `mention_position` = "Up", "Down", or "No change"
- [ ] `country` = region

---

## Expected Output Format

When running verification, expect output like:

```
================================================================================
SHEET 1: Overview (Calculated from JSON)
================================================================================
period_date   tracked_queries  your_citation  total_citation  citation_score
--------------------------------------------------------------------------------
2026-01-27                 50              4             433        0.048984
2026-01-28                 50              2             442        0.023750

================================================================================
SHEET 2: Overview_Queries (Calculated from JSON)
================================================================================
[Query rows with all fields...]

================================================================================
SHEET 3: Citation_Details (Summary from JSON)
================================================================================
Total rows: 875
Rows with brand_mentioned='Mentioned': 6
By mention_status: {'lost': 346, 'repeated': 174, 'New': 355}

================================================================================
VERIFICATION AGAINST EXCEL
================================================================================
Sheet 1 (Overview): ✅ ALL MATCH
Sheet 2 (Overview_Queries): ✅ ALL MATCH
Sheet 3 (Citation_Details): Row count ✅ MATCH
```

---

## Source Code Reference (Original Codebase - For Context Only)

> **Note:** These references are to the original Digital Force APIs codebase. They are NOT required for verification - the `verify_export.py` script is fully self-contained and implements all the logic independently.

| Function | File | Lines | Description |
|----------|------|-------|-------------|
| `get_export_data()` | `performance_history_service.py` | 403-792 | Main export data generation |
| `_get_data_by_date()` | `performance_history_service.py` | 83-245 | Process data for a single date |
| `_calculate_query_citation_score()` | `performance_history_service.py` | 247-317 | Calculate citation scores |
| `generate_excel_export()` | `performance_history_service.py` | 817-964 | Generate Excel file |
| `_get_adjusted_llm_weights()` | `project_summary.py` | 199-227 | Calculate adjusted LLM weights |
| `_calculate_max_citation_score()` | `project_summary.py` | 229-238 | Calculate max possible score |

**Key Formula (line 236):** `total_citation_score += normalized_citation_score / max_citation_score`

---

## Self-Sufficiency Checklist

This verification package is **fully self-contained**. To use on another system:

1. ✅ **`verify_export.py`** - Standalone Python script (only requires `json`, `sys` from stdlib)
2. ✅ **`CALCULATION_REFERENCE.md`** - Complete documentation with all formulas
3. ✅ **Optional:** `pandas` + `openpyxl` for Excel comparison (script works without them)

### Minimum Requirements:
- Python 3.6+
- MongoDB JSON export file
- Target domain name
- (Optional) Excel file for comparison
- (Optional) Region filter

### No External Dependencies Required:
- No access to original codebase needed
- No database connections needed
- No API access needed
- All constants and formulas are embedded in the script
