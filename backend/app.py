
from flask import Flask, request, jsonify
from flask_cors import CORS
import binascii

import b64tool

app = Flask(__name__)

# Izinkan website mengakses API.
# Nanti ganti dengan domain Firebase Hosting milikmu.
CORS(app)


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "status": "online",
        "message": "Base64 API is running"
    })


@app.route("/api/convert", methods=["POST"])
def convert():
    try:
        data = request.get_json(silent=True) or {}

        action = data.get("action")
        text = data.get("text", "")
        fmt = data.get("format", "base64")
        form = data.get("form", False)

        if not isinstance(text, str):
            return jsonify({"error": "Input harus berupa teks."}), 400

        if not text:
            return jsonify({"error": "Input tidak boleh kosong."}), 400

        if action == "encode":
            result = b64tool.encode(
                text.encode("utf-8"),
                fmt,
                form
            )

            return jsonify({
                "success": True,
                "action": "encode",
                "format": fmt,
                "result": result
            })

        elif action == "decode":
            result = b64tool.decode(
                text,
                fmt,
                form
            )

            try:
                output = result.decode("utf-8")
            except UnicodeDecodeError:
                output = result.hex()

            return jsonify({
                "success": True,
                "action": "decode",
                "format": fmt,
                "result": output
            })

        elif action == "detect":
            results = b64tool.detect(text)

            return jsonify({
                "success": True,
                "action": "detect",
                "results": [
                    {
                        "format": name,
                        "confidence": confidence,
                        "status": (
                            "DETECTED"
                            if confidence >= b64tool.CONFIDENCE_THRESHOLD
                            else "BELOW THRESHOLD"
                            if confidence > 0
                            else "NO MATCH"
                        )
                    }
                    for name, confidence in results
                ]
            })

        elif action == "peel":
            max_depth = data.get("max_depth", b64tool.MAX_PEEL_DEPTH)

            if not isinstance(max_depth, int) or not 1 <= max_depth <= 20:
                return jsonify({
                    "error": "Max depth harus antara 1 sampai 20."
                }), 400

            layers, final = b64tool.peel(text, max_depth)

            return jsonify({
                "success": True,
                "action": "peel",
                "layers": layers,
                "result": final
            })

        elif action == "chain":
            steps = data.get("steps", ["base64"])

            if not isinstance(steps, list) or not steps:
                return jsonify({
                    "error": "Steps harus berupa daftar format encoding."
                }), 400

            if any(
                not isinstance(step, str)
                or step.lower() not in b64tool.FORMATS
                for step in steps
            ):
                return jsonify({
                    "error": "Format encoding tidak valid."
                }), 400

            current = text.encode("utf-8")
            chain_results = []

            for step in steps:
                step = step.lower()
                current = b64tool.encode(current, step).encode("utf-8")

                chain_results.append({
                    "format": step,
                    "output": current.decode("utf-8")
                })

            return jsonify({
                "success": True,
                "action": "chain",
                "steps": chain_results,
                "result": current.decode("utf-8")
            })

        else:
            return jsonify({
                "error": "Action tidak valid."
            }), 400

    except (ValueError, UnicodeError, binascii.Error) as error:
        return jsonify({
            "success": False,
            "error": str(error)
        }), 400

    except Exception:
        app.logger.exception("API error")
        return jsonify({
            "success": False,
            "error": "Terjadi kesalahan pada server."
        }), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)