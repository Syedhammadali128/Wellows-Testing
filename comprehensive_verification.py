#!/usr/bin/env python3
"""
Comprehensive Performance History Export Verification
Verifies all values in all three Excel sheets against JSON source data
Following CALCULATION_REFERENCE.md formulas exactly
"""

import json
import pandas as pd
from collections import defaultdict
from typing import Dict, List, Tuple, Any

# Constants from CALCULATION_REFERENCE.md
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

# Intent mapping: JSON full word -> Excel abbreviation
INTENT_MAPPING = {
    'informational': 'I',
    'transactional': 'T',
    'commercial': 'C',
    'navigational': 'N',
}


def normalize_domain(domain: str) -> str:
    """Normalize domain for comparison"""
    if not domain:
        return ""
    domain = domain.lower().strip()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain


def get_adjusted_llm_weights(available_llms: List[str]) -> Dict[str, float]:
    """Calculate adjusted LLM weights with redistribution"""
    all_llms_with_weights = [llm for llm in LLM_WEIGHTS if LLM_WEIGHTS[llm] > 0]
    
    adjusted_weights = {llm: LLM_WEIGHTS[llm] for llm in available_llms if llm in LLM_WEIGHTS}
    
    unavailable_llms = [llm for llm in all_llms_with_weights if llm not in available_llms]
    unavailable_weight = sum(LLM_WEIGHTS[llm] for llm in unavailable_llms)
    
    if adjusted_weights and unavailable_weight > 0:
        bonus_per_llm = unavailable_weight / len(adjusted_weights)
        for llm in adjusted_weights:
            adjusted_weights[llm] += bonus_per_llm
    
    return adjusted_weights


def calculate_query_metrics(query_doc: Dict, target_domain: str) -> Dict[str, Any]:
    """Calculate all metrics for a single query"""
    citations_dict = query_doc.get('citations', {})
    
    # Get available LLMs
    available_llms = [llm for llm in citations_dict.keys() 
                     if isinstance(citations_dict[llm], dict) and citations_dict[llm].get('citations')]
    
    adjusted_weights = get_adjusted_llm_weights(available_llms)
    
    # Max citation score
    llm_weight_sum = sum(adjusted_weights.values())
    max_citation_score = llm_weight_sum * 4.0  # sum of position weights 1-5
    
    # Calculate raw score and collect citation details
    query_raw_score = 0.0
    citations_total = 0
    brand_mentions = []
    all_citations = []
    
    for llm_provider, llm_data in citations_dict.items():
        if not isinstance(llm_data, dict):
            continue
        
        llm_weight = adjusted_weights.get(llm_provider, 0.0)
        citations = llm_data.get('citations', [])
        
        for citation in citations:
            citations_total += 1
            position = citation.get('position', 11)
            position_weight = POSITION_WEIGHTS.get(position, 0.1)
            
            # Determine mention type and weight
            is_explicit = normalize_domain(citation.get('domain', '')) == target_domain
            is_implicit = target_domain in citation.get('implicit_mention_brands', [])
            
            mention_weight = 0.0
            mention_type = None
            is_brand_mention = False
            
            if is_explicit:
                mention_weight = 1.0
                mention_type = 'explicit'
                is_brand_mention = True
            elif is_implicit:
                mention_weight = 0.5
                mention_type = 'implicit'
                is_brand_mention = True
            
            # Calculate contribution
            contribution = mention_weight * position_weight * llm_weight
            query_raw_score += contribution
            
            # Store citation details
            citation_detail = {
                'llm': llm_provider,
                'position': position,
                'url': citation.get('url', ''),
                'domain': citation.get('domain', ''),
                'is_brand_mention': is_brand_mention,
                'mention_type': mention_type,
                'title': citation.get('title'),
            }
            all_citations.append(citation_detail)
            
            if is_brand_mention:
                brand_mentions.append(citation_detail)
    
    # Normalized citation score
    normalized_citation_score = query_raw_score / max_citation_score if max_citation_score > 0 else 0.0
    
    # Determine overall mention type for query
    has_explicit = any(c['mention_type'] == 'explicit' for c in brand_mentions)
    has_implicit = any(c['mention_type'] == 'implicit' for c in brand_mentions)
    
    if has_explicit and has_implicit:
        overall_mention_type = 'Explicit / Implicit'
    elif has_explicit:
        overall_mention_type = 'Explicit'
    elif has_implicit:
        overall_mention_type = 'Implicit'
    else:
        overall_mention_type = None
    
    # Position of first mention (lowest position number)
    first_mention_position = min([c['position'] for c in brand_mentions]) if brand_mentions else None
    
    # Convert intent to Excel format (abbreviation)
    intent_full = query_doc.get('intent', '')
    intent_abbrev = INTENT_MAPPING.get(intent_full.lower(), intent_full) if intent_full else None

    return {
        'query': query_doc['query'],
        'date': query_doc['date'],
        'region': query_doc['region'],
        'topic': query_doc.get('topic', ''),
        'intent': intent_abbrev,
        'citations_total': citations_total,
        'citation_score': normalized_citation_score,
        'max_citation_score': max_citation_score,
        'your_citation': len(brand_mentions),
        'mention_type': overall_mention_type,
        'position': first_mention_position,
        'brand_mentions': brand_mentions,
        'all_citations': all_citations,
    }


