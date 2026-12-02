# zyBooks browser logic, moved here from scraper.py.
# The sign-in clicks, course link click, "View content explorer" click, and the
# h4 lesson matching are the same steps as coding_three()/software_engineering().
# Changes (approved): the two functions are merged into one that takes the course,
# the email/password come from .env, and the login is saved to data/auth_state.json
# so the next run can skip signing in.
import re

from playwright.sync_api import sync_playwright

import config

AUTH_STATE_PATH = config.DATA_DIR / "auth_state.json"

# Each course's zyBook link and slow_mo value, copied from scraper.py.
ZYBOOKS_COURSES = {
    "Coding III": {"href": "/zybook/CUWCSC4400KelloggFall2026", "slow_mo": 500},
    "Software Engineering": {"href": "/zybook/CUWCSC3070KelloggFall2026", "slow_mo": 1000},
}


class ZyBooksError(Exception):
    pass


# The lesson number at the start of an h4 heading, like "3.14" from "3.14 Linked lists".
# Returns None if the heading doesn't start with a number.
def lesson_number_from_heading(heading):
    match = re.match(r"\s*(\d+)\.(\d+)\b", heading)
    if not match:
        return None
    return f"{int(match.group(1))}.{int(match.group(2))}"


class ZyBooksSession:
    """Opens a browser, logs in, and goes to the course's content explorer.

    Use it with `with`, so the browser always closes:
        with ZyBooksSession("Coding III") as zb:
            matches, missing = zb.match_lessons(["3.14", "3.15"])
    """

    def __init__(self, which_course, headless=None):
        if which_course not in ZYBOOKS_COURSES:
            raise ZyBooksError(f"No zyBooks link is set up for {which_course}. Known courses: {', '.join(ZYBOOKS_COURSES)}")
        self.which_course = which_course
        self.course = ZYBOOKS_COURSES[which_course]
        self.headless = config.HEADLESS if headless is None else headless
        self._playwright = None
        self.browser = None
        self.context = None
        self.page = None

    def __enter__(self):
        self._playwright = sync_playwright().start()
        try:
            self.open_content_explorer()
        except Exception:
            self.close()
            raise
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def close(self):
        try:
            if self.browser:
                self.browser.close()
        finally:
            if self._playwright:
                self._playwright.stop()
            self._playwright = None
            self.browser = None

    def open_content_explorer(self):
        self.browser = self._playwright.chromium.launch(headless=self.headless, slow_mo=self.course["slow_mo"]) # Creates a new browser

        # Reuse the saved login if there is one
        if AUTH_STATE_PATH.exists():
            self.context = self.browser.new_context(storage_state=str(AUTH_STATE_PATH))
        else:
            self.context = self.browser.new_context()
        self.context.set_default_timeout(30_000)

        page = self.context.new_page() # Creates a new page
        self.page = page
        page.goto("https://www.zybooks.com/") # Go to the link

        # Look for the zybooks sign in button:
        page.get_by_role("link", name="Sign In", exact=True).click() # Click the sign-in button

        # If the saved login still works, zyBooks goes straight to the library and the course link shows up.
        # Otherwise the sign-in form shows up. Wait for whichever comes first.
        email_box = page.locator('input[type="email"]')
        course_link = page.locator(f'a[href="{self.course["href"]}"]')
        email_box.or_(course_link).first.wait_for()

        if email_box.is_visible():
            if not config.ZYBOOKS_EMAIL or not config.ZYBOOKS_PASSWORD:
                raise ZyBooksError("Your zyBooks email and password are not set. Type `setup` to enter them.")

            # Locate the email type
            email_box.fill(config.ZYBOOKS_EMAIL)

            # Locate the password type
            page.locator('input[type="password"]').fill(config.ZYBOOKS_PASSWORD)

            # Press the sign-in button:
            page.get_by_role("button", name="Sign In").click()

        # Access the link to the class
        course_link.click()

        # Logged in now, so save the session for next time
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.context.storage_state(path=str(AUTH_STATE_PATH))

        # View the chapters within that class
        view_chapters = page.get_by_role("link", name="View content explorer", exact=True)
        view_chapters.click()

        # Wait for the first chapters element to appear before moving onto the next line of code.
        page.locator('h4').first.wait_for()
        self.content_explorer_url = page.url

    # Find the h4 lessons whose number (like "3.14") is in the Canvas sections list.
    # The exact match means "3.1" won't match "3.14".
    # Returns (matches, missing): matches is a list of {"section", "title"} in page order,
    # missing is the Canvas sections that didn't show up on the zyBooks page.
    def match_lessons(self, sections):
        chapters = self.page.locator('h4') # Locate all the chapter text
        matches = []
        found = []
        for chapter in chapters.all():
            heading = chapter.inner_text()
            lesson_number = lesson_number_from_heading(heading)
            if lesson_number and lesson_number in sections:
                matches.append({"section": lesson_number, "title": heading.strip()})
                found.append(lesson_number)

        missing = [section for section in sections if section not in found]
        return matches, missing

    # Open one lesson by clicking its h4, scrape its text, then go back to the content explorer.
    # Returns {"section", "title", "content"}. Raises on failure (extract_lessons catches it).
    def extract_lesson(self, section):
        page = self.page
        heading = None
        for chapter in page.locator('h4').all():
            if lesson_number_from_heading(chapter.inner_text()) == section:
                heading = chapter
                break
        if heading is None:
            raise ZyBooksError(f"{section} was not found on the zyBooks page")

        step = "opening the lesson"
        try:
            heading.click()
            page.wait_for_url("**/chapter/**/section/**")
            step = "waiting for the lesson content to load"
            page.locator(CONTENT_CONTAINER).first.wait_for()
            page.locator("h1").first.wait_for()
            step = "reading the lesson text"
            # Activities finish rendering after the container appears; scroll down so lazy parts load too
            page.wait_for_timeout(1500)
            page.mouse.wheel(0, 100_000)
            page.wait_for_timeout(1000)

            title = page.locator("h1").first.inner_text().strip()
            content = clean_text(page.evaluate(EXTRACT_JS, CONTENT_CONTAINER))
            if not content:
                raise ZyBooksError("the lesson page loaded but no text was found")
            return {"section": section, "title": title, "content": content, "url": page.url}
        except Exception as error:
            raise ZyBooksError(f"timed out or failed while {step}: {str(error).splitlines()[0]}") from error
        finally:
            self.back_to_content_explorer()

    def back_to_content_explorer(self):
        page = self.page
        if page.url == self.content_explorer_url:
            return
        try:
            page.go_back()
            page.locator('h4').first.wait_for(timeout=10_000)
        except Exception:
            page.goto(self.content_explorer_url)
            page.locator('h4').first.wait_for()

    # Extract several lessons. Each lesson gets one retry (zyBooks pages are sometimes slow),
    # and one failure doesn't stop the batch.
    # Yields (section, record, error) where exactly one of record/error is None.
    def extract_lessons(self, sections, attempts=2):
        for section in sections:
            for attempt in range(1, attempts + 1):
                try:
                    yield section, self.extract_lesson(section), None
                    break
                except Exception as error:
                    if attempt == attempts or "not found on the zyBooks page" in str(error):
                        yield section, None, str(error).splitlines()[0]
                        break


