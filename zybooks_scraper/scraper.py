import sys
from playwright.sync_api import sync_playwright

# Claude (Opus 5.5): extra imports for the Canvas API part
import os # Reads CANVAS_BASE_URL and CANVAS_TOKEN from environment variables
import re # Finds week numbers and section numbers like 3.14 inside text
import requests # Sends web requests to the Canvas REST API

# Claude (Opus 5.5): load the logins and Canvas settings from study_assistant/.env
# (the same file the study assistant uses), so nothing secret is written in this file.
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent / "study_assistant" / ".env")

# Anything not in .env is typed in here (secret ones stay hidden) and only kept until the script ends.
from getpass import getpass
for _name, _question, _hidden in [
    ("CANVAS_BASE_URL", "Canvas web address (e.g. https://yourschool.instructure.com)", False),
    ("CANVAS_TOKEN", "Canvas access token", True),
    ("ZYBOOKS_EMAIL", "zyBooks email", False),
    ("ZYBOOKS_PASSWORD", "zyBooks password", True),
]:
    if not os.getenv(_name):
        os.environ[_name] = (getpass if _hidden else input)(f"{_question}: ").strip()


# Claude (Opus 5.5): fill in the zyBooks sign-in form with ZYBOOKS_EMAIL / ZYBOOKS_PASSWORD from .env.
# Returns False (after printing an error) if they aren't set.
def fill_zybooks_login(page):
    email = os.getenv("ZYBOOKS_EMAIL")
    password = os.getenv("ZYBOOKS_PASSWORD")
    if not email or not password:
        print("Error: ZYBOOKS_EMAIL and ZYBOOKS_PASSWORD must be set (type them when asked, or put them in study_assistant/.env)")
        return False

    # Locate the email type
    page.locator('input[type="email"]').fill(email)

    # Locate the password type
    page.locator('input[type="password"]').fill(password)
    return True


course_name = input("Which class would you like to access? If you would like to quit type 'q' or 'quit' ") # Takes a class input
course_name = course_name.lower().strip() # Sets the input to lowercase and strips it of access space.


# ---------------------------------------------------------------------------
# Claude (Opus 5.5): Canvas API helper functions.
# Everything from here down to "END of Claude's Canvas helpers" was written by Claude.
# ---------------------------------------------------------------------------

# Claude (Opus 5.5):
# Send a GET request to Canvas and return ALL the results as one list.
# Canvas splits long lists into "pages". It tells us where the next page is
# in the response's "Link" header (requests turns it into response.links),
# so we keep asking for the next page until there isn't one.
# Returns None (after printing an error) if something goes wrong.
def canvas_get(endpoint, params=None):
    base_url = os.getenv("CANVAS_BASE_URL")
    token = os.getenv("CANVAS_TOKEN")

    if not base_url:
        print("Error: CANVAS_BASE_URL is not set. Example: export CANVAS_BASE_URL=https://yourschool.instructure.com")
        return None

    if not token:
        print("Error: CANVAS_TOKEN is not set. Make one in Canvas under Account > Settings > New Access Token.")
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
            print("Error: Canvas rejected your token (401). Check that CANVAS_TOKEN is correct and not expired.")
            return None

        if not response.ok:
            print(f"Error: Canvas request failed with status {response.status_code} for {url}")
            return None

        results.extend(response.json())

        # Go to the next page. The "next" url already has per_page etc. in it, so don't send params again.
        url = response.links.get("next", {}).get("url")
        request_params = None

    return results


# Claude (Opus 5.5):
# Check whether some text looks like the Coding III course.
# Matches things like "Coding III", "Coding 3", "coding three", "CSC 4400", "CSC-4400".
def looks_like_coding_three(text):
    text = (text or "").lower()
    if re.search(r"\bcoding\s*(iii|3|three)\b", text):
        return True
    if re.search(r"csc\s*-?\s*4400(?!\d)", text):
        return True
    return False


# Claude (Opus 5.5):
# Check whether some text looks like the Software Engineering course.
# Matches things like "Software Engineering", "CSC 3070", "CSC-3070".
def looks_like_software_engineering(text):
    text = (text or "").lower()
    if re.search(r"\bsoftware\s*engineering\b", text):
        return True
    if re.search(r"csc\s*-?\s*3070(?!\d)", text):
        return True
    return False


# Claude (Opus 5.5):
# Check whether some text matches the course we're looking for.
# which_course is either "Coding III" or "Software Engineering".
def course_matches(which_course, text):
    if which_course == "Coding III":
        return looks_like_coding_three(text)
    if which_course == "Software Engineering":
        return looks_like_software_engineering(text)
    return False


# Claude (Opus 5.5):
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


# Claude (Opus 5.5):
# Check whether some text mentions a certain week, like "Week 5" or "week05".
# The \b stops "Week 5" from matching "Week 50".
def mentions_week(text, week):
    return re.search(rf"\bweek\s*0*{week}\b", (text or "").lower()) is not None


# Claude (Opus 5.5):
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


# Claude (Opus 5.5):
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


# Claude (Opus 5.5):
# Ask which week to study, then use Canvas to get the list of zyBooks sections for that week.
# which_course is either "Coding III" or "Software Engineering".
# Returns a list like ["3.14", "4.1", ...], or None if anything went wrong.
def get_sections_for_week(which_course):
    week = input("Which Canvas week would you like to study? (for example 5) ").strip()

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

    return sections

# ---------------------------------------------------------------------------
# END of Claude's Canvas helpers
# ---------------------------------------------------------------------------


