"""Statistical integrity tests; fixtures are synthetic and never reported as results."""

import importlib.util
from pathlib import Path
import unittest

import numpy as np
import pandas as pd

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "analyze.py"
spec = importlib.util.spec_from_file_location("pointnav_analysis", MODULE)
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


def fixture():
    rows = []
    for i, split in enumerate(["test_a", "test_a", "test_b", "test_b"]):
        for method in ["baseline", "recovery", "oracle"]:
            success = int(method != "baseline" or i % 2 == 0)
            rows.append({
                "method": method, "split": split, "episode_id": str(i),
                "scene_id": "scene", "success": success, "spl": success * 0.8,
                "distance_to_goal": 0.1 if success else 3.0, "collisions": 1 if success else 20,
                "action_count": 30 if success else 500,
            })
    return pd.DataFrame(rows)


class AnalysisTests(unittest.TestCase):
    def test_identical_method_columns_have_exactly_zero_paired_difference(self):
        data = np.array([0.0, 0.1, 0.7, 1.0, 0.4])
        means, draws, counts = analysis.stratified_bootstrap(
            np.column_stack([data, data]), ["a", "a", "a", "b", "b"], 1000, 2,
        )
        np.testing.assert_array_equal(draws[:, 0] - draws[:, 1], np.zeros(1000))
        self.assertEqual(means[0], means[1])
        np.testing.assert_array_equal(counts, [5, 5])

    def test_strata_sizes_are_preserved_and_pool_is_episode_weighted(self):
        # A has 3 zero episodes and B has 1 one episode: every draw must be 0.25.
        means, draws, _ = analysis.stratified_bootstrap([0, 0, 0, 1], ["a", "a", "a", "b"], 100, 3)
        self.assertEqual(means[0], 0.25)
        np.testing.assert_array_equal(draws[:, 0], np.full(100, 0.25))

    def test_failed_episodes_remain_in_success_and_spl_denominators(self):
        result = analysis.compute_analysis(fixture(), 100, 1)
        row = next(r for r in result["summary"] if r["group_type"] == "pooled" and r["method"] == "baseline")
        self.assertEqual(row["n"], 4)
        self.assertEqual(row["success_mean"], 0.5)
        self.assertEqual(row["spl_mean"], 0.4)
        self.assertEqual(row["action_count_mean"], 265)
        delta = next(r for r in result["paired_comparisons"] if r["group_type"] == "pooled" and r["comparison"] == "recovery-baseline" and r["metric"] == "success")
        self.assertEqual(delta["mean_difference"], 0.5)

    def test_duplicate_rows_are_rejected(self):
        frame = fixture()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            analysis.validate_data(pd.concat([frame, frame.iloc[[0]]]))

    def test_missing_pairs_are_rejected(self):
        frame = fixture().iloc[1:]
        with self.assertRaisesRegex(ValueError, "Unpaired"):
            analysis.validate_data(frame)

    def test_split_leakage_is_rejected(self):
        frame = fixture()
        frame.loc[1, "split"] = "test_c"
        with self.assertRaisesRegex(ValueError, "more than one split"):
            analysis.validate_data(frame)

    def test_success_and_spl_consistency(self):
        frame = fixture()
        frame.loc[3, "spl"] = 0.5  # Episode 1 baseline is a failure.
        with self.assertRaisesRegex(ValueError, "SPL cannot exceed"):
            analysis.validate_data(frame)

    def test_optional_unavailable_metric_is_null_not_zero(self):
        result = analysis.compute_analysis(fixture(), 50, 5)
        row = result["summary"][0]
        self.assertIsNone(row["soft_spl_mean"])
        self.assertIsNone(row["soft_spl_ci_low"])
        self.assertEqual(row["soft_spl_n"], 0)

    def test_bootstrap_is_reproducible(self):
        values = np.arange(20)
        _, draw1, _ = analysis.stratified_bootstrap(values, ["a"] * 10 + ["b"] * 10, 100, 31)
        _, draw2, _ = analysis.stratified_bootstrap(values, ["a"] * 10 + ["b"] * 10, 100, 31)
        np.testing.assert_array_equal(draw1, draw2)

    def test_input_row_order_does_not_change_results(self):
        original = analysis.compute_analysis(fixture(), 100, 20)
        shuffled = analysis.compute_analysis(fixture().sample(frac=1, random_state=3), 100, 20)
        self.assertEqual(original, shuffled)

    def test_pairing_uses_scene_and_episode_not_episode_alone(self):
        frame = fixture()
        frame.loc[frame.episode_id == "2", ["scene_id", "episode_id"]] = ["other_scene", "0"]
        checked = analysis.validate_data(frame)
        self.assertEqual(len(checked), 12)


if __name__ == "__main__":
    unittest.main()
