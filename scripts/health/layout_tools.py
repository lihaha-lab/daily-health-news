"""Local queue, public-source readback and preflight tools; never edit cloud state."""

import argparse
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, value):
    # Historical review receipts must never be silently replaced.
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def original_key(value):
    parsed = urlparse(str(value))
    if (
        parsed.scheme != "https"
        or parsed.netloc != "mp.weixin.qq.com"
        or parsed.username
        or parsed.password
    ):
        raise ValueError("Expected an HTTPS WeChat article URL")
    if re.fullmatch(r"/s/[A-Za-z0-9_-]+", parsed.path):
        return (parsed.netloc, parsed.path)
    query = parse_qs(parsed.query)
    keys = ("__biz", "mid", "idx", "sn")
    if parsed.path != "/s" or not all(len(query.get(key, [])) == 1 for key in keys):
        raise ValueError("Expected stable WeChat article parameters")
    return (parsed.netloc, *(query[key][0] for key in keys))


def maybe_key(value):
    try:
        return original_key(value)
    except ValueError:
        return None


def normalize_title(value):
    return re.sub(r"\W+", "", str(value))


def prepare_queue(snapshot, month, starting_issue, reserved=()):
    date.fromisoformat(month + "-01")
    if not re.fullmatch(r"\d{4}-\d{2}", month) or starting_issue < 1:
        raise ValueError("Expected YYYY-MM and a positive starting issue")
    daily = snapshot["daily"]
    reference = snapshot["reference"]
    used = {
        maybe_key(row["fields"].get("\u6765\u6e90\u94fe\u63a5"))
        for row in daily + reference
        if row["fields"].get("\u5c55\u793a\u671f\u53f7")
    }
    rejected = [
        row["fields"]
        for row in reference
        if row["fields"].get("\u5ba1\u6838\u72b6\u6001") == "\u6dd8\u6c70"
    ]
    rejected_urls = {
        maybe_key(fields.get("\u6765\u6e90\u94fe\u63a5")) for fields in rejected
    }
    rejected_titles = {
        normalize_title(fields.get("\u6587\u672c")) for fields in rejected
    }
    reserved_keys = {
        maybe_key(row["fields"].get("\u6765\u6e90\u94fe\u63a5"))
        for row in daily + reference
        if row["record_id"] in reserved
    }
    selected, excluded, seen = [], [], set()
    for row in sorted(
        daily,
        key=lambda item: (
            str(item["fields"].get("\u53d1\u5e03\u65e5\u671f", "")),
            item["record_id"],
        ),
    ):
        fields = row["fields"]
        published = fields.get("\u53d1\u5e03\u65e5\u671f", "")
        if (
            fields.get("\u5ba1\u6838\u72b6\u6001") != "\u81ea\u52a8\u9009\u5165"
            or fields.get("\u5c55\u793a\u671f\u53f7")
            or not isinstance(published, str)
            or not published.startswith(month + "-")
        ):
            continue
        url_key = maybe_key(fields.get("\u6765\u6e90\u94fe\u63a5"))
        try:
            date.fromisoformat(published)
            valid_date = True
        except ValueError:
            valid_date = False
        reason = None
        if not url_key or not valid_date:
            reason = "invalid_original_or_date"
        elif row["record_id"] in reserved or url_key in reserved_keys:
            reason = "reserved"
        elif url_key in used:
            reason = "already_assigned_original"
        elif (
            url_key in rejected_urls
            or normalize_title(fields.get("\u6587\u672c")) in rejected_titles
        ):
            reason = "human_rejected_original_or_title"
        elif url_key in seen:
            reason = "duplicate_original_in_queue"
        if reason:
            excluded.append({"recordId": row["record_id"], "reason": reason})
            continue
        seen.add(url_key)
        publisher = re.search(
            r"^Publisher: (.+?)\. Original reviewed in WeChat\.",
            fields.get("\u521d\u7b5b\u63d0\u793a", ""),
        ) or re.search(
            r"\u516c\u4f17\u53f7\uff1a(.+?)\u3002",
            fields.get("\u521d\u7b5b\u63d0\u793a", ""),
        )
        selected.append(
            {
                "recordId": row["record_id"],
                "sourceTable": "\u6bcf\u65e5\u65b0\u95fb",
                "reportedTitle": fields.get("\u6587\u672c", ""),
                "date": published,
                "url": fields["\u6765\u6e90\u94fe\u63a5"],
                "summary": fields.get("\u5185\u5bb9\u6458\u5f55", ""),
                "source": fields.get("\u4fe1\u606f\u6765\u6e90")
                or (publisher[1] if publisher else ""),
                "originalStatus": fields["\u5ba1\u6838\u72b6\u6001"],
                "imageUrl": None,
                "sourceVerification": "not_verified_in_this_run",
                "cloudAssigned": False,
            }
        )
    return {
        "capturedAt": snapshot.get("capturedAt"),
        "status": "editorial_review_required",
        "startingIssue": starting_issue,
        "eligibleCount": len(selected),
        "groups": [
            {
                "number": starting_issue + offset // 5,
                "completeFive": len(selected[offset : offset + 5]) == 5,
                "articles": selected[offset : offset + 5],
                "eventDeduplication": "editorial_review_required",
            }
            for offset in range(0, len(selected), 5)
        ],
        "excluded": excluded,
    }


