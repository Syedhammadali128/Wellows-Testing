#!/usr/bin/env python3
"""
Performance History Export Verification Script

This script verifies Excel export data against MongoDB JSON source data.
It mirrors the exact logic used in app/services/performance_history_service.py

Usage:
    python verify_export.py <json_file> <target_domain> <excel_file> [region]
    
Example:
    python verify_export.py project-1661.json bolt.new performance_history.xlsx us
"""

import json
import sys
from collections import defaultdict
from typing import Dict, List, Any, Optional

# Try to import pandas/openpyxl for Excel comparison
try:
    import pandas as pd
    HAS_PANDAS = True
except ImportError:
    HAS_PANDAS = False

# ============================================================================
# CONSTANTS (from app/services/project_summary.py)
# ============================================================================
POSITION_WEIGHTS = {
    1: 1.0, 2: 0.9, 3: 0.8, 4: 0.7, 5: 0.6,
    6: 0.5, 7: 0.4, 8: 0.3, 9: 0.2, 10: 0.1
}

LLM_WEIGHTS = {
    "openai": 0.3,
    "google_ai_overview": 0.25,
    "perplexity": 0.2,
    "gemini": 0.15,
    "google_ai_mode": 0.10,
    "claude": 0.0,
    "grok": 0.0,
}

IMPLICIT_MULTIPLIER = 0.5

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================
def normalize_domain(domain: str) -> str:
    """Normalize domain by removing www. prefix and lowercasing."""
    if not domain:
        return ""
    domain = domain.lower().strip()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain


def get_adjusted_llm_weights(available_llms: List[str]) -> Dict[str, float]:
    """Calculate adjusted LLM weights when some LLMs are unavailable."""
    all_llms_with_weights = [llm for llm in LLM_WEIGHTS if LLM_WEIGHTS[llm] > 0]
    adjusted_weights = {llm: LLM_WEIGHTS[llm] for llm in available_llms if llm in LLM_WEIGHTS}
    
    unavailable_llms = [llm for llm in all_llms_with_weights if llm not in available_llms]
    unavailable_weight = sum(LLM_WEIGHTS[llm] for llm in unavailable_llms)
    
    if adjusted_weights and unavailable_weight > 0:
        bonus_per_llm = unavailable_weight / len(adjusted_weights)
        for llm in adjusted_weights:
            adjusted_weights[llm] += bonus_per_llm
    
    return adjusted_weights


def calculate_max_citation_score(adjusted_weights: Dict[str, float]) -> float:
    """Calculate max possible citation score."""
    llm_weight_sum = sum(adjusted_weights.values())
    position_weight_sum = sum(POSITION_WEIGHTS[i] for i in range(1, 6))  # 4.0
    return llm_weight_sum * position_weight_sum


def get_mention_info(citation: Dict, target_domain: str) -> tuple:
    """Determine mention type and weight for a citation."""
    citation_domain = normalize_domain(citation.get("domain", ""))
    
    if citation_domain == target_domain:
        return ("explicit", 1.0)
    elif target_domain in citation.get("implicit_mention_brands", []):
        return ("implicit", IMPLICIT_MULTIPLIER)
    else:
        return (None, 0.0)


