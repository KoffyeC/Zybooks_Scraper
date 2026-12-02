# Small text tools used on what the AI sends back (and on questions sent to it):
#   count_words      counts words the way a reader would (markdown symbols don't count)
#   trim_to_words    last-resort cut so a summary is never over the word limit
#   clean_math       turns raw LaTeX like $O(\log N)$ into plain text like O(log N)
#   clean_question   finds and removes question marks before a question goes to the AI
import re

# ---------- word counting ----------

def count_words(text):
    """Words a reader sees: headings, prose, and code all count; '#', '-', '**', '=' etc. don't."""
    return sum(1 for token in text.split() if re.search(r"[A-Za-z0-9]", token))


def _cut_line(line, budget):
    """The longest start of `line` that ends on a full sentence and has at most `budget` words."""
    sentences = re.split(r"(?<=[.!?])\s+", line)
    kept, used = [], 0
    for sentence in sentences:
        n = count_words(sentence)
        if used + n > budget:
            break
        kept.append(sentence)
        used += n
    return " ".join(kept)


def trim_to_words(text, limit):
    """Cut text so count_words(result) <= limit, keeping whole lines/sentences and valid markdown."""
    if count_words(text) <= limit:
        return text
    out, used, in_code, fence_at = [], 0, False, 0
    for line in text.splitlines():
        n = count_words(line)
        if line.strip().startswith("```"):
            in_code = not in_code
            fence_at = len(out)
            if used + n <= limit:
                out.append(line)
                used += n
            continue
        if used + n <= limit:
            out.append(line)
            used += n
            continue
        if in_code:
            out = out[:fence_at] # Half a code example is worse than none, so drop the whole block
        else:
            part = _cut_line(line, limit - used)
            if part.strip():
                out.append(part)
        break
    # Don't leave a heading with nothing under it, or a code block that never closes
    while out and (out[-1].strip() == "" or out[-1].lstrip().startswith("#")):
        out.pop()
    if sum(1 for l in out if l.strip().startswith("```")) % 2:
        out.append("```")
    return "\n".join(out).rstrip()


# ---------- math cleanup ----------

_SYMBOLS = {
    "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠", "ne": "≠", "approx": "≈",
    "times": "×", "cdot": "·", "div": "÷", "pm": "±", "infty": "∞", "in": "∈", "notin": "∉",
    "rightarrow": "→", "to": "→", "leftarrow": "←", "Rightarrow": "⇒", "leftrightarrow": "↔",
    "ldots": "...", "cdots": "...", "dots": "...",
    "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉", "sum": "Σ", "prod": "Π",
    "Theta": "Θ", "theta": "θ", "Omega": "Ω", "omega": "ω", "alpha": "α", "beta": "β",
    "gamma": "γ", "delta": "δ", "Delta": "Δ", "lambda": "λ", "mu": "μ", "pi": "π", "sigma": "σ",
    "log": "log", "ln": "ln", "lg": "lg", "max": "max", "min": "min", "mod": "mod",
    "left": "", "right": "", ",": " ", ";": " ", ":": " ", "!": "", "quad": " ", "qquad": " ",
    "{": "{", "}": "}", "%": "%", "_": "_", "#": "#", "&": "&", "$": "$",
}
_SUPER_CHARS, _SUB_CHARS = "0123456789+-=()n", "0123456789+-=()"
_SUPER = str.maketrans(_SUPER_CHARS, "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ")
_SUB = str.maketrans(_SUB_CHARS, "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎")


def _script(body, table, chars, marker):
    """N^2 -> N², a_{10} -> a₁₀. Falls back to N^(k+1) when there's no small character for it."""
    if body and all(c in chars for c in body):
        return body.translate(table)
    return marker + body if len(body) == 1 else f"{marker}({body})"


def latex_to_text(math):
    s = math
    for _ in range(3): # Nested \frac{\text{a}}{b} etc. need a few passes
        s = re.sub(r"\\(?:text|mathrm|mathbf|mathit|textbf|textit|operatorname|mathcal)\{([^{}]*)\}", r"\1", s)
        s = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}",
                   lambda m: f"{m[1]}/{m[2]}" if len(m[1]) <= 2 and len(m[2]) <= 2 else f"({m[1]})/({m[2]})", s)
        s = re.sub(r"\\sqrt\{([^{}]*)\}", lambda m: "√" + (m[1] if len(m[1]) == 1 else f"({m[1]})"), s)
    s = re.sub(r"\\([A-Za-z]+|[,;:!{}%_#&$])", lambda m: _SYMBOLS.get(m[1], m[1]), s)
    s = re.sub(r"\^\{([^{}]*)\}|\^(\w)", lambda m: _script(m[1] or m[2], _SUPER, _SUPER_CHARS, "^"), s)
    s = re.sub(r"_\{([^{}]*)\}|_(\d)", lambda m: _script(m[1] or m[2], _SUB, _SUB_CHARS, "_"), s)
    s = s.replace("{", "").replace("}", "")
    return re.sub(r"[ \t]{2,}", " ", s).strip()


# Math the AI might write: $$...$$, \[...\], \(...\), or $...$ (not "$5 and $10")
_MATH = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|(?<![\w$])\$(?=\S)([^$\n]+?)(?<=\S)\$(?![\w$])", re.S)
_CODE = re.compile(r"(```.*?```|`[^`\n]*`)", re.S)


def clean_math(text):
    """Turn LaTeX math into readable plain text. Code blocks and `inline code` are left alone."""
    parts = _CODE.split(text)
    for i in range(0, len(parts), 2): # Even pieces are outside code
        parts[i] = _MATH.sub(lambda m: latex_to_text(next(g for g in m.groups() if g is not None)), parts[i])
        # Leftover commands written without $ around them, like O(N \log N)
        parts[i] = re.sub(r"\\(?:log|cdot|times|leq?|geq?|neq|infty|Theta|Omega|rightarrow|to)\b",
                          lambda m: _SYMBOLS[m[0][1:]], parts[i])
    return "".join(parts)


# ---------- questions ----------

def clean_question(text):
    """Find and remove question marks (and the extra spaces they leave) before the AI sees the question."""
    return re.sub(r"\s{2,}", " ", text.replace("?", "").replace("？", "")).strip()
