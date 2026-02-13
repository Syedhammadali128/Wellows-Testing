#!/usr/bin/env python3
"""
Performance History Export Verification Script

This script calculates all metrics from MongoDB JSON data that should match
the Excel export from the /performance-history/export endpoint.

Usage:
    python verify_export.py <json_file> <target_domain> [excel_file]

Example:
    python verify_export.py project-1661.json bolt.new
    python verify_export.py project-1661.json bolt.new performance_history.xlsx
"""

import json
import sys
from collections import defaultdict
from typing import Dict, List, Any, Optional

# ============================================================================
# CONSTANTS (from app/services/project_summary.py)
# ============================================================================

POSITION_WEIGHTS = {i: round(1.0 - (i - 1) * 0.1, 1) for i in range(1, 11)}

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
    """Normalize domain by removing www. prefix and converting to lowercase."""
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


def calculate_query_metrics(doc: Dict[str, Any], target_domain: str) -> Dict[str, Any]:
    """Calculate all metrics for a single query document."""
    citations = doc.get("citations", {})
    available_llms = list(citations.keys())
    adjusted_weights = get_adjusted_llm_weights(available_llms)
    
    # Max citation score = llm_weight_sum × position_weight_sum(1-5)
    position_weight_sum = sum(POSITION_WEIGHTS[i] for i in range(1, 6))  # 4.0
    llm_weight_sum = sum(adjusted_weights.values())
    max_cs = llm_weight_sum * position_weight_sum
    
    total_citations = 0
    explicit_mentions = 0
    implicit_mentions = 0
    first_mention_position = None
    query_raw_score = 0.0
    citation_details = []
    
    for llm_provider, llm_data in citations.items():
        llm_citations = llm_data.get("citations", [])
        llm_weight = adjusted_weights.get(llm_provider, 0.0)
        
        for citation in llm_citations:
            total_citations += 1
            domain = normalize_domain(citation.get("domain", ""))
            implicit_brands = citation.get("implicit_mention_brands", [])
            position = citation.get("position", 0)
            
            # Determine mention type
            mention_type = None
            mention_weight = 0.0
            brand_mentioned = "Not Mentioned"
            
            if domain == target_domain:
                mention_type = "explicit"
                mention_weight = 1.0
                explicit_mentions += 1
                brand_mentioned = "Mentioned"
            elif target_domain in implicit_brands:
                mention_type = "implicit"
                mention_weight = IMPLICIT_MULTIPLIER
                implicit_mentions += 1
                brand_mentioned = "Mentioned"
            
            if first_mention_position is None and mention_type:
                first_mention_position = position
            
            pos_weight = POSITION_WEIGHTS.get(position, 0.1)
            query_raw_score += mention_weight * pos_weight * llm_weight
            
            citation_details.append({
                "date": doc.get("date"),
                "query": doc.get("query"),
                "platform": llm_provider,
                "rank": position,
                "url": citation.get("url", ""),
                "brand_mentioned": brand_mentioned,
                "mention_type": mention_type,
                "country": doc.get("region", "us"),
            })
    
    normalized_score = query_raw_score / max_cs if max_cs > 0 else 0.0
    
    # Determine mention_type string for Overview_Queries
    if explicit_mentions > 0 and implicit_mentions > 0:
        mention_type_str = "Explicit / Implicit"
    elif explicit_mentions > 0:
        mention_type_str = "Explicit"
    elif implicit_mentions > 0:
        mention_type_str = "Implicit"
    else:
        mention_type_str = None
    
    return {
        "date": doc.get("date"),
        "query": doc.get("query"),
        "topic": doc.get("topic"),
        "intent": doc.get("intent"),
        "region": doc.get("region", "us"),
        "citations_total": total_citations,
        "explicit_mentions": explicit_mentions,
        "implicit_mentions": implicit_mentions,
        "your_citations": explicit_mentions + implicit_mentions,
        "first_mention_position": first_mention_position,
        "mention_type": mention_type_str,
        "normalized_citation_score": round(normalized_score, 4),
        "max_citation_score": round(max_cs, 4),
        # This is the key formula from line 236
        "citation_score_contribution": normalized_score / max_cs if max_cs > 0 else 0.0,
        "citation_details": citation_details,
    }