# Access the coding three class
def coding_three(playwright):
    # Claude (Opus 5.5): get the week's sections from Canvas first, so the browser
    # only opens if Canvas actually found a reading.
    sections = get_sections_for_week("Coding III")
    if not sections:
        return

    browser = playwright.chromium.launch(headless=True, slow_mo = 500) # Creates a new browser
    page = browser.new_page() # Creates a new page
    page.goto("https://www.zybooks.com/") # Go to the link

    # Look for the zybooks sign in button:
    page.get_by_role("link", name="Sign In", exact = True).click() # Click the sign-in button

    # Type the email and password from .env
    if not fill_zybooks_login(page):
        browser.close()
        return

    # Press the sign-in button:
    page.get_by_role("button", name = "Sign In").click()

    # Access the link to the coding three class
    coding_three_link = page.locator('a[href="/zybook/CUWCSC4400KelloggFall2026"]')
    coding_three_link.click()

    # View the chapters within that class
    view_chapters = page.get_by_role("link", name = "View content explorer", exact=True)
    view_chapters.click()

    # Locate all the chapter text
    chapters = page.locator('h4')

    # Wait for the first chapters element to appear before moving onto the next line of code.
    chapters.first.wait_for()

    # Print all the lessons for every chapter from this class.
    # Claude (Opus 5.5): changed this loop to only print lessons whose number (like "3.14")
    # is in the Canvas sections list. The exact match means "3.1" won't match "3.14".
    printed_sections = []
    for chapter in chapters.all():
        heading = chapter.inner_text()
        match = re.match(r"\s*(\d+)\.(\d+)\b", heading) # The lesson number at the start of the heading
        if match:
            lesson_number = f"{int(match.group(1))}.{int(match.group(2))}"
            if lesson_number in sections:
                print(heading)
                printed_sections.append(lesson_number)

    # Claude (Opus 5.5): say which Canvas sections didn't show up on the zyBooks page
    missing = [section for section in sections if section not in printed_sections]
    if missing:
        print("These sections were not found on the zyBooks page:", ", ".join(missing))



# Access the software engineering class
def software_engineering(playwright):
    # Claude (Opus 5.5): get the week's sections from Canvas first, so the browser
    # only opens if Canvas actually found a reading.
    sections = get_sections_for_week("Software Engineering")
    if not sections:
        return

    browser = playwright.chromium.launch(headless=True, slow_mo=1000) # Create a new browser
    page = browser.new_page() #Create a new page
    page.goto("https://www.zybooks.com/") # Go to the link

    # Look for the zybooks sign in button:
    page.get_by_role("link", name="Sign In", exact = True).click() # Click the sign-in button

    # Type the email and password from .env
    if not fill_zybooks_login(page):
        browser.close()
        return

    # Press the sign-in button:
    page.get_by_role("button", name = "Sign In").click()

    # Access the link to the coding three class
    software_engineering_link = page.locator('a[href="/zybook/CUWCSC3070KelloggFall2026"]')
    software_engineering_link.click()

    # View the chapters within that class
    view_chapters = page.get_by_role("link", name = "View content explorer", exact=True)
    view_chapters.click()

    # Locate all the chapter text
    chapters = page.locator('h4')

    # Wait for the first chapters element to appear before moving onto the next line of code.
    chapters.first.wait_for()


    # Once it grabs all the lessons, will go into each zybook and copy the material from the lessons into a string.
    # Next, using the A.I. I want it to look into each element in the array, grab a lesson content, summarize and print it out.
    def grab_lesson_content(lesson_content):
        lessons = []
        for les in lesson_content:
            # Find that 'les' in the zybook, click its link and copy its material, storing that material in lessons.
            lessons.append(les)



    # Print all the lessons for every chapter from this class.
    # Claude (Opus 5.5): changed this loop to only print lessons whose number (like "3.14")
    # is in the Canvas sections list. The exact match means "3.1" won't match "3.14".
    printed_sections = []
    for chapter in chapters.all():
        heading = chapter.inner_text()
        match = re.match(r"\s*(\d+)\.(\d+)\b", heading) # The lesson number at the start of the heading
        if match:
            lesson_number = f"{int(match.group(1))}.{int(match.group(2))}"
            if lesson_number in sections:
                print(heading)
                printed_sections.append(lesson_number)

    grab_lesson_content(printed_sections)

    # Claude (Opus 5.5): say which Canvas sections didn't show up on the zyBooks page
    missing = [section for section in sections if section not in printed_sections]
    if missing:
        print("These sections were not found on the zyBooks page:", ", ".join(missing))




    # Create a string arrayList of that many number of lessons.
    # Next, I want zybooks to go into each one, and store all the text content including participation activities, challenges, notes, coding problems, etc. in it.
    # Then, using A.I. I want it to pull the information from the arraylist
    # Then draft up for me a summary for each lesson.




# This is what is needed to run the playwright code
with sync_playwright() as playwright:
    # If the user types anything related to coding three, run the coding three function
    if "coding iii" in course_name or "coding three" in course_name or "coding 3" in course_name or "coding" in course_name:
        coding_three(playwright)

    # If the user types anything related to software engineering, run the coding three function
    elif "software" in course_name or "engineering" in course_name or "software engineering" in course_name:
        software_engineering(playwright)

    # If the user types "quit" or "q", quit the program
    elif "quit" in course_name or "q" in course_name:
        print("You have quit")
        sys.exit()

    # If all the other conditionals fail, run the appropriate print statement.
    else:
        print("There is no course with that associated with that name.")