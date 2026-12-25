"""Count cross-split entities locally. No identifiers go into the output."""
import argparse
import csv
import json
from pathlib import Path


def inspect(path: Path, entity: str, split: str, goal: str) -> dict:
    groups = {}
    missing = rows = 0
    if not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError('需要不超过 32 MiB 的普通 CSV 文件')
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f, strict=True)
        names = reader.fieldnames or []
        if entity == split or len(names) != len(set(names)) or not {entity, split} <= set(names):
            raise ValueError('请确认实体列和划分列存在、互异且列名唯一')
        for rows, row in enumerate(reader, 1):
            if rows > 100000 or None in row or None in row.values():
                raise ValueError('表格超限或行列错位')
            key, part = row[entity].strip(), row[split].strip()
            if part not in {'train', 'validation', 'test'}:
                raise ValueError('仅接受 train / validation / test')
            if not key:
                missing += 1
                continue
            groups.setdefault(key, set()).add(part)
    if not rows:
        raise ValueError('CSV 没有数据行')
    count = sum(len(v) > 1 for v in groups.values())
    return dict(rows=rows, entities=len(groups), missing_rows=missing,
                overlapping_entities=count, goal=goal,
                goal_conflicts={'unknown': None, 'new': count, 'view': 0}[goal],
                scope='metadata_only', complete=not missing)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv', type=Path)
    p.add_argument('--entity', default='entity_id')
    p.add_argument('--split', default='image_split')
    p.add_argument('--goal', choices=['unknown','new','view'], default='unknown')
    args = p.parse_args()
    try:
        print(json.dumps(inspect(args.csv, args.entity, args.split, args.goal)))
    except (ValueError, OSError, csv.Error) as exc:
        p.error(str(exc) if type(exc) is ValueError else '无法读取 CSV，请检查编码、格式或访问权限')
