import threading

from pycloudflared import try_cloudflare

from backend import config
from backend.app import create_app

app = create_app()

if __name__ == "__main__":
    tunnel = try_cloudflare(port=5000, verbose=False)
    config.PUBLIC_URL = tunnel.tunnel
    # keep reading cloudflared's log so it never gets stuck
    threading.Thread(target=lambda: list(iter(lambda: tunnel.process.stderr.readline(), "")) and None,
                     daemon=True).start()

    print(f"\n  Public link  ->  {tunnel.tunnel}")
    print("  QR code      ->  http://127.0.0.1:5000/qr\n")
    app.run(host="127.0.0.1", port=5000, debug=False)