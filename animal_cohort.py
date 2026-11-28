import hashlib
import json
import numpy as np
import pandas as pd
from animal_inputs import nmd_animal
from common_samples import common_records


RULE = "Complete Shannon panel and finite NMD; at least two eligible animals per group"


def select_common(data):
    original, status, normal = nmd_animal(data)
    distance, keep = common_records(original, data["complete"], data["groups"], 0)
    return distance, original, keep, status, normal


def selection_reason(complete, original, included):
    if included:
        return "Included"
    if not complete:
        return "Incomplete entropy panel"
    if not np.isfinite(original):
        return "NMD unavailable"
    return "Fewer than two common records in group"


def cohort_counts(records):
    rows = []
    for (model, group), frame in records.groupby(["Model", "Group"], sort=False):
        kept = frame[frame.Included_common.astype(bool)]
        ids = sorted(kept.Sample_ID.astype(str))
        rows.append(
            dict(
                Model=model,
                Group=group,
                N_input=len(frame),
                N_included=len(kept),
                N_excluded=len(frame) - len(kept),
                Included_IDs="; ".join(ids),
                Excluded_IDs="; ".join(
                    frame.loc[~frame.Included_common.astype(bool), "Sample_ID"].astype(str)
                ),
                ID_list_sha256=hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
                Rule=RULE,
            )
        )
    return pd.DataFrame(rows)
