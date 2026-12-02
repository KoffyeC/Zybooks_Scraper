# Canvas API logic, moved here from scraper.py.
# The functions below are the same as in scraper.py. The only change is in
# get_sections_for_week: it takes the week as an argument instead of calling input().
import os # Reads CANVAS_BASE_URL and CANVAS_TOKEN from environment variables
import re # Finds week numbers and section numbers like 3.14 inside text

import requests # Sends web requests to the Canvas REST API

import config # noqa: F401  (importing config loads .env into the environment)


# The two courses this app knows how to open in zyBooks.
KNOWN_COURSES = ["Coding III", "Software Engineering"]


# Turn whatever the user typed into one of KNOWN_COURSES (or None).
# Same checks, in the same order, as the course_name checks at the bottom of scraper.py.
def resolve_course_name(text):
    text = (text or "").lower().strip()
    if not text:
        return None
    if "coding iii" in text or "coding three" in text or "coding 3" in text or "coding" in text:
        return "Coding III"
    if "software" in text or "engineering" in text or "software engineering" in text:
        return "Software Engineering"
    return None


# Send a GET request to Canvas and return ALL the results as one list.
# Canvas splits long lists into "pages". It tells us where the next page is
# in the response's "Link" header (requests turns it into response.links),
# so we keep asking for the next page until there isn't one.
# Returns None (after printing an error) if something goes wrong.
def canvas_get(endpoint, params=None):
    base_url = os.getenv("CANVAS_BASE_URL")
    token = os.getenv("CANVAS_TOKEN")

    if not base_url:
        print("Error: your Canvas web address is not set. Type `setup` to enter it (e.g. https://yourschool.instructure.com).")
        return None

    if not token:
        print("Error: your Canvas token is not set. Make one in Canvas under Account > Settings > New Access Token, then type `setup` to enter it.")
        return None

    headers = {"Authorization": f"Bearer {token}"}

    url = base_url.rstrip("/") + endpoint # rstrip("/") avoids a double slash like ".com//api"
    request_params = {"per_page": 100} # Ask for up to 100 results per page so there are fewer pages
    if params:
        request_params.update(params)

    results = []

    while url:
        try:
            response = requests.get(url, headers=headers, params=request_params, timeout=30)
        except requests.RequestException as error:
            print(f"Error: could not connect to Canvas ({error}).")
            return None

        if response.status_code == 401:
            print("Error: Canvas rejected your token (401). Type `setup` to enter a new token.")
            return None

        if not response.ok:
            print(f"Error: Canvas request failed with status {response.status_code} for {url}")
            if response.status_code in (403, 404) or response.status_code >= 500:
                print("Check your Canvas web address and token: type `setup` to fix them. "
                      "Use your school's Canvas address, e.g. https://yourschool.instructure.com")
            return None

        results.extend(response.json())

        # Go to the next page. The "next" url already has per_page etc. in it, so don't send params again.
        url = response.links.get("next", {}).get("url")
        request_params = None

    return results


# List all active Canvas courses (used by the `course` command with no argument).
def list_active_courses():
    return canvas_get("/api/v1/courses", {"enrollment_state": "active"})


# Check whether some text looks like the Coding III course.
# Matches things like "Coding III", "Coding 3", "coding three", "CSC 4400", "CSC-4400".
def looks_like_coding_three(text):
    text = (text or "").lower()
    if re.search(r"\bcoding\s*(iii|3|three)\b", text):
        return True
    if re.search(r"csc\s*-?\s*4400(?!\d)", text):
        return True
    return False


# Check whether some text looks like the Software Engineering course.
# Matches things like "Software Engineering", "CSC 3070", "CSC-3070".
def looks_like_software_engineering(text):
    text = (text or "").lower()
    if re.search(r"\bsoftware\s*engineering\b", text):
        return True
    if re.search(r"csc\s*-?\s*3070(?!\d)", text):
        return True
    return False


# Check whether some text matches the course we're looking for.
# which_course is either "Coding III" or "Software Engineering".
def course_matches(which_course, text):
    if which_course == "Coding III":
        return looks_like_coding_three(text)
    if which_course == "Software Engineering":
        return looks_like_software_engineering(text)
    return False


