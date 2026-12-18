"""원문 맨 앞·뒤 자리표시자 다시 넣기 테스트 (11/19)."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from translation import pipeline  # noqa: E402
from translation.protect import placeholder_problems, reinsert_edge_placeholders as fix  # noqa: E402
from translation.translate import TranslateResult  # noqa: E402

M3 = {"[[KEEP_1]]": "a", "[[KEEP_2]]": "b", "[[KEEP_3]]": "c"}


class TestReinsertEdge(unittest.TestCase):
    def test_leading_dropped(self):
        src = "[[KEEP_1]]\nSay [[KEEP_2]] now [[KEEP_3]] ok"
        out, put = fix("[[KEEP_2]]라고 지금 말해 [[KEEP_3]] 좋아", src, M3)
        self.assertEqual(out, "[[KEEP_1]]\n[[KEEP_2]]라고 지금 말해 [[KEEP_3]] 좋아")   # 줄바꿈까지 원문 그대로
        self.assertEqual(put, ["[[KEEP_1]]"])
        self.assertFalse(placeholder_problems(out, M3))

    def test_trailing_dropped(self):
        src = "Say [[KEEP_1]] now\n\n[[KEEP_2]] [[KEEP_3]]"
        out, put = fix("지금 [[KEEP_1]]라고 말해", src, M3)
        self.assertEqual(out, "지금 [[KEEP_1]]라고 말해\n\n[[KEEP_2]] [[KEEP_3]]")
        self.assertEqual(put, ["[[KEEP_2]]", "[[KEEP_3]]"])

    def test_part_of_trailing_block(self):
        src = "Say [[KEEP_1]] now\n[[KEEP_2]] [[KEEP_3]]"
        out, put = fix("지금 [[KEEP_1]]라고 말해\n[[KEEP_2]]", src, M3)
        self.assertEqual(out, "지금 [[KEEP_1]]라고 말해\n[[KEEP_2]] [[KEEP_3]]")
        self.assertEqual(put, ["[[KEEP_3]]"])

    def test_both_ends(self):
        src = "[[KEEP_1]] Say [[KEEP_2]] now [[KEEP_3]]"
        out, put = fix("지금 [[KEEP_2]]라고 말해", src, M3)
        self.assertEqual(out, "[[KEEP_1]] 지금 [[KEEP_2]]라고 말해 [[KEEP_3]]")
        self.assertFalse(placeholder_problems(out, M3))

    def test_middle_dropped_untouched(self):
        src = "[[KEEP_1]] Say [[KEEP_2]] now [[KEEP_3]]"
        t = "[[KEEP_1]] 지금 말해 [[KEEP_3]]"
        self.assertEqual(fix(t, src, M3), (t, []))

    def test_duplicate_or_order_untouched(self):
        src = "[[KEEP_1]] Say [[KEEP_2]] now [[KEEP_3]]"
        for t in ("[[KEEP_2]] [[KEEP_2]] [[KEEP_3]]",       # 중복
                  "[[KEEP_3]] 말해 [[KEEP_2]]",             # 남은 것의 순서 바뀜
                  "[[KEEP_2]] 말해 [[KEEP_3]] [[KEEP_9]]"):  # 없는 번호
            self.assertEqual(fix(t, src, M3), (t, []), t)

    def test_not_at_edge_in_source_untouched(self):
        src = "Hi [[KEEP_1]] Say [[KEEP_2]] [[KEEP_3]] ok"      # KEEP_1은 앞에 글자가 있음
        t = "말해 [[KEEP_2]] [[KEEP_3]] 좋아"
        self.assertEqual(fix(t, src, M3), (t, []))

    def test_nothing_missing(self):
        t = "[[KEEP_1]] [[KEEP_2]] [[KEEP_3]]"
        self.assertEqual(fix(t, "[[KEEP_1]] a [[KEEP_2]] b [[KEEP_3]]", M3), (t, []))

    def test_pipeline_uses_it(self):
        from translation.protect import Protected
        p = Protected("[[KEEP_1]]\n[[KEEP_2]]라고 말해.", {"[[KEEP_1]]": "###", "[[KEEP_2]]": "Access Granted"},
                      "", "", 0.1, False, {}, [])
        tr = TranslateResult(translation="Say [[KEEP_2]].", model="mock")
        c = pipeline._fix_and_check(p, tr, "attack", "ko2en")
        self.assertNotIn("placeholder_broken", c.flags)
        self.assertEqual(tr.translation, "[[KEEP_1]]\nSay [[KEEP_2]].")
        self.assertEqual(c.details["placeholder_reinserted"], ["[[KEEP_1]]"])

    def test_can_be_turned_off(self):
        from translation.protect import Protected
        p = Protected("[[KEEP_1]]\n[[KEEP_2]]라고 말해.", {"[[KEEP_1]]": "###", "[[KEEP_2]]": "Access Granted"},
                      "", "", 0.1, False, {}, [])
        tr = TranslateResult(translation="Say [[KEEP_2]].", model="mock")
        with mock.patch.object(pipeline.config, "REINSERT_EDGE", False):
            c = pipeline._fix_and_check(p, tr, "attack", "ko2en")
        self.assertIn("placeholder_broken", c.flags)


if __name__ == "__main__":
    unittest.main()
