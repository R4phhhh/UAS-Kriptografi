
const encoder = new TextEncoder();
const decoder = new TextDecoder("utf-8", { fatal: true });

const B32_STD = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
const B32_HEX = "0123456789ABCDEFGHIJKLMNOPQRSTUV";

// =========================
// BASE64
// =========================

function bytesToB64(bytes) {
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin);
}

function b64ToBytes(str) {
  const bin = atob(str);
  const out = new Uint8Array(bin.length);

  for (let i = 0; i < bin.length; i++) {
    out[i] = bin.charCodeAt(i);
  }

  return out;
}

// =========================
// BASE32
// =========================

function bytesToB32(bytes, alphabet = B32_STD) {
  let bits = 0;
  let value = 0;
  let out = "";

  for (const b of bytes) {
    value = (value << 8) | b;
    bits += 8;

    while (bits >= 5) {
      out += alphabet[(value >>> (bits - 5)) & 31];
      bits -= 5;
    }
  }

  if (bits > 0) {
    out += alphabet[(value << (5 - bits)) & 31];
  }

  while (out.length % 8 !== 0) out += "=";

  return out;
}

function b32ToBytes(str, alphabet = B32_STD) {
  const cleaned = str
    .replace(/\s+/g, "")
    .toUpperCase()
    .replace(/=+$/, "");

  let bits = 0;
  let value = 0;
  const out = [];

  for (const ch of cleaned) {
    const idx = alphabet.indexOf(ch);

    if (idx === -1) {
      throw new Error("Karakter Base32 tidak valid.");
    }

    value = (value << 5) | idx;
    bits += 5;

    if (bits >= 8) {
      out.push((value >>> (bits - 8)) & 255);
      bits -= 8;
    }
  }

  return new Uint8Array(out);
}

// =========================
// ENCODE
// =========================

