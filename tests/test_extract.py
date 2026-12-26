"""Notification templates based on real Viana wording, with IDs anonymized."""
import unittest

from app.processor import process

BASE = "https://vianna.vru.ac.ir/lms"
ALGO = "طراحي الگوريتم ها گروه(1)"
SIGNAL = "سيگنال ها و سيستم ها گروه(1)"
COMPILER = "اصول طراحي كامپايلر گروه(1)"
DIGITAL = "طراحي سيستم هاي ديجيتال گروه(1)"

# (type, raw, title, course, course_id, item_id, session_number, mentioned_date)
SAMPLES = [
 (81, ' جلسه سیترا   جلسه 49  از درس <a href="/course/101">طراحي الگوريتم ها گروه(1)</a> حذف شد', "جلسه 49", ALGO, 101, None, 49, None),
 (80, 'جلسه سیترا <a href="/citra/101/1001">جلسه مجازی 5 دی</a> به درس  طراحي الگوريتم ها گروه(1)  اضافه شد.', "جلسه مجازی 5 دی", ALGO, 101, 1001, None, "5 دی"),
 (80, 'جلسه سیترا <a href="/citra/101/1002">جلسه مجازی 30 آذر</a> به درس  طراحي الگوريتم ها گروه(1)  اضافه شد.', "جلسه مجازی 30 آذر", ALGO, 101, 1002, None, "30 آذر"),
 (82, 'جلسه سیترا <a href="/citra/102/1003">جلسه 34</a> در درس  جبرخطي گروه(1)  ویرایش شد', "جلسه 34", "جبرخطي گروه(1)", 102, 1003, 34, None),
 (6, 'تمرین <a href="/practice/103/1004">خلاصه نویسی کتاب </a> به درس  آشنايي باقانون اساسي جمهوري اسلامي ايران گروه(2)  اضافه شد', "خلاصه نویسی کتاب", "آشنايي باقانون اساسي جمهوري اسلامي ايران گروه(2)", 103, 1004, None, None),
 (8, 'تمرین <a href="/practice/104/1005">پروژه تحلیلگر لغوی</a> در درس  اصول طراحي كامپايلر گروه(1)  ویرایش شد', "پروژه تحلیلگر لغوی", COMPILER, 104, 1005, None, None),
 (30, 'محتوا  <a href="/content/105/1006">اسلایدهای فصل اول</a> به درس  مباحث ويژه1 گروه(1)  اضافه شد', "اسلایدهای فصل اول", "مباحث ويژه1 گروه(1)", 105, 1006, None, None),
 (32, 'محتوا  <a href="/content/106/1007">فیلم 05-09</a> در درس  اقتصاد مهندسي گروه(1)  ویرایش شد', "فیلم 05-09", "اقتصاد مهندسي گروه(1)", 106, 1007, None, None),
 (18, 'آزمون <a href="/exam/107/1008">آزمون اول</a> به درس  طراحي سيستم هاي ديجيتال گروه(1)  اضافه شد', "آزمون اول", DIGITAL, 107, 1008, None, None),
 (73, 'آزمون <a href="/exam/108/1009">پایان ترم</a> توسط استاد درس  سيگنال ها و سيستم ها گروه(1)  باز شد', "پایان ترم", SIGNAL, 108, 1009, None, None),
 (20, 'آزمون <a href="/exam/104/1010">اصول طراحی کامپایلرها(پایان ترم)</a> در درس  اصول طراحي كامپايلر گروه(1)  ویرایش شد', "اصول طراحی کامپایلرها(پایان ترم)", COMPILER, 104, 1010, None, None),
 (62, 'آزمون  پایان ترم  توسط استاد درس <a href="/course/108">سيگنال ها و سيستم ها گروه(1)</a> قفل شد', "پایان ترم", SIGNAL, 108, None, None, None),
 (19, 'آزمون  اصول طراحی کامپایلرها(پایان ترم)  از درس <a href="/course/104">اصول طراحي كامپايلر گروه(1)</a> حذف شد', "اصول طراحی کامپایلرها(پایان ترم)", COMPILER, 104, None, None, None),
]


def note_for(kind, raw):
    return process({"notificationId": 1, "operationTypeId": kind, "template": raw,
                    "createDateTime": "2026-12-25T21:22:50.97"}, BASE)


class ExtractTests(unittest.TestCase):
    def test_real_samples(self):
        self.assertEqual(len({s[0] for s in SAMPLES}), 12)
        for kind, raw, *expected in SAMPLES:
            with self.subTest(kind=kind):
                n = note_for(kind, raw)
                self.assertEqual([n.title, n.course, n.course_id, n.item_id,
                                  n.session_number, n.mentioned_date], expected)
                self.assertEqual(n.raw_template, raw)
                self.assertTrue(n.links[0].startswith(BASE + "/"))

    def test_creation_date_is_separate_from_mentioned_date(self):
        n = note_for(80, SAMPLES[2][1])
        self.assertEqual((n.date, n.mentioned_date), ("۱۴۰۵/۱۰/۰۴", "30 آذر"))

    def test_unknown_type_and_new_wording_are_not_guessed(self):
        for kind, raw in ((999, SAMPLES[1][1]), (80, "متنی با قالب دیگر")):
            n = note_for(kind, raw)
            self.assertEqual((n.title, n.course, n.mentioned_date), (None, None, None))
            self.assertEqual(n.raw_template, raw)


if __name__ == "__main__":
    unittest.main()