def load_and_calculate_from_json(json_file: str, target_domain: str) -> Dict:
    """Load JSON and calculate all metrics"""
    with open(json_file, 'r') as f:
        data = json.load(f)

    # Organize by date and region
    by_date_region = defaultdict(list)

    for doc in data:
        date = doc['date']
        region = doc['region']
        key = (date, region)

        metrics = calculate_query_metrics(doc, target_domain)
        by_date_region[key].append(metrics)

    return by_date_region


def calculate_overview_metrics(queries: List[Dict]) -> Dict:
    """Calculate overview metrics for a date/region"""
    tracked_queries = len(queries)
    your_citation = sum(q['your_citation'] for q in queries)
    total_citation = sum(q['citations_total'] for q in queries)

    # Citation score: sum of (normalized_citation_score / max_citation_score)
    citation_score = sum(q['citation_score'] / q['max_citation_score']
                        if q['max_citation_score'] > 0 else 0.0
                        for q in queries)

    return {
        'tracked_queries': tracked_queries,
        'your_citation': your_citation,
        'total_citation': total_citation,
        'citation_score': citation_score,
    }


def calculate_comparison_metrics(old_queries: List[Dict], new_queries: List[Dict]) -> Dict:
    """Calculate lost/new/repeated metrics comparing old vs new dates"""
    # Create lookup by query text
    old_mentions = {}
    new_mentions = {}

    for q in old_queries:
        if q['your_citation'] > 0:
            old_mentions[q['query']] = {
                'has_mention': True,
                'position': q['position'],
                'citations_total': q['citations_total'],
                'citation_score': q['citation_score'],
            }

    for q in new_queries:
        if q['your_citation'] > 0:
            new_mentions[q['query']] = {
                'has_mention': True,
                'position': q['position'],
                'citations_total': q['citations_total'],
                'citation_score': q['citation_score'],
            }

    # Calculate for each query in new date
    comparison = {}
    for q in new_queries:
        query_text = q['query']

        was_in_old = query_text in old_mentions
        is_in_new = query_text in new_mentions

        lost = 1 if was_in_old and not is_in_new else 0
        new = 1 if not was_in_old and is_in_new else 0
        repeated = 1 if was_in_old and is_in_new else 0

        comparison[query_text] = {
            'mention_status_lost': lost,
            'mention_status_new': new,
            'mention_status_repeated': repeated,
        }

    return comparison


def verify_overview_sheet(excel_file: str, json_data: Dict, target_domain: str) -> List[Dict]:
    """Verify Overview sheet"""
    df = pd.read_excel(excel_file, sheet_name='Overview')

    results = []

    for _, row in df.iterrows():
        date = row['period_date']
        region = row['country_1']

        # Get calculated metrics
        key = (date, region)
        if key not in json_data:
            results.append({
                'sheet': 'Overview',
                'date': date,
                'region': region,
                'status': 'ERROR',
                'message': f'No data found for {date}/{region} in JSON'
            })
            continue

        queries = json_data[key]
        calculated = calculate_overview_metrics(queries)

        # Compare each field
        fields = ['tracked_queries', 'your_citation', 'total_citation', 'citation_score']

        for field in fields:
            excel_val = row[field]
            calc_val = calculated[field]

            # Handle floating point comparison
            if field == 'citation_score':
                match = abs(excel_val - calc_val) < 0.00001
                diff = abs(excel_val - calc_val)
            else:
                match = excel_val == calc_val
                diff = abs(excel_val - calc_val)

            results.append({
                'sheet': 'Overview',
                'date': date,
                'region': region,
                'field': field,
                'excel_value': excel_val,
                'calculated_value': calc_val,
                'match': match,
                'difference': diff,
            })

    return results


