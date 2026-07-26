# SRT Subtitle Translator (Japanese → English)

Translates `.srt` subtitle files from Japanese to English using Google Translate. No API key required.

## Setup

```bash
pip install -r requirements.txt
```

## Usage

```bash
# Basic — outputs <filename>_en.srt
python translate_srt.py input.srt

# Custom output path
python translate_srt.py input.srt -o translated.srt

# Adjust batch size & delay (for large files / rate limiting)
python translate_srt.py input.srt --batch-size 20 --delay 0.5
```

## Options

| Flag             | Default | Description                                  |
| ---------------- | ------- | -------------------------------------------- |
| `input`          | —       | Path to the input `.srt` file                |
| `-o / --output`  | auto    | Output file path (default: `<input>_en.srt`) |
| `--batch-size`   | 30      | Subtitles per API call                       |
| `--delay`        | 0.3     | Seconds between API calls                    |
| `--source-lang`  | `ja`    | Source language code                          |
| `--target-lang`  | `en`    | Target language code                         |

## How It Works

1. Parses the `.srt` file preserving all timing data
2. Strips styling tags (e.g. `<i>`, `{\an8}`) before translation
3. Batch-translates text via Google Translate (free, no key needed)
4. Re-attaches styling tags to the translated text
5. Writes a new `.srt` file with identical timing
