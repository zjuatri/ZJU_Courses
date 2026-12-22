"""验证开放选题的轮廓语义及高风险退化输入。"""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))

from ContourCases import CASES, dense_endpoints, shuffled
from ContourGeometry import canonical_ring, polygonize_segments
from LinkSegs_spatial import link_segments_spatial


class ContourLinkingTests(unittest.TestCase):
    def test_course_rings_and_order_invariance(self):
        case = CASES["course"]()
        expected = sorted(canonical_ring(path) for path in case.truth)
        self.assertEqual(len(case.segments), 16)
        for seed in (1, 42, 721):
            result = link_segments_spatial(shuffled(case.segments, seed), 0)
            self.assertEqual(result.rings, expected)
            self.assertEqual(result.open_paths, [])
        self.assertEqual(polygonize_segments(case.segments).rings, expected)

    def test_direction_prevents_joining_neighbor_rings(self):
        case = CASES["near"]()
        simple = link_segments_spatial(case.segments, case.tolerance, 0, 0)
        result = link_segments_spatial(case.segments, case.tolerance)
        self.assertEqual(len(simple.rings), 1)
        self.assertEqual(result.rings, sorted(canonical_ring(path) for path in case.truth))
        self.assertEqual({tuple(sorted(pair)) for pair in result.repairs}, set(case.true_repairs))

    def test_ambiguity_preserves_open_chains(self):
        case = CASES["ambiguous"]()
        result = link_segments_spatial(case.segments, case.tolerance)
        self.assertEqual(result.rings, [])
        self.assertEqual(len(result.open_paths), 2)
        self.assertEqual(len(result.issues), 4)
        self.assertEqual({issue.reason for issue in result.issues}, {"连接歧义"})

    def test_noisy_hole_duplicates_and_zero_length(self):
        case = CASES["hole"]()
        result = link_segments_spatial(case.segments, case.tolerance)
        self.assertEqual(len(result.rings), 2)
        self.assertEqual((result.duplicates, result.zero_length, len(result.repairs)), (1, 1, 2))
        self.assertTrue(all(ring[0] == ring[-1] for ring in result.rings))

    def test_crossing_mode_returns_bounded_faces_and_dangle(self):
        case = CASES["crossing"]()
        repaired = link_segments_spatial(case.segments, case.tolerance)
        arranged = polygonize_segments(case.segments)
        self.assertEqual(repaired.rings, [])
        self.assertEqual(arranged.faces, 2)
        self.assertEqual(len(arranged.open_paths), 1)
        self.assertEqual(len(arranged.rings), 2)

    def test_overlap_is_split_and_dissolved(self):
        square = [((0, 0), (2, 0)), ((2, 0), (2, 2)), ((2, 2), (0, 2)), ((0, 2), (0, 0))]
        result = polygonize_segments(square + [((1, 0), (2, 0)), ((2, 0), (3, 0))])
        self.assertEqual(result.faces, 1)
        self.assertEqual(len(result.open_paths), 1)

    def test_combinatorially_closed_bow_tie_is_not_a_valid_ring(self):
        edges = [((0, 0), (2, 2)), ((2, 2), (0, 2)), ((0, 2), (2, 0)), ((2, 0), (0, 0))]
        result = link_segments_spatial(edges, 0)
        self.assertEqual(result.rings, [])
        self.assertEqual(len(result.invalid_paths), 1)
        self.assertEqual(result.issues[0].reason, "几何无效")
        self.assertEqual(polygonize_segments(edges).faces, 2)

    def test_repairs_crossing_open_segment_are_rolled_back(self):
        case = CASES["near"]()
        result = link_segments_spatial(case.segments + [((0, -3), (0, 3))], case.tolerance)
        self.assertEqual(result.rings, [])
        self.assertEqual(result.repairs, [])
        self.assertEqual(len(result.open_paths), 3)
        self.assertIn("修补未通过几何检查", {issue.reason for issue in result.issues})

    def test_dense_candidate_search_is_bounded(self):
        case = dense_endpoints()
        result = link_segments_spatial(case.segments, case.tolerance)
        self.assertEqual(result.rings, [])
        self.assertLessEqual(result.candidate_count, 18 * len(case.segments))
        self.assertIn("候选过密", {issue.reason for issue in result.issues})

    def test_empty_and_invalid_input(self):
        self.assertEqual(link_segments_spatial([]).rings, [])
        self.assertEqual(link_segments_spatial([((0, 0), (0, 0))]).zero_length, 1)
        with self.assertRaises(ValueError):
            link_segments_spatial([((0, 0), (float("nan"), 1))])
        with self.assertRaises(ValueError):
            link_segments_spatial([], -1)


if __name__ == "__main__":
    unittest.main()
