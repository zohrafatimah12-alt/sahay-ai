"""Make the owner-passphrase hash for a hosted deployment.   Run:  python -m utils.owner_hash
Choose a long passphrase (12+ characters) that you do not use anywhere else. Paste the printed line into the host's Secrets.
The passphrase itself is not saved anywhere by this tool."""
import getpass
import sys

from services import access

first = getpass.getpass("Choose an owner passphrase: ")
if len(first) < access.MIN_LENGTH:
    sys.exit(f"Use at least {access.MIN_LENGTH} characters.")
if getpass.getpass("Type it again: ") != first:
    sys.exit("The two did not match.")
print("\nAdd this line to the host's Secrets (keep it private):\n")
print(f'SAHAY_OWNER_HASH = "{access.make_hash(first)}"')
