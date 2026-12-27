import pandas as pd

from triage.score import score

TRUTH = [{"order_id": "a", "order_date": "2026-03-04", "quantity": 2},
         {"order_id": "b", "order_date": "2026-05-06", "quantity": 1}]


def test_score():
    assert score(pd.DataFrame(TRUTH), TRUTH) == (True, 0)
    assert score(pd.DataFrame(TRUTH[:1]), TRUTH) == (True, 1)
    # valid format, wrong value: day and month swapped
    swapped = [TRUTH[0] | {"order_date": "2026-04-03"}, TRUTH[1]]
    assert score(pd.DataFrame(swapped), TRUTH) == (False, 0)
