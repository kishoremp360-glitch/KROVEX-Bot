import json
with open(r'F:\Death Bot\PHASE_3_UNIQUE_ACTION_REGISTRY.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

actions = data['actions']
for a in actions:
    if 'Alt' in a['name'] and ('Modern' in a['category'] or 'Ratings' in a['category']):
        print(f"{a['action_id']}: {a['name']} ({a['category']})")
    if a['action_id'] in ['KRV-MOD-059', 'KRV-MOD-060', 'KRV-MOD-061', 'KRV-MOD-062']:
        print(f"FOUND: {a['action_id']}: {a['name']} ({a['category']})")
    if a['action_id'] in ['KRV-RTF-015', 'KRV-RTF-016', 'KRV-RTF-017', 'KRV-RTF-018', 'KRV-RTF-019', 'KRV-RTF-020', 'KRV-RTF-021', 'KRV-RTF-022', 'KRV-RTF-023']:
        print(f"FOUND: {a['action_id']}: {a['name']} ({a['category']})")