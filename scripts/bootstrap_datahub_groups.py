#!/usr/bin/env python3
"""
Bootstrap DataHub groups and assign them to built-in roles.

Connects to DataHub frontend, authenticates as the native admin,
then creates groups and maps each to a DataHub built-in role.

Commands:
    add-defaults        Create the three pre-defined Keycloak-synced groups.
    add                 Create a single custom group (requires --name, --role).

Usage:
    # Add the three default groups (datahub_admins / editors / readers)
    python scripts/bootstrap_datahub_groups.py add-defaults

    # Add a single custom group
    python scripts/bootstrap_datahub_groups.py add --name my_team --role Editor
    python scripts/bootstrap_datahub_groups.py add --name ops_team --role Admin --description "Ops team"

Environment overrides (optional):
    DATAHUB_FRONTEND_URL   default: http://localhost:9002
    DATAHUB_ADMIN_USER     default: datahub
    DATAHUB_ADMIN_PASS     default: datahub
"""

import argparse
import os
import sys
import requests

FRONTEND_URL = os.getenv("DATAHUB_FRONTEND_URL", "http://localhost:9002")
ADMIN_USER = os.getenv("DATAHUB_ADMIN_USER", "datahub")
ADMIN_PASS = os.getenv("DATAHUB_ADMIN_PASS", "datahub")

VALID_ROLES = ("Admin", "Editor", "Reader")

# Pre-defined groups mirroring the Keycloak setup
# (group_id, description, role_name)
DEFAULT_GROUPS = [
    ("datahub_admins",  "Full platform administration. Mirrors Keycloak group datahub_admins.", "Admin"),
    ("datahub_editors", "Edit metadata and lineage. Mirrors Keycloak group datahub_editors.",   "Editor"),
    ("datahub_readers", "Read-only access. Mirrors Keycloak group datahub_readers.",            "Reader"),
]

# ── GraphQL mutations ──────────────────────────────────────────────────────────

CREATE_GROUP_MUTATION = """
mutation CreateGroup($input: CreateGroupInput!) {
  createGroup(input: $input)
}
"""

BATCH_ASSIGN_ROLE_MUTATION = """
mutation BatchAssignRole($input: BatchAssignRoleInput!) {
  batchAssignRole(input: $input)
}
"""


# ── DataHub helpers ────────────────────────────────────────────────────────────

def login() -> requests.Session:
    session = requests.Session()
    resp = session.post(
        f"{FRONTEND_URL}/logIn",
        json={"username": ADMIN_USER, "password": ADMIN_PASS},
        timeout=15,
    )
    if resp.status_code != 200:
        print(f"  Login failed ({resp.status_code}): {resp.text}")
        sys.exit(1)
    return session


def graphql(session: requests.Session, query: str, variables: dict) -> dict:
    resp = session.post(
        f"{FRONTEND_URL}/api/v2/graphql",
        json={"query": query, "variables": variables},
        headers={"Content-Type": "application/json"},
        timeout=15,
    )
    resp.raise_for_status()
    body = resp.json()
    if "errors" in body:
        raise RuntimeError(body["errors"])
    return body.get("data", {})


def create_group(session: requests.Session, group_id: str, description: str) -> bool:
    try:
        graphql(
            session,
            CREATE_GROUP_MUTATION,
            {"input": {"id": group_id, "name": group_id, "description": description}},
        )
        return True
    except RuntimeError as e:
        err = str(e)
        if "already exists" in err.lower() or "conflict" in err.lower():
            print("    (already exists, skipping create)")
            return True
        print(f"    ERROR creating group: {e}")
        return False


def assign_role(session: requests.Session, actor_urn: str, role_name: str) -> bool:
    role_urn = f"urn:li:dataHubRole:{role_name}"
    try:
        graphql(
            session,
            BATCH_ASSIGN_ROLE_MUTATION,
            {"input": {"roleUrn": role_urn, "actors": [actor_urn]}},
        )
        return True
    except RuntimeError as e:
        print(f"    ERROR assigning role: {e}")
        return False


def process_groups(session: requests.Session, groups: list[tuple[str, str, str]]):
    """Create + assign roles for a list of (group_id, description, role_name) tuples."""
    results = []
    for group_id, description, role_name in groups:
        print(f"Group: {group_id}  ->  Role: {role_name}")
        if description:
            print(f"  Description: {description}")

        print("  Creating group...")
        ok_create = create_group(session, group_id, description)

        print(f"  Assigning role '{role_name}'...")
        ok_role = assign_role(session, f"urn:li:corpGroup:{group_id}", role_name)

        status = "OK" if (ok_create and ok_role) else "FAILED"
        results.append((group_id, role_name, status))
        print()

    print("=" * 50)
    print("Summary")
    print("=" * 50)
    for group_id, role_name, status in results:
        print(f"  {group_id:30s}  ->  {role_name:8s}  [{status}]")
    print()

    failed = [r for r in results if r[2] == "FAILED"]
    if failed:
        print(f"{len(failed)} group(s) failed. Check DataHub logs.")
        sys.exit(1)
    else:
        print("Done.")