def calculate_query_comparison(all_query_metrics: List[Dict]) -> Dict:
    """Calculate citation changes (lost, new, repeated) for queries across dates.

    Returns a dict with:
    - 'by_date': List of metrics for each query on each date
    - 'comparison': List of comparison metrics showing changes between dates
    """
    from collections import defaultdict

    # Group queries by (query_text, region)
    query_by_key = defaultdict(dict)  # {(query, region): {date: query_metrics}}

    for qm in all_query_metrics:
        key = (qm["query"], qm.get("region", "us"))
        date = qm["date"]
        query_by_key[key][date] = {
            "citations_total": qm["citations_total"],
            "citation_score": qm["normalized_citation_score"],
            "your_citations": qm["your_citations"],
            "has_mention": qm["your_citations"] > 0
        }

    # Results by date (individual date metrics)
    by_date_results = []

    # Comparison results (changes between dates)
    comparison_results = []

    for (query_text, region), date_data in query_by_key.items():
        dates = sorted(date_data.keys())

        # Add individual date metrics
        for date in dates:
            metrics = date_data[date]
            by_date_results.append({
                "date": date,
                "query": query_text,
                "region": region,
                "citations_total": metrics["citations_total"],
                "citation_score": metrics["citation_score"],
                "your_citations": metrics["your_citations"],
                "has_mention": metrics["has_mention"]
            })

        # Calculate comparison between dates
        for i in range(len(dates)):
            current_date = dates[i]
            current_metrics = date_data[current_date]

            if i == 0:
                # First date - no previous to compare
                prev_citations = 0
                prev_score = 0.0
                citation_change = current_metrics["citations_total"]
                score_change = current_metrics["citation_score"]

                mention_status_lost = 0
                mention_status_new = 1 if current_metrics["has_mention"] else 0
                mention_status_repeated = 0
            else:
                previous_date = dates[i - 1]
                previous_metrics = date_data[previous_date]

                prev_citations = previous_metrics["citations_total"]
                prev_score = previous_metrics["citation_score"]
                citation_change = current_metrics["citations_total"] - prev_citations
                score_change = current_metrics["citation_score"] - prev_score

                # Mention status
                if previous_metrics["has_mention"] and current_metrics["has_mention"]:
                    mention_status_lost = 0
                    mention_status_new = 0
                    mention_status_repeated = 1
                elif previous_metrics["has_mention"] and not current_metrics["has_mention"]:
                    mention_status_lost = 1
                    mention_status_new = 0
                    mention_status_repeated = 0
                elif not previous_metrics["has_mention"] and current_metrics["has_mention"]:
                    mention_status_lost = 0
                    mention_status_new = 1
                    mention_status_repeated = 0
                else:
                    mention_status_lost = 0
                    mention_status_new = 0
                    mention_status_repeated = 0

            comparison_results.append({
                "date": current_date,
                "query": query_text,
                "region": region,
                "citations_total": current_metrics["citations_total"],
                "citation_score": current_metrics["citation_score"],
                "prev_citations_total": prev_citations,
                "prev_citation_score": prev_score,
                "citation_change": citation_change,
                "score_change": score_change,
                "mention_status_lost": mention_status_lost,
                "mention_status_new": mention_status_new,
                "mention_status_repeated": mention_status_repeated,
                "has_mention": current_metrics["has_mention"]
            })

    return {
        "by_date": by_date_results,
        "comparison": comparison_results
    }


def calculate_all_metrics(mongo_data: List[Dict], target_domain: str) -> Dict[str, Any]:
    """Calculate all metrics from MongoDB data, grouped by date."""
    target_domain = normalize_domain(target_domain)

    # Process all queries
    all_query_metrics = [calculate_query_metrics(doc, target_domain) for doc in mongo_data]

    # Group by date
    by_date = defaultdict(list)
    for qm in all_query_metrics:
        by_date[qm["date"]].append(qm)

    # Calculate overview metrics per date
    overview = []
    for date in sorted(by_date.keys()):
        queries = by_date[date]
        overview.append({
            "period_date": date,
            "tracked_queries": len(queries),
            "your_citation": sum(q["your_citations"] for q in queries),
            "total_citation": sum(q["citations_total"] for q in queries),
            "citation_score": sum(q["citation_score_contribution"] for q in queries),
        })

    # Flatten citation details
    all_citation_details = []
    for qm in all_query_metrics:
        all_citation_details.extend(qm["citation_details"])

    # Calculate query comparison (mention status changes between dates)
    query_comparison = calculate_query_comparison(all_query_metrics)

    return {
        "overview": overview,
        "overview_queries": all_query_metrics,
        "citation_details": all_citation_details,
        "query_comparison": query_comparison,
    }


