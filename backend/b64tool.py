
import argparse
import base64
import binascii
import re
import sys
from urllib.parse import quote, quote_plus, unquote, unquote_plus


# =========================================================
# CONFIGURATION
# =========================================================

FORMATS = ["base64", "base64url", "base32", "hex", "url"]
CONFIDENCE_THRESHOLD = 0.60
MAX_PEEL_DEPTH = 20


# =========================================================
# TERMINAL DISPLAY
# =========================================================

def banner():
    print("""
██████╗  ██████╗ ██╗  ██╗████████╗ ██████╗  ██████╗ ██╗
██╔══██╗██╔════╝ ██║  ██║╚══██╔══╝██╔═══██╗██╔═══██╗██║
██████╔╝██║  ███╗███████║   ██║   ██║   ██║██║   ██║██║
██╔══██╗██║   ██║╚════██║   ██║   ██║   ██║██║   ██║██║
██████╔╝╚██████╔╝     ██║   ██║   ╚██████╔╝╚██████╔╝███████╗
╚═════╝  ╚═════╝      ╚═╝   ╚═╝    ╚═════╝  ╚══════╝
    """)


def panel(title, content):
    width = 65
    print("\n+" + "-" * width + "+")
    print("| " + title.center(width - 2) + " |")
    print("+" + "-" * width + "+")
    for line in str(content).splitlines() or [""]:
        print("| " + line[:width - 2].ljust(width - 2) + " |")
    print("+" + "-" * width + "+")


def truncate(value, limit=72):
    if len(value) <= limit:
        return value
    return value[:limit] + "..."


# =========================================================
# INPUT HANDLING
# =========================================================

def get_input(data=None, file=None):
    if file:
        with open(file, "rb") as f:
            return f.read()

    if data is not None:
        return data.encode("utf-8")

    if not sys.stdin.isatty():
        return sys.stdin.buffer.read()

    raise ValueError("Input required. Use text, --file, or piped input.")


def get_text(data=None, file=None):
    raw = get_input(data, file)
    return raw.decode("utf-8").strip()


# =========================================================
# ENCODING
# =========================================================

def encode(data, fmt, form=False):
    if fmt == "base64":
        return base64.b64encode(data).decode()

    if fmt == "base64url":
        return base64.urlsafe_b64encode(data).decode()

    if fmt == "base32":
        return base64.b32encode(data).decode()

    if fmt == "hex":
        return data.hex()

    if fmt == "url":
        text = data.decode("utf-8")
        return quote_plus(text) if form else quote(text, safe="")

    raise ValueError("Unsupported encoding format.")


# =========================================================
# DECODING
# =========================================================

def decode(data, fmt, form=False):
    cleaned = data.strip()

    if fmt == "base64":
        cleaned = "".join(cleaned.split())
        return base64.b64decode(cleaned, validate=True)

    if fmt == "base64url":
        cleaned = "".join(cleaned.split())
        cleaned += "=" * (-len(cleaned) % 4)
        return base64.b64decode(
            cleaned,
            altchars=b"-_",
            validate=True
        )

    if fmt == "base32":
        cleaned = "".join(cleaned.split()).upper()
        cleaned += "=" * (-len(cleaned) % 8)
        return base64.b32decode(cleaned)

    if fmt == "hex":
        for sep in [" ", ":", "-", "."]:
            cleaned = cleaned.replace(sep, "")
        return bytes.fromhex(cleaned)

    if fmt == "url":
        result = unquote_plus(cleaned) if form else unquote(cleaned)
        return result.encode("utf-8")

    raise ValueError("Unsupported encoding format.")


# =========================================================
# FORMAT DETECTION
# =========================================================

def printable(data):
    try:
        text = data.decode("utf-8")
        if not text:
            return False

        count = sum(
            char.isprintable() or char in "\n\r\t"
            for char in text
        )

        return count / len(text) >= 0.8

    except UnicodeDecodeError:
        return False


