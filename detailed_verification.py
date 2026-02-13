#!/usr/bin/env python3
"""
Detailed verification with comparison metrics (lost/new/repeated)
and comprehensive reporting
"""

import json
import pandas as pd
from collections import defaultdict
from comprehensive_verification import (
    load_and_calculate_from_json,
    calculate_overview_metrics,
    POSITION_WEIGHTS,
    LLM_WEIGHTS,
    normalize_domain
)


def calculate_comparison_metrics_detailed(json_data: dict) -> dict:
    """
    Calculate lost/new/repeated metrics by comparing dates
    Assumes we have exactly 2 dates (old and new)
    """
    # Get sorted dates
    dates = sorted(set((date, region) for date, region in json_data.keys()))
    
    if len(dates) != 2:
        print(f"Warning: Expected 2 dates, found {len(dates)}")
        return {}
    
    old_date, old_region = dates[0]
    new_date, new_region = dates[1]
    
    old_queries = json_data[(old_date, old_region)]
    new_queries = json_data[(new_date, new_region)]
    
    # Create lookup by query text for old date
    old_mentions = {}
    for q in old_queries:
        old_mentions[q['query']] = {
            'has_mention': q['your_citation'] > 0,
            'position': q['position'],
            'citations_total': q['citations_total'],
            'citation_score': q['citation_score'],
        }
    
    # Calculate comparison for ALL queries (both old and new dates)
    # We need to handle queries that appear in both dates
    all_query_texts = set()
    for q in old_queries:
        all_query_texts.add(q['query'])
    for q in new_queries:
        all_query_texts.add(q['query'])

    comparison = {}

    # For each unique query, calculate comparison for BOTH dates
    for query_text in all_query_texts:
        # Find query in old date
        old_q = next((q for q in old_queries if q['query'] == query_text), None)
        # Find query in new date
        new_q = next((q for q in new_queries if q['query'] == query_text), None)

        # Determine mention status in each date
        was_mentioned_in_old = old_q and old_q['your_citation'] > 0
        is_mentioned_in_new = new_q and new_q['your_citation'] > 0

        # For OLD date row: all should be 0 (no comparison yet)
        if old_q:
            comparison[(query_text, old_date)] = {
                'mention_status_lost': 0,
                'mention_status_new': 0,
                'mention_status_repeated': 0,
            }

        # For NEW date row: calculate based on old vs new
        if new_q:
            lost = 1 if was_mentioned_in_old and not is_mentioned_in_new else 0
            new = 1 if not was_mentioned_in_old and is_mentioned_in_new else 0
            repeated = 1 if was_mentioned_in_old and is_mentioned_in_new else 0

            comparison[(query_text, new_date)] = {
                'mention_status_lost': lost,
                'mention_status_new': new,
                'mention_status_repeated': repeated,
            }

    return comparison


def verify_with_comparison(json_file: str, excel_file: str, target_domain: str):
    """Comprehensive verification including comparison metrics"""
    
    print("="*100)
    print("DETAILED VERIFICATION WITH COMPARISON METRICS")
    print("="*100)
    
    # Load and calculate
    print(f"\nLoading JSON: {json_file}")
    json_data = load_and_calculate_from_json(json_file, target_domain)
    
    print(f"\nFound {len(json_data)} date/region combinations:")
    for (date, region), queries in sorted(json_data.items()):
        print(f"  - {date} / {region}: {len(queries)} queries")
    
    # Calculate comparison metrics
    print("\nCalculating comparison metrics (lost/new/repeated)...")
    comparison = calculate_comparison_metrics_detailed(json_data)
    
    # Load Excel
    print(f"\nLoading Excel: {excel_file}")
    df_queries = pd.read_excel(excel_file, sheet_name='Overview_Queries')
    
    # Verify comparison fields
    print("\n" + "="*100)
    print("VERIFYING COMPARISON FIELDS (mention_status_lost/new/repeated)")
    print("="*100)
    
    comparison_results = []
    
    for _, row in df_queries.iterrows():
        query_text = row['query']
        date = row['period_date']

        # Use (query_text, date) as key
        key = (query_text, date)

        if key in comparison:
            calc = comparison[key]

            for field in ['mention_status_lost', 'mention_status_new', 'mention_status_repeated']:
                excel_val = row[field]
                calc_val = calc[field]
                match = excel_val == calc_val

                comparison_results.append({
                    'date': date,
                    'query': query_text[:50] + '...',
                    'field': field,
                    'excel': excel_val,
                    'calculated': calc_val,
                    'match': match,
                })
    
    # Print results
    matches = sum(1 for r in comparison_results if r['match'])
    mismatches = sum(1 for r in comparison_results if not r['match'])
    
    print(f"\nTotal comparison checks: {len(comparison_results)}")
    print(f"✅ Matches: {matches} ({100*matches/len(comparison_results):.1f}%)")
    print(f"❌ Mismatches: {mismatches}")
    
    if mismatches > 0:
        print("\n" + "="*100)
        print("MISMATCHES IN COMPARISON FIELDS:")
        print("="*100)
        
        for r in comparison_results:
            if not r['match']:
                print(f"\n❌ Date: {r['date']} | Field: {r['field']}")
                print(f"   Query: {r['query']}")
                print(f"   Excel: {r['excel']} | Calculated: {r['calculated']}")
    else:
        print("\n🎉 All comparison fields match perfectly!")
    
    return comparison_results


def main():
    import sys
    
    if len(sys.argv) < 4:
        print("Usage: python detailed_verification.py <json_file> <excel_file> <target_domain>")
        sys.exit(1)
    
    json_file = sys.argv[1]
    excel_file = sys.argv[2]
    target_domain = sys.argv[3]
    
    verify_with_comparison(json_file, excel_file, target_domain)


if __name__ == '__main__':
    main()

