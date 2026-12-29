#!/usr/bin/env python3
"""Rebuilds README.md, the field, level and state pages and data/jobs.json from the list SpaceJobs.Now publishes every night.

SpaceJobs.Now reads each space company's own careers site nightly and publishes this list as public files. This script
reads those files, joins them into one list and writes the tables. Standard library only.
Run: python3 scripts/update.py
"""
import datetime as dt
import json
import os
import re
import urllib.request
import urllib.error

# ---- what this repository lists -------------------------------------------------------------------------------------
CONFIG = {
    "repo": "Cleared-Space-Jobs",
    "medium": "cleared-list",
    "store": "clearance-pages",
    "min_rows": 300,
    "title": "Security Clearance Space Jobs (Secret, Top Secret, TS/SCI)",
    "what_short": "that name a security clearance",
    "site_list": "/space-jobs-with-security-clearance",
    "intro": lambda l: [
        "Open US space and aerospace jobs whose posting names a security clearance (Secret, Top Secret or TS/SCI), at satellite builders, launch companies, defense primes and the contractors that run space ranges and ground systems. Many say the clearance can be obtained after hiring: those are the way in for new graduates and veterans.",
        "",
        f"Read each night from each company's own careers site by [SpaceJobs.Now]({l}), a free job board for the space industry. A clearance requires US citizenship; each role's page shows what its posting states about the level and when it is needed.",
    ],
    "links": lambda link: [
        "- Entry-level cleared roles: the first table below",
        f"- How clearances work for space jobs (and what ITAR means): [ITAR and security clearance guide]({link('/learn/itar-security-clearance-space-jobs')})",
        f"- Transitioning military & veterans (MOS/AFSC/SFSC/NEC code matcher & DoD SkillBridge): [Space Jobs for Veterans]({link('/space-jobs-for-veterans')})",
        f"- DoD SkillBridge space employers and active fellowships: [DoD SkillBridge Space Guide]({link('/learn/dod-skillbridge-space-companies')})",
        "- Engineers and technicians with experience: [Aerospace and Defense Engineering Jobs, 2027](https://github.com/founden-bot/2027-Aerospace-Defense-Engineering-Jobs), by specialty, with pay and who may apply",
        "- Internships at space companies: [Summer2027-Space-Internships](https://github.com/spacejobsnow/Summer2027-Space-Internships)",
        "- New graduates: [New-Grad-Space-Jobs](https://github.com/spacejobsnow/New-Grad-Space-Jobs)",
        "- The same list as data: [data/jobs.json](data/jobs.json) (CC BY 4.0)",
    ],
    "nav": "[All roles](../README.md) · [By field](../README.md#by-field) · [By clearance level](../README.md#by-clearance-level) · [By state](../README.md#by-state)",
    "field_title": lambda label: f"Cleared {label.lower()} jobs in space",
    "state_title": lambda name: f"Security clearance space jobs in {name}",
    "field_intro": lambda l: f"US roles whose posting names a security clearance, read each night from each company's own careers site by [SpaceJobs.Now]({l}). Each role's page shows the level its posting states and whether it is needed to start.",
    "tag_pages": [
        ("entry-level", "entry-level cleared", "/space-jobs-with-security-clearance/entry-level", "Cleared roles whose posting takes people with no or little experience."),
        ("secret", "Secret clearance", "/space-jobs-with-security-clearance/secret", "Roles whose posting names a Secret clearance."),
        ("top-secret", "Top Secret clearance", "/space-jobs-with-security-clearance/top-secret", "Roles whose posting names a Top Secret clearance."),
        ("ts-sci", "TS/SCI clearance", "/space-jobs-with-security-clearance/ts-sci", "Roles whose posting names TS/SCI access."),
        ("apply-without-a-clearance", "apply-without-a-clearance", "/space-jobs-with-security-clearance/apply-without-a-clearance", "Cleared roles whose posting asks only that you can obtain the clearance and names no active one: the employer starts the investigation after it hires you (US citizenship still required)."),
        ("polygraph", "polygraph", "/space-jobs-with-security-clearance/polygraph", "Roles whose posting names a polygraph (CI or full-scope) beside the clearance."),
    ],
    "tag_title": lambda label: f"{label[0].upper() + label[1:]} space jobs",
    "tag_heading": "By clearance level",
    "readme_tables": [
        ("Entry-level cleared roles", lambda j: "entry-level" in j["tags"]),
        ("Cleared roles you can apply to without a clearance", lambda j: "apply-without-a-clearance" in j["tags"] and "entry-level" not in j["tags"]),
        ("Roles that ask for an active clearance, or do not say", lambda j: "entry-level" not in j["tags"] and "apply-without-a-clearance" not in j["tags"]),
    ],
    "extra_lists": [],
}
# ---------------------------------------------------------------------------------------------------------------------

