import csv
import json
from pathlib import Path
from linkify_it import LinkifyIt

BASE_DIR = Path(__file__).resolve().parent.parent

DATASET_PATH = BASE_DIR / "datasets/smishtank_extraction_benchmark.csv"
TLD_PATH = BASE_DIR / "data/iana_tlds.txt"
RESULTS_DIR = BASE_DIR / "results"

REPORT_PATH = RESULTS_DIR / "linkify_iana_report.txt"
DETAILS_PATH = RESULTS_DIR / "linkify_iana_details.csv"

RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def load_iana_tlds():
    if not TLD_PATH.exists():
        raise FileNotFoundError(f"IANA TLD file not found: {TLD_PATH}")

    lines = TLD_PATH.read_text(encoding="utf-8").splitlines()

    tlds = [
        line.strip().lower()
        for line in lines
        if line.strip() and not line.startswith("#")
    ]

    tlds = sorted(set(tlds))

    if len(tlds) < 1000:
        raise ValueError(
            f"Unexpectedly small IANA TLD list: {len(tlds)} entries"
        )

    return tlds


# Keep Linkify-it's existing TLDs and add the IANA list.
iana_tlds = load_iana_tlds()

linkify = LinkifyIt()
linkify.tlds(iana_tlds, keep_old=True)


def calculate_metrics(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    return precision, recall, f1


def load_dataset():
    with DATASET_PATH.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)

        required = {"message", "expected_urls"}
        missing = required - set(reader.fieldnames or [])

        if missing:
            raise ValueError(f"Missing dataset columns: {missing}")

        rows = []

        for row in reader:
            expected = json.loads(row["expected_urls"])

            if not isinstance(expected, list):
                raise ValueError("expected_urls must contain a JSON list")

            rows.append({
                "sample_id": row["sample_id"],
                "message": row["message"],
                "expected": set(expected),
            })

        return rows


def extract_candidates(message):
    urls = set()
    emails = set()

    for match in linkify.match(message) or []:
        original = message[match.index:match.last_index]

        if match.schema == "mailto:":
            emails.add(original)
        else:
            urls.add(original)

    return urls, emails


def main():
    rows = load_dataset()

    total_tp = 0
    total_fp = 0
    total_fn = 0

    exact_matches = 0
    negative_messages = 0
    negative_fp_messages = 0

    multi_url_messages = 0
    multi_url_exact_matches = 0

    total_extracted_urls = 0
    total_email_candidates = 0
    messages_with_email_candidates = 0

    details = []

    for row in rows:
        sample_id = row["sample_id"]
        message = row["message"]
        expected = row["expected"]

        extracted_urls, extracted_emails = extract_candidates(message)

        tp = expected & extracted_urls
        fp = extracted_urls - expected
        fn = expected - extracted_urls

        total_tp += len(tp)
        total_fp += len(fp)
        total_fn += len(fn)

        total_extracted_urls += len(extracted_urls)
        total_email_candidates += len(extracted_emails)

        if extracted_emails:
            messages_with_email_candidates += 1

        exact = expected == extracted_urls

        if exact:
            exact_matches += 1

        if not expected:
            negative_messages += 1

            if extracted_urls:
                negative_fp_messages += 1

        if len(expected) > 1:
            multi_url_messages += 1

            if exact:
                multi_url_exact_matches += 1

        details.append({
            "sample_id": sample_id,
            "message": message,
            "expected_urls": json.dumps(
                sorted(expected), ensure_ascii=False
            ),
            "extracted_urls": json.dumps(
                sorted(extracted_urls), ensure_ascii=False
            ),
            "email_candidates": json.dumps(
                sorted(extracted_emails), ensure_ascii=False
            ),
            "tp": json.dumps(sorted(tp), ensure_ascii=False),
            "fp": json.dumps(sorted(fp), ensure_ascii=False),
            "fn": json.dumps(sorted(fn), ensure_ascii=False),
            "exact_match": exact,
        })

    precision, recall, f1 = calculate_metrics(
        total_tp, total_fp, total_fn
    )

    accuracy = exact_matches / len(rows) if rows else 0

    negative_fp_rate = (
        negative_fp_messages / negative_messages
        if negative_messages else 0
    )

    multi_accuracy = (
        multi_url_exact_matches / multi_url_messages
        if multi_url_messages else 0
    )

    report = [
        "=" * 70,
        "LINKIFY-IT IANA TLD URL EXTRACTION EVALUATION",
        "=" * 70,
        "",
        "Configuration:",
        f"  IANA TLD entries loaded: {len(iana_tlds)}",
        "  Existing Linkify-it TLDs retained",
        "  IANA TLDs added using keep_old=True",
        "  mailto: matches routed to email candidates",
        "  All other matches routed to URL candidates",
        "  Original message substrings used",
        "  Exact, case-sensitive set comparison",
        "",
        f"Total messages: {len(rows)}",
        f"Expected URLs: {total_tp + total_fn}",
        f"Extracted URLs: {total_extracted_urls}",
        f"Email candidates extracted: {total_email_candidates}",
        f"Messages with email candidates: {messages_with_email_candidates}",
        "",
        "URL-LEVEL METRICS",
        "-" * 70,
        f"True Positives: {total_tp}",
        f"False Positives: {total_fp}",
        f"False Negatives: {total_fn}",
        f"Precision: {precision:.4f} ({precision:.2%})",
        f"Recall: {recall:.4f} ({recall:.2%})",
        f"F1 Score: {f1:.4f} ({f1:.2%})",
        "",
        "MESSAGE-LEVEL METRICS",
        "-" * 70,
        f"Exact matches: {exact_matches}/{len(rows)}",
        f"Incorrect messages: {len(rows) - exact_matches}",
        f"Exact-match accuracy: {accuracy:.2%}",
        "",
        "NEGATIVE MESSAGE METRICS",
        "-" * 70,
        f"Messages without expected URLs: {negative_messages}",
        f"Negative messages with extracted URLs: {negative_fp_messages}",
        f"Negative false-positive rate: {negative_fp_rate:.2%}",
        "",
        "MULTI-URL METRICS",
        "-" * 70,
        f"Messages with multiple expected URLs: {multi_url_messages}",
        f"Completely correct: {multi_url_exact_matches}/{multi_url_messages}",
        f"Multi-URL exact-match accuracy: {multi_accuracy:.2%}",
        "",
        "INCORRECT EXTRACTION SUMMARY",
        "-" * 70,
        f"Messages with URL errors: {len(rows) - exact_matches}",
        f"Total URL false positives: {total_fp}",
        f"Total URL false negatives: {total_fn}",
        "",
        "=" * 70,
    ]

    with REPORT_PATH.open("w", encoding="utf-8") as file:
        file.write("\n".join(report) + "\n")

    with DETAILS_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=details[0].keys())
        writer.writeheader()
        writer.writerows(details)

    print("\n".join(report))
    print(f"\nReport saved: {REPORT_PATH}")
    print(f"Details saved: {DETAILS_PATH}")


if __name__ == "__main__":
    main()
