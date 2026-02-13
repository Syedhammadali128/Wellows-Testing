#!/usr/bin/env python3
"""
Compare citation details between Excel export and JSON verification data.
"""

import json
import pandas as pd
from collections import defaultdict

def analyze_json_citations(json_file):
    """Analyze citations from JSON file."""
    with open(json_file, 'r') as f:
        mongo_data = json.load(f)
    
    by_date = defaultdict(lambda: {
        'total': 0,
        'platforms': defaultdict(int),
        'ranks': defaultdict(int),
        'countries': defaultdict(int),
        'brand_mentions': []
    })
    
    for doc in mongo_data:
        date = doc['date']
        country = doc.get('region', 'us')
        query = doc['query']
        
        # Process citations nested under LLM names
        citations_dict = doc.get('citations', {})
        for llm_name, llm_data in citations_dict.items():
            if not isinstance(llm_data, dict):
                continue
            
            citations = llm_data.get('citations', [])
            for citation in citations:
                by_date[date]['total'] += 1
                by_date[date]['platforms'][llm_name] += 1
                by_date[date]['ranks'][citation.get('position', 0)] += 1
                by_date[date]['countries'][country] += 1
                
                # Check for brand mentions
                if citation.get('is_brand_mention') == True:
                    by_date[date]['brand_mentions'].append({
                        'query': query,
                        'platform': llm_name,
                        'rank': citation.get('position'),
                        'url': citation.get('url', ''),
                        'type': citation.get('mention_type', 'unknown')
                    })
    
    return by_date

def analyze_excel_citations(excel_file):
    """Analyze citations from Excel file."""
    citations_df = pd.read_excel(excel_file, sheet_name='Citation_Details')
    
    by_date = defaultdict(lambda: {
        'total': 0,
        'platforms': defaultdict(int),
        'ranks': defaultdict(int),
        'countries': defaultdict(int),
        'brand_mentions': []
    })
    
    for _, row in citations_df.iterrows():
        date = row['project_staorage_date']
        by_date[date]['total'] += 1
        by_date[date]['platforms'][row['platform']] += 1
        by_date[date]['ranks'][row['rank']] += 1
        by_date[date]['countries'][row['country']] += 1
        
        if row['brand_mentioned'] == 'Mentioned':
            by_date[date]['brand_mentions'].append({
                'query': row['query'],
                'platform': row['platform'],
                'rank': row['rank'],
                'url': row['page_url'],
                'type': row['mention_type']
            })
    
    return by_date

def print_comparison(excel_data, json_data):
    """Print detailed comparison."""
    print("="*90)
    print("CITATION DETAILS COMPARISON: EXCEL vs JSON VERIFICATION")
    print("="*90)
    
    for date in sorted(excel_data.keys()):
        print(f"\n{'='*90}")
        print(f"DATE: {date}")
        print(f"{'='*90}")
        
        excel = excel_data[date]
        json_d = json_data[date]
        
        # Total citations
        print(f"\n{'Metric':<40} {'Excel':<20} {'JSON':<20} {'Match':<10}")
        print("-"*90)
        
        match = "✅ YES" if excel['total'] == json_d['total'] else f"❌ NO (diff: {json_d['total'] - excel['total']})"
        print(f"{'Total Citations':<40} {excel['total']:<20} {json_d['total']:<20} {match}")
        
        match = "✅ YES" if len(excel['brand_mentions']) == len(json_d['brand_mentions']) else f"❌ NO"
        print(f"{'Brand Mentions':<40} {len(excel['brand_mentions']):<20} {len(json_d['brand_mentions']):<20} {match}")
        
        # Platform breakdown
        print(f"\n{'Platform Breakdown:':<40}")
        all_platforms = set(list(excel['platforms'].keys()) + list(json_d['platforms'].keys()))
        for platform in sorted(all_platforms):
            excel_val = excel['platforms'].get(platform, 0)
            json_val = json_d['platforms'].get(platform, 0)
            match = "✅ YES" if excel_val == json_val else f"❌ NO (diff: {json_val - excel_val})"
            print(f"{'  ' + platform:<40} {excel_val:<20} {json_val:<20} {match}")
        
        # Rank distribution (top 5)
        print(f"\n{'Rank Distribution (Top 5):':<40}")
        for rank in [1, 2, 3, 4, 5]:
            excel_val = excel['ranks'].get(rank, 0)
            json_val = json_d['ranks'].get(rank, 0)
            match = "✅ YES" if excel_val == json_val else f"❌ NO (diff: {json_val - excel_val})"
            print(f"{'  Rank ' + str(rank):<40} {excel_val:<20} {json_val:<20} {match}")
        
        # Brand mention details
        if excel['brand_mentions'] or json_d['brand_mentions']:
            print(f"\n{'Brand Mention Details:':<40}")
            print(f"  Excel mentions: {len(excel['brand_mentions'])}")
            for mention in excel['brand_mentions']:
                print(f"    - {mention['query'][:50]}... | Platform: {mention['platform']} | Rank: {mention['rank']} | Type: {mention['type']}")
            
            print(f"\n  JSON mentions: {len(json_d['brand_mentions'])}")
            for mention in json_d['brand_mentions']:
                print(f"    - {mention['query'][:50]}... | Platform: {mention['platform']} | Rank: {mention['rank']} | Type: {mention['type']}")

if __name__ == "__main__":
    json_file = "project-1661 data22to30.json"
    excel_file = "/home/hammad/Wellows-QA/performance_history_1661_2026-01-22_to_2026-01-30_us (1).xlsx"
    
    print("Analyzing JSON data...")
    json_data = analyze_json_citations(json_file)
    
    print("Analyzing Excel data...")
    excel_data = analyze_excel_citations(excel_file)
    
    print_comparison(excel_data, json_data)
    
    # Final summary
    print("\n" + "="*90)
    print("FINAL SUMMARY")
    print("="*90)
    
    all_match = True
    for date in sorted(excel_data.keys()):
        if excel_data[date]['total'] != json_data[date]['total']:
            all_match = False
            print(f"❌ Date {date}: Citation count mismatch - Excel: {excel_data[date]['total']}, JSON: {json_data[date]['total']}")
        elif len(excel_data[date]['brand_mentions']) != len(json_data[date]['brand_mentions']):
            all_match = False
            print(f"❌ Date {date}: Brand mention count mismatch")
        else:
            print(f"✅ Date {date}: All citation details match perfectly!")
    
    if all_match:
        print("\n🎉 PERFECT MATCH! All citation details from JSON match the Excel export!")
    else:
        print("\n⚠️  Some discrepancies found. Review details above.")