BLOB = "https://v4jmgkewgmoxqrya.public.blob.vercel-storage.com"
SITE = "https://spacejobs.now"
TAG = f"utm_source=github&utm_medium={CONFIG['medium']}"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
REPO = CONFIG["repo"]
PAGES_BASE = f"https://spacejobsnow.github.io/{REPO}/"

FIELDS = [
    ("ground-software", "Software and IT"), ("gnc-flight-software", "Flight software and GNC"),
    ("mechanical-structures", "Mechanical, structures and thermal"), ("avionics-electrical", "Avionics and electrical"),
    ("rf-communications", "RF, communications and payloads"), ("propulsion", "Propulsion"),
    ("systems-test", "Systems, integration and test"), ("launch-mission-ops", "Launch and mission operations"),
    ("manufacturing", "Manufacturing"), ("quality-safety", "Quality and mission assurance"),
    ("science-imaging", "Science, imaging and Earth data"), ("business-programs", "Business and programs"),
    ("supply-chain-facilities", "Supply chain and facilities"),
]
STATES = {"AL": "Alabama", "AZ": "Arizona", "CA": "California", "CO": "Colorado", "DC": "Washington, DC", "FL": "Florida",
          "GA": "Georgia", "MA": "Massachusetts", "MD": "Maryland", "MS": "Mississippi", "NM": "New Mexico", "NY": "New York",
          "OH": "Ohio", "PA": "Pennsylvania", "TX": "Texas", "UT": "Utah", "VA": "Virginia", "WA": "Washington"}


def slug_of(code):
    return "district-of-columbia" if code == "DC" else STATES[code].lower().replace(" ", "-")


