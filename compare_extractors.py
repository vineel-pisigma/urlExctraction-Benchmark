import csv
import sys
import time
from pathlib import Path
from collections import Counter

from linkify_it import LinkifyIt
from urlextract import URLExtract

PROJECT_BACKEND = Path.home() / "pisigma/Smishing-Detector/backend"
sys.path.insert(0, str(PROJECT_BACKEND))

from app.utils.url_extractor import URLExtractor

DATASET = Path(__file__).parent / "SMSSpamCollection"

linkify = LinkifyIt()
urlextract = URLExtract(
    extract_email=False,
    cache_dns=False,
)

extractors = {
    "Current": lambda text: URLExtractor.extract(text),
    "Linkify": lambda text: [
        match.raw for match in (linkify.match(text) or [])
    ],
    "URLExtract": lambda text: [
        item[0] if isinstance(item, tuple) else item
        for item in urlextract.find_urls(
            text,
            check_dns=False,
            get_indices=True,
        )
    ],
}

messages = []

with DATASET.open("r", encoding="utf-8", errors="replace", newline="") as f:
    for row in csv.reader(f, delimiter="\t"):
        if len(row) >= 2:
            messages.append((row[0], row[1]))

print(f"Messages loaded: {len(messages)}")
print()

results = {}

for name, extractor in extractors.items():
    start = time.perf_counter()
    outputs = []

    for label, message in messages:
        urls = extractor(message)
        outputs.append((label, message, urls))

    elapsed = time.perf_counter() - start
    results[name] = outputs

    total = sum(len(urls) for _, _, urls in outputs)
    messages_with_candidates = sum(bool(urls) for _, _, urls in outputs)
    ham_candidates = sum(
        bool(urls) for label, _, urls in outputs if label == "ham"
    )
    spam_candidates = sum(
        bool(urls) for label, _, urls in outputs if label == "spam"
    )
    unique = {
        url.casefold()
        for _, _, urls in outputs
        for url in urls
    }

    print(f"=== {name} ===")
    print(f"Messages with candidates: {messages_with_candidates}")
    print(f"Ham messages with candidates: {ham_candidates}")
    print(f"Spam messages with candidates: {spam_candidates}")
    print(f"Total URL candidates: {total}")
    print(f"Unique candidates: {len(unique)}")
    print(f"Processing time: {elapsed:.4f} seconds")
    print()

print("=== CURATED TEST CASES ===")

tests = [
    "Visit example.com/login now",
    "I'll call you tomorrow.ca",
    "You are fine. Inshah Allah",
    "Your account is blocked. Visit https://example.com/login now.",
    "Open www.example.co.uk for details",
    "Email me at user@example.com",
    "Visit 192.168.1.10/login",
    "Click https://bit.ly/abc123.",
    "Visit example.com/path?id=123&ref=test",
    "Go to hxxps://example[.]com/login",
    "Message me at support@example.com",
    "This is a normal sentence without any link.",
]

for text in tests:
    print(f"\nText: {text}")
    for name, extractor in extractors.items():
        print(f"  {name}: {extractor(text)}")

print("\n=== FIRST 15 HAM CANDIDATES PER EXTRACTOR ===")

for name, outputs in results.items():
    print(f"\n--- {name} ---")
    shown = 0

    for label, message, urls in outputs:
        if label == "ham" and urls:
            print(f"Message: {message}")
            print(f"Candidates: {urls}")
            shown += 1
            if shown == 15:
                break

