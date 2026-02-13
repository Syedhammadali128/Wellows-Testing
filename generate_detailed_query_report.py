#!/usr/bin/env python3
"""
Generate detailed markdown report for ALL queries with verification results
Matches Excel sheet structure with all fields
"""

import json
import pandas as pd
from comprehensive_verification import (
    load_and_calculate_from_json,
    calculate_overview_metrics,
    INTENT_MAPPING
)


def generate_detailed_report(json_file: str, excel_file: str, target_domain: str, output_file: str):
    """Generate comprehensive detailed report for all queries"""
    
    print(f"Loading data from {json_file}...")
    json_data = load_and_calculate_from_json(json_file, target_domain)
    
    print(f"Loading Excel from {excel_file}...")
    df_overview = pd.read_excel(excel_file, sheet_name='Overview')
    df_queries = pd.read_excel(excel_file, sheet_name='Overview_Queries')
    df_citations = pd.read_excel(excel_file, sheet_name='Citation_Details')
    
    # Start building the markdown report
    lines = []
    
    # Header
    lines.append("# Detailed Query-Level Verification Report")
    lines.append("")
    lines.append(f"**Project:** {target_domain}")
    lines.append(f"**JSON Source:** `{json_file}`")
    lines.append(f"**Excel Export:** `{excel_file}`")
    lines.append(f"**Verification Date:** 2026-02-03")
    lines.append("")
    lines.append("---")
    lines.append("")
    
    # Overview Summary
    lines.append("## Overview Summary")
    lines.append("")
    
    for (date, region), queries in sorted(json_data.items()):
        calc_overview = calculate_overview_metrics(queries)
        excel_row = df_overview[(df_overview['period_date'] == date) & (df_overview['country_1'] == region)]
        
        if len(excel_row) > 0:
            excel_row = excel_row.iloc[0]
            
            lines.append(f"### Date: {date} | Region: {region}")
            lines.append("")
            lines.append("| Metric | Excel | Calculated | Match |")
            lines.append("|--------|-------|------------|-------|")
            
            # Tracked Queries
            match = "✅" if excel_row['tracked_queries'] == calc_overview['tracked_queries'] else "❌"
            lines.append(f"| Tracked Queries | {excel_row['tracked_queries']} | {calc_overview['tracked_queries']} | {match} |")
            
            # Your Citation
            match = "✅" if excel_row['your_citation'] == calc_overview['your_citation'] else "❌"
            lines.append(f"| Your Citation | {excel_row['your_citation']} | {calc_overview['your_citation']} | {match} |")
            
            # Total Citation
            match = "✅" if excel_row['total_citation'] == calc_overview['total_citation'] else "❌"
            lines.append(f"| Total Citation | {excel_row['total_citation']} | {calc_overview['total_citation']} | {match} |")
            
            # Citation Score
            excel_score = excel_row['citation_score']
            calc_score = calc_overview['citation_score']
            diff = abs(excel_score - calc_score)
            match = "✅" if diff < 0.0001 else "⚠️"
            lines.append(f"| Citation Score | {excel_score:.5f} | {calc_score:.6f} | {match} |")
            
            if diff >= 0.0001:
                lines.append(f"| | | Difference: {diff:.6f} | |")
            
            lines.append("")
    
    lines.append("---")
    lines.append("")
    
    # Query-Level Details
    lines.append("## Query-Level Verification Details")
    lines.append("")
    lines.append("All 100 queries with field-by-field comparison")
    lines.append("")
    
    # Group by date
    for (date, region), queries in sorted(json_data.items()):
        lines.append(f"### Date: {date} | Region: {region}")
        lines.append("")
        lines.append(f"**Total Queries:** {len(queries)}")
        lines.append("")
        
        # Create lookup for calculated data
        calc_lookup = {q['query']: q for q in queries}
        
        # Get Excel rows for this date
        excel_rows = df_queries[df_queries['period_date'] == date]
        
        query_num = 1
        for _, excel_row in excel_rows.iterrows():
            query_text = excel_row['query']
            
            if query_text in calc_lookup:
                calc = calc_lookup[query_text]
                
                lines.append(f"#### Query {query_num}: {query_text[:80]}...")
                lines.append("")
                lines.append("| Field | Excel | Calculated | Match |")
                lines.append("|-------|-------|------------|-------|")
                
                # Citations Total
                match = "✅" if excel_row['citations_total'] == calc['citations_total'] else "❌"
                lines.append(f"| Citations Total | {excel_row['citations_total']} | {calc['citations_total']} | {match} |")
                
                # Citation Score
                excel_score = excel_row['citation_score']
                calc_score = calc['citation_score']
                diff = abs(excel_score - calc_score)
                match = "✅" if diff < 0.0001 else "⚠️"
                lines.append(f"| Citation Score | {excel_score:.4f} | {calc_score:.6f} | {match} |")
                
                # Topic
                excel_topic = excel_row['topic']
                calc_topic = calc['topic']
                match = "✅" if excel_topic == calc_topic else "❌"
                lines.append(f"| Topic | {excel_topic} | {calc_topic} | {match} |")
                
                # Intent
                excel_intent = excel_row['intent']
                calc_intent = calc['intent']
                match = "✅" if excel_intent == calc_intent else "❌"
                lines.append(f"| Intent | {excel_intent} | {calc_intent} | {match} |")
                
                # Mention Type
                excel_mt = excel_row['mention_type']
                calc_mt = calc['mention_type']
                # Handle NaN
                if pd.isna(excel_mt) and calc_mt is None:
                    match = "✅"
                    excel_mt = "None"
                    calc_mt = "None"
                elif pd.isna(excel_mt) or calc_mt is None:
                    match = "❌"
                else:
                    match = "✅" if excel_mt == calc_mt else "❌"
                lines.append(f"| Mention Type | {excel_mt} | {calc_mt} | {match} |")
                
                # Position
                excel_pos = excel_row['position']
                calc_pos = calc['position']
                # Handle NaN
                if pd.isna(excel_pos) and calc_pos is None:
                    match = "✅"
                    excel_pos = "None"
                    calc_pos = "None"
                elif pd.isna(excel_pos) or calc_pos is None:
                    match = "❌"
                else:
                    match = "✅" if excel_pos == calc_pos else "❌"
                lines.append(f"| Position | {excel_pos} | {calc_pos} | {match} |")

                # Comparison fields (mention_status_lost, new, repeated)
                lines.append(f"| Mention Status Lost | {excel_row['mention_status_lost']} | - | - |")
                lines.append(f"| Mention Status New | {excel_row['mention_status_new']} | - | - |")
                lines.append(f"| Mention Status Repeated | {excel_row['mention_status_repeated']} | - | - |")

                # Show brand mentions if any
                if calc['your_citation'] > 0:
                    lines.append("")
                    lines.append("**Brand Mentions:**")
                    for i, mention in enumerate(calc['brand_mentions'], 1):
                        lines.append(f"- Mention {i}: Platform={mention['llm']}, Position={mention['position']}, Type={mention['mention_type']}")
                        lines.append(f"  - URL: {mention['url'][:80]}...")

                # Show all citations summary
                if calc['citations_total'] > 0:
                    lines.append("")
                    lines.append(f"**All Citations ({calc['citations_total']} total):**")

                    # Group by platform
                    by_platform = {}
                    for cit in calc['all_citations']:
                        platform = cit['llm']
                        if platform not in by_platform:
                            by_platform[platform] = []
                        by_platform[platform].append(cit)

                    for platform, cits in sorted(by_platform.items()):
                        lines.append(f"- **{platform}**: {len(cits)} citations")
                        # Show first 3 citations
                        for i, cit in enumerate(cits[:3], 1):
                            brand_status = "✅ BRAND MENTION" if cit['is_brand_mention'] else ""
                            lines.append(f"  - Position {cit['position']}: {cit['url'][:60]}... {brand_status}")
                        if len(cits) > 3:
                            lines.append(f"  - ... and {len(cits) - 3} more")

                lines.append("")
                lines.append("---")
                lines.append("")

                query_num += 1

        lines.append("")
    
    # Write to file
    print(f"Writing report to {output_file}...")
    with open(output_file, 'w') as f:
        f.write('\n'.join(lines))
    
    print(f"✅ Report generated: {output_file}")
    print(f"   Total lines: {len(lines)}")


def main():
    import sys
    
    if len(sys.argv) < 4:
        print("Usage: python generate_detailed_query_report.py <json_file> <excel_file> <target_domain> [output_file]")
        sys.exit(1)
    
    json_file = sys.argv[1]
    excel_file = sys.argv[2]
    target_domain = sys.argv[3]
    output_file = sys.argv[4] if len(sys.argv) > 4 else f"DETAILED_QUERY_VERIFICATION_{target_domain.replace('.', '_')}.md"
    
    generate_detailed_report(json_file, excel_file, target_domain, output_file)


if __name__ == '__main__':
    main()