def get(store, name):
    # A facet with too few jobs for a page of its own has no file: a missing file is read as empty.
    req = urllib.request.Request(f"{BLOB}/{store}/{name}.json", headers={"User-Agent": "spacejobsnow-github-list"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"no file for {store}/{name}: skipped")
            return {}
        raise


def read_list(store):
    """Every job of one published list, with the facets each file names it under."""
    index = get(store, "index")
    names = [f"kind-{k['kind']}" for k in index.get("kinds", []) if k.get("page", True)]
    names += [s["code"] for s in index.get("states", []) if s.get("page", True)]
    facet_names = [f["facet"] for f in index.get("facets", []) if f.get("page", True)]
    jobs = {}
    for name in names:
        for j in get(store, name).get("jobs") or []:
            if j.get("path") and j.get("title"):
                jobs.setdefault(j["path"], dict(j, tags=set()))
    for facet in facet_names:
        for j in get(store, f"facet-{facet}").get("jobs") or []:
            if j.get("path") and j.get("title"):
                jobs.setdefault(j["path"], dict(j, tags=set()))["tags"].add(facet)
    for j in index.get("other") or []:
        if j.get("path") and j.get("title"):
            jobs.setdefault(j["path"], dict(j, tags=set()))
    for j in jobs.values():
        j["tags"] |= set(j.get("facets") or [])
    return index, list(jobs.values())


def link(path):
    return f"{SITE}{path}{'&' if '?' in path else '?'}{TAG}"


def cell(text):
    return (text or "").replace("|", "/").replace("\n", " ").strip()


def in_us(job):
    return bool(job.get("states")) or bool(job.get("inUs")) or "United States" in (job.get("place") or "")


def posted(job):
    try:
        return dt.datetime.fromisoformat(job["postedAt"].replace("Z", "+00:00")).strftime("%b %-d")
    except Exception:
        return ""


def rows(jobs, extra=None):
    head = "| Company | Role | Location | Pay |" + (f" {extra[0]} |" if extra else "") + " Posted |"
    out = [head, "|---|---|---|---|" + ("---|" if extra else "") + "---|"]
    for j in jobs:
        out.append(f"| **{cell(j['company'])}** | [{cell(j['title'])}]({link(j['path'])}) | {cell(j.get('place'))} | {cell(j.get('pay'))} |"
                   + (f" {cell(extra[1](j))} |" if extra else "") + f" {posted(j)} |")
    return out


# The longest any page here may be. An assistant that opens a page for someone reads its first 100,000 characters, and a
# front page of 499,000 bytes was left out of the page GitHub sends altogether (29 Dec 2026). A longer list goes on in parts.
# What it reads is GitHub's page around ours, about 9,000 characters, with every link of ours written out in full (size).
SHOWN_BYTES = 88_000


def size(lines):
    """How long lines are once GitHub has written each link to a page of this list out in full."""
    full = len(f"https://github.com/spacejobsnow/{REPO}/blob/main/")
    return sum(len(line.encode()) + 1 + full * len(re.findall(r"\]\((?!http|#)", line)) for line in lines)


def in_turn(jobs):
    """The same jobs with every company's newest before anyone's second, for a table too short to hold them all."""
    met, turn = {}, []
    for j in jobs:
        met[j["company"]] = met.get(j["company"], 0) + 1
        turn.append(met[j["company"]])
    return [j for _, j in sorted(zip(turn, jobs), key=lambda x: x[0])]


def fill(tables, room):
    """The rows of each table that fit in the room, one more to each in turn, so a long table never crowds out a short one."""
    taken = [0] * len(tables)
    moving = True
    while moving:
        moving = False
        for i, own in enumerate(tables):
            if taken[i] < len(own) and len(own[taken[i]].encode()) + 1 <= room:
                room -= len(own[taken[i]].encode()) + 1
                taken[i] += 1
                moving = True
    return [own[:n] for own, n in zip(tables, taken)]


def page(path, title, description, lines):
    full = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    front = ["---", f"title: \"{title}\"", f"description: \"{description}\"", "---", ""]
    with open(full, "w") as f:
        f.write("\n".join(front + lines + [""]))


def job_page(path, title, description, lines, jobs, extra=None):
    """A page of jobs in as many parts as it takes to keep each short enough to be read whole. Returns the parts' names."""
    table = rows(jobs, extra)
    head, own = table[:2], table[2:]
    parts, room = [[]], SHOWN_BYTES - size(lines) - size(head) - 1500
    for line in own:
        if size(parts[-1]) + len(line.encode()) + 1 > room:
            parts.append([])
            room = SHOWN_BYTES - size(head) - 2500
        parts[-1].append(line)
    name = lambda i: path if i == 0 else f"{path}-{i + 1}"
    for i, some in enumerate(parts):
        way = []
        if len(parts) > 1:
            first = sum(map(len, parts[:i])) + 1
            way = [f"Jobs {first:,} to {first + len(some) - 1:,} of {len(jobs):,}. Part " + ", ".join(str(n + 1) if n == i else f"[{n + 1}]({name(n).split('/')[-1]}.md)" for n in range(len(parts))), ""]
        named = title if i == 0 else f"{title}, part {i + 1}"
        page(name(i) + ".md", named, description, (lines if i == 0 else [f"# {named}", "", CONFIG["nav"], ""]) + way + head + some)
    return [name(i) for i in range(len(parts))]


def most(jobs, n=5):
    companies = sorted({j["company"] for j in jobs}, key=lambda c: -sum(1 for j in jobs if j["company"] == c))
    return companies, ", ".join(companies[:n])


def main():
    index, jobs = read_list(CONFIG["store"])
    jobs = sorted(jobs, key=lambda j: (j.get("postedAt") or "", j["company"]), reverse=True)
    us = [j for j in jobs if in_us(j)]
    if len(us) < CONFIG["min_rows"]:
        raise SystemExit(f"only {len(us)} US roles read: keeping the last list")
    today = dt.datetime.now(dt.timezone.utc).strftime("%-d %b %Y")
    companies, top = most(us)
    nav = CONFIG["nav"]
    written = []

    by_field = {slug: [j for j in us if j.get("kind") == slug] for slug, _ in FIELDS}
    for slug, label in FIELDS:
        fj = by_field[slug]
        if not fj:
            continue
        cs, t = most(fj)
        title = CONFIG["field_title"](label)
        written += job_page(f"fields/{slug}", title, f"{len(fj):,} open {label.lower()} roles at US space companies ({t}), {CONFIG['what_short']}, updated daily.", [
            f"# {title}", "",
            f"**{len(fj):,} open at {len(cs)} companies, most at {t}. Updated {today}.**", "",
            CONFIG["field_intro"](link(CONFIG["site_list"] + "/" + slug)), "",
            nav, "",
        ], fj, CONFIG.get("extra"))

    by_state = {code: [j for j in us if code in (j.get("states") or [])] for code in STATES}
    for code, sj in by_state.items():
        if len(sj) < 5:
            continue
        cs, t = most(sj)
        title = CONFIG["state_title"](STATES[code])
        written += job_page(f"states/{slug_of(code)}", title, f"{len(sj):,} open space roles in {STATES[code]} ({t}), {CONFIG['what_short']}, updated daily.", [
            f"# {title}", "",
            f"**{len(sj):,} open at {len(cs)} companies, most at {t}. Updated {today}.**", "",
            CONFIG["field_intro"](link(CONFIG["site_list"] + "/" + slug_of(code))), "",
            nav, "",
        ], sj, CONFIG.get("extra"))

    for key, label, site_path, intro in CONFIG.get("tag_pages", []):
        tj = [j for j in us if key in j["tags"]]
        if not tj:
            continue
        cs, t = most(tj)
        title = CONFIG["tag_title"](label)
        written += job_page(f"levels/{key}", title, f"{len(tj):,} open {label} roles at US space companies ({t}), updated daily.", [
            f"# {title}", "",
            f"**{len(tj):,} open at {len(cs)} companies, most at {t}. Updated {today}.**", "",
            intro + f" The same list with pay and filters: [{label} space jobs on SpaceJobs.Now]({link(site_path)}).", "",
            nav, "",
        ], tj, CONFIG.get("extra"))

    head = [f"# {CONFIG['title']}", ""] + CONFIG["intro"](link(CONFIG["site_list"])) + [
        "",
        f"**{len(us):,} open in the United States at {len(companies)} companies, most at {top}. Updated {today}.**",
        "",
        "A role is added when the company posts it and taken off when the company takes it down. Pay is shown only where the posting states it. Each role opens its page on SpaceJobs.Now with the full posting and how to apply.",
        "",
    ] + CONFIG["links"](link) + ["", "## By field", ""]
    head += [f"- [{label}](fields/{slug}.md) ({len(by_field[slug])})" for slug, label in FIELDS if by_field.get(slug)]
    if CONFIG.get("tag_pages"):
        head += ["", f"## {CONFIG['tag_heading']}", ""]
        head += [f"- [{label}](levels/{key}.md) ({sum(1 for j in us if key in j['tags'])})" for key, label, _, _ in CONFIG["tag_pages"] if any(key in j["tags"] for j in us)]
    head += ["", "## By state", ""]
    head.append(", ".join(f"[{STATES[c]}](states/{slug_of(c)}.md) ({len(v)})" for c, v in sorted(by_state.items(), key=lambda x: -len(x[1])) if len(v) >= 5))
    tables = [(name, [j for j in us if picker(j)], CONFIG.get("extra")) for name, picker in CONFIG["readme_tables"]]
    for name, store in CONFIG.get("extra_lists", []):
        _, ej = read_list(store)
        tables.append((name, [j for j in sorted(ej, key=lambda j: j.get("postedAt") or "", reverse=True) if in_us(j)], None))
    tables = [t for t in tables if t[1]]
    shown = fill([rows(in_turn(tj), extra)[2:] for _, tj, extra in tables], SHOWN_BYTES - size(head) - 200 * len(tables) - 500)
    for (name, tj, extra), own in zip(tables, shown):
        many = f"({len(tj):,})" if len(own) == len(tj) else f"({len(own):,} of {len(tj):,}, each company's newest first)"
        head += ["", f"## {name} {many}", ""] + rows([], extra) + own
    foot = ["", "## Missing a company?", "", "Open an issue with the company's careers page and we look at adding it to the nightly read.", "",
            "The list is free to reuse with credit to SpaceJobs.Now (CC BY 4.0).", ""]
    with open(os.path.join(ROOT, "README.md"), "w") as f:
        f.write("\n".join(head + foot))

    for folder in ("fields", "states", "levels"):  # a page or part whose jobs are gone goes too
        for old in os.listdir(os.path.join(ROOT, folder)) if os.path.isdir(os.path.join(ROOT, folder)) else []:
            if f"{folder}/{old[:-3]}" not in written:
                os.remove(os.path.join(ROOT, folder, old))
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    data = [{"company": j["company"], "title": j["title"], "location": j.get("place"), "states": j.get("states") or [], "pay": j.get("pay"),
             "field": j.get("kind"), "tags": sorted(j["tags"]), "posted": (j.get("postedAt") or "")[:10], "url": link(j["path"])} for j in us]
    with open(os.path.join(ROOT, "data", "jobs.json"), "w") as f:
        json.dump({"source": "SpaceJobs.Now (https://spacejobs.now)", "license": "CC BY 4.0", "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"), "jobs": data}, f, indent=1)
    with open(os.path.join(ROOT, "data", "pages.txt"), "w") as f:
        f.write("\n".join([PAGES_BASE] + [PAGES_BASE + w for w in written]) + "\n")
    print(f"{len(us)} US roles, {len(companies)} companies, {len(written)} pages")


if __name__ == "__main__":
    main()
