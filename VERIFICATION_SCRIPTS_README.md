# Verification Scripts Documentation

This directory contains comprehensive verification scripts for the Performance History Export system.

## Scripts Overview

### 1. `comprehensive_verification.py`
**Purpose:** Main verification script that checks all three Excel sheets against JSON source data

**Usage:**
```bash
python3 comprehensive_verification.py <json_file> <excel_file> <target_domain>
```

**Example:**
```bash
python3 comprehensive_verification.py "project-1661 data22to30.json" "performance_history_1661_2026-01-22_to_2026-01-30_us (1).xlsx" bolt.new
```

**What it verifies:**
- **Overview Sheet:** tracked_queries, your_citation, total_citation, citation_score
- **Overview_Queries Sheet:** citations_total, citation_score, topic, intent, mention_type, position
- **Citation_Details Sheet:** total_citations_count, brand_mentions_count

**Output:** Console report with matches/mismatches and sample results

---

### 2. `detailed_verification.py`
**Purpose:** Extended verification that includes comparison metrics (lost/new/repeated)

**Usage:**
```bash
python3 detailed_verification.py <json_file> <excel_file> <target_domain>
```

**Example:**
```bash
python3 detailed_verification.py "project-1661 data22to30.json" "performance_history_1661_2026-01-22_to_2026-01-30_us (1).xlsx" bolt.new
```

**What it verifies:**
- All fields from `comprehensive_verification.py`
- **Comparison Fields:** mention_status_lost, mention_status_new, mention_status_repeated
- Validates old vs new date comparison logic

**Output:** Console report focused on comparison metrics

---

### 3. `verify_export.py`
**Purpose:** Original verification script with markdown report generation

**Usage:**
```bash
python verify_export.py <json_file> <target_domain> [region]
```

**Example:**
```bash
python verify_export.py "project-1661 data22to30.json" bolt.new
python verify_export.py "project-1661 data22to30.json" bolt.new us
```

**What it does:**
- Calculates all metrics from JSON
- Generates markdown report with query-level details
- Shows date-wise metrics and query comparison

**Output:** 
- Console output with summary
- Markdown file: `verification_results_{domain}.md`

---

## Verification Reports

### `COMPREHENSIVE_VERIFICATION_REPORT.md`
Complete verification report showing:
- Executive summary (99.5% match)
- Sheet-by-sheet verification results
- Detailed field comparisons
- Calculation formulas verified
- Minor differences explained

### `CITATION_VERIFICATION_SUMMARY.md`
Earlier verification report focusing on:
- Citation counts
- Brand mentions
- Mention fields (mention_position, mention_type, brand_mentioned)
- Sentiment field analysis

---

## Key Findings

### ✅ Perfect Matches (99.5%)
- All count fields (tracked_queries, your_citation, total_citation)
- All comparison fields (mention_status_lost, mention_status_new, mention_status_repeated)
- All metadata fields (topic, intent, mention_type, position)
- All citation details (platform, rank, brand_mentioned)

### ⚠️ Minor Differences (0.5%)
- 3 citation_score fields with tiny floating-point rounding (0.000016 to 0.000038)
- Cause: Excel rounds to 5 decimal places, Python uses full precision
- Impact: Negligible (<0.1% difference)

---

## Calculation Reference

All verifications follow formulas from `CALCULATION_REFERENCE.md`:

- **Position Weights:** 1.0 → 0.1 for ranks 1-10
- **LLM Weights:** openai (0.3), google_ai_overview (0.25), etc.
- **Adjusted Weights:** Redistribution when LLMs unavailable
- **Max Citation Score:** llm_weight_sum × 4.0
- **Query Score:** query_raw_score / max_citation_score
- **Total Score:** Σ (normalized_score / max_citation_score)
- **Mention Detection:** explicit (1.0), implicit (0.5)
- **Domain Normalization:** lowercase, strip www.

---

## Running Full Verification

To run complete verification on your data:

```bash
# Step 1: Run comprehensive verification
python3 comprehensive_verification.py "your_data.json" "your_export.xlsx" your.domain

# Step 2: Run detailed verification with comparison metrics
python3 detailed_verification.py "your_data.json" "your_export.xlsx" your.domain

# Step 3: Generate markdown report
python verify_export.py "your_data.json" your.domain
```

---

## Dependencies

```bash
pip install pandas openpyxl
```

---

**Last Updated:** 2026-02-03  
**Verification Status:** ✅ PASSED (99.5% accuracy)
