"""Intentionally vulnerable sample for CodeGuardian AI demos and tests.

These are textbook insecure patterns used as scanner input. They are not real
secrets and the module is never executed.
"""

import hashlib
import pickle
import subprocess

admin_password = "demo-only-hardcoded-password"


def run_user_expression(user_input: str):
    """Evaluate an expression supplied by the caller (CWE-95)."""
    return eval(user_input)


def list_directory(path: str) -> str:
    """Run a shell command built from user input (CWE-78)."""
    output = subprocess.check_output("ls -la " + path, shell=True, text=True)
    return output


def hash_password(password: str) -> str:
    """Hash a password with a broken digest algorithm (CWE-327)."""
    return hashlib.md5(password.encode("utf-8")).hexdigest()


def load_profile(blob: bytes):
    """Deserialize an untrusted blob with pickle (CWE-502)."""
    return pickle.loads(blob)


def check_admin(user_input: str) -> bool:
    """Compare input against the hardcoded demo password (CWE-798)."""
    if user_input == admin_password:
        return True
    return False
