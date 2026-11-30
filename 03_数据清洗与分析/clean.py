"""Transform raw HN HTML into one analytical row per technology hiring post."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import re
import unicodedata

from bs4 import BeautifulSoup
import jieba
import pandas as pd

HERE = Path(__file__).resolve().parent
RAW = HERE.parent / "02_数据采集与溯源" / "raw_data.csv"
STOP = set("about after also and are can company from full have hiring looking more our out role team the their this time work with you your".split())
SKILLS = {
    "Python": r"python", "TypeScript": r"typescript", "JavaScript": r"javascript",
    "React": r"react(?:\.js| native)?", "SQL": r"sql", "PostgreSQL": r"postgres(?:ql)?",
    "Kubernetes": r"kubernetes|k8s", "Docker": r"docker", "AWS": r"aws",
    "GCP": r"gcp|google cloud", "Azure": r"azure", "Go": r"golang|go(?=\s*[,/|])",
    "Rust": r"rust", "Java": r"java", "C++": r"c\+\+", "C#": r"c\#",
    "Node.js": r"node\.?js", "Next.js": r"next\.?js", "Linux": r"linux",
    "Terraform": r"terraform", "Redis": r"redis", "Kafka": r"kafka",
    "Swift": r"swift", "PyTorch": r"pytorch", "LLM": r"llms?|large language models?",
    "CI/CD": r"ci\s*/\s*cd", "FastAPI": r"fastapi", "Ruby": r"ruby(?: on rails)?",
    "Distributed Systems": r"distributed systems", "RAG": r"rag\b|retrieval[- ]augmented generation",
}
SKILL_PATTERNS = {k: re.compile(rf"(?<![\w])(?:{v})(?![\w])", re.I) for k, v in SKILLS.items()}
TECH_TITLE = re.compile(r"\b(?:engineers?|engineering|developers?|programmers?|devops|sre|scientists?|data analysts?|architects?|cto|ciso|full[- ]?stack|sysadmin|software development|mlops|technical lead|security researchers?|research scientists?)\b", re.I)
ROLE_PATTERNS = [
    ("AI / ML", r"\b(?:ai|ml|llm|machine learning|applied ai|deep learning|mlops|nlp|computer vision|applied scientist|research scientist)\b.{0,32}\b(?:engineers?|engineering|developers?|scientists?|researchers?|research|leads?|positions?|roles?|platform)\b|\b(?:engineers?|scientists?|researchers?)\s*[-,/(–—:]?\s*(?:ai|ml|llm|machine learning)\b|\b(?:applied|research) scientist\b"),
    ("数据工程", r"\b(?:data (?:platform|infrastructure|warehouse|engineers?|engineering|scientists?|analysts?)|analytics engineers?)\b"),
    ("平台与安全", r"\b(?:devops|sre|site reliability|infrastructure engineers?|platform engineers?|security engineers?|cloud engineers?|systems engineers?)\b"),
    ("前端与全栈", r"\b(?:front[- ]?end|full[- ]?stack|mobile engineers?|ios engineers?|android engineers?)\b"),
    ("后端与通用软件", r"\b(?:back[- ]?end|software engineers?|software developers?|product engineers?|founding engineers?|web developers?)\b"),
]
ROLES = [(label, re.compile(pattern, re.I)) for label, pattern in ROLE_PATTERNS]
MODES = [
    ("混合", re.compile(r"\bhybrid\b", re.I)),
    ("现场", re.compile(r"\b(?:on[- ]?site|in[- ]person|in[- ]office|no remote)\b", re.I)),
    ("远程", re.compile(r"\bremote(?:ly)?\b", re.I)),
]
US = re.compile(r"\b(?:USA|United States|U\.S\.(?:A\.)?|US(?=\b)|NYC|New York|San Francisco|Bay Area|Seattle|Boston|Austin|Chicago|Los Angeles|California|Denver|Washington DC|Palo Alto|Brooklyn|San Mateo|Mountain View|Redwood City|Sunnyvale|SF(?=\b))\b")
OTHER_DOLLAR = r"CAD|AUD|NZD|SGD|HKD|MXN|C\$|CA\$|A\$|AU\$|\bCanada\b|\bAustralia\b|\bSingapore\b"
MONEY = r"(?:US\$|USD\s*|\$)"
AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|\d{2,6})(?:\.\d+)?"
PAY = re.compile(rf"(?<![\w$])(?P<c1>{MONEY})\s*(?P<a>{AMOUNT})\s*(?P<k1>[kK])?\b(?:\s*(?:[-–—]{{1,2}}|to)\s*(?P<c2>{MONEY})?\s*(?P<b>{AMOUNT})\s*(?P<k2>[kK])?\b)?", re.I)
YEARS = re.compile(r"\b(\d{1,2})(?:\s*[-–]\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?)(?:\s+(?:of\s+)?(?:relevant\s+|professional\s+|industry\s+|hands-on\s+|work\s+|software\s+|engineering\s+){0,3}experience|\s+(?:building|working|developing|shipping|writing))\b", re.I)


def plain_text(body):
    soup = BeautifulSoup(body, "html.parser")
    for link in soup.select("a"):
        if link.get_text(strip=True).startswith(("https://", "http://", "mailto:")):
            link.decompose()
    for tag in soup.select("br"):
        tag.replace_with("\n")
    for tag in soup.select("p,div,li,pre"):
        tag.insert_before("\n")
    return "\n".join(
        re.sub(r"\s+", " ", unicodedata.normalize("NFKC", line)).strip()
        for line in soup.get_text().splitlines() if line.strip()
    )


def classify(text):
    lines = text.splitlines()
    header = lines[0][:420]
    evidence = [header]
    for line in lines[1:]:
        if len(line) <= 155 or re.search(r"\b(?:hiring|looking for|seek(?:ing)?|open roles?|as an?)\b", line, re.I):
            evidence.append(line[:250])
    # A generic use of "backend" alone does not qualify a post.
    if not TECH_TITLE.search(" ".join(evidence)) or len(text) < 65:
        return None, None
    # Use short, role-like lines and hiring statements for category selection.
    role_lines = [line for line in evidence if TECH_TITLE.search(line)]
    # First-line pipes distinguish title slots from the company name and location.
    role_lines[:1] = [part for part in role_lines[0].split("|") if TECH_TITLE.search(part)] or role_lines[:1]
    for label, pattern in ROLES:
        for line in role_lines:
            match = pattern.search(line)
            if match:
                return label, match.group(0)
    return "其他技术岗位", TECH_TITLE.search(" ".join(evidence)).group(0)


def work_mode(text):
    lines = text.splitlines()
    headline = " ".join(lines[:2])[:360]
    source = headline if any(rule.search(headline) for _, rule in MODES) else " ".join(lines[:5])[:700]
    matches = [label for label, rule in MODES if rule.search(source)]
    if re.search(r"\b(?:no|not|non[- ]?)\s*remote\b", source, re.I):
        matches = [mode for mode in matches if mode != "远程"]
    if "混合" in matches:
        return "混合"
    if len(matches) > 1:
        return "多种方式"
    return matches[0] if matches else "未明确"


def salary(text):
    matches = []
    header = text.splitlines()[0][:420]
    for line in text.splitlines():
        for match in PAY.finditer(line):
            before = line[max(0, match.start() - 44):match.start()]
            after = line[match.end():match.end() + 36]
            near = before + match.group(0) + after
            if re.search(OTHER_DOLLAR, line, re.I):
                continue
            if not (re.search(r"\bUSD\b|US\$", near, re.I) or
                    (US.search(header) and not re.search(OTHER_DOLLAR, header, re.I))):
                continue
            if re.search(r"\b(?:up to|starting at|raised|funding|valued at|series [a-d]|stipend|sign[- ]on|revenue|budget|bonus of|total compensation|ote)\s*[:~ ]*$", before, re.I):
                continue
            if re.search(r"\b(?:funding|revenue|arr|sign[- ]on|total compensation|ote|stipend|trial|bake-off|1099|convert to)\b", line, re.I):
                continue
            if re.match(r"\s*(?:\+\s*(?:$|/)|[mMbB]\b|[-–—]|to\s+|/(?:hr|h|mo|month|week|day)\b|(?:per|a)\s*(?:hour|month|week|day)\b|hourly\b|monthly\b|weekly\b)", after, re.I):
                continue

            def amount(value, suffix):
                return round(float(value.replace(",", "")) * (1000 if suffix else 1))
            end = match.group("b")
            low = amount(match.group("a"), match.group("k1") or (match.group("k2") if end and len(match.group("a")) <= 3 else None))
            high = amount(end, match.group("k2") or (match.group("k1") if len(end) <= 3 else None)) if end else low
            # Single figures require a nearby annual pay cue to avoid identifying unrelated prices.
            cue = re.search(r"\b(?:salari(?:es)|salary|compensation|base pay|base salary|annual|yearly|per year|\/yr)\b", near, re.I)
            if not end and (not cue or re.search(r"\bfrom\s*[:~ ]*$", before, re.I)):
                continue
            if 40_000 <= low <= high <= 800_000:
                matches.append((low, high, match.group(0).strip()))
    unique = {(low, high) for low, high, _ in matches}
    if len(unique) == 1:
        return matches[0]
    return None, None, ""


def experience(text):
    counts = {int(m) for m in YEARS.findall(text) if 0 < int(m) <= 20}
    return next(iter(counts)) if len(counts) == 1 else None


def get_skills(text):
    tokens = set(re.findall(r"[a-z0-9+#.-]+", text.casefold())) - STOP
    # HN posts are mostly English, so jieba only handles the CJK segments.
    for chunk in re.findall(r"[\u3400-\u9fff]+", text):
        tokens.update(word for word in jieba.lcut(chunk) if len(word) > 1 and word not in STOP)
    searchable = text.replace("’", "'")
    skills = [label for label, rule in SKILL_PATTERNS.items() if rule.search(searchable)]
    return ";".join(skills), len(tokens)


def clean(paths):
    source = pd.concat([pd.read_csv(p, dtype={"post_id": "string", "thread_id": "string"})
                        for p in paths], ignore_index=True)
    source["posted_at_utc"] = pd.to_datetime(source["posted_at_utc"], utc=True, errors="coerce")
    counts = Counter(raw_rows=len(source), empty_after_html=0, same_month_exact_text=0,
                     without_tech_signal=0)
    counts["missing_required"] = int(source[["post_id", "posted_at_utc", "html_body", "thread_month"]].isna().any(axis=1).sum())
    source = source.dropna(subset=["post_id", "posted_at_utc", "html_body", "thread_month"])
    counts["duplicate_ids"] = int(source.duplicated("post_id", keep="last").sum())
    source = source.drop_duplicates("post_id", keep="last")
    results = []
    seen = set()
    for record in source.itertuples(index=False):
        text = plain_text(record.html_body)
        if not text:
            counts["empty_after_html"] += 1
            continue
        signature = (record.thread_month, re.sub(r"\W+", "", text.casefold()))
        if signature in seen:
            counts["same_month_exact_text"] += 1
            continue
        seen.add(signature)
        category, evidence = classify(text)
        if not category:
            counts["without_tech_signal"] += 1
            continue
        low, high, pay_evidence = salary(text)
        skills, tokens = get_skills(text)
        experience_years = experience(text)
        results.append({
            "post_id": record.post_id, "post_url": record.post_url,
            "thread_month": record.thread_month, "posted_at_utc": record.posted_at_utc.isoformat(),
            "category": category, "category_evidence": evidence, "work_mode": work_mode(text),
            "salary_low_usd": low, "salary_high_usd": high,
            "salary_mid_usd": (low + high) / 2 if low else None, "salary_evidence": pay_evidence,
            "experience_min_years": experience_years, "skills": skills, "unique_tokens": tokens,
        })
    if not results:
        raise ValueError("No valid technology hiring posts after cleaning")
    output = pd.DataFrame(results).sort_values(["thread_month", "posted_at_utc", "post_id"])
    for field in ("salary_low_usd", "salary_high_usd", "experience_min_years"):
        output[field] = output[field].astype("Int64")
    counts["clean_rows"] = len(output)
    return output, counts


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="*", type=Path)
    args = parser.parse_args()
    data, counts = clean(args.inputs or [RAW])
    data.to_csv(HERE / "clean_data.csv", index=False, encoding="utf-8-sig")
    (HERE / "cleaning_audit.json").write_text(json.dumps(counts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(counts, ensure_ascii=False))
    data.info()


if __name__ == "__main__":
    main()