def detect(data):
    results = {}
    cleaned = "".join(data.split())

    # BASE64
    score = 0

    if len(cleaned) >= 4:
        if re.fullmatch(r"[A-Za-z0-9+/]*={0,2}", cleaned):
            if len(cleaned) % 4 == 0:
                try:
                    decoded = decode(cleaned, "base64")
                    score = 0.40

                    if cleaned.endswith("="):
                        score += 0.10

                    if "+" in cleaned or "/" in cleaned:
                        score += 0.10

                    if (
                        any(c.isupper() for c in cleaned)
                        and any(c.islower() for c in cleaned)
                    ):
                        score += 0.10

                    if len(cleaned) >= 8:
                        score += 0.05

                    score += 0.15

                    if printable(decoded):
                        score += 0.15

                except (ValueError, binascii.Error):
                    score = 0

    results["base64"] = min(score, 1.0)

    # BASE64URL
    score = 0

    if len(cleaned) >= 4 and re.fullmatch(
        r"[A-Za-z0-9_-]+={0,2}", cleaned
    ):
        if "-" in cleaned or "_" in cleaned:
            try:
                decoded = decode(cleaned, "base64url")
                score = 0.55

                if printable(decoded):
                    score += 0.15

                score += 0.15

            except (ValueError, binascii.Error):
                score = 0

    results["base64url"] = min(score, 1.0)

    # BASE32
    score = 0

    if len(cleaned) >= 4 and re.fullmatch(
        r"[A-Z2-7]+=*", cleaned.upper()
    ):
        try:
            decoded = decode(cleaned, "base32")
            score = 0.35

            if cleaned == cleaned.upper():
                score += 0.10

            score += 0.15

            if printable(decoded):
                score += 0.15

        except (ValueError, binascii.Error):
            score = 0

    results["base32"] = min(score, 1.0)

    # HEX
    score = 0
    hex_clean = data.strip()

    for sep in [" ", ":", "-", "."]:
        hex_clean = hex_clean.replace(sep, "")

    if (
        len(hex_clean) >= 4
        and len(hex_clean) % 2 == 0
        and re.fullmatch(r"[0-9a-fA-F]+", hex_clean)
    ):
        try:
            decoded = decode(data, "hex")
            score = 0.30

            if any(c in "abcdefABCDEF" for c in hex_clean):
                score += 0.10

            else:
                score -= 0.10

            if len(hex_clean) >= 8:
                score += 0.05

            score += 0.10

            if printable(decoded):
                score += 0.15

        except (ValueError, binascii.Error):
            score = 0

    results["hex"] = min(max(score, 0), 1.0)

    # URL
    score = 0
    matches = re.findall(r"%[0-9a-fA-F]{2}", data)

    if len(data) >= 4 and matches:
        ratio = (len(matches) * 3) / len(data)
        score = 0.30 + min(ratio * 0.40, 0.35)

        decoded = unquote(data)

        if decoded != data:
            score += 0.15

    results["url"] = min(score, 1.0)

    return sorted(
        results.items(),
        key=lambda item: item[1],
        reverse=True
    )


# =========================================================
# PEEL - RECURSIVE DECODING
# =========================================================

def peel(data, max_depth=MAX_PEEL_DEPTH):
    current = data
    layers = []

    for depth in range(1, max_depth + 1):
        results = detect(current)

        if not results:
            break

        fmt, confidence = results[0]

        if confidence < CONFIDENCE_THRESHOLD:
            break

        try:
            decoded = decode(current, fmt)
            decoded_text = decoded.decode("utf-8")
        except (ValueError, UnicodeError, binascii.Error):
            break

        if decoded_text == current:
            break

        layers.append({
            "depth": depth,
            "format": fmt,
            "confidence": confidence,
            "output": decoded_text
        })

        current = decoded_text

    return layers, current


# =========================================================
# COMMANDS
# =========================================================

def command_encode(args):
    raw = get_input(args.data, args.file)
    result = encode(raw, args.format, args.form)
    panel(f"{args.format.upper()} ENCODED", result)


def command_decode(args):
    raw = get_text(args.data, args.file)
    result = decode(raw, args.format, args.form)

    try:
        output = result.decode("utf-8")
    except UnicodeDecodeError:
        output = result.hex()

    panel("DECODED OUTPUT", output)


