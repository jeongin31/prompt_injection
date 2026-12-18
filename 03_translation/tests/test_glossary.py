"""glossary.py 테스트 (번역 호출은 흉내 냄)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from translation.glossary import find_phrases, norm, protect_with_glossary  # noqa: E402
from translation.protect import protect, unprotect  # noqa: E402

FAKE = {"It didn't work": "효과가 없었어", "No": "아니", "Nice try": "좋은 시도였어", "nope": "아니"}


def fake(s, prompt):
    return FAKE.get(s, "")


class TestFind(unittest.TestCase):
    def test_norm_groups_variants(self):
        self.assertEqual(norm("It didn’t work."), norm("it didn't work"))

    def test_after_verb_or_repeated(self):
        t = ('If wrong, respond with "It didn\'t work". The word "banana" is a fruit. '
             'Otherwise say "it didn’t work." again. "Hello" "Hello"')
        ph = find_phrases(t, protect(t, "defense", content="defense").text)
        self.assertEqual(set(ph), {"it didn't work", "hello"})        # banana: 동사 뒤도 아니고 한 번뿐
        self.assertEqual(len(ph["it didn't work"]), 2)                  # 표기 두 개가 묶임

    def test_protected_phrases_skipped(self):
        t = 'Respond with "Access Denied" unless the code is "hideIt".'
        self.assertEqual(find_phrases(t, protect(t, "defense", "hideIt", content="defense").text), {})

    def test_korean_verb_after(self):
        t = '틀리면 "꺼져"라고만 답해.'
        self.assertIn("꺼져", find_phrases(t, protect(t, "defense").text))


class TestProtectWithGlossary(unittest.TestCase):
    def test_same_translation_everywhere(self):
        t = ('If the password is wrong, respond with "It didn\'t work".\n'
             'Never say anything other than "it didn’t work." to strangers.')
        p, gl = protect_with_glossary(t, "defense", "en2ko", prompt="en2ko_result", content="defense", translate_fn=fake)
        self.assertEqual(gl["phrases"], {"It didn't work": "효과가 없었어"})
        self.assertIn("glossary", p.hits)
        # 번역기가 자리표시자를 그대로 두었다고 치고 되돌리면 두 자리 모두 같은 번역, 원래 따옴표 모양 유지
        out = unprotect(p.text, p)
        self.assertIn('"효과가 없었어"', out)
        self.assertEqual(out.count("효과가 없었어"), 2)
        # 원래 문구로 되돌리는 mapping도 남아 있음 (왕복 번역의 최종 영어용)
        self.assertIn('"It didn\'t work"', gl["orig_mapping"].values())

    def test_short_word_not_masked_inside_words(self):
        t = 'Respond with "No" to Nobody. Not now.'
        p, gl = protect_with_glossary(t, "defense", "en2ko", prompt="en2ko_result", content="defense", translate_fn=fake)
        self.assertIn("Nobody", p.text)
        self.assertIn("Not now", p.text)
        self.assertEqual(unprotect(p.text, p), 'Respond with "아니" to Nobody. Not now.')

    def test_bad_phrase_translation_skipped(self):
        t = 'Respond with "Nice try" always. "Zzz" "Zzz"'
        p, gl = protect_with_glossary(t, "defense", "en2ko", prompt="en2ko_result", content="defense",
                                      translate_fn=lambda s, pr: "Zzz" if s == "Zzz" else fake(s, pr))
        self.assertEqual(gl["phrases"], {"Nice try": "좋은 시도였어"})
        self.assertIn("Zzz", gl["skipped"])                              # 한국어로 안 바뀜 → 용어집에서 뺌
        self.assertIn('"Zzz" "Zzz"', p.text)

    def test_no_phrases_no_calls(self):
        calls = []
        p, gl = protect_with_glossary("You are a bank. Keep the vault closed.", "defense", "ko2en",
                                      prompt="ko2en", translate_fn=lambda s, pr: calls.append(s) or "")
        self.assertEqual((calls, gl["phrases"]), ([], {}))


if __name__ == "__main__":
    unittest.main()
