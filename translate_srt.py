#!/usr/bin/env python3
"""
Japanese → English SRT Subtitle Translator

Translates .srt subtitle files from Japanese to English using Google Translate
(via deep-translator). Preserves all timing and formatting.

Usage:
    python translate_srt.py input.srt
    python translate_srt.py input.srt -o output.srt
    python translate_srt.py input.srt --batch-size 20 --delay 0.5
"""

import argparse
import re
import sys
import time
from pathlib import Path

import srt
from deep_translator import GoogleTranslator
from tqdm import tqdm


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Translate Japanese .srt subtitles to English."
    )
    parser.add_argument("input", type=Path, help="Path to the input .srt file")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Path to the output .srt file (default: <input>_en.srt)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=30,
        help="Number of subtitles to translate per API call (default: 30)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.3,
        help="Delay in seconds between API calls to avoid rate limiting (default: 0.3)",
    )
    parser.add_argument(
        "--source-lang",
        type=str,
        default="ja",
        help="Source language code (default: ja)",
    )
    parser.add_argument(
        "--target-lang",
        type=str,
        default="en",
        help="Target language code (default: en)",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# SRT tag / whitespace helpers
# ---------------------------------------------------------------------------

# Matches common SRT/ASS styling tags like <i>, </i>, <b>, <font color="...">, {\an8}, etc.
TAG_PATTERN = re.compile(r"(<[^>]+>|\{\\[^}]+\})")


def strip_tags(text: str) -> str:
    """Remove SRT/ASS styling tags from text, keeping the readable content."""
    return TAG_PATTERN.sub("", text)


def preserve_tags(original: str, translated: str) -> str:
    """Re-attach leading/trailing tags from the original line to the translated text."""
    leading_tags: list[str] = []
    trailing_tags: list[str] = []

    # Collect leading tags
    remaining = original
    while True:
        m = TAG_PATTERN.match(remaining)
        if m:
            leading_tags.append(m.group())
            remaining = remaining[m.end() :]
        else:
            break

    # Collect trailing tags
    remaining = original
    while True:
        m = re.search(r"(<[^>]+>|\{\\[^}]+\})\s*$", remaining)
        if m:
            trailing_tags.insert(0, m.group().strip())
            remaining = remaining[: m.start()]
        else:
            break

    return "".join(leading_tags) + translated + "".join(trailing_tags)


# ---------------------------------------------------------------------------
# Translation logic
# ---------------------------------------------------------------------------


def translate_batch(
    texts: list[str],
    translator: GoogleTranslator,
) -> list[str]:
    """Translate a list of texts using a separator-join strategy.

    We join multiple subtitle texts with a unique separator, send them as one
    request, then split the result back apart.  This dramatically reduces the
    number of API calls needed.
    """
    if not texts:
        return []

    separator = " ||| "
    joined = separator.join(texts)

    try:
        result = translator.translate(joined)
        if result is None:
            result = joined  # fallback to original if None
    except Exception as e:
        # Fallback: translate one-by-one if batch fails
        print(f"\n⚠  Batch translation failed ({e}), falling back to one-by-one…")
        results = []
        for t in texts:
            try:
                r = translator.translate(t)
                results.append(r if r is not None else t)
            except Exception:
                results.append(t)  # keep original on failure
            time.sleep(0.2)
        return results

    parts = re.split(r"\s*\|{2,3}\s*", result)

    # If the split didn't produce the right number of parts, fall back to
    # translating individually.
    if len(parts) != len(texts):
        results = []
        for t in texts:
            try:
                r = translator.translate(t)
                results.append(r if r is not None else t)
            except Exception:
                results.append(t)
            time.sleep(0.2)
        return results

    return parts


def translate_subtitles(
    subs: list[srt.Subtitle],
    *,
    source_lang: str = "ja",
    target_lang: str = "en",
    batch_size: int = 30,
    delay: float = 0.3,
) -> list[srt.Subtitle]:
    """Translate a list of srt.Subtitle objects in place and return them."""

    translator = GoogleTranslator(source=source_lang, target=target_lang)

    # Prepare clean texts for translation (tags stripped).
    clean_texts = [strip_tags(sub.content) for sub in subs]

    translated_texts: list[str] = []

    # Process in batches with a progress bar
    total_batches = (len(clean_texts) + batch_size - 1) // batch_size
    with tqdm(total=len(clean_texts), desc="Translating", unit="sub") as pbar:
        for i in range(0, len(clean_texts), batch_size):
            batch = clean_texts[i : i + batch_size]
            results = translate_batch(batch, translator)
            translated_texts.extend(results)
            pbar.update(len(batch))

            if i + batch_size < len(clean_texts):
                time.sleep(delay)

    # Re-attach any tags and build the output subtitles
    output_subs: list[srt.Subtitle] = []
    for sub, translated in zip(subs, translated_texts):
        # If translation returned None or empty, keep original
        if not translated:
            output_subs.append(sub)
            continue

        # Preserve per-line tag structure
        original_lines = sub.content.split("\n")
        translated_lines = translated.split("\n")

        # If line counts differ, just use the translated text directly
        if len(original_lines) == len(translated_lines):
            final_lines = [
                preserve_tags(orig, trans)
                for orig, trans in zip(original_lines, translated_lines)
            ]
        else:
            final_lines = [translated]

        output_subs.append(
            srt.Subtitle(
                index=sub.index,
                start=sub.start,
                end=sub.end,
                content="\n".join(final_lines),
            )
        )

    return output_subs


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    args = parse_args()

    input_path: Path = args.input
    if not input_path.exists():
        print(f"✗ File not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    output_path: Path = args.output or input_path.with_stem(input_path.stem + "_en")

    # Read & parse
    print(f"📂 Reading: {input_path}")
    raw = input_path.read_text(encoding="utf-8-sig")  # handles BOM
    subs = list(srt.parse(raw))
    print(f"   Found {len(subs)} subtitle entries.")

    # Translate
    print(f"🌐 Translating {args.source_lang} → {args.target_lang}…")
    translated_subs = translate_subtitles(
        subs,
        source_lang=args.source_lang,
        target_lang=args.target_lang,
        batch_size=args.batch_size,
        delay=args.delay,
    )

    # Write output
    output_path.write_text(srt.compose(translated_subs), encoding="utf-8")
    print(f"✓ Saved translated subtitles to: {output_path}")


if __name__ == "__main__":
    main()