def print_results(results: Dict[str, Any]):
    """Print calculated results in a readable format, organized by date."""
    print("=" * 80)
    print("SHEET 1: OVERVIEW")
    print("=" * 80)
    print(f"{'Date':<12} {'Queries':>10} {'Your Cit':>10} {'Total Cit':>12} {'Cit Score':>12}")
    print("-" * 80)
    for row in results["overview"]:
        print(f"{row['period_date']:<12} {row['tracked_queries']:>10} {row['your_citation']:>10} "
              f"{row['total_citation']:>12} {row['citation_score']:>12.6f}")

    # Group queries by date
    from collections import defaultdict
    queries_by_date = defaultdict(list)
    for qm in results["overview_queries"]:
        queries_by_date[qm["date"]].append(qm)

    # Group citation details by date
    citations_by_date = defaultdict(list)
    for cd in results["citation_details"]:
        citations_by_date[cd["date"]].append(cd)

    # Print results date-wise
    for date in sorted(queries_by_date.keys()):
        print("\n" + "=" * 80)
        print(f"DATE: {date}")
        print("=" * 80)

        # Overview Queries for this date
        print("\nOVERVIEW_QUERIES:")
        print("-" * 80)
        print(f"{'Query':<55} {'Reg':>3} {'Cit':>5} {'Score':>8} {'Pos':>5} {'Type':<20}")
        print("-" * 80)

        date_queries = queries_by_date[date]
        for qm in date_queries:
            pos = qm["first_mention_position"] or "-"
            mt = qm["mention_type"] or "-"
            region = qm.get("region", "us").upper()
            query_text = qm["query"][:52] + "..." if len(qm["query"]) > 55 else qm["query"]
            print(f"{query_text:<55} {region:>3} {qm['citations_total']:>5} {qm['normalized_citation_score']:>8.4f} "
                  f"{str(pos):>5} {mt:<20}")

        print(f"\nTotal queries for {date}: {len(date_queries)}")

        # Citation Details for this date
        print(f"\nCITATION_DETAILS:")
        print("-" * 80)
        date_citations = citations_by_date[date]
        mentioned = sum(1 for c in date_citations if c["brand_mentioned"] == "Mentioned")
        print(f"Total citations: {len(date_citations)}")
        print(f"Brand mentioned: {mentioned}")
        print(f"Not mentioned: {len(date_citations) - mentioned}")

        # Show region breakdown
        from collections import defaultdict
        regions = defaultdict(int)
        for c in date_citations:
            regions[c.get("country", "us").upper()] += 1
        print(f"\nCitations by Region:")
        for region, count in sorted(regions.items()):
            print(f"  {region}: {count}")

        if mentioned > 0:
            print(f"\nBrand Mentions:")
            print(f"{'Platform':<20} {'Rank':>5} {'Type':<10} {'Reg':>3} {'URL':<45}")
            print("-" * 80)
            for c in date_citations:
                if c["brand_mentioned"] == "Mentioned":
                    url = c["url"][:42] + "..." if len(c["url"]) > 45 else c["url"]
                    region = c.get("country", "us").upper()
                    print(f"{c['platform']:<20} {c['rank']:>5} {c['mention_type']:<10} {region:>3} {url:<45}")

    # Query Metrics by Date (Individual Date Results)
    if results.get("query_comparison") and results["query_comparison"].get("by_date"):
        print("\n" + "=" * 80)
        print("QUERY METRICS BY DATE")
        print("=" * 80)

        from collections import defaultdict
        by_date_region = defaultdict(list)
        for qm in results["query_comparison"]["by_date"]:
            key = (qm["date"], qm["region"].upper())
            by_date_region[key].append(qm)

        for (date, region) in sorted(by_date_region.keys()):
            print(f"\nDate: {date} | Region: {region}")
            print("-" * 120)
            print(f"{'Query':<45} {'Citations':>10} {'Score':>10} {'Your Cit':>10} {'Mention':>8}")
            print("-" * 120)

            queries = by_date_region[(date, region)]
            for qm in queries:
                query_text = qm["query"][:42] + "..." if len(qm["query"]) > 45 else qm["query"]
                mention = "Yes" if qm["has_mention"] else "No"
                print(f"{query_text:<45} {qm['citations_total']:>10} {qm['citation_score']:>10.4f} {qm['your_citations']:>10} {mention:>8}")

            # Summary
            total_cit = sum(q["citations_total"] for q in queries)
            total_score = sum(q["citation_score"] for q in queries)
            total_your_cit = sum(q["your_citations"] for q in queries)
            mentions_count = sum(1 for q in queries if q["has_mention"])
            print(f"\nSummary - Total Citations: {total_cit}, Total Score: {total_score:.4f}, Your Citations: {total_your_cit}, Mentions: {mentions_count}")

    # Query Comparison (Changes Between Dates)
    if results.get("query_comparison") and results["query_comparison"].get("comparison"):
        print("\n" + "=" * 80)
        print("QUERY COMPARISON - CHANGES BETWEEN DATES")
        print("=" * 80)

        comparison_by_date_region = defaultdict(list)
        for comp in results["query_comparison"]["comparison"]:
            key = (comp["date"], comp["region"].upper())
            comparison_by_date_region[key].append(comp)

        for (date, region) in sorted(comparison_by_date_region.keys()):
            print(f"\nDate: {date} | Region: {region}")
            print("-" * 140)
            print(f"{'Query':<40} {'Cit':>6} {'Score':>8} {'Lost':>6} {'New':>6} {'Repeat':>7} {'Δ Cit':>7} {'Δ Score':>9}")
            print("-" * 140)

            comparisons = comparison_by_date_region[(date, region)]
            for comp in comparisons:
                query_text = comp["query"][:37] + "..." if len(comp["query"]) > 40 else comp["query"]
                print(f"{query_text:<40} {comp['citations_total']:>6} {comp['citation_score']:>8.4f} "
                      f"{comp['mention_status_lost']:>6} {comp['mention_status_new']:>6} {comp['mention_status_repeated']:>7} "
                      f"{comp['citation_change']:>7} {comp['score_change']:>9.4f}")

            # Summary
            total_lost = sum(c["mention_status_lost"] for c in comparisons)
            total_new = sum(c["mention_status_new"] for c in comparisons)
            total_repeated = sum(c["mention_status_repeated"] for c in comparisons)
            total_cit = sum(c["citations_total"] for c in comparisons)
            total_score = sum(c["citation_score"] for c in comparisons)
            print(f"\nSummary - Citations: {total_cit}, Score: {total_score:.4f}, Lost: {total_lost}, New: {total_new}, Repeated: {total_repeated}")

    print("\n" + "=" * 80)
    print("OVERALL SUMMARY")
    print("=" * 80)
    print(f"Total queries: {len(results['overview_queries'])}")
    print(f"Total citation detail rows: {len(results['citation_details'])}")
    mentioned_total = sum(1 for c in results["citation_details"] if c["brand_mentioned"] == "Mentioned")
    print(f"Citations with brand mentioned: {mentioned_total}")
    print(f"Citations without brand mention: {len(results['citation_details']) - mentioned_total}")