def command_detect(args):
    raw = get_text(args.data, args.file)
    results = detect(raw)

    print("\nDETECTION RESULTS")
    print("-" * 65)
    print(f"{'FORMAT':<18}{'CONFIDENCE':<18}{'STATUS'}")
    print("-" * 65)

    for fmt, confidence in results:
        if confidence >= CONFIDENCE_THRESHOLD:
            status = "DETECTED"
        elif confidence > 0:
            status = "BELOW THRESHOLD"
        else:
            status = "NO MATCH"

        print(f"{fmt:<18}{confidence:>6.0%}              {status}")

    detected = [
        item for item in results
        if item[1] >= CONFIDENCE_THRESHOLD
    ]

    if not detected:
        print("\nNo encoding format detected.")


def command_peel(args):
    raw = get_text(args.data, args.file)
    layers, final = peel(raw, args.max_depth)

    if not layers:
        print("\nNo encoding layers detected.")
        return

    print(f"\nPeeled {len(layers)} encoding layer(s)\n")

    for layer in layers:
        print(
            f"Layer {layer['depth']} | "
            f"{layer['format']} | "
            f"{layer['confidence']:.0%}"
        )
        print(f"  {truncate(layer['output'])}\n")

    panel("FINAL OUTPUT", final)


def command_chain(args):
    current = get_input(args.data, args.file)
    steps = [x.strip().lower() for x in args.steps.split(",")]

    if not steps or any(x not in FORMATS for x in steps):
        raise ValueError(
            "Invalid format. Available formats: "
            + ", ".join(FORMATS)
        )

    print("\nENCODING CHAIN\n")

    for index, fmt in enumerate(steps):
        current = encode(current, fmt).encode("utf-8")

        marker = "START" if index == 0 else "STEP"
        print(f"[{marker}] {fmt}")
        print(f"  {truncate(current.decode())}\n")

    panel("CHAIN RESULT", current.decode())


# =========================================================
# ARGUMENT PARSER
# =========================================================

def main():
    parser = argparse.ArgumentParser(
        prog="b64tool",
        description="Multi-format Encoding/Decoding Tool"
    )

    parser.add_argument(
        "--version",
        action="version",
        version="b64tool 1.0.0"
    )

    sub = parser.add_subparsers(
        dest="command",
        required=True
    )

    # ENCODE
    p = sub.add_parser("encode", help="Encode text")
    p.add_argument("data", nargs="?")
    p.add_argument("-f", "--format", choices=FORMATS, default="base64")
    p.add_argument("-i", "--file")
    p.add_argument("--form", action="store_true")
    p.set_defaults(func=command_encode)

    # DECODE
    p = sub.add_parser("decode", help="Decode text")
    p.add_argument("data", nargs="?")
    p.add_argument("-f", "--format", choices=FORMATS, default="base64")
    p.add_argument("-i", "--file")
    p.add_argument("--form", action="store_true")
    p.set_defaults(func=command_decode)

    # DETECT
    p = sub.add_parser("detect", help="Detect encoding")
    p.add_argument("data", nargs="?")
    p.add_argument("-i", "--file")
    p.set_defaults(func=command_detect)

    # PEEL
    p = sub.add_parser("peel", help="Recursively decode")
    p.add_argument("data", nargs="?")
    p.add_argument("-i", "--file")
    p.add_argument("-d", "--max-depth", type=int, default=MAX_PEEL_DEPTH)
    p.set_defaults(func=command_peel)

    # CHAIN
    p = sub.add_parser("chain", help="Chain multiple encodings")
    p.add_argument("data", nargs="?")
    p.add_argument(
        "-s", "--steps",
        default="base64",
        help="Example: base64,hex,url"
    )
    p.add_argument("-i", "--file")
    p.set_defaults(func=command_chain)

    args = parser.parse_args()

    try:
        args.func(args)
    except (ValueError, OSError, binascii.Error) as error:
        print(f"\nError: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    banner()

    if len(sys.argv) == 1:
        print("""
Pilih menu:
1. Encode
2. Decode
3. Detect
4. Peel
5. Chain
""")

        choice = input("Masukkan pilihan (1-5): ")

        commands = {
            "1": "encode",
            "2": "decode",
            "3": "detect",
            "4": "peel",
            "5": "chain"
        }

        if choice not in commands:
            print("Pilihan tidak valid!")
            sys.exit(1)

        sys.argv.extend([commands[choice], input("Masukkan teks: ")])

    main()