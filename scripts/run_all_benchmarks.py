import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"

APPROACHES = [
    {
        "name": "PiSigma URLExtractor",
        "script": "evaluate_url_extractor.py",
        "report": "url_extractor_report.txt",
    },
    {
        "name": "Linkify-it",
        "script": "evaluate_linkify.py",
        "report": "linkify_report.txt",
    },
    {
        "name": "URLExtract",
        "script": "evaluate_urlextract.py",
        "report": "urlextract_report.txt",
    },
    {
        "name": "Linkify-it + Email Routing",
        "script": "evaluate_linkify_routed.py",
        "report": "linkify_routed_report.txt",
    },
    {
        "name": "Linkify-it + IANA TLDs",
        "script": "evaluate_linkify_iana.py",
        "report": "linkify_iana_report.txt",
    },
]

FULL_OUTPUT = RESULTS / "all_approaches_full_output.txt"
METRICS_OUTPUT = RESULTS / "all_approaches_metrics.txt"

METRIC_PATTERN = re.compile(
    r"precision|recall|f1|accuracy|"
    r"true positive|false positive|false negative|"
    r"\bTP\b|\bFP\b|\bFN\b|\bTN\b|"
    r"expected|extracted|"
    r"negative|multi.?url|confusion matrix|"
    r"total messages|total samples|"
    r"email candidates",
    re.IGNORECASE,
)


def run_benchmark(approach):
    script_path = ROOT / "scripts" / approach["script"]
    report_path = RESULTS / approach["report"]

    print(f"\nRunning: {approach['name']}")

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    output = []
    output.append("=" * 90)
    output.append(f"APPROACH: {approach['name']}")
    output.append(f"SCRIPT: {approach['script']}")
    output.append(f"EXIT CODE: {result.returncode}")
    output.append("=" * 90)

    if result.stdout:
        output.append("\n--- CONSOLE OUTPUT ---")
        output.append(result.stdout)

    if result.stderr:
        output.append("\n--- ERRORS / WARNINGS ---")
        output.append(result.stderr)

    report_text = ""

    if report_path.exists():
        report_text = report_path.read_text(
            encoding="utf-8",
            errors="replace",
        )
        output.append("\n--- GENERATED REPORT ---")
        output.append(report_text)
    else:
        output.append("\nREPORT FILE NOT FOUND.")

    return result.returncode, "\n".join(output), report_text


def main():
    RESULTS.mkdir(exist_ok=True)

    full_sections = []
    metric_sections = []
    failures = []

    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")

    full_sections.append(f"BENCHMARK RUN: {timestamp}")
    full_sections.append(f"PROJECT: {ROOT}")
    full_sections.append("")

    metric_sections.append(f"BENCHMARK METRICS: {timestamp}")
    metric_sections.append("=" * 90)

    for approach in APPROACHES:
        return_code, full_output, report_text = run_benchmark(approach)

        full_sections.append(full_output)

        if return_code != 0:
            failures.append(approach["name"])

        metric_sections.append("")
        metric_sections.append("=" * 90)
        metric_sections.append(approach["name"])
        metric_sections.append("=" * 90)

        if report_text:
            matched_lines = [
                line.strip()
                for line in report_text.splitlines()
                if METRIC_PATTERN.search(line)
            ]

            if matched_lines:
                metric_sections.extend(matched_lines)
            else:
                metric_sections.append(
                    "No metric lines detected. Check the full report."
                )
        else:
            metric_sections.append("Report unavailable.")

        if return_code != 0:
            metric_sections.append(
                f"ERROR: Evaluator exited with code {return_code}."
            )

    FULL_OUTPUT.write_text(
        "\n\n".join(full_sections),
        encoding="utf-8",
    )

    METRICS_OUTPUT.write_text(
        "\n".join(metric_sections) + "\n",
        encoding="utf-8",
    )

    print("\n" + "=" * 70)
    print("ALL BENCHMARKS FINISHED")
    print("=" * 70)
    print("Full output:", FULL_OUTPUT)
    print("Metrics only:", METRICS_OUTPUT)

    if failures:
        print("\nFailed evaluators:")
        for name in failures:
            print("-", name)
        sys.exit(1)

    print("\nAll five evaluators completed successfully.")


if __name__ == "__main__":
    main()