# ============================================================================
# MAIN DATA PROCESSOR CLASS
# ============================================================================
class ExportVerifier:
    def __init__(self, json_file: str, target_domain: str, region: str = None):
        self.json_file = json_file
        self.target_domain = normalize_domain(target_domain)
        self.region = region
        self.data = []
        self.dates = set()
        
    def load_data(self):
        """Load JSON data and filter by region if specified."""
        with open(self.json_file, 'r') as f:
            all_data = json.load(f)
        
        # Filter by region if specified
        if self.region:
            self.data = [d for d in all_data if d.get('region') == self.region]
        else:
            self.data = all_data
        
        # Get unique dates
        self.dates = sorted(set(d.get('date') for d in self.data))
        
        print(f"Loaded {len(self.data)} documents from {self.json_file}")
        print(f"Target domain: {self.target_domain}")
        print(f"Region filter: {self.region if self.region else 'None'}")
        print(f"Dates found: {self.dates}")
        print()
    
    def _process_query_data(self, doc: Dict) -> Dict:
        """Process a single query document (mirrors _get_data_by_date logic)."""
        query = doc.get("query")
        date = doc.get("date")
        intent = doc.get("intent", "")
        topic = doc.get("topic", "")
        region = doc.get("region", "")
        citations = doc.get("citations", {})
        
        result = {
            "query": query,
            "date": date,
            "intent": intent,
            "topic": topic,
            "region": region,
            "first_mention_position": None,
            "total_explicit_mentions": 0,
            "total_implicit_mentions": 0,
            "total_citations": 0,
            "citations": {},
            "max_citation_score": 0.0,
            "normalized_citation_score": 0.0,
        }
        
        if not citations or not isinstance(citations, dict):
            return result
        
        available_llms = list(citations.keys())
        adjusted_weights = get_adjusted_llm_weights(available_llms)
        max_citation_score = calculate_max_citation_score(adjusted_weights)
        query_raw_score = 0.0

        for llm_provider in citations:
            llm_data = citations.get(llm_provider, {})
            llm_citations = llm_data.get("citations", [])
            llm_weight = adjusted_weights.get(llm_provider, 0.0)

            result["citations"][llm_provider] = {"citations": []}

            for citation in llm_citations:
                result["total_citations"] += 1
                mention_type, mention_weight = get_mention_info(citation, self.target_domain)

                if mention_type == "explicit":
                    result["total_explicit_mentions"] += 1
                elif mention_type == "implicit":
                    result["total_implicit_mentions"] += 1

                # Track first mention position
                if result["first_mention_position"] is None and mention_type:
                    result["first_mention_position"] = citation.get("position")

                # Calculate citation score contribution
                position = citation.get("position", 0)
                position_weight = POSITION_WEIGHTS.get(position, 0.1)
                query_raw_score += mention_weight * position_weight * llm_weight

                # Store citation data
                result["citations"][llm_provider]["citations"].append({
                    "url": citation.get("url"),
                    "domain": normalize_domain(citation.get("domain", "")),
                    "position": position,
                    "title": citation.get("title"),
                    "mention_type": mention_type,
                    "implicit_mention_brands": citation.get("implicit_mention_brands", []),
                })

        # Calculate normalized score
        result["max_citation_score"] = max_citation_score
        if max_citation_score > 0:
            result["normalized_citation_score"] = query_raw_score / max_citation_score

        return result

    def get_data_by_date(self, date: str) -> Dict:
        """Get aggregated data for a specific date (mirrors _get_data_by_date)."""
        date_data = [d for d in self.data if d.get('date') == date]

        result = {
            "date": date,
            "data": [],
            "total_citations": 0,
            "total_mentions": 0,
            "total_queries": 0,
            "total_citation_score": 0.0,
            "urls_llm_mentions": {},
        }

        for doc in date_data:
            query_result = self._process_query_data(doc)
            result["total_queries"] += 1
            result["total_citations"] += query_result["total_citations"]
            result["total_mentions"] += query_result["total_explicit_mentions"] + query_result["total_implicit_mentions"]

            # KEY FORMULA: Divide normalized_score by max_citation_score AGAIN (line 236)
            if query_result["max_citation_score"] > 0:
                result["total_citation_score"] += query_result["normalized_citation_score"] / query_result["max_citation_score"]

            # Build URLs to LLM mentions mapping
            for llm_provider, llm_data in query_result["citations"].items():
                for citation in llm_data["citations"]:
                    url = citation.get("url")
                    if url not in result["urls_llm_mentions"]:
                        result["urls_llm_mentions"][url] = []
                    result["urls_llm_mentions"][url].append(llm_provider)

            result["data"].append(query_result)

        return result

    # ========================================================================
    # SHEET 1: Overview
    # ========================================================================
    def generate_sheet1_overview(self) -> List[Dict]:
        """Generate Overview sheet data."""
        overview_data = []

        for date in self.dates:
            date_result = self.get_data_by_date(date)
            overview_data.append({
                "period_date": date,
                "tracked_queries": date_result["total_queries"],
                "your_citation": date_result["total_mentions"],
                "total_citation": date_result["total_citations"],
                "citation_score": date_result["total_citation_score"],
            })

        return overview_data

    # ========================================================================
    # SHEET 2: Overview_Queries
    # ========================================================================
    def generate_sheet2_queries(self) -> List[Dict]:
        """Generate Overview_Queries sheet data."""
        queries_data = []

        # If we have 2 dates, the older date is secondary, newer is primary
        # The code swaps primary/secondary at lines 426-428
        if len(self.dates) == 2:
            secondary_date = min(self.dates)  # Older date
            primary_date = max(self.dates)    # Newer date
        else:
            primary_date = self.dates[0] if self.dates else None
            secondary_date = None

        # Build data structures matching the export logic
        secondary_data_result = self.get_data_by_date(secondary_date) if secondary_date else None
        primary_data_result = self.get_data_by_date(primary_date) if primary_date else None

        # Build lookup for secondary date URLs per query+llm
        secondary_urls = {}  # {(query, llm): [urls]}
        if secondary_data_result:
            for item in secondary_data_result["data"]:
                query = item["query"]
                for llm, llm_data in item["citations"].items():
                    key = (query, llm)
                    secondary_urls[key] = [c["url"] for c in llm_data["citations"]]

        # Process each query for each date
        for date in self.dates:
            date_result = self.get_data_by_date(date)

            for item in date_result["data"]:
                # Determine mention_type
                if item["total_explicit_mentions"] > 0 and item["total_implicit_mentions"] > 0:
                    mention_type = "Explicit / Implicit"
                elif item["total_explicit_mentions"] > 0:
                    mention_type = "Explicit"
                elif item["total_implicit_mentions"] > 0:
                    mention_type = "Implicit"
                else:
                    mention_type = ""

                # Calculate mention_status counts
                mention_status_lost = 0
                mention_status_new = 0
                mention_status_repeated = 0

                query = item["query"]

                if date == secondary_date and primary_data_result:
                    # For secondary (older) date: compare with primary
                    for llm, llm_data in item["citations"].items():
                        primary_query_item = next(
                            (x for x in primary_data_result["data"] if x["query"] == query), None
                        )
                        for citation in llm_data["citations"]:
                            if citation["mention_type"]:
                                # Check if URL exists in primary date
                                primary_llm_urls = []
                                if primary_query_item and llm in primary_query_item["citations"]:
                                    primary_llm_urls = [c["url"] for c in primary_query_item["citations"][llm]["citations"]]

                                if citation["url"] in primary_llm_urls:
                                    mention_status_repeated += 1
                                else:
                                    mention_status_lost += 1

                elif date == primary_date and secondary_data_result:
                    # For primary (newer) date: compare with secondary
                    for llm, llm_data in item["citations"].items():
                        secondary_query_item = next(
                            (x for x in secondary_data_result["data"] if x["query"] == query), None
                        )
                        for citation in llm_data["citations"]:
                            if citation["mention_type"]:
                                # Check if URL exists in secondary date
                                secondary_llm_urls = []
                                if secondary_query_item and llm in secondary_query_item["citations"]:
                                    secondary_llm_urls = [c["url"] for c in secondary_query_item["citations"][llm]["citations"]]

                                if citation["url"] in secondary_llm_urls:
                                    mention_status_repeated += 1
                                else:
                                    mention_status_new += 1

                queries_data.append({
                    "period_date": date,
                    "query": query,
                    "topic": item["topic"],
                    "intent": item["intent"][0].upper() if item["intent"] else "",
                    "mention_type": mention_type,
                    "position": item["first_mention_position"],
                    "citations_total": item["total_citations"],
                    "citation_score": item["normalized_citation_score"],
                    "mention_status_lost": mention_status_lost,
                    "mention_status_new": mention_status_new,
                    "mention_status_repeated": mention_status_repeated,
                })

        return queries_data

    # ========================================================================
    # SHEET 3: Citation_Details
    # ========================================================================
    def generate_sheet3_citations(self) -> List[Dict]:
        """Generate Citation_Details sheet data."""
        citations_data = []

        # Same date logic as sheet 2
        if len(self.dates) == 2:
            secondary_date = min(self.dates)
            primary_date = max(self.dates)
        else:
            primary_date = self.dates[0] if self.dates else None
            secondary_date = None

        secondary_data_result = self.get_data_by_date(secondary_date) if secondary_date else None
        primary_data_result = self.get_data_by_date(primary_date) if primary_date else None

        # Build combined URL to LLM mentions
        urls_llm_mentions = {}
        for date in self.dates:
            date_result = self.get_data_by_date(date)
            for url, llms in date_result["urls_llm_mentions"].items():
                if url not in urls_llm_mentions:
                    urls_llm_mentions[url] = set()
                urls_llm_mentions[url].update(llms)

        # Build lookup for secondary data: {(query, llm, url): position}
        secondary_url_positions = {}
        if secondary_data_result:
            for item in secondary_data_result["data"]:
                query = item["query"]
                for llm, llm_data in item["citations"].items():
                    for citation in llm_data["citations"]:
                        key = (query, llm, citation["url"])
                        secondary_url_positions[key] = citation["position"]

        # Build lookup for primary data
        primary_url_positions = {}
        if primary_data_result:
            for item in primary_data_result["data"]:
                query = item["query"]
                for llm, llm_data in item["citations"].items():
                    for citation in llm_data["citations"]:
                        key = (query, llm, citation["url"])
                        primary_url_positions[key] = citation["position"]

        # Process secondary date first (older), then primary (newer)
        if secondary_data_result:
            for item in secondary_data_result["data"]:
                query = item["query"]
                region = item["region"]

                for llm, llm_data in item["citations"].items():
                    for citation in llm_data["citations"]:
                        url = citation["url"]
                        key = (query, llm, url)

                        # Determine mention_status
                        if key in primary_url_positions:
                            mention_status = "repeated"
                            # Determine mention_position (comparing old to new)
                            old_pos = citation["position"]
                            new_pos = primary_url_positions[key]
                            if old_pos > new_pos:
                                mention_position = "Down"
                            elif old_pos < new_pos:
                                mention_position = "Up"
                            else:
                                mention_position = "No change"
                        else:
                            mention_status = "lost"
                            mention_position = "No change"

                        all_mentions = " | ".join(sorted(urls_llm_mentions.get(url, [])))
                        brand_mentioned = "Mentioned" if citation["mention_type"] else "Not Mentioned"

                        citations_data.append({
                            "project_staorage_date": secondary_date,
                            "query": query,
                            "platform": llm,
                            "rank": citation["position"],
                            "mention_position": mention_position,
                            "mention_status": mention_status,
                            "page_url": url,
                            "page_title_or_snippet": citation.get("title", ""),
                            "all_mentions": all_mentions,
                            "brand_mentioned": brand_mentioned,
                            "sentiment": "-",
                            "mention_type": citation["mention_type"] or "",
                            "country": region,
                        })

        # Process primary date (newer)
        if primary_data_result:
            for item in primary_data_result["data"]:
                query = item["query"]
                region = item["region"]

                for llm, llm_data in item["citations"].items():
                    for citation in llm_data["citations"]:
                        url = citation["url"]
                        key = (query, llm, url)

                        # Determine mention_status
                        if key in secondary_url_positions:
                            mention_status = "repeated"
                            new_pos = citation["position"]
                            old_pos = secondary_url_positions[key]
                            if new_pos > old_pos:
                                mention_position = "Down"
                            elif new_pos < old_pos:
                                mention_position = "Up"
                            else:
                                mention_position = "No change"
                        else:
                            mention_status = "New"
                            mention_position = "No change"

                        all_mentions = " | ".join(sorted(urls_llm_mentions.get(url, [])))
                        brand_mentioned = "Mentioned" if citation["mention_type"] else "Not Mentioned"

                        citations_data.append({
                            "project_staorage_date": primary_date,
                            "query": query,
                            "platform": llm,
                            "rank": citation["position"],
                            "mention_position": mention_position,
                            "mention_status": mention_status,
                            "page_url": url,
                            "page_title_or_snippet": citation.get("title", ""),
                            "all_mentions": all_mentions,
                            "brand_mentioned": brand_mentioned,
                            "sentiment": "-",
                            "mention_type": citation["mention_type"] or "",
                            "country": region,
                        })

        return citations_data


