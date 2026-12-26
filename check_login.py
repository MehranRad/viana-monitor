"""Phase 2 test: log in, then ask for one notification to prove the session works.
Prints no password, token or cookie values."""
import requests

from app.auth import AuthError, ViannaAuth
from config import BASE_URL, load_settings


def main() -> None:
    settings = load_settings()
    auth = ViannaAuth(BASE_URL, settings.username, settings.password)
    try:
        auth.login()
        print("1) Login: OK")
        source = {"server": "set by the server", "manual": "set by us from the JWT"}
        print(f"2) Token cookie: {source[auth.cookie_source]}")
        print(f"   Cookie names: {sorted(c.name for c in auth.session.cookies)}")

        response = auth.session.get(
            f"{BASE_URL}/api/Notification/FetchNotification",
            params={"pageSize": 1, "pageNumber": 1},
            timeout=30,
            allow_redirects=False,
        )
        print(f"3) Notification API: HTTP {response.status_code}")
        try:
            data = response.json()
            ok = data["messageResponse"]["success"] and isinstance(data["items"], list)
        except (ValueError, KeyError, TypeError):
            ok = False
        if ok:
            print(f"4) Session works. Total notifications: {data.get('totalCount')}")
        else:
            print("4) Session NOT accepted.")
            print(f"   Content type: {response.headers.get('Content-Type')}")
    except AuthError as error:
        print(error)
    except requests.exceptions.SSLError as error:
        print(f"Certificate problem: {error}")
    except requests.RequestException as error:
        print(f"Network problem: {type(error).__name__}: {error}")


if __name__ == "__main__":
    main()
