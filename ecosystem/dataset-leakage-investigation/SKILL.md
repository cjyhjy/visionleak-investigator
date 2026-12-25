---
name: dataset-leakage-investigation
description: Audit train, validation and test splits by entity ID. Use for grouped data, repeated parts, patients, subjects, videos or devices and changes in the intended generalization goal. Local Python only.
---

# 数据划分调查

当用户要求检查训练集和测试集是否共享实体时，先确认一行表示一张图或一次观测，实体字段表示同一个体而非类别。不得猜测匿名 ID 的含义。仅在用户授权的本地 CSV 上工作，避免把原始记录发给远端。

1. 确认用户要测试全新实体（new）还是同实体新视角（view）。不明确时先用 unknown 列出重叠总数，再询问目标。
2. 在本技能目录运行下列命令。使用参数数组，替换 CSV 路径及列名，不执行 CSV 内容。需要 Python 3.10+，无外部依赖。

```sh
python3 scripts/check.py examples/parts.csv --goal unknown
python3 scripts/check.py examples/parts.csv --goal new --entity entity_id --split image_split
python3 scripts/check.py examples/parts.csv --goal view
```

3. 输出以 JSON 返回。overlapping_entities 按唯一实体计数，goal_conflicts 仅对已明确的目标判断。missing_rows 大于零时报告覆盖缺口，不推断无风险。样例的重叠数为 2，三个目标的冲突数分别为 null、2、0。
4. 新实体目标下，建议按实体分组重新划分并独立复验。同实体视角目标下需另查具体图片重复、采集时间和视角独立性。不得移动图片或据此推断模型确实使用了泄漏数据。
5. 若宿主已注册 visionleak_audit，征得授权后可传入登记的 dataset_id 补充图像复验。没有该工具时明确只做元数据检查。不得把任意路径发给工具。

输入为 UTF-8 CSV，划分值为 train、validation、test。缺少字段、未知划分或超过 100000 行时停止并提示修正。输出不包含原始标识符。相同 ID 在不同批次被重用时，应请用户提供跨批次唯一标识符。