def fetch_source(article, output_directory):
    record_id = str(article.get("recordId", ""))
    value = article.get("url", "")
    result = {"recordId": record_id, "url": value, "images": []}
    if not re.fullmatch(r"[A-Za-z0-9_-]+", record_id) or not maybe_key(value):
        return {**result, "status": "invalid_record_or_original"}
    try:
        request = Request(value, headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(request, timeout=15) as response:
            raw = response.read(4_000_001)
            final_url = response.url
        if len(raw) > 4_000_000:
            return {**result, "status": "response_too_large"}
        text = raw.decode("utf-8", "replace")
        with (Path(output_directory) / f"{record_id}.html").open(
            "x", encoding="utf-8"
        ) as stream:
            stream.write(text)
        content = re.search(
            r'<div\b[^>]*\bid=["\']js_content["\'][^>]*>([\s\S]+)', text
        )
        blocked = not content or any(
            marker in text[:6000]
            for marker in (
                "\u73af\u5883\u5f02\u5e38",
                "\u8bbf\u95ee\u8fc7\u4e8e\u9891\u7e41",
                "\u8be5\u5185\u5bb9\u5df2\u88ab\u53d1\u5e03\u8005\u5220\u9664",
            )
        )
        if not blocked:
            body = content[1].split("<script", 1)[0]
            result["images"] = list(
                dict.fromkeys(
                    html.unescape(image)
                    for image in re.findall(
                        r'(?:data-src|src)=["\'](https://mmbiz\.qpic\.cn/[^"\']+)', body
                    )
                )
            )
        return {
            **result,
            "finalUrl": final_url,
            "bytes": len(raw),
            "status": "blocked_or_no_article_body"
            if blocked
            else "body_available_needs_editor_review",
        }
    except FileExistsError:
        return {**result, "status": "existing_source_not_overwritten"}
    except Exception as error:
        return {**result, "status": "request_failed", "errorType": type(error).__name__}


def preflight(issue, readbacks=()):
    articles = issue.get("articles", [])
    keys = [maybe_key(article.get("url")) for article in articles]
    reads = {item["recordId"]: item for item in readbacks}
    required = (
        "source",
        "date",
        "title",
        "topic",
        "summary",
        "takeaway",
        "url",
        "recordId",
    )
    checks = {
        "fiveArticles": len(articles) == 5,
        "fiveUniqueStableOriginalUrls": len(keys) == 5
        and None not in keys
        and len(set(keys)) == 5,
        "allRequiredTextFields": len(articles) == 5
        and all(all(article.get(key) for key in required) for article in articles),
        "fivePublicBodiesAvailable": len(articles) == 5
        and all(
            reads.get(article.get("recordId"), {}).get("status")
            == "body_available_needs_editor_review"
            for article in articles
        ),
        "fiveNewsImagesMarkedVerified": len(articles) == 5
        and all(
            urlparse(str(article.get("imageUrl", ""))).scheme == "https"
            and article.get("imageVerified") is True
            for article in articles
        ),
        "cloudSavedAndReadback": False,
        "mobileVisualReview": False,
        "feishuDisplayIssueSynced": False,
    }
    return {
        "number": issue.get("number"),
        "status": "local_preflight_only",
        "textPreflightPassed": all(
            checks[key]
            for key in (
                "fiveArticles",
                "fiveUniqueStableOriginalUrls",
                "allRequiredTextFields",
            )
        ),
        "checks": checks,
        "note": (
            "HTTP availability and local preflight do not prove "
            "editorial or cloud acceptance."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    queue = commands.add_parser("queue", help="Prepare a local unassigned-news queue")
    queue.add_argument("snapshot", type=Path)
    queue.add_argument("output", type=Path)
    queue.add_argument("--month", required=True)
    queue.add_argument("--starting-issue", type=int, required=True)
    queue.add_argument("--reserve-record-id", action="append", default=[])
    fetch = commands.add_parser(
        "fetch", help="Read public originals, without login or bypass"
    )
    fetch.add_argument(
        "input", type=Path, help="Article array, issue object or grouped queue"
    )
    fetch.add_argument(
        "output_directory", type=Path, help="A new directory for local readbacks"
    )
    check = commands.add_parser("preflight", help="Write a new local preflight receipt")
    check.add_argument("input", type=Path)
    check.add_argument("output", type=Path)
    check.add_argument("--readbacks", type=Path)
    args = parser.parse_args()
    if args.command == "queue":
        write_json(
            args.output,
            prepare_queue(
                read_json(args.snapshot),
                args.month,
                args.starting_issue,
                args.reserve_record_id,
            ),
        )
    elif args.command == "fetch":
        source = read_json(args.input)
        articles = source if isinstance(source, list) else source.get("articles")
        if articles is None:
            articles = [
                article for group in source["groups"] for article in group["articles"]
            ]
        identifiers = [article.get("recordId") for article in articles]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("Duplicate record IDs in input")
        args.output_directory.mkdir(parents=True, exist_ok=False)
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(
                pool.map(
                    lambda article: fetch_source(article, args.output_directory),
                    articles,
                )
            )
        write_json(args.output_directory / "source-readback.json", results)
    else:
        write_json(
            args.output,
            preflight(
                read_json(args.input),
                read_json(args.readbacks) if args.readbacks else [],
            ),
        )


if __name__ == "__main__":
    main()
