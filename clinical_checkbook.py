import pandas as pd
from joint_reports import workbook


def tables(cases, out, lang):
    blocks = []
    for index in range(4):
        items = []
        for t, c in cases.items():
            q = c.tables[index].copy()
            if q.empty:
                continue
            if "Study" not in q:
                q.insert(0, "Study", t)
            items.append(q)
        blocks.append(pd.concat(items, ignore_index=True) if items else pd.DataFrame())
    stats, ledger, ids, shares = blocks
    tabs = []
    for key, title in [
        ("Primary", "主要组间比较"),
        ("Extension", "延长期组内配对"),
        ("Full", "全周期组间核查"),
        ("Paired", "分别配对"),
        ("Fixed", "全程固定"),
        ("Weighted", "按基线人数加权"),
        ("Visit", "各访视原值"),
    ]:
        if stats.empty:
            break
        subset = stats[stats.Analysis == key].copy()
        if not subset.empty:
            if key == "Extension":
                subset.rename(
                    columns={
                        "ArmN": "FollowupN",
                        "ControlN": "PairedN",
                        "ArmValue": "FollowupValue",
                        "ControlValue": "ReferenceValue",
                    },
                    inplace=True,
                )
            tabs.append((title, key, subset))
    for zh, en, df in [
        ("置换方案", "Permutation plans", ledger),
        ("各方案患者", "Participants", ids),
        ("试验构成", "Source proportions", shares),
    ]:
        if not df.empty:
            tabs.append((zh, en, df))
    desc = [
        (
            "Primary",
            "各周分别纳入，组值减本组基线后再作组间比较。仅检验至指定分期周，未分期时覆盖全部随访。",
            "Visit-specific enrollment. Compare group changes from baseline through the transition or all visits for unphased studies.",
        ),
        (
            "Extension",
            "同一患者的分期周与本次随访配对。随访减分期周，同一人内随机交换前后标签。",
            "Paired within each arm. Follow-up minus transition, swapping visits within subjects.",
        ),
        (
            "Full / Visit",
            "全周期基线变化组间比较与当周原值比较分别校正。",
            "Full-period changes and observed levels are separate families.",
        ),
        (
            "Paired / Fixed",
            "各随访分别与基线配对并重算基线，或仅纳入全部访视均合格者。",
            "Recompute baseline per matched follow-up or restrict to patients eligible at every visit.",
        ),
        (
            "Weighted",
            "按来源试验基线共同人数占比固定权重，各组各次重算。",
            "Use trial shares among eligible baseline participants within each group at each visit.",
        ),
        (
            "Holm",
            "每库每页独立校正。核查页 EarlyHolm 为截至分期周单独校正。Check 为高精度复核，Threshold 列列出跨越的阈值。",
            "Separate Holm families per study and sheet. EarlyHolm covers the initial phase. Check uses higher precision. Threshold lists cutoffs crossed.",
        ),
        (
            "Plan",
            "同库同方案按整名患者置换，三项指标共用名单及分组，组间置换限来源试验内。",
            "Within each plan, all three measures share participants and assignments. Reassign patient trajectories within trial for arm comparisons.",
        ),
    ]
    tabs.append(
        (
            "说明",
            "Notes",
            pd.DataFrame([dict(Section=k, Details=a if lang == "zh" else b) for k, a, b in desc]),
        )
    )
    workbook(
        out / ("临床分期与稳健性.xlsx" if lang == "zh" else "Clinical_checks.xlsx"), tabs, lang
    )
