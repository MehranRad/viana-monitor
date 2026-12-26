import unittest

from app.processor import parse_template, process

BASE = "https://vianna.vru.ac.ir/lms"


class ProcessorTests(unittest.TestCase):
    def test_persian_text_and_inline_tags(self):
        text, _ = parse_template("<p>درس <b>طراحی الگوریتم‌ها</b>:&nbsp;جلسه</p><br>۵ دی", BASE)
        self.assertEqual(text, "درس طراحی الگوریتم‌ها: جلسه\n۵ دی")

    def test_links(self):
        html = ('<a href="course/5">a</a><a href="/lms/x">b</a>'
                '<a href="javascript:void(0)">c</a><a href="#">d</a>')
        self.assertEqual(parse_template(html, BASE)[1], (BASE + "/course/5", BASE + "/x"))

    def test_types_and_date(self):
        item = {"notificationId": 1, "operationTypeId": 81,
                "createDateTime": "2026-12-25T21:22:50.97"}
        note = process(item, BASE)
        self.assertEqual((note.event, note.jalali_date), ("deleted", "۱۴۰۵/۱۰/۰۴ ۲۱:۲۲"))
        self.assertEqual(process({**item, "operationTypeId": 99}, BASE).event, "unknown")

    def test_verified_types(self):
        expected = {
            80: ("citra_session", "added"), 81: ("citra_session", "deleted"),
            82: ("citra_session", "edited"), 6: ("exercise", "added"),
            8: ("exercise", "edited"), 18: ("exam", "added"), 19: ("exam", "deleted"),
            20: ("exam", "edited"), 62: ("exam", "locked"), 73: ("exam", "opened"),
            30: ("content", "added"), 32: ("content", "edited")}
        for kind, pair in expected.items():
            note = process({"notificationId": 1, "operationTypeId": kind}, BASE)
            self.assertEqual((note.category, note.event), pair)
            self.assertNotIn("{", note.label)

    def test_unknown_type_keeps_everything(self):
        item = {"notificationId": 1, "operationTypeId": 999, "template": "<p>متن</p>"}
        note = process(item, BASE)
        self.assertEqual((note.category, note.event, note.text), ("unknown", "unknown", "متن"))
        self.assertEqual((note.operation_type, note.raw_template), (999, "<p>متن</p>"))

    def test_date_and_time(self):
        note = process({"notificationId": 1, "createDateTime": "2026-12-25T21:22:50.97"}, BASE)
        self.assertEqual((note.date, note.time), ("۱۴۰۵/۱۰/۰۴", "۲۱:۲۲"))

    def test_bad_date_is_kept(self):
        self.assertEqual(process({"notificationId": 2, "createDateTime": "?"}, BASE).jalali_date, "?")


if __name__ == "__main__":
    unittest.main()
