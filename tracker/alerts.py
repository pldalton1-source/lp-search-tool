"""macOS notifications via osascript."""
import subprocess


def notify(title: str, message: str, url: str | None = None):
    """Send a macOS notification. URL is included in message text."""
    body = message if not url else f"{message}\n{url}"
    # Escape double quotes for AppleScript
    safe_title = title.replace('"', "'")
    safe_body = body.replace('"', "'").replace("\n", " — ")
    script = f'display notification "{safe_body}" with title "{safe_title}"'
    try:
        subprocess.run(["osascript", "-e", script], check=False, timeout=5)
    except Exception:
        pass