function jsEncodeSingle(text, fmt, opts = {}) {
  const bytes = encoder.encode(text);

  if (fmt === "base64") {
    return bytesToB64(bytes);
  }

  if (fmt === "base64url") {
    return bytesToB64(bytes)
      .replace(/\+/g, "-")
      .replace(/\//g, "_")
      .replace(/=+$/, "");
  }

  if (fmt === "base32") {
    return bytesToB32(
      bytes,
      opts.b32_hex ? B32_HEX : B32_STD
    );
  }

  if (fmt === "hex") {
    let hex = Array.from(bytes)
      .map(b => b.toString(16).padStart(2, "0"))
      .join("");

    if (opts.hex_upper) hex = hex.toUpperCase();

    if (opts.hex_sep === "space") {
      hex = hex.match(/.{1,2}/g)?.join(" ") || "";
    }

    if (opts.hex_sep === "colon") {
      hex = hex.match(/.{1,2}/g)?.join(":") || "";
    }

    return hex;
  }

  if (fmt === "url") {
    const result = encodeURIComponent(text);
    return opts.form ? result.replace(/%20/g, "+") : result;
  }

  throw new Error("Format tidak didukung.");
}

// =========================
// DECODE
// =========================

function jsDecodeBytes(text, fmt, opts = {}) {
  let cleaned = text.trim();

  if (fmt === "base64") {
    cleaned = cleaned.replace(/\s+/g, "");

    if (
      !/^[A-Za-z0-9+/]*={0,2}$/.test(cleaned) ||
      cleaned.length % 4 !== 0
    ) {
      throw new Error("Input Base64 tidak valid.");
    }

    return b64ToBytes(cleaned);
  }

  if (fmt === "base64url") {
    cleaned = cleaned
      .replace(/\s+/g, "")
      .replace(/-/g, "+")
      .replace(/_/g, "/");

    cleaned += "=".repeat((4 - (cleaned.length % 4)) % 4);

    return b64ToBytes(cleaned);
  }

  if (fmt === "base32") {
    return b32ToBytes(
      cleaned,
      opts.b32_hex ? B32_HEX : B32_STD
    );
  }

  if (fmt === "hex") {
    cleaned = cleaned.replace(/[\s:\-.]/g, "");

    if (
      cleaned.length % 2 !== 0 ||
      !/^[0-9a-fA-F]*$/.test(cleaned)
    ) {
      throw new Error("Input Hexadecimal tidak valid.");
    }

    const out = new Uint8Array(cleaned.length / 2);

    for (let i = 0; i < out.length; i++) {
      out[i] = parseInt(cleaned.substr(i * 2, 2), 16);
    }

    return out;
  }

  if (fmt === "url") {
    const raw = opts.form
      ? cleaned.replace(/\+/g, " ")
      : cleaned;

    return encoder.encode(decodeURIComponent(raw));
  }

  throw new Error("Format tidak didukung.");
}

function jsDecodeSingle(text, fmt, opts = {}) {
  const bytes = jsDecodeBytes(text, fmt, opts);

  try {
    return decoder.decode(bytes);
  } catch {
    return Array.from(bytes)
      .map(b => b.toString(16).padStart(2, "0"))
      .join("");
  }
}

// =========================
// PRINTABLE BYTE CHECK
// =========================

function isPrintableBytes(bytes) {
  try {
    const str = decoder.decode(bytes);

    if (!str) return false;

    let ok = 0;

    for (const ch of str) {
      const c = ch.charCodeAt(0);

      if (
        (c >= 32 && c !== 127) ||
        ch === "\n" ||
        ch === "\r" ||
        ch === "\t"
      ) {
        ok++;
      }
    }

    return ok / str.length >= 0.8;
  } catch {
    return false;
  }
}

// =========================
// AUTO DETECT
// =========================

function jsDetect(payload) {
  const data = (payload.data || "").trim();

  if (!data) {
    throw new Error("Masukkan teks terlebih dahulu untuk dideteksi.");
  }

  const cleaned = data.replace(/\s+/g, "");

  const scores = {
    base64: 0,
    base64url: 0,
    base32: 0,
    hex: 0,
    url: 0
  };

  // Base64
  if (
    cleaned.length >= 4 &&
    /^[A-Za-z0-9+/]*={0,2}$/.test(cleaned) &&
    cleaned.length % 4 === 0
  ) {
    try {
      const dec = jsDecodeBytes(cleaned, "base64");

      let s = 0.40;

      if (cleaned.endsWith("=")) s += 0.10;
      if (cleaned.includes("+") || cleaned.includes("/")) s += 0.10;
      if (/[A-Z]/.test(cleaned) && /[a-z]/.test(cleaned)) s += 0.10;
      if (cleaned.length >= 8) s += 0.05;

      s += 0.15;

      if (isPrintableBytes(dec)) s += 0.15;

      scores.base64 = Math.min(s, 1);
    } catch {}
  }

  // Base64URL
  if (
    cleaned.length >= 4 &&
    /^[A-Za-z0-9_-]+={0,2}$/.test(cleaned) &&
    /[-_]/.test(cleaned)
  ) {
    try {
      const dec = jsDecodeBytes(cleaned, "base64url");

      let s = 0.55 + 0.15;

      if (isPrintableBytes(dec)) s += 0.15;

      scores.base64url = Math.min(s, 1);
    } catch {}
  }

  // Base32
  if (
    cleaned.length >= 4 &&
    /^[A-Z2-7]+=*$/i.test(cleaned)
  ) {
    try {
      const dec = jsDecodeBytes(cleaned, "base32");

      let s = 0.35 + 0.15;

      if (cleaned === cleaned.toUpperCase()) s += 0.10;
      if (isPrintableBytes(dec)) s += 0.15;

      scores.base32 = Math.min(s, 1);
    } catch {}
  }

  // Hexadecimal
  const hexClean = data.replace(/[\s:\-.]/g, "");

  if (
    hexClean.length >= 4 &&
    hexClean.length % 2 === 0 &&
    /^[0-9a-fA-F]+$/.test(hexClean)
  ) {
    try {
      const dec = jsDecodeBytes(data, "hex");

      let s = 0.30 + 0.10;

      s += /[a-fA-F]/.test(hexClean) ? 0.10 : -0.10;

      if (hexClean.length >= 8) s += 0.05;
      if (isPrintableBytes(dec)) s += 0.15;

      scores.hex = Math.min(Math.max(s, 0), 1);
    } catch {}
  }

  // URL Encoding
  const urlMatches = data.match(/%[0-9a-fA-F]{2}/g);

  if (data.length >= 4 && urlMatches) {
    const ratio = (urlMatches.length * 3) / data.length;

    let s = 0.30 + Math.min(ratio * 0.40, 0.35);

    try {
      if (decodeURIComponent(data) !== data) s += 0.15;
    } catch {}

    scores.url = Math.min(s, 1);
  }

  const results = Object.entries(scores)
    .sort((a, b) => b[1] - a[1])
    .map(([format, confidence]) => ({
      format,
      confidence: Number(confidence.toFixed(4)),
      percent: Math.round(confidence * 100),
      status:
        confidence >= 0.6
          ? "DETECTED"
          : confidence > 0
            ? "BELOW THRESHOLD"
            : "NO MATCH"
    }));

  return {
    threshold: 0.6,
    results,
    top_match: results[0].confidence >= 0.6
      ? results[0]
      : null
  };
}

// =========================
// PEEL
// =========================

function jsPeel(payload) {
  let current = (payload.data || "").trim();

  if (!current) {
    throw new Error("Masukkan teks encoded terlebih dahulu untuk proses Peel.");
  }

  const maxDepth = Math.max(
    1,
    Math.min(Number(payload.max_depth) || 20, 50)
  );

  const layers = [];

  for (let depth = 1; depth <= maxDepth; depth++) {
    const det = jsDetect({ data: current });
    const top = det.results[0];

    if (!top || top.confidence < 0.6) break;

    try {
      const decText = decoder.decode(
        jsDecodeBytes(current, top.format)
      );

      if (decText === current) break;

      layers.push({
        depth,
        format: top.format,
        confidence: top.confidence,
        percent: top.percent,
        output: decText
      });

      current = decText;
    } catch {
      break;
    }
  }

  return {
    layers,
    final: current,
    count: layers.length
  };
}

// =========================
// CHAIN
// =========================

function jsChain(payload) {
  const steps = (payload.steps || "")
    .split(",")
    .map(s => s.trim().toLowerCase())
    .filter(Boolean);

  const valid = [
    "base64",
    "base64url",
    "base32",
    "hex",
    "url"
  ];

  if (!steps.length || steps.some(s => !valid.includes(s))) {
    throw new Error(
      "Format langkah tidak valid. Pilihan: " + valid.join(", ")
    );
  }

  let current = payload.data || "";
  const history = [];

  steps.forEach((fmt, i) => {
    current = jsEncodeSingle(current, fmt);

    history.push({
      step: i + 1,
      format: fmt,
      output: current
    });
  });

  return {
    steps: history,
    result: current
  };
}

// =========================
// EXPORT FUNCTIONS
// =========================

export {
  encoder,
  decoder,
  B32_STD,
  B32_HEX,
  bytesToB64,
  b64ToBytes,
  bytesToB32,
  b32ToBytes,
  jsEncodeSingle,
  jsDecodeBytes,
  jsDecodeSingle,
  isPrintableBytes,
  jsDetect,
  jsPeel,
  jsChain
};


// =========================
// PUBLIC API COMPATIBILITY
// =========================

function encode(data, format = "base64", form = false) {
    return jsEncodeSingle(data, format, { form });
}

function decode(data, format = "base64", form = false) {
    return jsDecodeBytes(data, format, { form });
}

function detect(data) {
    const result = jsDetect({ data });

    return result.results.map(item => [
        item.format,
        item.confidence
    ]);
}

function peel(data, maxDepth = 20) {
    const result = jsPeel({
        data,
        max_depth: maxDepth
    });

    return {
        layers: result.layers,
        result: result.final,
        count: result.count
    };
}

function chain(data, steps = []) {
    const result = jsChain({
        data,
        steps: steps.join(",")
    });

    return result;
}

export {
    encode,
    decode,
    detect,
    peel,
    chain
};