# AI calls: lesson summaries and Q&A. The AI only summarizes and answers questions;
# it never picks the course, week, or sections.
# AI_PROVIDER (chosen in `setup`) picks the service: "gemini" (google-genai SDK) or "anthropic" (Anthropic SDK).
import time

import config
import prompts
from textfix import clean_math, count_words, trim_to_words

# zyBooks lessons are usually 3,000-15,000 characters. Anything past this is cut off
# (with a note to the user) so one huge page can't blow up the request.
MAX_CONTENT_CHARS = 120_000

# Seconds to wait before each retry of a temporary error
RETRY_DELAYS = [3, 8, 20]


class SummarizerError(Exception):
    pass


def fit_content(content, limit=MAX_CONTENT_CHARS):
    """Returns (content, was_truncated)."""
    if len(content) <= limit:
        return content, False
    return content[:limit] + "\n\n[... reading truncated for length ...]", True


def _ask_gemini(prompt, system=None):
    from google import genai
    from google.genai import errors, types

    if not config.GEMINI_API_KEY:
        raise SummarizerError("Your Gemini API key is not set. Type `setup` to enter it.")
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    for attempt in range(len(RETRY_DELAYS) + 1):
        try:
            response = client.models.generate_content(
                model=config.MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    max_output_tokens=16_000,
                    # This app sends no tools, so turn off automatic function calling
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                ),
            )
            break
        except errors.APIError as e:
            # 429 (rate limit) and 5xx ("high demand") are usually temporary, so wait and retry
            temporary = e.code == 429 or (e.code or 0) >= 500
            if temporary and attempt < len(RETRY_DELAYS):
                time.sleep(RETRY_DELAYS[attempt])
                continue
            if isinstance(e, errors.ClientError) and e.code != 429:
                # Bad key, unknown model... not worth retrying
                if "api key" in (e.message or "").lower() or e.code in (401, 403):
                    raise SummarizerError("Gemini rejected your API key. Type `setup` to enter it again.") from e
                raise SummarizerError(f"Gemini rejected the request ({e.code}): {e.message}") from e
            raise SummarizerError(f"Gemini error ({e.code}): {e.message} Try again in a moment.") from e
    text = (response.text or "").strip()
    if not text:
        reason = response.candidates[0].finish_reason if response.candidates else "no candidates"
        raise SummarizerError(f"Gemini returned no text (finish reason: {reason})")
    return text


def _ask_anthropic(prompt, system=None):
    import anthropic

    if not config.ANTHROPIC_API_KEY:
        raise SummarizerError("Your Anthropic API key is not set. Type `setup` to enter it.")
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    kwargs = {"system": system} if system else {}
    try:
        response = client.beta.messages.create(
            model=config.MODEL,
            max_tokens=16_000,
            output_config={"effort": "medium"},
            # If a safety classifier declines, the API retries on a fallback model in the same call
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": prompt}],
            **kwargs,
        )
    except anthropic.AuthenticationError as e:
        raise SummarizerError("Anthropic rejected your API key. Type `setup` to enter it again.") from e
    except anthropic.NotFoundError as e:
        raise SummarizerError(f"Unknown model '{config.MODEL}'. Check MODEL in your .env file") from e
    except anthropic.RateLimitError as e:
        raise SummarizerError("Rate limited by Anthropic. Wait a minute and try again.") from e
    except anthropic.APIStatusError as e:
        raise SummarizerError(f"Anthropic error ({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise SummarizerError("Could not reach Anthropic. Check your internet connection.") from e

    if response.stop_reason == "refusal":
        raise SummarizerError("The model declined this request.")
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    if not text:
        raise SummarizerError(f"The model returned no text (stop reason: {response.stop_reason})")
    return text


PROVIDERS = {"gemini": _ask_gemini, "anthropic": _ask_anthropic}


def ask_model(prompt, system=None):
    provider = PROVIDERS.get(config.AI_PROVIDER)
    if provider is None:
        raise SummarizerError(f"AI_PROVIDER must be one of {', '.join(PROVIDERS)} (got '{config.AI_PROVIDER}')")
    return provider(prompt, system)


def summarize(record, word_count):
    """record is {"section", "title", "content"}. Returns (summary_text, was_truncated).

    The summary is never over word_count words. Models can't count exactly, so:
    far too short -> ask once for more; too long -> ask up to twice to shorten;
    still too long -> cut at the last full sentence that fits.
    """
    content, truncated = fit_content(record["content"])
    low = max(word_count * 9 // 10, 1) # Aim for 90-100% of the limit
    prompt = prompts.fill(prompts.SUMMARY_PROMPT, word_count=word_count, low=low,
                          section=record["section"], title=record["title"], content=content)
    text = clean_math(ask_model(prompt))

    if count_words(text) < low:
        retry = clean_math(ask_model(prompt + prompts.fill(prompts.EXPAND_NOTE, count=count_words(text),
                                                           low=low, word_count=word_count)))
        if count_words(retry) > count_words(text):
            text = retry

    for _ in range(2):
        if count_words(text) <= word_count:
            break
        text = clean_math(ask_model(prompts.fill(prompts.SHORTEN_PROMPT, count=count_words(text),
                                                 low=low, word_count=word_count, summary=text)))

    return trim_to_words(text, word_count), truncated


def answer(question, records, scope):
    """Q&A grounded only in the given cached lessons. records is a list of {"section", "title", "content"}.
    Returns (answer_text, truncated_sections)."""
    per_lesson = max(MAX_CONTENT_CHARS // max(len(records), 1), 20_000)
    parts, truncated = [], []
    for record in records:
        content, cut = fit_content(record["content"], per_lesson)
        if cut:
            truncated.append(record["section"])
        parts.append(f'<reading section="{record["section"]}" title="{record["title"]}">\n{content}\n</reading>')
    # question is filled before readings so text inside a reading can't be mistaken for a placeholder
    prompt = prompts.fill(prompts.QA_PROMPT, question=question, scope=scope, readings="\n\n".join(parts) or "(no readings cached for this)")
    return clean_math(ask_model(prompt, system=prompts.QA_SYSTEM)), truncated
