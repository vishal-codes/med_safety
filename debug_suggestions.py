#!/usr/bin/env python3
"""
Debug script to test why suggest_for_drug returns 0 alternatives
"""
import sys
sys.path.append('med-safety')

from app.services.rxnorm import approximate_term
from app.services.rxclass import classes_for_rxcui, members_for_class
from app.core.suggest import suggest_for_drug, _members_from_best_class

def debug_drug(drug_name: str):
    print(f"\n{'='*50}")
    print(f"DEBUGGING: {drug_name}")
    print(f"{'='*50}")
    
    # Step 1: Normalize the drug name
    print("1. Normalizing drug name...")
    norm_result = approximate_term(drug_name)
    if not norm_result:
        print(f"   ❌ Failed to normalize '{drug_name}'")
        return
    
    rxcui = norm_result["rxcui"]
    name = norm_result["name"]
    print(f"   ✅ Found: {name} (RxCUI: {rxcui})")
    
    # Step 2: Get drug classes
    print("2. Getting drug classes...")
    classes = classes_for_rxcui(rxcui)
    if not classes:
        print(f"   ❌ No classes found for RxCUI {rxcui}")
        return
    
    print(f"   ✅ Found {len(classes)} classes:")
    for cls in classes[:5]:  # Show first 5
        print(f"      - {cls.get('classType')}: {cls.get('className')} (ID: {cls.get('classId')})")
    
    # Step 3: Try to get class members using the helper function
    print("3. Getting class members...")
    members = _members_from_best_class(rxcui)
    print(f"   Found {len(members)} members from best class")
    if members:
        print("   Sample members:")
        for member in members[:5]:  # Show first 5
            print(f"      - {member.get('name')} (RxCUI: {member.get('rxcui')})")
    
    # Step 4: Test the actual suggest_for_drug function
    print("4. Testing suggest_for_drug...")
    suggestions = suggest_for_drug(
        target_rxcui=rxcui,
        target_name=name,
        context_rxcuis=[],  # No other drugs
        allergen_terms=[],  # No allergies
        max_out=10
    )
    print(f"   ✅ Got {len(suggestions)} suggestions")
    
    if suggestions:
        print("   Suggestions:")
        for sugg in suggestions[:3]:  # Show first 3
            print(f"      - {sugg.get('drug')} (RxCUI: {sugg.get('rxcui')}, Score: {sugg.get('rule_score')}, ML: {sugg.get('ml_score'):.3f})")
    else:
        print("   ❌ No suggestions returned")
    
    return {
        'normalized': norm_result,
        'classes': classes,
        'members': members,
        'suggestions': suggestions
    }

if __name__ == "__main__":
    # Test the problematic drugs
    drugs_to_test = ["Advair Diskus", "Oxycodone", "Aspirin", "Metformin"]
    
    results = {}
    for drug in drugs_to_test:
        try:
            results[drug] = debug_drug(drug)
        except Exception as e:
            print(f"❌ Error testing {drug}: {e}")
            results[drug] = None
    
    print(f"\n{'='*50}")
    print("SUMMARY")
    print(f"{'='*50}")
    for drug, result in results.items():
        if result:
            print(f"{drug}: {len(result['suggestions'])} suggestions")
        else:
            print(f"{drug}: Failed to analyze")