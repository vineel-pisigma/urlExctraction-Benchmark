#!/usr/bin/env python3

"""
PiSigma URL Extractor Evaluation

Evaluates the actual URLExtractor implementation from Smishing-Detector
against the message-level benchmark.

Outputs:
    results/url_extractor_report.txt
    results/url_extractor_details.csv
"""

import json
import sys
from pathlib import Path

import pandas as pd


# --------------------------------------------------
# Configuration
# --------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parents[1]

BACKEND_DIR = (
    Path.home()
    / "pisigma"
    / "Smishing-Detector"
    / "backend"
)

BENCHMARK_FILE = (
    PROJECT_DIR
    / "datasets"
    / "smishtank_extraction_benchmark.csv"
)

RESULTS_DIR = PROJECT_DIR / "results"

REPORT_FILE = RESULTS_DIR / "url_extractor_report.txt"
DETAILS_FILE = RESULTS_DIR / "url_extractor_details.csv"


# --------------------------------------------------
# Import actual backend implementation
# --------------------------------------------------

if not BACKEND_DIR.exists():
    raise FileNotFoundError(
        f"Backend directory not found: {BACKEND_DIR}"
    )

sys.path.insert(0, str(BACKEND_DIR))

from app.utils.url_extractor import URLExtractor


# --------------------------------------------------
# Utility functions
# --------------------------------------------------

def percentage(value, total):
    if total == 0:
        return 0.0
    return value / total * 100


def section(title):
    return "\n" + "=" * 90 + "\n" + title + "\n" + "=" * 90


def format_urls(urls):
    if not urls:
        return "None"
    return "\n".join(f"    - {url}" for url in urls)


# --------------------------------------------------
# Load benchmark
# --------------------------------------------------

def load_benchmark():

    if not BENCHMARK_FILE.exists():
        raise FileNotFoundError(
            f"Benchmark not found: {BENCHMARK_FILE}"
        )

    df = pd.read_csv(BENCHMARK_FILE)

    required_columns = {
        "sample_id",
        "message",
        "expected_urls",
        "label",
    }

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing benchmark columns: {sorted(missing_columns)}"
        )

    if df["message"].isna().any():
        raise ValueError("Benchmark contains empty messages.")

    if df["sample_id"].duplicated().any():
        raise ValueError("Duplicate sample IDs found.")

    if df["message"].duplicated().any():
        raise ValueError("Duplicate messages found.")

    return df


# --------------------------------------------------
# Evaluate extractor
# --------------------------------------------------

def evaluate(df):

    detailed_results = []

    total_tp = 0
    total_fp = 0
    total_fn = 0

    exact_match_count = 0
    negative_total = 0
    negative_fp_count = 0

    multi_url_total = 0
    multi_url_exact = 0

    for _, row in df.iterrows():

        sample_id = str(row["sample_id"])
        message = str(row["message"])
        label = str(row["label"])

        try:
            expected = json.loads(row["expected_urls"])
        except (json.JSONDecodeError, TypeError) as exc:
            raise ValueError(
                f"Invalid expected_urls JSON for {sample_id}"
            ) from exc

        if not isinstance(expected, list):
            raise ValueError(
                f"expected_urls must be a list for {sample_id}"
            )

        # Run the real backend extractor.
        predicted = URLExtractor.extract(message)

        if not isinstance(predicted, list):
            raise TypeError(
                f"Extractor returned a non-list for {sample_id}"
            )

        # Exact, case-sensitive matching.
        expected_set = set(expected)
        predicted_set = set(predicted)

        true_positives = expected_set & predicted_set
        false_positives = predicted_set - expected_set
        false_negatives = expected_set - predicted_set

        is_exact = expected_set == predicted_set

        total_tp += len(true_positives)
        total_fp += len(false_positives)
        total_fn += len(false_negatives)

        exact_match_count += int(is_exact)

        if label == "NO_URL":
            negative_total += 1

            if predicted:
                negative_fp_count += 1

        if len(expected) > 1:
            multi_url_total += 1
            multi_url_exact += int(is_exact)

        if false_positives and false_negatives:
            error_type = "BOTH_FP_AND_FN"
        elif false_positives:
            error_type = "FALSE_POSITIVE"
        elif false_negatives:
            error_type = "FALSE_NEGATIVE"
        elif is_exact:
            error_type = "EXACT_MATCH"
        else:
            error_type = "OTHER"

        detailed_results.append({
            "sample_id": sample_id,
            "label": label,
            "message": message,
            "expected_urls": json.dumps(
                expected, ensure_ascii=False
            ),
            "extracted_urls": json.dumps(
                predicted, ensure_ascii=False
            ),
            "true_positives": json.dumps(
                sorted(true_positives), ensure_ascii=False
            ),
            "false_positives": json.dumps(
                sorted(false_positives), ensure_ascii=False
            ),
            "false_negatives": json.dumps(
                sorted(false_negatives), ensure_ascii=False
            ),
            "exact_match": is_exact,
            "error_type": error_type,
        })

    return {
        "details": detailed_results,
        "tp": total_tp,
        "fp": total_fp,
        "fn": total_fn,
        "exact": exact_match_count,
        "negative_total": negative_total,
        "negative_fp": negative_fp_count,
        "multi_total": multi_url_total,
        "multi_exact": multi_url_exact,
    }


# --------------------------------------------------
# Generate human-readable report
# --------------------------------------------------

