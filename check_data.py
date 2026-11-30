import json

with open('export_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print(f'总数据条数: {len(data)}')

# 检查第154条数据（索引154）
if len(data) > 154:
    case = data[154]
    print(f'\n第155条数据 (索引154):')
    print(f'  case_id: {case.get("case_id")}')
    print(f'  name: {case.get("name")}')
    print(f'  triples数量: {len(case.get("triples", []))}')
    if case.get('triples'):
        print(f'  triples[0]: {case["triples"][0]}')

# 检查所有数据中是否有空值
empty_head_cases = []
empty_tail_cases = []
for i, case in enumerate(data):
    for j, t in enumerate(case.get('triples', [])):
        if not t.get('head') or str(t.get('head', '')).strip() == '':
            empty_head_cases.append((i, j, case.get('case_id')))
        if not t.get('tail') or str(t.get('tail', '')).strip() == '':
            empty_tail_cases.append((i, j, case.get('case_id')))

if empty_head_cases:
    print(f'\n发现 {len(empty_head_cases)} 个空head的三元组:')
    for idx in empty_head_cases[:5]:
        print(f'  数据索引{idx[0]}, triple索引{idx[1]}, case_id={idx[2]}')

if empty_tail_cases:
    print(f'\n发现 {len(empty_tail_cases)} 个空tail的三元组:')
    for idx in empty_tail_cases[:5]:
        print(f'  数据索引{idx[0]}, triple索引{idx[1]}, case_id={idx[2]}')

if not empty_head_cases and not empty_tail_cases:
    print('\n未发现空head或空tail的三元组')