# ============================================================================
# VERIFICATION & OUTPUT FUNCTIONS
# ============================================================================
def print_sheet1(data: List[Dict]):
    """Print Sheet 1 (Overview) in Excel format."""
    print("=" * 100)
    print("SHEET 1: Overview (Calculated from JSON)")
    print("=" * 100)
    print(f"{'period_date':<12} {'tracked_queries':>16} {'your_citation':>14} {'total_citation':>15} {'citation_score':>15}")
    print("-" * 100)
    for row in data:
        print(f"{row['period_date']:<12} {row['tracked_queries']:>16} {row['your_citation']:>14} {row['total_citation']:>15} {row['citation_score']:>15.6f}")
    print()


def print_sheet2(data: List[Dict], limit: int = None):
    """Print Sheet 2 (Overview_Queries) in Excel format."""
    print("=" * 100)
    print("SHEET 2: Overview_Queries (Calculated from JSON)")
    print("=" * 100)
    print(f"{'period_date':<12} {'citations_total':>14} {'citation_score':>14} {'pos':>4} {'mention_type':<20} {'lost':>5} {'new':>5} {'repeat':>6}  query")
    print("-" * 100)

    display_data = data[:limit] if limit else data
    for row in display_data:
        pos = str(int(row['position'])) if row['position'] else "-"
        mt = row['mention_type'] if row['mention_type'] else "-"
        print(f"{row['period_date']:<12} {row['citations_total']:>14} {row['citation_score']:>14.4f} {pos:>4} {mt:<20} {row['mention_status_lost']:>5} {row['mention_status_new']:>5} {row['mention_status_repeated']:>6}  {row['query'][:60]}")

    if limit and len(data) > limit:
        print(f"... and {len(data) - limit} more rows")
    print()


