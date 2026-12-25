import csv
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_DIR = BASE_DIR / "results"

OUTPUT_PATH = RESULTS_DIR / "all_approaches_false_positives.txt"

APPROACHES = [
    {
        "name": "PISIGMA BACKEND URL EXTRACTOR",
        "file": "url_extractor_details.csv",
        "fp_column": "false_positives",
    },
    {
        "name": "LINKIFY-IT (DEFAULT CONFIGURATION)",
        "file": "linkify_details.csv",
        "fp_column": "false_positives",
    },
    {
        "name": "LINKIFY-IT (EMAIL-ROUTED CONFIGURATION)",
        "file": "linkify_routed_details.csv",
        "fp_column": "fp",
    },
    {
        "name": "URLEXTRACT",
        "file": "urlextract_details.csv",
        "fp_column": "false_positives",
    },
]


def parse_json_list(value, field_name):
    try:
        result = json.loads(value or "[]")
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON in {field_name}: {value!r}"
        ) from exc

    if not isinstance(result, list):
        raise ValueError(f"{field_name} must contain a JSON list")

    return result


def load_approach(config):
    path = RESULTS_DIR / config["file"]

    if not path.exists():
        raise FileNotFoundError(f"Missing evaluation file: {path}")

    records = []

    with path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)

        required = {
            "sample_id",
            "message",
            "expected_urls",
            "extracted_urls",
            config["fp_column"],
        }

        missing = required - set(reader.fieldnames or [])

        if missing:
            raise ValueError(
                f"{path.name} is missing columns: {sorted(missing)}"
            )

        for row in reader:
            expected = parse_json_list(
                row["expected_urls"], "expected_urls"
            )
            extracted = parse_json_list(
                row["extracted_urls"], "extracted_urls"
            )
            false_positives = parse_json_list(
                row[config["fp_column"]], config["fp_column"]
            )

            # Independently verify the recorded false positives.
            verified_fp = set(extracted) - set(expected)

            if verified_fp != set(false_positives):
                raise ValueError(
                    f"False-positive mismatch in {path.name}, "
                    f"sample {row['sample_id']}: "
                    f"recorded={false_positives}, "
                    f"verified={sorted(verified_fp)}"
                )

            if false_positives:
                records.append({
                    "sample_id": row["sample_id"],
                    "label": row.get("label", "Not recorded"),
                    "message": row["message"],
                    "expected": expected,
                    "extracted": extracted,
                    "false_positives": false_positives,
                })

    return records


def write_section(output, config, records, total_messages):
    total_fp = sum(len(row["false_positives"]) for row in records)
    affected_messages = len(records)

    output.write("\n")
    output.write("=" * 100 + "\n")
    output.write(config["name"] + "\n")
    output.write("=" * 100 + "\n\n")

    output.write(f"Dataset messages: {total_messages}\n")
    output.write(f"Messages with false positives: {affected_messages}\n")
    output.write(f"False-positive URL count: {total_fp}\n")

    rate = affected_messages / total_messages if total_messages else 0
    output.write(f"Message-level false-positive rate: {rate:.2%}\n")

    output.write("\n" + "-" * 100 + "\n")
    output.write("INDIVIDUAL FALSE-POSITIVE CASES\n")
    output.write("-" * 100 + "\n")

    if not records:
        output.write("\nNo false positives found.\n")
        return total_fp, affected_messages

    for number, row in enumerate(records, start=1):
        output.write(f"\nCASE {number}\n")
        output.write("-" * 80 + "\n")

        output.write(f"Sample ID: {row['sample_id']}\n")
        output.write(f"Label: {row['label']}\n")

        output.write("\nORIGINAL MESSAGE:\n")
        output.write(row["message"] + "\n")

        output.write("\nEXPECTED URLS:\n")
        if row["expected"]:
            for url in row["expected"]:
                output.write(f"  - {url}\n")
        else:
            output.write("  None\n")

        output.write("\nEXTRACTED URLS:\n")
        if row["extracted"]:
            for url in row["extracted"]:
                output.write(f"  - {url}\n")
        else:
            output.write("  None\n")

        output.write("\nFALSE-POSITIVE URLS:\n")
        for url in row["false_positives"]:
            output.write(f"  [FP] {url}\n")

        output.write("\n")

    return total_fp, affected_messages


def main():
    all_results = []

    for config in APPROACHES:
        records = load_approach(config)

        if not all_results:
            total_messages = sum(
                1 for _ in (RESULTS_DIR / config["file"]).open(
                    "r", encoding="utf-8", newline=""
                )
            ) - 1
        else:
            if len(records) < 0:
                raise AssertionError("Unreachable")

        all_results.append((config, records))

    # Verify all evaluation files contain the same number of messages.
    message_counts = []

    for config in APPROACHES:
        with (RESULTS_DIR / config["file"]).open(
            "r", encoding="utf-8", newline=""
        ) as file:
            message_counts.append(sum(1 for _ in csv.DictReader(file)))

    if len(set(message_counts)) != 1:
        raise ValueError(
            f"Evaluation files have different message counts: {message_counts}"
        )

    total_messages = message_counts[0]

    with OUTPUT_PATH.open("w", encoding="utf-8") as output:
        output.write("=" * 100 + "\n")
        output.write("FALSE-POSITIVE COMPARISON REPORT\n")
        output.write("=" * 100 + "\n")
        output.write(f"\nDataset: {total_messages} messages\n")
        output.write("Comparison: Four URL extraction approaches\n")
        output.write("Matching: Exact, case-sensitive URL comparison\n")
        output.write(
            "False positive: Extracted URL not present in expected_urls\n"
        )

        summary = []

        for config, records in all_results:
            fp_count, affected_count = write_section(
                output, config, records, total_messages
            )

            summary.append({
                "name": config["name"],
                "fp": fp_count,
                "affected": affected_count,
                "rate": affected_count / total_messages
                if total_messages else 0,
            })

        output.write("\n\n")
        output.write("=" * 100 + "\n")
        output.write("FINAL COMPARISON SUMMARY\n")
        output.write("=" * 100 + "\n\n")

        output.write(
            f"{'Approach':<43} {'FP URLs':>10} "
            f"{'Affected':>10} {'FP Rate':>12}\n"
        )
        output.write("-" * 80 + "\n")

        for item in summary:
            output.write(
                f"{item['name']:<43} "
                f"{item['fp']:>10} "
                f"{item['affected']:>10} "
                f"{item['rate']:>11.2%}\n"
            )

        output.write("\n")
        output.write(
            "NOTE: This report measures false positives against the "
            "current benchmark annotations.\n"
        )
        output.write(
            "An apparent false positive may also indicate an incomplete "
            "or ambiguous expected_urls annotation.\n"
        )

    print("FALSE-POSITIVE REPORT GENERATED")
    print(f"Dataset messages: {total_messages}")
    print(f"Approaches compared: {len(APPROACHES)}")
    print(f"Output: {OUTPUT_PATH}")

    for item in summary:
        print(
            f"{item['name']}: "
            f"{item['fp']} false-positive URLs, "
            f"{item['affected']} affected messages"
        )


if __name__ == "__main__":
    main()
