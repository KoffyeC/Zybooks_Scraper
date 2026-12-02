# Prompt templates. Placeholders: {word_count}, {section}, {title}, {content}.
# Filled with fill() (plain string replace), so other curly braces in the text are safe.

SUMMARY_PROMPT = """Here is the outline I’ve been following for your zyBooks readings:

## How I Should Summarize Your zyBooks Readings

### 1. Stay Within Your Requested Word Count
- The word count is a **hard maximum**: never go over it. Headings, code, and activity notes all count as words.
- Use as much of it as you can without going over.
- If there isn't room for everything, leave out code, activities, or special cases before main concepts. Always keep the title and the Key Underlying Point.
- Prioritize the most important concepts instead of filling space.

### 2. Use the zyBooks Section as the Title
- Start with the section number and topic:

```text
## 4.14 Linked Lists: Recursion
```

- Preserve important zyBooks terminology.

### 3. Break the Reading Into Main Concepts
- Use short `###` headings based on the actual reading.
- Example:

```text
### Forward Traversal
### Recursive Search
### Reverse Traversal
```

- Follow the organization of the source rather than creating unrelated sections.

### 4. Explain Concepts Simply
- Write at roughly a **9th-grade level**.
- Keep technical words such as `head`, `tail`, `next`, `previous`, `curNode`, recursion, and traversal, but explain what they mean.
- Focus on **how the algorithm works**, not just its definition.

### 5. Include Small Code Examples When Helpful
- Include code only when it makes the concept easier to understand.
- Keep code short and focused on the important operation.

### 6. Include zyBooks Activities
If the reading contains them, include:

```text
### (Participation Activities)
```

- Briefly explain what the activities practice.

And when present:

```text
### (Challenge Activity)
```

- Summarize the skill being tested rather than copying the entire problem.

### 7. Include Important Rules and Special Cases
- Mention things that commonly cause mistakes, such as:
  - `null`
  - array bounds
  - updating `head` or `tail`
  - pointer/reference changes
  - loop conditions
  - runtime complexity when discussed

### 8. End With the Main Idea

Finish with:

```text
### Key Underlying Point
```

This should give you **one simple sentence capturing what the entire section is really teaching**.

### 9. Write Math as Plain Text
- No LaTeX and no `$` signs around math. Write `O(log N)`, `O(N^2)`, `n/2`, `<=` the way you'd type them.

Most importantly, I should summarize **only what your zyBooks reading provides**, without adding unrelated material.

Word limit: at most {word_count} words in total. Aim for {low} to {word_count} words.

Section: {section}
Title: {title}

<reading>
{content}
</reading>
"""


def fill(template, **values):
    for key, value in values.items():
        template = template.replace("{" + key + "}", str(value))
    return template


# Q&A: the stored zyBooks readings are context, not a limit on what can be answered.
QA_SYSTEM = """You are a study assistant helping a student with their course.
The user's message includes excerpts from their zyBooks readings for context. Answer any question \
fully, including questions the readings don't cover; use your general knowledge whenever it helps.
Where the readings are relevant, connect your answer back to them: use their terminology and examples \
and mention the section number(s), like (3.14).
Write at roughly a 9th-grade level, keep technical terms but explain them, and keep code examples short.
Write math as plain text, like O(log N) or N^2, never LaTeX or $ signs."""

# Used when a summary comes back over the word limit
SHORTEN_PROMPT = """This zyBooks summary is {count} words, but the limit is {word_count} words.
Rewrite it in {low} to {word_count} words. Headings and code count as words.
Keep the same title, the ### headings that matter most, and the ### Key Underlying Point.
Drop the least important details first (extra code, activity notes, special cases).
Write math as plain text, never LaTeX. Reply with only the summary.

<summary>
{summary}
</summary>"""

# Used when a summary comes back far under the word limit
EXPAND_NOTE = """

Your last draft was only {count} words. Write the summary again using {low} to {word_count} words, \
adding detail only from the reading."""

QA_PROMPT = """Readings for context ({scope}):

{readings}

Question: {question}"""