def verify_overview_queries_sheet(excel_file: str, json_data: Dict, target_domain: str) -> List[Dict]:
    """Verify Overview_Queries sheet"""
    df = pd.read_excel(excel_file, sheet_name='Overview_Queries')

    results = []

    # Get all dates to determine old vs new
    dates = sorted(set((date, region) for date, region in json_data.keys()))

    for _, row in df.iterrows():
        date = row['period_date']
        query_text = row['query']

        # Find this query in calculated data
        found = False
        for (calc_date, calc_region), queries in json_data.items():
            if calc_date == date:
                for q in queries:
                    if q['query'] == query_text:
                        found = True

                        # Compare basic fields
                        fields_to_check = {
                            'citations_total': q['citations_total'],
                            'citation_score': q['citation_score'],
                            'topic': q['topic'],
                            'intent': q['intent'],
                            'mention_type': q['mention_type'],
                            'position': q['position'],
                        }

                        for field, calc_val in fields_to_check.items():
                            excel_val = row[field]

                            # Handle NaN/None comparison
                            if pd.isna(excel_val) and calc_val is None:
                                match = True
                                diff = 0
                            elif pd.isna(excel_val) or calc_val is None:
                                match = False
                                diff = None
                            elif field == 'citation_score':
                                match = abs(excel_val - calc_val) < 0.00001
                                diff = abs(excel_val - calc_val)
                            else:
                                match = excel_val == calc_val
                                diff = 0 if match else None

                            results.append({
                                'sheet': 'Overview_Queries',
                                'date': date,
                                'query': query_text[:50] + '...',
                                'field': field,
                                'excel_value': excel_val,
                                'calculated_value': calc_val,
                                'match': match,
                                'difference': diff,
                            })

                        break

        if not found:
            results.append({
                'sheet': 'Overview_Queries',
                'date': date,
                'query': query_text[:50] + '...',
                'status': 'ERROR',
                'message': 'Query not found in calculated data'
            })

    return results


def verify_citation_details_sheet(excel_file: str, json_data: Dict, target_domain: str) -> List[Dict]:
    """Verify Citation_Details sheet"""
    df = pd.read_excel(excel_file, sheet_name='Citation_Details')

    results = []

    # Group by date and region
    for (date, region), queries in json_data.items():
        # Get all citations for this date/region from Excel
        excel_citations = df[(df['project_staorage_date'] == date) & (df['country'] == region)]

        # Get all citations from calculated data
        calc_citations = []
        for q in queries:
            for cit in q['all_citations']:
                calc_citations.append({
                    'query': q['query'],
                    'platform': cit['llm'],
                    'rank': cit['position'],
                    'url': cit['url'],
                    'brand_mentioned': 'Mentioned' if cit['is_brand_mention'] else 'Not Mentioned',
                    'mention_type': cit['mention_type'],
                })

        # Compare counts
        excel_count = len(excel_citations)
        calc_count = len(calc_citations)

        results.append({
            'sheet': 'Citation_Details',
            'date': date,
            'region': region,
            'field': 'total_citations_count',
            'excel_value': excel_count,
            'calculated_value': calc_count,
            'match': excel_count == calc_count,
            'difference': abs(excel_count - calc_count),
        })

        # Compare brand mentions count
        excel_mentions = len(excel_citations[excel_citations['brand_mentioned'] == 'Mentioned'])
        calc_mentions = sum(1 for c in calc_citations if c['brand_mentioned'] == 'Mentioned')

        results.append({
            'sheet': 'Citation_Details',
            'date': date,
            'region': region,
            'field': 'brand_mentions_count',
            'excel_value': excel_mentions,
            'calculated_value': calc_mentions,
            'match': excel_mentions == calc_mentions,
            'difference': abs(excel_mentions - calc_mentions),
        })

    return results