def print_sheet3_summary(data: List[Dict]):
    """Print Sheet 3 (Citation_Details) summary."""
    print("=" * 100)
    print("SHEET 3: Citation_Details (Summary from JSON)")
    print("=" * 100)
    print(f"Total rows: {len(data)}")

    mentioned = [r for r in data if r['brand_mentioned'] == 'Mentioned']
    print(f"Rows with brand_mentioned='Mentioned': {len(mentioned)}")

    by_status = {}
    for r in data:
        status = r['mention_status']
        by_status[status] = by_status.get(status, 0) + 1
    print(f"By mention_status: {by_status}")

    by_position = {}
    for r in data:
        pos = r['mention_position']
        by_position[pos] = by_position.get(pos, 0) + 1
    print(f"By mention_position: {by_position}")
    print()

    # Print mentioned rows
    if mentioned:
        print("Rows where brand is mentioned:")
        print(f"{'date':<12} {'platform':<20} {'rank':>5} {'mention_pos':<12} {'mention_status':<10} {'mention_type':<10}")
        print("-" * 80)
        for r in mentioned:
            print(f"{r['project_staorage_date']:<12} {r['platform']:<20} {r['rank']:>5} {r['mention_position']:<12} {r['mention_status']:<10} {r['mention_type']:<10}")
    print()