def save_results_to_file(results: Dict[str, Any], target_domain: str, output_file: str):
    """Save results to a markdown file."""
    from collections import defaultdict

    # Group queries by date
    queries_by_date = defaultdict(list)
    for qm in results["overview_queries"]:
        queries_by_date[qm["date"]].append(qm)

    # Group citation details by date
    citations_by_date = defaultdict(list)
    for cd in results["citation_details"]:
        citations_by_date[cd["date"]].append(cd)

    with open(output_file, 'w') as f:
        f.write(f"# Performance History Verification Report\n\n")
        f.write(f"**Target Domain:** {target_domain}\n\n")
        if results.get('filter_region'):
            f.write(f"**Region Filter:** {results.get('filter_region')}\n\n")
        f.write(f"**Generated:** {results.get('timestamp', 'N/A')}\n\n")

        # Overview Section
        f.write("## Overview Summary\n\n")
        f.write("| Date | Tracked Queries | Your Citations | Total Citations | Citation Score |\n")
        f.write("|------|-----------------|----------------|-----------------|----------------|\n")
        for row in results["overview"]:
            f.write(f"| {row['period_date']} | {row['tracked_queries']} | {row['your_citation']} | "
                   f"{row['total_citation']} | {row['citation_score']:.6f} |\n")

        # Date-wise detailed results
        for date in sorted(queries_by_date.keys()):
            f.write(f"\n---\n\n## Date: {date}\n\n")

            # Overview Queries for this date
            f.write("### Query-Level Metrics\n\n")
            f.write("| Query | Region | Citations | Score | Position | Mention Type |\n")
            f.write("|-------|--------|-----------|-------|----------|-------------|\n")

            date_queries = queries_by_date[date]
            for qm in date_queries:
                pos = qm["first_mention_position"] if qm["first_mention_position"] else "-"
                mt = qm["mention_type"] if qm["mention_type"] else "-"
                region = qm.get("region", "us").upper()
                query_text = qm["query"][:70] + "..." if len(qm["query"]) > 70 else qm["query"]
                f.write(f"| {query_text} | {region} | {qm['citations_total']} | {qm['normalized_citation_score']:.4f} | "
                       f"{pos} | {mt} |\n")

            f.write(f"\n**Total queries:** {len(date_queries)}\n\n")

            # Citation Details for this date
            f.write("### Citation Details\n\n")
            date_citations = citations_by_date[date]
            mentioned = sum(1 for c in date_citations if c["brand_mentioned"] == "Mentioned")
            f.write(f"- **Total citations:** {len(date_citations)}\n")
            f.write(f"- **Brand mentioned:** {mentioned}\n")
            f.write(f"- **Not mentioned:** {len(date_citations) - mentioned}\n\n")

            # Show region breakdown
            regions = defaultdict(int)
            for c in date_citations:
                regions[c.get("country", "us").upper()] += 1
            f.write("**Citations by Region:**\n")
            for region, count in sorted(regions.items()):
                f.write(f"- {region}: {count}\n")
            f.write("\n")

            if mentioned > 0:
                f.write("#### Brand Mentions\n\n")
                f.write("| Platform | Rank | Type | Region | URL |\n")
                f.write("|----------|------|------|--------|-----|\n")
                for c in date_citations:
                    if c["brand_mentioned"] == "Mentioned":
                        region = c.get("country", "us").upper()
                        f.write(f"| {c['platform']} | {c['rank']} | {c['mention_type']} | {region} | {c['url']} |\n")
                f.write("\n")

        # Query Metrics by Date (Individual Date Results)
        if results.get("query_comparison") and results["query_comparison"].get("by_date"):
            f.write("\n---\n\n## Query Metrics by Date\n\n")
            f.write("This section shows all citation metrics for each query on each date.\n\n")

            by_date_region = defaultdict(list)
            for qm in results["query_comparison"]["by_date"]:
                key = (qm["date"], qm["region"].upper())
                by_date_region[key].append(qm)

            for (date, region) in sorted(by_date_region.keys()):
                f.write(f"### Date: {date} | Region: {region}\n\n")
                f.write("| Query | Citations Total | Citation Score | Your Citations | Has Mention |\n")
                f.write("|-------|-----------------|----------------|----------------|-------------|\n")

                queries = by_date_region[(date, region)]
                for qm in queries:
                    query_text = qm["query"][:60] + "..." if len(qm["query"]) > 60 else qm["query"]
                    mention = "Yes" if qm["has_mention"] else "No"
                    f.write(f"| {query_text} | {qm['citations_total']} | {qm['citation_score']:.4f} | {qm['your_citations']} | {mention} |\n")

                # Summary
                total_cit = sum(q["citations_total"] for q in queries)
                total_score = sum(q["citation_score"] for q in queries)
                total_your_cit = sum(q["your_citations"] for q in queries)
                mentions_count = sum(1 for q in queries if q["has_mention"])

                f.write(f"\n**Summary for {date} - {region}:**\n")
                f.write(f"- Total Citations: {total_cit}\n")
                f.write(f"- Total Score: {total_score:.4f}\n")
                f.write(f"- Your Citations: {total_your_cit}\n")
                f.write(f"- Queries with Mentions: {mentions_count}\n\n")

        # Query Comparison (Changes Between Dates)
        if results.get("query_comparison") and results["query_comparison"].get("comparison"):
            f.write("\n---\n\n## Query Comparison - Changes Between Dates\n\n")
            f.write("This table shows how citations and mentions changed for each query across dates.\n\n")

            comparison_by_date_region = defaultdict(list)
            for comp in results["query_comparison"]["comparison"]:
                key = (comp["date"], comp["region"].upper())
                comparison_by_date_region[key].append(comp)

            for (date, region) in sorted(comparison_by_date_region.keys()):
                f.write(f"### Date: {date} | Region: {region}\n\n")
                f.write("| Query | Citations Total | Citation Score | Lost | New | Repeated | Δ Citations | Δ Score |\n")
                f.write("|-------|-----------------|----------------|------|-----|----------|-------------|----------|\n")

                comparisons = comparison_by_date_region[(date, region)]
                for comp in comparisons:
                    query_text = comp["query"][:50] + "..." if len(comp["query"]) > 50 else comp["query"]
                    f.write(f"| {query_text} | {comp['citations_total']} | {comp['citation_score']:.4f} | "
                           f"{comp['mention_status_lost']} | {comp['mention_status_new']} | {comp['mention_status_repeated']} | "
                           f"{comp['citation_change']:+d} | {comp['score_change']:+.4f} |\n")

                # Summary
                total_lost = sum(c["mention_status_lost"] for c in comparisons)
                total_new = sum(c["mention_status_new"] for c in comparisons)
                total_repeated = sum(c["mention_status_repeated"] for c in comparisons)
                total_cit = sum(c["citations_total"] for c in comparisons)
                total_score = sum(c["citation_score"] for c in comparisons)
                avg_cit_change = sum(c["citation_change"] for c in comparisons) / len(comparisons) if comparisons else 0
                avg_score_change = sum(c["score_change"] for c in comparisons) / len(comparisons) if comparisons else 0

                f.write(f"\n**Summary for {date} - {region}:**\n")
                f.write(f"- Total Citations: {total_cit}\n")
                f.write(f"- Total Score: {total_score:.4f}\n")
                f.write(f"- Mentions Lost: {total_lost}\n")
                f.write(f"- Mentions New: {total_new}\n")
                f.write(f"- Mentions Repeated: {total_repeated}\n")
                f.write(f"- Avg Citation Change: {avg_cit_change:+.2f}\n")
                f.write(f"- Avg Score Change: {avg_score_change:+.6f}\n\n")

        # Overall Summary
        f.write("\n---\n\n## Overall Summary\n\n")
        f.write(f"- **Total queries:** {len(results['overview_queries'])}\n")
        f.write(f"- **Total citations:** {len(results['citation_details'])}\n")
        mentioned_total = sum(1 for c in results["citation_details"] if c["brand_mentioned"] == "Mentioned")
        f.write(f"- **Citations with brand mentioned:** {mentioned_total}\n")
        f.write(f"- **Citations without brand mention:** {len(results['citation_details']) - mentioned_total}\n")


