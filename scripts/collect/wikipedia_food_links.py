"""Collect a fixed Wikipedia article graph for the link-analysis experiment."""
import argparse
import json
import re
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[2]
TITLES = ROOT / "data/eval/link_analysis/titles.txt"
ENCYCLOPEDIA = "https://en.wikipedia.org"
API = ENCYCLOPEDIA + "/w/api.php"
USER_AGENT = "KleanNhamLinkAnalysis/1.0 (https://kleannham.luchtithvichea.com; student IR experiment)"
EXCLUDED = ("table, figure, style, script, .hatnote, .infobox, .navbox, .shortdescription, .reference, "
            ".reflist, .mw-references-wrap, .sidebar, .sistersitebox, .metadata, .noprint, .mw-editsection")


def collect_page(client, title):
    from bs4 import BeautifulSoup

    response = client.get(API, timeout=25, params={
        "action": "parse", "page": title, "redirects": 1, "prop": "text|revid", "format": "json",
        "formatversion": 2, "maxlag": 5,
    })
    response.raise_for_status()
    result = response.json()
    if "parse" not in result:
        raise RuntimeError(f"Wikipedia did not return {title}: {result.get('error', {})}")
    page = result["parse"]
    article = BeautifulSoup(page["text"], "html.parser").select_one(".mw-parser-output")
    if article is None:
        raise RuntimeError(f"Wikipedia returned no article content for {title}")
    for element in article.select(EXCLUDED):
        if element.parent is not None:
            element.decompose()

    lead = []
    for element in article.find_all(["p", "h2"]):
        if element.name == "h2":
            break
        lead.append(element.get_text(" ", strip=True))
    if not any(lead):
        raise ValueError(f"{title} has no introductory prose")
    targets = set()
    for link in article.select("p a[href], li a[href]"):
        url = urlsplit(link["href"])
        if url.netloc not in ("", "en.wikipedia.org") or not url.path.startswith("/wiki/") or "new" in link.get("class", []):
            continue
        targets.add(unquote(url.path[len("/wiki/"):]).replace("_", " "))

    words = re.findall(r"[^\W_]+", (page["title"] + " " + " ".join(lead)).casefold())
    return {
        "title": page["title"], "page_id": page["pageid"], "revision_id": page["revid"],
        "url": ENCYCLOPEDIA + "/wiki/" + quote(page["title"].replace(" ", "_")),
        "revision_url": f"{ENCYCLOPEDIA}/w/index.php?oldid={page['revid']}",
        "term_counts": dict(sorted(Counter(words).items())), "outgoing": sorted(targets),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--titles", type=Path, default=TITLES)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("--out must be a new file")
    titles = args.titles.read_text(encoding="utf-8").splitlines()
    titles = list(dict.fromkeys(line.strip() for line in titles if line.strip()))
    if len(titles) < 2:
        parser.error("Provide at least two article titles")

    with requests.Session() as client:
        client.headers["User-Agent"] = USER_AGENT
        client.mount("https://", HTTPAdapter(max_retries=Retry(
            total=2, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504),
            respect_retry_after_header=True,
        )))
        pages = []
        for title in titles:
            page = collect_page(client, title)
            pages.append(page)
            print(f"{len(pages)}/{len(titles)} {page['title']}", flush=True)
            time.sleep(1)

    canonical_titles = {page["title"] for page in pages}
    if len(canonical_titles) != len(titles):
        raise ValueError("Two titles resolved to the same article")
    aliases = dict(zip(titles, (page["title"] for page in pages)))
    for page in pages:
        targets = {aliases.get(title, title) for title in page["outgoing"]}
        page["outgoing"] = sorted((targets & canonical_titles) - {page["title"]})
    if not any(page["outgoing"] for page in pages):
        raise ValueError("No links between the selected articles")

    snapshot = {
        "collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "English Wikipedia contributors", "api": API,
        "license": "CC BY-SA 4.0", "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "extraction": "Article title and lead term frequencies. Directed links within selected articles from prose and lists, excluding references, infoboxes, and navigation templates.",
        "pages": sorted(pages, key=lambda page: page["title"]),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(snapshot, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
