"""Turn a raw notification into clean Persian text, links and a date."""
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urljoin, urlsplit

import jdatetime
from bs4 import BeautifulSoup

from app.extract import extract

# operationTypeId -> (category, action), verified from real notifications.
# Other IDs are kept and labelled as unknown.
OPERATIONS = {
    80: ("citra_session", "added"),
    81: ("citra_session", "deleted"),
    82: ("citra_session", "edited"),
    6: ("exercise", "added"),
    8: ("exercise", "edited"),
    18: ("exam", "added"),
    19: ("exam", "deleted"),
    20: ("exam", "edited"),
    62: ("exam", "locked"),
    73: ("exam", "opened"),
    30: ("content", "added"),
    32: ("content", "edited"),
}
CATEGORIES = {"citra_session": "جلسه سیترا", "exercise": "تمرین",
              "exam": "آزمون", "content": "محتوای درس"}
ACTIONS = {"added": "➕ {} اضافه شد", "deleted": "🗑 {} حذف شد",
           "edited": "✏️ {} ویرایش شد", "opened": "🔓 {} توسط استاد باز شد",
           "locked": "🔒 {} قفل شد"}
PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
BLOCK_TAGS = ["p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"]


@dataclass(frozen=True)
class Notification:
    id: int
    operation_type: int | None
    category: str         # "exam", "exercise", ... or "unknown"
    event: str            # the action: "added", "edited", ... or "unknown"
    label: str            # Persian label for category and action
    text: str
    links: tuple[str, ...]
    created_at: str       # original value from the API
    jalali_date: str
    raw_template: str
    # Filled only when the text or link really contains them
    course: str | None = None
    title: str | None = None
    session_number: int | None = None
    mentioned_date: str | None = None  # date written in the title, not creation date
    course_id: int | None = None
    item_id: int | None = None

    @property
    def date(self) -> str:
        return self.jalali_date.partition(" ")[0]

    @property
    def time(self) -> str:
        return self.jalali_date.partition(" ")[2]


def parse_template(html: str, base_url: str) -> tuple[str, tuple[str, ...]]:
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()

    links = []
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if href in ("", "#"):
            continue
        # Viana's links are router paths such as /course/1; the site lives under /lms
        app_path = urlsplit(base_url).path.rstrip("/")
        if (href.startswith("/") and not href.startswith("//")
                and not href.startswith(app_path + "/")):
            href = app_path + href
        url = urljoin(base_url.rstrip("/") + "/", href)
        if urlsplit(url).scheme in ("http", "https") and url not in links:
            links.append(url)

    # Line breaks only where the HTML has them, so inline tags don't split sentences
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for tag in soup.find_all(BLOCK_TAGS):
        tag.insert_before("\n")
        tag.append("\n")
    lines = (" ".join(line.split()) for line in soup.get_text().split("\n"))
    return "\n".join(line for line in lines if line), tuple(links)


def to_jalali(value: str) -> str:
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value or ""
    jalali = jdatetime.datetime.fromgregorian(datetime=moment)
    return jalali.strftime("%Y/%m/%d %H:%M").translate(PERSIAN_DIGITS)


def process(item: dict, base_url: str) -> Notification:
    operation = item.get("operationTypeId")
    category, event = OPERATIONS.get(operation, ("unknown", "unknown"))
    if category == "unknown":
        label = f"ℹ️ اعلان (نوع {operation})"
    else:
        label = ACTIONS[event].format(CATEGORIES[category])
    raw = item.get("template") or ""
    text, links = parse_template(raw, base_url)
    created = item.get("createDateTime") or ""
    return Notification(item["notificationId"], operation, category, event, label,
                        text, links, created, to_jalali(created), raw,
                        **extract(raw, category, event))
