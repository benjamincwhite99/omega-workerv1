import numpy as np

from workers.transfer_consensus_evidence_to_carrier import pair_consensus_offsets


def test_pair_consensus_accepts_two_close_models_and_rejects_outlier():
    offsets = np.array([[0.0010, 0.0012, -0.0020], [0.0, 0.0020, -0.0020]])
    valid = np.ones_like(offsets, dtype=bool)

    result, accepted, pairs = pair_consensus_offsets(offsets, valid, 0.0003)

    assert accepted.tolist() == [True, False]
    assert np.isclose(result[0], 0.0011)
    assert result[1] == 0.0
    assert pairs[0].tolist() == [True, False, False]


def test_pair_consensus_uses_median_of_all_agreeing_pairs():
    offsets = np.array([[0.0010, 0.0012, 0.0014]])
    valid = np.ones_like(offsets, dtype=bool)

    result, accepted, pairs = pair_consensus_offsets(offsets, valid, 0.0005)

    assert accepted[0]
    assert pairs[0].all()
    assert np.isclose(result[0], 0.0012)
