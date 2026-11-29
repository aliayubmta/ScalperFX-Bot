import json
import sys
import urllib.request


def main() -> int:
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000/api/health"
    try:
        with urllib.request.urlopen(url, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            print(json.dumps(data, indent=2))
            return 0 if data.get("status") == "OK" else 1
    except Exception as exc:
        print(json.dumps({"status": "UNHEALTHY", "error": str(exc)}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