def verify_against_excel(verifier: 'ExportVerifier', excel_file: str):
    """Compare calculated data against Excel file."""
    if not HAS_PANDAS:
        print("ERROR: pandas not available. Cannot compare with Excel.")
        return

    print("=" * 100)
    print("VERIFICATION AGAINST EXCEL")
    print("=" * 100)

    # Sheet 1 verification
    print("\n--- SHEET 1: Overview ---")
    overview_df = pd.read_excel(excel_file, sheet_name='Overview')
    calculated_overview = verifier.generate_sheet1_overview()

    sheet1_mismatches = []
    for calc_row in calculated_overview:
        date = calc_row['period_date']
        excel_row = overview_df[overview_df['period_date'] == date].iloc[0] if date in overview_df['period_date'].values else None

        if excel_row is not None:
            for field in ['tracked_queries', 'your_citation', 'total_citation', 'citation_score']:
                calc_val = calc_row[field]
                excel_val = excel_row[field]

                if field == 'citation_score':
                    match = abs(calc_val - excel_val) < 0.0001
                else:
                    match = calc_val == excel_val

                status = "✅" if match else "❌"
                print(f"  {date} | {field}: Calc={calc_val}, Excel={excel_val} {status}")

                if not match:
                    sheet1_mismatches.append((date, field, calc_val, excel_val))

    # Sheet 2 verification
    print("\n--- SHEET 2: Overview_Queries ---")
    queries_df = pd.read_excel(excel_file, sheet_name='Overview_Queries')
    calculated_queries = verifier.generate_sheet2_queries()

    sheet2_mismatches = []
    for calc_row in calculated_queries:
        date = calc_row['period_date']
        query = calc_row['query']

        excel_match = queries_df[(queries_df['period_date'] == date) & (queries_df['query'] == query)]
        if len(excel_match) == 0:
            sheet2_mismatches.append((date, query, "Row not found in Excel"))
            continue

        excel_row = excel_match.iloc[0]

        # Check numeric fields
        for field in ['citations_total', 'citation_score', 'mention_status_lost', 'mention_status_new', 'mention_status_repeated']:
            calc_val = calc_row[field]
            excel_val = excel_row[field]

            if field == 'citation_score':
                match = abs(calc_val - excel_val) < 0.0001
            else:
                match = int(calc_val) == int(excel_val)

            if not match:
                sheet2_mismatches.append((date, query[:40], field, calc_val, excel_val))

        # Check position
        calc_pos = calc_row['position']
        excel_pos = excel_row['position']
        if pd.isna(excel_pos):
            excel_pos = None

        if calc_pos != excel_pos:
            sheet2_mismatches.append((date, query[:40], 'position', calc_pos, excel_pos))

    print(f"  Total rows checked: {len(calculated_queries)}")
    print(f"  Mismatches: {len(sheet2_mismatches)}")
    if sheet2_mismatches:
        for m in sheet2_mismatches[:10]:
            print(f"    {m}")

    # Sheet 3 verification
    print("\n--- SHEET 3: Citation_Details ---")
    details_df = pd.read_excel(excel_file, sheet_name='Citation_Details')
    calculated_citations = verifier.generate_sheet3_citations()

    print(f"  Calculated rows: {len(calculated_citations)}")
    print(f"  Excel rows: {len(details_df)}")

    # Count brand mentions
    calc_mentioned = len([r for r in calculated_citations if r['brand_mentioned'] == 'Mentioned'])
    excel_mentioned = len(details_df[details_df['brand_mentioned'] == 'Mentioned'])
    match = calc_mentioned == excel_mentioned
    print(f"  Brand mentioned count: Calc={calc_mentioned}, Excel={excel_mentioned} {'✅' if match else '❌'}")

    # Summary
    print("\n" + "=" * 100)
    print("SUMMARY")
    print("=" * 100)
    print(f"Sheet 1 (Overview): {'✅ ALL MATCH' if not sheet1_mismatches else f'❌ {len(sheet1_mismatches)} MISMATCHES'}")
    print(f"Sheet 2 (Overview_Queries): {'✅ ALL MATCH' if not sheet2_mismatches else f'❌ {len(sheet2_mismatches)} MISMATCHES'}")
    print(f"Sheet 3 (Citation_Details): Row count {'✅ MATCH' if len(calculated_citations) == len(details_df) else '❌ MISMATCH'}")


# ============================================================================
# MAIN
# ============================================================================
def main():
    if len(sys.argv) < 3:
        print("Usage: python verify_export.py <json_file> <target_domain> [excel_file] [region]")
        print("Example: python verify_export.py project-1661.json bolt.new performance_history.xlsx us")
        sys.exit(1)

    json_file = sys.argv[1]
    target_domain = sys.argv[2]
    excel_file = sys.argv[3] if len(sys.argv) > 3 else None
    region = sys.argv[4] if len(sys.argv) > 4 else None

    # Create verifier and load data
    verifier = ExportVerifier(json_file, target_domain, region)
    verifier.load_data()

    # Generate and print all sheets
    sheet1_data = verifier.generate_sheet1_overview()
    print_sheet1(sheet1_data)

    sheet2_data = verifier.generate_sheet2_queries()
    print_sheet2(sheet2_data, limit=20)

    sheet3_data = verifier.generate_sheet3_citations()
    print_sheet3_summary(sheet3_data)

    # Verify against Excel if provided
    if excel_file:
        verify_against_excel(verifier, excel_file)


if __name__ == "__main__":
    main()