# The lesson body on a zyBooks section page
CONTENT_CONTAINER = ".section-content-resources-container"

# Parts of the page that aren't lesson content: buttons, icons, feedback links,
# and the animation's visual frames/captions (its full "assistive-text" description is kept instead).
SKIP_SELECTORS = ", ".join([
    "button", "nav", "header", "footer", "script", "style", "svg", "input",
    ".zb-icon", ".material-symbols-outlined", ".material-icons",
    ".zb-feedback", ".title-bar-chevron-container",
    ".animation-canvas", ".animation-controls", ".captions-expandable",
    ".ace_gutter",                                  # line numbers next to code
    ".activity-watermark",                          # internal activity id like 769626.5795350.qx3zqy7
    ".zyante-progression-status-bar", ".chevron-container", # challenge level markers 1 2 3 4 5
])

# Hide the skipped parts with a stylesheet, read the container's innerText
# (innerText leaves out hidden elements and keeps line breaks), then remove the stylesheet.
EXTRACT_JS = """(selector) => {
  const container = document.querySelector(selector);
  if (!container) return "";
  const style = document.createElement("style");
  style.textContent = `""" + SKIP_SELECTORS + """ { display: none !important; }`;
  document.head.appendChild(style);
  try {
    return container.innerText;
  } finally {
    style.remove();
  }
}"""


def clean_text(text):
    text = (text or "").replace("\xa0", " ").replace("​", "")
    lines = [line.rstrip() for line in text.splitlines()]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text) # At most one blank line in a row
    return text.strip()