def main():
    if len(sys.argv) < 3:
        print("Usage: python verify_export.py <json_file> <target_domain> [region]")
        print("Example: python verify_export.py project-1660.json vpnranks.com")
        print("Example with region filter: python verify_export.py project-1660.json vpnranks.com us")
        sys.exit(1)

    json_file = sys.argv[1]
    target_domain = sys.argv[2]
    filter_region = sys.argv[3].lower() if len(sys.argv) > 3 else None

    # Load JSON data
    with open(json_file, 'r') as f:
        mongo_data = json.load(f)

    # Filter by region if specified
    if filter_region:
        original_count = len(mongo_data)
        mongo_data = [doc for doc in mongo_data if doc.get('region', 'us').lower() == filter_region]
        print(f"Loaded {len(mongo_data)} documents from {json_file} (filtered from {original_count} for region: {filter_region.upper()})")
    else:
        print(f"Loaded {len(mongo_data)} documents from {json_file}")

    print(f"Target domain: {target_domain}")
    print()

    # Calculate all metrics
    results = calculate_all_metrics(mongo_data, target_domain)

    # Add timestamp and region filter info
    from datetime import datetime
    results['timestamp'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    results['filter_region'] = filter_region.upper() if filter_region else None

    # Print results
    print_results(results)

    # Save to markdown file
    if filter_region:
        output_file = f"verification_results_{target_domain.replace('.', '_')}_{filter_region.upper()}.md"
    else:
        output_file = f"verification_results_{target_domain.replace('.', '_')}.md"
    save_results_to_file(results, target_domain, output_file)
    print(f"\n✅ Results saved to: {output_file}")


if __name__ == "__main__":
    main()