# Find a course (Coding III or Software Engineering) in my active Canvas courses.
# Checks the course name, the course code, and the original name
# (Canvas shows your nickname in "name" if you renamed the course).
def find_canvas_course(which_course):
    courses = canvas_get("/api/v1/courses", {"enrollment_state": "active"})
    if courses is None:
        return None # canvas_get already printed the error

    for course in courses:
        name = course.get("name")
        code = course.get("course_code")
        original_name = course.get("original_name")

        if course_matches(which_course, name) or course_matches(which_course, code) or course_matches(which_course, original_name):
            return course

    # Not found: show what Canvas DID return so it's easy to see why
    print(f"Error: {which_course} was not found in your active Canvas courses. Courses Canvas returned:")
    for course in courses:
        print(f"  - {course.get('name')} ({course.get('course_code')})")
    return None


# Check whether some text mentions a certain week, like "Week 5" or "week05".
# The \b stops "Week 5" from matching "Week 50".
def mentions_week(text, week):
    return re.search(rf"\bweek\s*0*{week}\b", (text or "").lower()) is not None


# Pull the zyBooks section numbers out of text and expand ranges.
# Example: "Week 5 Reading: Course zyBook: - 3.14, 3.15, 12.4, 4.1-4.5"
#   -> ["3.14", "3.15", "12.4", "4.1", "4.2", "4.3", "4.4", "4.5"]
def extract_sections(text):
    # Only look at the text after the word "zybook" (if it's there), so other numbers in the title are ignored
    zybook_position = text.lower().find("zybook")
    if zybook_position != -1:
        text = text[zybook_position:]

    sections = []

    # Matches one section like "3.14", or a range like "4.1-4.5", "4.1 - 4.5", "4.1–4.5" or "4.1-5"
    pattern = r"(\d+)\.(\d+)(?:\s*[-–—]\s*(?:(\d+)\.)?(\d+))?"

    for match in re.finditer(pattern, text):
        chapter, start, end_chapter, end = match.groups()

        if end is None:
            # A single section, like 3.14
            numbers = [f"{int(chapter)}.{int(start)}"]
        elif end_chapter is not None and int(end_chapter) != int(chapter):
            # A range across chapters (like 3.9-4.2) can't be expanded without knowing chapter sizes
            print(f"Warning: can't expand the range {match.group(0)} across chapters, so only its first and last sections are used.")
            numbers = [f"{int(chapter)}.{int(start)}", f"{int(end_chapter)}.{int(end)}"]
        else:
            # A range in the same chapter, like 4.1-4.5
            first = min(int(start), int(end))
            last = max(int(start), int(end))
            numbers = [f"{int(chapter)}.{n}" for n in range(first, last + 1)]

        for number in numbers:
            if number not in sections: # Skip duplicates
                sections.append(number)

    return sections


# Look through the course modules for the week's zyBooks reading and return its title.
# An item counts if it (or the module it's in) mentions the week,
# and its title mentions "zybook" and contains section numbers.
def find_zybooks_reading(course_id, week):
    # include[]=items asks Canvas to send each module's items along with the modules (fewer requests)
    modules = canvas_get(f"/api/v1/courses/{course_id}/modules", {"include[]": "items"})
    if modules is None:
        return None

    week_found = False

    for module in modules:
        module_is_this_week = mentions_week(module.get("name"), week)

        # Canvas leaves out "items" when a module has too many, so ask for them separately in that case
        items = module.get("items")
        if items is None:
            items = canvas_get(f"/api/v1/courses/{course_id}/modules/{module['id']}/items")
            if items is None:
                return None

        if module_is_this_week:
            week_found = True

        for item in items:
            title = item.get("title", "")

            if not (module_is_this_week or mentions_week(title, week)):
                continue

            week_found = True

            if "zybook" in title.lower() and extract_sections(title):
                return title

    if not week_found:
        print(f"Error: Week {week} was not found in the Canvas modules.")
    else:
        print(f"Error: Week {week} was found, but no zyBooks reading with section numbers was found in it.")
    return None


# Use Canvas to get the list of zyBooks sections for a week.
# which_course is either "Coding III" or "Software Engineering".
# Returns (reading_title, ["3.14", "4.1", ...]), or None if anything went wrong.
def get_sections_for_week(which_course, week):
    week = str(week).strip()

    if not week.isdigit():
        print("Error: please type the week as a number, like 5.")
        return None

    week = str(int(week)) # Turns "05" into "5"

    course = find_canvas_course(which_course)
    if course is None:
        return None

    print(f"Found Canvas course: {course.get('name')}")

    reading = find_zybooks_reading(course["id"], week)
    if reading is None:
        return None

    sections = extract_sections(reading)

    print()
    print("Canvas says you should study:")
    print(reading)
    print("Sections:", ", ".join(sections))
    print()

    return reading, sections