def generate_report(df, metrics):

    tp = metrics["tp"]
    fp = metrics["fp"]
    fn = metrics["fn"]

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    total_messages = len(df)

    exact_accuracy = (
        metrics["exact"] / total_messages
        if total_messages else 0
    )

    negative_fp_rate = (
        metrics["negative_fp"] / metrics["negative_total"]
        if metrics["negative_total"] else 0
    )

    multi_accuracy = (
        metrics["multi_exact"] / metrics["multi_total"]
        if metrics["multi_total"] else 0
    )

    details = metrics["details"]

    incorrect = [
        item for item in details
        if item["error_type"] != "EXACT_MATCH"
    ]

    lines = []

    lines.append("PISIGMA URL EXTRACTOR EVALUATION REPORT")
    lines.append("Evaluation of the actual backend URLExtractor")
    lines.append("Matching method: Exact, case-sensitive URL string matching")
    lines.append("")

    lines.append(section("1. DATASET SUMMARY"))
    lines.append(f"Total messages evaluated : {total_messages}")
    lines.append(
        f"URL_PRESENT messages     : {(df['label'] == 'URL_PRESENT').sum()}"
    )
    lines.append(
        f"NO_URL messages          : {(df['label'] == 'NO_URL').sum()}"
    )
    lines.append(
        f"Expected URL occurrences: {tp + fn}"
    )
    lines.append(
        f"Extracted URL occurrences: {tp + fp}"
    )

    lines.append(section("2. URL-LEVEL EVALUATION"))
    lines.append(f"True Positives  (TP): {tp}")
    lines.append(f"False Positives (FP): {fp}")
    lines.append(f"False Negatives (FN): {fn}")
    lines.append("")
    lines.append(f"Precision: {precision:.4f} ({precision * 100:.2f}%)")
    lines.append(f"Recall   : {recall:.4f} ({recall * 100:.2f}%)")
    lines.append(f"F1 Score : {f1:.4f} ({f1 * 100:.2f}%)")

    lines.append(section("3. MESSAGE-LEVEL EVALUATION"))
    lines.append(
        f"Exact-match messages: {metrics['exact']} / {total_messages}"
    )
    lines.append(
        f"Incorrect messages  : {len(incorrect)} / {total_messages}"
    )
    lines.append(
        f"Exact-match accuracy: {exact_accuracy * 100:.2f}%"
    )

    lines.append(section("4. NEGATIVE MESSAGE EVALUATION"))
    lines.append(
        f"NO_URL messages: {metrics['negative_total']}"
    )
    lines.append(
        f"Messages with false URL detections: {metrics['negative_fp']}"
    )
    lines.append(
        f"Negative false-positive rate: {negative_fp_rate * 100:.2f}%"
    )

    lines.append(section("5. MULTI-URL MESSAGE EVALUATION"))
    lines.append(
        f"Multi-URL messages: {metrics['multi_total']}"
    )
    lines.append(
        f"Completely correct: {metrics['multi_exact']}"
    )
    lines.append(
        f"Multi-URL exact-match accuracy: {multi_accuracy * 100:.2f}%"
    )

    lines.append(section("6. INCORRECT EXTRACTIONS"))

    if not incorrect:
        lines.append("No incorrect extractions found.")
    else:
        lines.append(
            f"Total messages with extraction errors: {len(incorrect)}"
        )

        for item in incorrect:

            lines.append("")
            lines.append("-" * 90)
            lines.append(f"Sample ID : {item['sample_id']}")
            lines.append(f"Label     : {item['label']}")
            lines.append(f"Error type: {item['error_type']}")

            lines.append("\nMESSAGE:")
            lines.append(f"  {item['message']}")

            expected = json.loads(item["expected_urls"])
            extracted = json.loads(item["extracted_urls"])
            false_positive = json.loads(item["false_positives"])
            false_negative = json.loads(item["false_negatives"])
            correct = json.loads(item["true_positives"])

            lines.append("\nEXPECTED URLS:")
            lines.append(format_urls(expected))

            lines.append("\nEXTRACTED URLS:")
            lines.append(format_urls(extracted))

            lines.append("\nCORRECT EXTRACTIONS:")
            lines.append(format_urls(correct))

            lines.append("\nFALSE POSITIVES (WRONG EXTRACTIONS):")
            lines.append(format_urls(false_positive))

            lines.append("\nFALSE NEGATIVES (MISSED URLS):")
            lines.append(format_urls(false_negative))

    lines.append(section("7. OUTPUT FILES"))
    lines.append(f"Detailed CSV : {DETAILS_FILE}")
    lines.append(f"Full report  : {REPORT_FILE}")

    lines.append("")
    lines.append(
        "NOTE: Results depend on the benchmark annotations. "
        "Exact matching treats capitalization and punctuation differences "
        "as mismatches. This report measures extraction against this dataset, "
        "not universal real-world performance."
    )

    return "\n".join(lines)


# --------------------------------------------------
# Main
# --------------------------------------------------

def main():

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading benchmark...")
    df = load_benchmark()

    print("Running actual backend URLExtractor...")
    metrics = evaluate(df)

    print("Generating detailed CSV...")

    details_df = pd.DataFrame(metrics["details"])
    details_df.to_csv(DETAILS_FILE, index=False)

    print("Generating evaluation report...")

    report = generate_report(df, metrics)
    REPORT_FILE.write_text(report, encoding="utf-8")

    print("\n" + report)

    print("\nEvaluation completed successfully.")


if __name__ == "__main__":
    main()
