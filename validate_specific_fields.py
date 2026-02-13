#!/usr/bin/env python3
"""
Validate specific fields from Overview_Queries sheet:
- citations_total
- citation_score  
- mention_status_lost
- mention_status_new
- mention_status_repeated
"""

import json
import pandas as pd
import sys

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

def normalize_domain(domain):
    domain = domain.lower().strip()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain

def get_adjusted_llm_weights(available_llms):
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

def calculate_citation_score(doc, target_domain):
    """Calculate citation score for a query"""
    citations_dict = doc.get('citations', {})
    available_llms = list(citations_dict.keys())
    
    adjusted_weights = get_adjusted_llm_weights(available_llms)
    
    # Calculate raw score
    raw_score = 0
    for llm, llm_data in citations_dict.items():
        llm_weight = adjusted_weights.get(llm, 0)
        
        for citation in llm_data.get('citations', []):
            # Determine mention weight
            domain = normalize_domain(citation.get('domain', ''))
            target_normalized = normalize_domain(target_domain)
            
            if domain == target_normalized or domain == f"locations.{target_normalized}":
                mention_weight = 1.0  # Explicit
            elif target_normalized in [normalize_domain(b) for b in citation.get('implicit_mention_brands', [])]:
                mention_weight = 0.5  # Implicit
            else:
                mention_weight = 0.0
            
            position = citation.get('position', 11)
            position_weight = POSITION_WEIGHTS.get(position, 0.1)
            
            raw_score += mention_weight * position_weight * llm_weight
    
    # Calculate max score
    max_citation_score = sum(adjusted_weights.values()) * 4.0
    
    # Normalize
    if max_citation_score > 0:
        normalized_score = raw_score / max_citation_score
    else:
        normalized_score = 0
    
    return normalized_score

def get_brand_mention_domains(doc, target_domain):
    """Get list of domains that are brand mentions for this query"""
    brand_mention_domains = []
    citations_dict = doc.get('citations', {})
    
    for llm, llm_data in citations_dict.items():
        for citation in llm_data.get('citations', []):
            if citation.get('is_brand_mention', False):
                brand_mention_domains.append(citation.get('domain'))
    
    return brand_mention_domains

def main():
    if len(sys.argv) < 4:
        print("Usage: python validate_specific_fields.py <json_file> <excel_file> <target_domain>")
        sys.exit(1)
    
    json_file = sys.argv[1]
    excel_file = sys.argv[2]
    target_domain = sys.argv[3]
    
    # Load data
    with open(json_file, 'r') as f:
        data = json.load(f)
    
    df_queries = pd.read_excel(excel_file, sheet_name='Overview_Queries')
    
    print("="*100)
    print("VALIDATING: citations_total, citation_score, mention_status_*")
    print("="*100)
    print(f"\nJSON: {json_file}")
    print(f"Excel: {excel_file}")
    print(f"Target domain: {target_domain}")
    print(f"\nQueries: {len(data)} (JSON), {len(df_queries)} (Excel)")
    
    # Organize by date
    dates = sorted(set(d['date'] for d in data))
    print(f"Dates: {dates}")
    
    # Build previous date brand mention map
    brand_mentions_by_query_date = {}
    for doc in data:
        query = doc['query']
        date = doc['date']
        domains = get_brand_mention_domains(doc, target_domain)
        brand_mentions_by_query_date[(query, date)] = domains
    
    # Validate
    results = {
        'citations_total': {'match': 0, 'mismatch': []},
        'citation_score': {'match': 0, 'mismatch': []},
        'mention_status_lost': {'match': 0, 'mismatch': []},
        'mention_status_new': {'match': 0, 'mismatch': []},
        'mention_status_repeated': {'match': 0, 'mismatch': []},
    }
    
    for idx, excel_row in df_queries.iterrows():
        query_text = excel_row['query']
        excel_date = str(excel_row['period_date'])
        
        json_doc = next((d for d in data if d['query'] == query_text and d['date'] == excel_date), None)
        if not json_doc:
            continue
        
        # 1. citations_total
        json_total = sum(len(llm_data.get('citations', [])) for llm_data in json_doc.get('citations', {}).values())
        excel_total = int(excel_row['citations_total'])
        
        if json_total == excel_total:
            results['citations_total']['match'] += 1
        else:
            results['citations_total']['mismatch'].append((query_text[:50], excel_date, excel_total, json_total))
        
        # 2. citation_score
        calc_score = calculate_citation_score(json_doc, target_domain)
        excel_score = float(excel_row['citation_score'])
        
        if abs(calc_score - excel_score) < 0.0001:
            results['citation_score']['match'] += 1
        else:
            results['citation_score']['mismatch'].append((query_text[:50], excel_date, excel_score, calc_score))
        
        # 3-5. mention_status fields
        current_domains = brand_mentions_by_query_date.get((query_text, excel_date), [])
        
        date_idx = dates.index(excel_date)
        if date_idx > 0:
            prev_date = dates[date_idx - 1]
            prev_domains = brand_mentions_by_query_date.get((query_text, prev_date), [])
        else:
            prev_domains = []
        
        # Count lost, new, repeated
        calc_lost = len([d for d in prev_domains if d not in current_domains])
        calc_new = len([d for d in current_domains if d not in prev_domains])
        calc_repeated = len([d for d in current_domains if d in prev_domains])
        
        excel_lost = 0 if pd.isna(excel_row['mention_status_lost']) else int(excel_row['mention_status_lost'])
        excel_new = 0 if pd.isna(excel_row['mention_status_new']) else int(excel_row['mention_status_new'])
        excel_repeated = 0 if pd.isna(excel_row['mention_status_repeated']) else int(excel_row['mention_status_repeated'])
        
        if calc_lost == excel_lost:
            results['mention_status_lost']['match'] += 1
        else:
            results['mention_status_lost']['mismatch'].append((query_text[:50], excel_date, excel_lost, calc_lost))
        
        if calc_new == excel_new:
            results['mention_status_new']['match'] += 1
        else:
            results['mention_status_new']['mismatch'].append((query_text[:50], excel_date, excel_new, calc_new))
        
        if calc_repeated == excel_repeated:
            results['mention_status_repeated']['match'] += 1
        else:
            results['mention_status_repeated']['mismatch'].append((query_text[:50], excel_date, excel_repeated, calc_repeated))
    
    # Print results
    print("\n" + "="*100)
    print("RESULTS:")
    print("="*100)
    
    for field, data in results.items():
        total = data['match'] + len(data['mismatch'])
        pct = (data['match'] / total * 100) if total > 0 else 0
        print(f"\n{field}:")
        print(f"  ✅ {data['match']}/{total} ({pct:.1f}%)")
        
        if data['mismatch'] and len(data['mismatch']) <= 5:
            print(f"  ❌ Mismatches:")
            for m in data['mismatch']:
                print(f"     {m[0]}... | {m[1]} | Excel: {m[2]} | Calc: {m[3]}")

if __name__ == "__main__":
    main()

