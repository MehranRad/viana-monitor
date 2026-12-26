"""Structured fields from Viana's sentence templates. Missing values stay None."""
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

PREFIXES = {"citra_session": "جلسه سیترا", "exercise": "تمرین",
            "exam": "آزمون", "content": "محتوا"}
# action -> (words between title and course, words at the end)
SENTENCES = {"added": ("به درس", "اضافه شد"), "deleted": ("از درس", "حذف شد"),
             "edited": ("در درس", "ویرایش شد"),
             "opened": ("توسط استاد درس", "باز شد"),
             "locked": ("توسط استاد درس", "قفل شد")}
MONTHS = "فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند"
MENTIONED_DATE = re.compile(rf"(?<!\d)\d{{1,2}} (?:{MONTHS})(?![\w\u200c])")
MASK = "\x00"  # stands in for the link text while matching


def unify(text: str) -> str:
    # one character for one character, so positions still match the original
    return text.translate(str.maketrans("يك", "یک"))


def extract(raw: str, category: str, event: str) -> dict:
    soup = BeautifulSoup(raw or "", "html.parser")
    anchors = soup.find_all("a", href=True)
    linked, path = "", []
    if len(anchors) == 1:
        # The link marks one field exactly, even if it contains words like "در درس"
        linked = " ".join(anchors[0].get_text().split())
        path = urlsplit(anchors[0]["href"]).path.strip("/").split("/")
        anchors[0].string = f" {MASK} "
    sentence = " ".join(soup.get_text().split())

    fields = {}
    if path[:1] == ["lms"]:
        path = path[1:]
    if len(path) >= 2 and path[1].isdigit():
        fields["course_id"] = int(path[1])
        if len(path) == 3 and path[2].isdigit():
            fields["item_id"] = int(path[2])

    if category not in PREFIXES or event not in SENTENCES:
        return fields
    connector, verb = SENTENCES[event]
    match = re.fullmatch(
        rf"{PREFIXES[category]} (?P<title>.+?) {connector} (?P<course>.+?) {verb} ?\.?",
        unify(sentence))
    if not match:
        return fields
    for name in ("title", "course"):
        start, end = match.span(name)
        fields[name] = sentence[start:end].replace(MASK, linked)

    title = unify(fields["title"])
    session = re.fullmatch(r"جلسه (\d+)", title)
    if category == "citra_session" and session:
        fields["session_number"] = int(session.group(1))
    date = MENTIONED_DATE.search(title)
    if date:  # the text gives no year, so none is added
        fields["mentioned_date"] = date.group()
    return fields
