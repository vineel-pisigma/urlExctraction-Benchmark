import json
from pathlib import Path

import pandas as pd
from linkify_it import LinkifyIt

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets" / "smishtank_extraction_benchmark.csv"
RESULTS = ROOT / "results"

REPORT = RESULTS / "linkify_report.txt"
DETAILS = RESULTS / "linkify_details.csv"


def main():
    df = pd.read_csv(DATASET).fillna("")

    linkify = LinkifyIt()
    details = []

    tp = fp = fn = exact = 0
    negative_total = negative_fp = 0
    multi_total = multi_exact = 0

    for _, row in df.iterrows():
        expected = json.loads(row["expected_urls"])
        predicted = [
            match.raw for match in (linkify.match(str(row["message"])) or [])
        ]

        expected_set = set(expected)
        predicted_set = set(predicted)

        correct = expected_set & predicted_set
        extra = predicted_set - expected_set
        missing = expected_set - predicted_set
        is_exact = expected_set == predicted_set

        tp += len(correct)
        fp += len(extra)
        fn += len(missing)
        exact += int(is_exact)

        if row["label"] == "NO_URL":
            negative_total += 1
            negative_fp += int(bool(predicted))

        if len(expected) > 1:
            multi_total += 1
            multi_exact += int(is_exact)

        details.append({
            "sample_id": row["sample_id"],
            "label": row["label"],
            "message": row["message"],
            "expected_urls": json.dumps(expected, ensure_ascii=False),
            "extracted_urls": json.dumps(predicted, ensure_ascii=False),
            "true_positives": json.dumps(sorted(correct), ensure_ascii=False),
            "false_positives": json.dumps(sorted(extra), ensure_ascii=False),
            "false_negatives": json.dumps(sorted(missing), ensure_ascii=False),
            "exact_match": is_exact,
        })

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0

    incorrect = [x for x in details if not x["exact_match"]]

    lines = [
        "LINKIFY-IT-PY URL EXTRACTION EVALUATION",
        "=" * 90,
        f"Total messages: {len(df)}",
        f"Expected URLs: {tp + fn}",
        f"Extracted URLs: {tp + fp}",
        "",
        "URL-LEVEL EVALUATION",
        "-" * 90,
        f"True Positives: {tp}",
        f"False Positives: {fp}",
        f"False Negatives: {fn}",
        f"Precision: {precision:.4f} ({precision:.2%})",
        f"Recall: {recall:.4f} ({recall:.2%})",
        f"F1 Score: {f1:.4f} ({f1:.2%})",
        "",
        "MESSAGE-LEVEL EVALUATION",
        "-" * 90,
        f"Exact matches: {exact}/{len(df)}",
        f"Incorrect messages: {len(incorrect)}",
        f"Exact-match accuracy: {exact / len(df):.2%}",
        "",
        "NEGATIVE MESSAGE EVALUATION",
        "-" * 90,
        f"NO_URL messages: {negative_total}",
        f"Messages flagged: {negative_fp}",
        f"Negative false-positive rate: {negative_fp / negative_total if negative_total else 0:.2%}",
        "",
        "MULTI-URL EVALUATION",
        "-" * 90,
        f"Multi-URL messages: {multi_total}",
        f"Completely correct: {multi_exact}",
        f"Exact-match accuracy: {multi_exact / multi_total if multi_total else 0:.2%}",
        "",
        "INCORRECT EXTRACTIONS",
        "=" * 90,
    ]

    for item in incorrect:
        lines.extend([
            "",
            "-" * 90,
            f"Sample ID: {item['sample_id']}",
            f"Label: {item['label']}",
            f"Message: {item['message']}",
            f"Expected: {item['expected_urls']}",
            f"Extracted: {item['extracted_urls']}",
            f"Correct: {item['true_positives']}",
            f"False positives: {item['false_positives']}",
            f"False negatives: {item['false_negatives']}",
        ])

    RESULTS.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(details).to_csv(DETAILS, index=False)
    REPORT.write_text("\n".join(lines), encoding="utf-8")

    print("\n" + "\n".join(lines))
    print(f"\nReport: {REPORT}")
    print(f"Details: {DETAILS}")


if __name__ == "__main__":
    main()
