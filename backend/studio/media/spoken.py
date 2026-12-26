"""Rewrite script text the way an American narrator would say it, before it reaches the voice.

Left alone, the voice reads 1962 as "nineteen hundred and sixty-two". Captions keep
the script's own spelling; only the words sent to the voice change.
"""
import re

ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
        "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
ORDINALS = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
# A four-digit number followed by one of these is a count, not a year.
COUNT_WORDS = {"points", "point", "fans", "people", "yards", "miles", "feet", "seats", "shots", "games", "wins", "dollars", "rebounds", "assists", "attendance"}
FRACTIONS = {"⅓": "a third", "⅔": "two thirds", "½": "a half", "¼": "a quarter", "¾": "three quarters"}
# Names the voice gets wrong, respelled so it says them right. Captions keep the real spelling.
# To check a respelling: voice._engine().tokenizer.phonemize(word, lang="en-us")
NAMES = {"Gehrig": "Gairig", "Koenig": "Kaynig", "Lazzeri": "La zairy", "Meusel": "Mewzle"}
# Don't space out initials: "N B A" comes out as "N B" and the word "a". Written plainly, NBA, PR and NFL are read correctly.
TERMS = [
    (r"\.com\b", " dot com"), (r"\bFT\b", "free throw"),
    (r"\bvs\.?(?=\s)", "versus"), (r"\bPa\.(?=\s|$)", "Pennsylvania"), (r"\bQ1\b", "first quarter"), (r"\bQ2\b", "second quarter"),
    (r"\bQ3\b", "third quarter"), (r"\bQ4\b", "fourth quarter"), (r"\bmin\.(?=\s|$)", "minutes"),
]


def words(n: int) -> str:
    """American style: 169 is "one hundred sixty-nine", with no "and"."""
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")
    if n < 1_000:
        return f"{ONES[n // 100]} hundred" + (f" {words(n % 100)}" if n % 100 else "")
    if n < 1_000_000:
        return f"{words(n // 1_000)} thousand" + (f" {words(n % 1_000)}" if n % 1_000 else "")
    return f"{words(n // 1_000_000)} million" + (f" {words(n % 1_000_000)}" if n % 1_000_000 else "")


def ordinal(n: int) -> str:
    text = words(n)
    head, sep, last = text.rpartition("-" if "-" in text else " ")
    if last in ORDINALS:
        last = ORDINALS[last]
    elif last.endswith("y"):
        last = last[:-1] + "ieth"
    else:
        last += "th"
    return f"{head}{sep}{last}"


def year(n: int) -> str:
    """1962 is "nineteen sixty-two", 1905 is "nineteen oh five", 2008 is "two thousand eight"."""
    if 2000 <= n <= 2009:
        return words(n)
    hi, lo = n // 100, n % 100
    if lo == 0:
        return f"{words(hi)} hundred"
    return f"{words(hi)} {'oh ' + ONES[lo] if lo < 10 else words(lo)}"


def _decimal(text: str) -> str:
    whole, _, frac = text.partition(".")
    return f"{words(int(whole))} point {' '.join(ONES[int(d)] for d in frac)}"


def _date(m: re.Match) -> str:
    out = f"{m.group(1)} {ordinal(int(m.group(2)))}"
    return out + (f", {year(int(m.group(3)))}" if m.group(3) else "")


def _year_or_count(m: re.Match) -> str:
    n = int(m.group(0))
    rest = m.string[m.end():].lstrip().split(" ", 1)[0].strip(".,;:!?").lower()
    if rest in COUNT_WORDS or m.string[max(m.start() - 1, 0)] == "$":
        return words(n)
    return year(n)


def respell(text: str, names: dict[str, str] | None = None) -> str:
    for name, sounds_like in {**NAMES, **(names or {})}.items():
        if len(sounds_like.split()) > len(name.split()) + 2:  # a note like "with a soft G as in..." would be read aloud
            continue
        text = re.sub(rf"\b{re.escape(name)}\b", sounds_like, text)
    return text


ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def roman(numeral: str) -> int:
    values = [ROMAN[c] for c in numeral]
    return sum(-v if i + 1 < len(values) and v < values[i + 1] else v for i, v in enumerate(values))


def normalize(text: str, names: dict[str, str] | None = None) -> str:
    text = respell(text, names)
    text = re.sub(r"\bSuper Bowl ([IVXLC]+)\b", lambda m: f"Super Bowl {roman(m.group(1))}", text)  # LI is fifty-one, not "lie"
    text = re.sub(r"\b([A-Z][a-z]+) (II|III|IV)\b", lambda m: f"{m.group(1)} the {['Second', 'Third', 'Fourth'][roman(m.group(2)) - 2]}", text)
    text = re.sub(r"(\d)\s*[–—]\s*(\d)", r"\1-\2", text)  # a score written 28–3 reads like one written 28-3
    for pattern, spoken in TERMS:
        text = re.sub(pattern, spoken, text)
    for glyph, spoken in FRACTIONS.items():
        text = re.sub(rf"(\d+)\s*{glyph}", lambda m: f"{m.group(1)} and {spoken}", text)
        text = text.replace(glyph, spoken)
    text = re.sub(rf"\b({MONTHS})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}})\b)?", _date, text)
    text = re.sub(r"\b(\d{1,2})(?:st|nd|rd|th)\b", lambda m: ordinal(int(m.group(1))), text)
    text = re.sub(r"\b((?:18|19|20)\d0)s\b", lambda m: year(int(m.group(1)))[:-1] + "ies" if year(int(m.group(1))).endswith("y") else year(int(m.group(1))) + "s", text)
    text = re.sub(r"\$(\d[\d,]*)", lambda m: f"{words(int(m.group(1).replace(',', '')))} dollars", text)
    text = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 percent", text)
    text = re.sub(r"\b(\d{1,3})-(\d{1,3})\b", r"\1 to \2", text)  # scores: 169-147
    text = re.sub(r"\b(\d+):(\d{2})\b", lambda m: f"{words(int(m.group(1)))} {words(int(m.group(2)))}" if int(m.group(1)) else f"{words(int(m.group(2)))} seconds", text)
    text = re.sub(r"\b(?:1[1-9]|20)\d{2}\b(?!,\d)", _year_or_count, text)  # years before 1800 too: "In 1648" was once read as a plain number
    text = re.sub(r"\b\d+\.\d+\b", lambda m: _decimal(m.group(0)), text)
    text = re.sub(r"\b\d{1,3}(?:,\d{3})+\b", lambda m: words(int(m.group(0).replace(",", ""))), text)
    text = re.sub(r"\b\d+\b", lambda m: words(int(m.group(0))), text)
    return re.sub(r"\s{2,}", " ", text).strip()