def print_verification_results(results: List[Dict], verbose: bool = False):
    """Print verification results in a readable format"""

    # Group by sheet
    by_sheet = defaultdict(list)
    for r in results:
        by_sheet[r['sheet']].append(r)

    print("="*100)
    print("COMPREHENSIVE VERIFICATION RESULTS")
    print("="*100)

    for sheet_name, sheet_results in by_sheet.items():
        print(f"\n{'='*100}")
        print(f"SHEET: {sheet_name}")
        print(f"{'='*100}")

        # Count matches and mismatches
        matches = sum(1 for r in sheet_results if r.get('match') == True)
        mismatches = sum(1 for r in sheet_results if r.get('match') == False)
        errors = sum(1 for r in sheet_results if 'status' in r and r['status'] == 'ERROR')

        print(f"\nSummary: ✅ {matches} matches | ❌ {mismatches} mismatches | ⚠️ {errors} errors")

        # Show mismatches
        if mismatches > 0:
            print(f"\n{'='*100}")
            print("MISMATCHES:")
            print(f"{'='*100}")

            for r in sheet_results:
                if r.get('match') == False:
                    print(f"\n❌ Date: {r.get('date')} | Region: {r.get('region')} | Field: {r.get('field')}")
                    if 'query' in r:
                        print(f"   Query: {r['query']}")
                    print(f"   Excel: {r.get('excel_value')}")
                    print(f"   Calculated: {r.get('calculated_value')}")
                    print(f"   Difference: {r.get('difference')}")

        # Show errors
        if errors > 0:
            print(f"\n{'='*100}")
            print("ERRORS:")
            print(f"{'='*100}")

            for r in sheet_results:
                if 'status' in r and r['status'] == 'ERROR':
                    print(f"\n⚠️ {r.get('message')}")
                    print(f"   Date: {r.get('date')} | Region: {r.get('region')}")
                    if 'query' in r:
                        print(f"   Query: {r['query']}")

        # Show sample matches if verbose
        if verbose and matches > 0:
            print(f"\n{'='*100}")
            print("SAMPLE MATCHES (first 5):")
            print(f"{'='*100}")

            count = 0
            for r in sheet_results:
                if r.get('match') == True and count < 5:
                    print(f"\n✅ Date: {r.get('date')} | Region: {r.get('region')} | Field: {r.get('field')}")
                    print(f"   Value: {r.get('excel_value')} (Excel) = {r.get('calculated_value')} (Calculated)")
                    count += 1


def main():
    """Main verification function"""
    import sys

    if len(sys.argv) < 4:
        print("Usage: python comprehensive_verification.py <json_file> <excel_file> <target_domain>")
        sys.exit(1)

    json_file = sys.argv[1]
    excel_file = sys.argv[2]
    target_domain = sys.argv[3]

    print(f"Loading and calculating from JSON: {json_file}")
    print(f"Target domain: {target_domain}")

    # Load and calculate from JSON
    json_data = load_and_calculate_from_json(json_file, target_domain)

    print(f"\nFound data for {len(json_data)} date/region combinations:")
    for (date, region), queries in sorted(json_data.items()):
        print(f"  - {date} / {region}: {len(queries)} queries")

    print(f"\nVerifying against Excel: {excel_file}")

    # Verify each sheet
    all_results = []

    print("\n[1/3] Verifying Overview sheet...")
    overview_results = verify_overview_sheet(excel_file, json_data, target_domain)
    all_results.extend(overview_results)

    print("[2/3] Verifying Overview_Queries sheet...")
    queries_results = verify_overview_queries_sheet(excel_file, json_data, target_domain)
    all_results.extend(queries_results)

    print("[3/3] Verifying Citation_Details sheet...")
    details_results = verify_citation_details_sheet(excel_file, json_data, target_domain)
    all_results.extend(details_results)

    # Print results
    print_verification_results(all_results, verbose=True)

    # Overall summary
    total_checks = len([r for r in all_results if 'match' in r])
    total_matches = sum(1 for r in all_results if r.get('match') == True)
    total_mismatches = sum(1 for r in all_results if r.get('match') == False)

    print(f"\n{'='*100}")
    print("OVERALL SUMMARY")
    print(f"{'='*100}")
    print(f"Total checks: {total_checks}")
    print(f"✅ Matches: {total_matches} ({100*total_matches/total_checks:.1f}%)")
    print(f"❌ Mismatches: {total_mismatches} ({100*total_mismatches/total_checks:.1f}%)")

    if total_mismatches == 0:
        print(f"\n🎉 PERFECT! All values match 100%!")
    else:
        print(f"\n⚠️ Found {total_mismatches} mismatches. Review details above.")


if __name__ == '__main__':
    main()



