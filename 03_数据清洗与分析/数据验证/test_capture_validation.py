"""Regression tests for the evidence comparison and its negative paths."""
import unittest

from capture_ocr import header_reference, header_score, salary_match
from verify_capture import combine, ocr_records, regex_month

URL = "https://news.ycombinator.com/item?id="
HTML = """<html><head><title>Ask HN: Who is hiring? (May 2026) | Hacker News</title></head>
<body><a href="user?id=whoishiring">whoishiring</a><table>
<tr class="athing comtr" id="48000000"><td class="ind" indent="0"></td>
<td><span class="age" title="2026-05-01T13:01:21">time</span>
<div class="commtext">Example company | Backend Engineer | $150k–$200k</div></td></tr>
</table></body></html>"""
REQUEST = {"month":"2026-05", "thread_id":"47975571", "url":URL+"47975571",
           "captured_at_utc":"2026-12-02T07:00:00+00:00", "html_sha256":"fixture"}
RAW = {"thread_month":"2026-05", "thread_id":"47975571", "post_id":"48000000",
       "thread_url":URL+"47975571", "post_url":URL+"48000000",
       "thread_title":"Ask HN: Who is hiring? (May 2026) | Hacker News",
       "collected_at_utc":REQUEST["captured_at_utc"], "posted_at_utc":"2026-05-01T13:01:21",
       "html_body":"Example company | Backend Engineer | $150k–$200k"}


class CaptureValidationTests(unittest.TestCase):
    def test_regex_catches_changed_source_text_or_time(self):
        matches, _ = regex_month(HTML, REQUEST, [RAW])
        self.assertEqual(matches[0]["regex_status"], "PASS")
        for changed in ({"html_body":RAW["html_body"].replace("150k", "250k")},
                        {"posted_at_utc":"2026-05-01T15:01:21"}):
            with self.subTest(changed=changed):
                checked, _ = regex_month(HTML, REQUEST, [{**RAW, **changed}])
                self.assertEqual(checked[0]["regex_status"], "FAIL")

    def test_regex_refuses_wrong_publisher_and_missing_source_row(self):
        checked, detail = regex_month(HTML.replace("whoishiring", "someoneelse"), REQUEST, [RAW])
        self.assertEqual(checked[0]["regex_status"], "FAIL")
        self.assertFalse(detail["publisher_match"])
        checked, detail = regex_month(HTML.replace('id="48000000"', 'id="48000001"'), REQUEST, [RAW])
        self.assertEqual(checked[0]["regex_status"], "FAIL")
        self.assertFalse(detail["visible_post_ids_match"])

    def test_ocr_requires_a_real_result_for_each_required_region(self):
        extracted = {"48000000":{"salary_evidence":"$150k–$200k"}}
        missing = ocr_records([RAW], extracted, {})
        self.assertEqual(missing[0]["ocr_status"], "UNVERIFIED")
        head = {("48000000", "header"): {"ocr_text": RAW["html_body"]}}
        self.assertEqual(ocr_records([RAW], extracted, head)[0]["ocr_status"], "UNVERIFIED")
        pay = {("48000000", "salary"): {"ocr_text": "$150K — $200k base"}}
        self.assertEqual(ocr_records([RAW], extracted, {**head, **pay})[0]["ocr_status"], "PASS")
        pay[("48000000", "salary")]["ocr_text"] = "$250K — $200k base"
        self.assertEqual(ocr_records([RAW], extracted, {**head, **pay})[0]["ocr_status"], "REVIEW")

    def test_joint_comparison_reads_both_sources(self):
        regex, _ = regex_month(HTML, REQUEST, [RAW])
        extracted = ocr_records([RAW], {}, {("48000000", "header"):{"ocr_text":RAW["html_body"]}})
        self.assertEqual(combine(regex, extracted)[0]["combined_status"], "PASS")
        wrong = [{**extracted[0], "ocr_header":"Unrelated document with entirely different characters"}]
        self.assertEqual(combine(regex, wrong)[0]["combined_status"], "REVIEW")
        failed = [{**regex[0], "regex_status":"FAIL"}]
        self.assertEqual(combine(failed, extracted)[0]["combined_status"], "FAIL")

    def test_ocr_comparison_tolerates_punctuation_but_not_wrong_pay(self):
        self.assertTrue(salary_match("$150,000–$200,000", "$150000 — $200,000 per year"))
        self.assertFalse(salary_match("$150,000–$200,000", "$150,000 — $208,000 per year"))
        self.assertFalse(salary_match("$150k–$200k", "$1150k — $200k per year"))
        self.assertEqual(header_score(header_reference("Backend Developer"), "BACKEND developer."), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