# ── CLI ────────────────────────────────────────────────────────────────────────

def cmd_add_defaults(args):
    print(f"Connecting to DataHub at {FRONTEND_URL}")
    print(f"Authenticating as '{ADMIN_USER}'...\n")
    session = login()
    print("Authenticated. Adding default groups...\n")
    process_groups(session, DEFAULT_GROUPS)


def cmd_add(args):
    # Normalise role to title-case so "admin" -> "Admin", "EDITOR" -> "Editor"
    role = args.role.strip().capitalize()
    # Handle "admin" -> "Admin" but also "editor"/"reader" edge cases are fine with capitalize
    # Map common abbreviations
    role_map = {"admin": "Admin", "editor": "Editor", "reader": "Reader"}
    role = role_map.get(role.lower(), role)

    if role not in VALID_ROLES:
        print(f"ERROR: --role must be one of {VALID_ROLES} (got '{args.role}')")
        sys.exit(1)

    group_id = args.name.strip()
    if not group_id:
        print("ERROR: --name cannot be empty")
        sys.exit(1)

    description = (args.description or "").strip()

    print(f"Connecting to DataHub at {FRONTEND_URL}")
    print(f"Authenticating as '{ADMIN_USER}'...\n")
    session = login()
    print("Authenticated. Adding group...\n")
    process_groups(session, [(group_id, description, role)])


def cmd_assign_user(args):
    role_map = {"admin": "Admin", "editor": "Editor", "reader": "Reader"}
    role = role_map.get(args.role.strip().lower(), args.role.strip().capitalize())
    if role not in VALID_ROLES:
        print(f"ERROR: --role must be one of {VALID_ROLES} (got '{args.role}')")
        sys.exit(1)

    username = args.username.strip()
    if not username:
        print("ERROR: --username cannot be empty")
        sys.exit(1)

    user_urn = f"urn:li:corpuser:{username}"
    print(f"Connecting to DataHub at {FRONTEND_URL}")
    print(f"Authenticating as '{ADMIN_USER}'...\n")
    session = login()
    print("Authenticated.\n")

    print(f"User: {username}  ->  Role: {role}")
    print(f"  Assigning role '{role}'...")
    ok = assign_role(session, user_urn, role)
    print()
    if ok:
        print(f"Done. {username} now has the {role} role.")
    else:
        print(f"FAILED. Check DataHub logs.")
        sys.exit(1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Bootstrap DataHub groups and assign built-in roles.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python scripts/bootstrap_datahub_groups.py add-defaults
  python scripts/bootstrap_datahub_groups.py add --name my_team --role Editor
  python scripts/bootstrap_datahub_groups.py add --name ops --role Admin --description "Ops team"
  python scripts/bootstrap_datahub_groups.py assign-user --username datahub --role Admin
        """,
    )
    parser.add_argument(
        "--url", metavar="URL",
        default=FRONTEND_URL,
        help=f"DataHub frontend URL (default: {FRONTEND_URL})",
    )
    parser.add_argument(
        "--user", metavar="USER",
        default=ADMIN_USER,
        help=f"DataHub admin username (default: {ADMIN_USER})",
    )
    parser.add_argument(
        "--password", metavar="PASS",
        default=ADMIN_PASS,
        help="DataHub admin password (default: from DATAHUB_ADMIN_PASS env var)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # add-defaults
    sub.add_parser(
        "add-defaults",
        help="Create the three pre-defined groups: datahub_admins, datahub_editors, datahub_readers",
    )

    # add
    add_p = sub.add_parser("add", help="Create a single custom group")
    add_p.add_argument("--name", required=True, metavar="GROUP_NAME",
                       help="Group ID / name (e.g. my_team)")
    add_p.add_argument("--role", required=True, metavar="ROLE",
                       help=f"DataHub role to assign: {', '.join(VALID_ROLES)}")
    add_p.add_argument("--description", metavar="TEXT", default="",
                       help="Optional group description")

    # assign-user
    au_p = sub.add_parser("assign-user", help="Assign a role directly to an existing user")
    au_p.add_argument("--username", required=True, metavar="USERNAME",
                      help="DataHub username / corpUser ID (e.g. datahub, admin@example.com)")
    au_p.add_argument("--role", required=True, metavar="ROLE",
                      help=f"DataHub role to assign: {', '.join(VALID_ROLES)}")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    # Allow --url / --user / --password to override the module-level globals
    global FRONTEND_URL, ADMIN_USER, ADMIN_PASS
    FRONTEND_URL = args.url
    ADMIN_USER = args.user
    ADMIN_PASS = args.password

    if args.command == "add-defaults":
        cmd_add_defaults(args)
    elif args.command == "add":
        cmd_add(args)
    elif args.command == "assign-user":
        cmd_assign_user(args)


if __name__ == "__main__":
    main()
