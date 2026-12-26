"""Who may do what in the review. Plain functions only: no screens, no storage.

The rules live here and not on the screen, so no screen can forget to ask.
"""
import hashlib
import hmac
import secrets
from dataclasses import dataclass

# What each role may do. "correct" means changing a mark, which is a legal judgement.
RIGHTS = {
    "attorney": frozenset({"approve", "correct"}),
    "hr": frozenset({"approve"}),
    # An auditor reads the findings and the log and changes nothing.
    "auditor": frozenset(),
}
MIN_PASSWORD = 12
# scrypt makes every guess slow and memory-hungry. These values follow the OWASP password storage advice (16 MB, 5 passes).
COST = {"n": 2 ** 14, "r": 8, "p": 5, "maxmem": 64 * 1024 * 1024}


@dataclass(frozen=True)
class User:
    """A person who is signed in. checked is False for a demo account, because anybody can open one."""
    username: str
    name: str
    role: str
    checked: bool = True


@dataclass(frozen=True)
class Account:
    """One reviewer in the settings. It holds a scrambled password and never the password itself."""
    username: str
    role: str
    name: str
    secret: str


def may(user: User | None, action: str) -> bool:
    """True when this person's role allows the action. Nobody signed in means no."""
    return user is not None and action in RIGHTS.get(user.role, frozenset())


def scramble(password: str, salt: bytes | None = None) -> str:
    """A one-way form of a password, as salt.hash. The salt makes equal passwords look different."""
    salt = salt or secrets.token_bytes(16)
    return f"{salt.hex()}.{hashlib.scrypt(password.encode(), salt=salt, **COST).hex()}"


def fits(password: str, secret: str) -> bool:
    """Compare in constant time, so the time taken gives nothing away."""
    return hmac.compare_digest(scramble(password, bytes.fromhex(secret.split(".")[0])), secret)


def read_accounts(setting: str) -> dict[str, Account]:
    """Read "username|role|name|salt.hash" entries, separated by semicolons or new lines.

    A mistake raises ValueError. The app then lets nobody in, instead of falling back to the open demo accounts.
    """
    accounts = {}
    for number, entry in enumerate((e.strip() for e in setting.replace("\n", ";").split(";") if e.strip()), start=1):
        parts = [p.strip() for p in entry.split("|")]
        if len(parts) != 4 or not all(parts) or parts[1] not in RIGHTS:
            raise ValueError(f"entry {number}")
        username, role, name, secret = parts
        salt, _, digest = secret.partition(".")
        try:
            sizes = len(bytes.fromhex(salt)), len(bytes.fromhex(digest))
        except ValueError:
            raise ValueError(f"entry {number}") from None
        if sizes != (16, 64) or username.lower() in accounts:
            raise ValueError(f"entry {number}")
        accounts[username.lower()] = Account(username.lower(), role, name, secret)
    return accounts
