#!/usr/bin/env python3
"""
Create custom Superset roles with tailored permission sets.

Runs a Python snippet inside the Superset container via docker exec,
using Superset's security manager directly (the REST API does not expose
a write endpoint for role permissions in this Superset version).

  superset_editor  – union of Alpha + sql_lab permissions.

  superset_viewer  – Gamma minus all write/create/edit/delete permissions.

Usage:
    python scripts/bootstrap_superset_roles.py

Environment overrides (optional):
    SUPERSET_CONTAINER  default: superset
"""

import os
import sys
import subprocess
import textwrap

CONTAINER = os.getenv("SUPERSET_CONTAINER", "superset")

# ── Inner script (runs inside the container) ───────────────────────────────────
# Uses Superset's app context and security manager directly.

_INNER = textwrap.dedent(
    """\
import sys

# Viewer = Gamma minus any permission that creates, edits, or deletes content.
VIEWER_WRITE_PREFIXES = (
    "can write on Dashboard",
    "can_add",
    "can_edit",
    "can_delete",
    "can_copy_dash",
    "can_import",
    "can_overwrite",
    "can_save",
)


def ensure_role(sm, name):
    role = sm.find_role(name)
    if role:
        print(f"  Role '{name}' already exists - clearing and reapplying permissions.")
    else:
        role = sm.add_role(name)
        print(f"  Created role '{name}'.")
    return role


def set_role_permissions(sm, db, role, target_perms):
    # Explicitly replace a role's permissions using FAB's own add/del methods.
    current = set(p.id for p in role.permissions)
    target  = set(p.id for p in target_perms)
    target_map = {p.id: p for p in target_perms}

    to_remove = [p for p in role.permissions if p.id not in target]
    to_add    = [target_map[pid] for pid in (target - current)]

    for perm in to_remove:
        sm.del_permission_role(role, perm)
    for perm in to_add:
        sm.add_permission_role(role, perm)

    db.session.commit()
    print(f"  Added {len(to_add)}, removed {len(to_remove)} permissions.")
    print(f"  Role now has {len(target)} permissions.")


try:
    from superset.app import create_app
    app = create_app()
except Exception as e:
    print(f"ERROR: Could not create Superset app: {e}")
    import traceback; traceback.print_exc()
    sys.exit(1)

with app.app_context():
    from superset import db
    from superset.extensions import security_manager as sm

    # ── superset_editor  (Alpha + sql_lab) ────────────────────────────────
    print("=" * 56)
    print("Building superset_editor  (Alpha + sql_lab)")
    print("=" * 56)

    alpha = sm.find_role("Alpha")
    if not alpha:
        print("ERROR: Alpha role not found. Run 'superset init' first.")
        sys.exit(1)

    sql_lab = sm.find_role("sql_lab")
    if not sql_lab:
        print("ERROR: sql_lab role not found. Run 'superset init' first.")
        sys.exit(1)

    # Union of Alpha + sql_lab permissions (deduplicated by ID)
    seen = {}
    for p in list(alpha.permissions) + list(sql_lab.permissions):
        seen[p.id] = p
    editor_perms = list(seen.values())
    print(f"  Alpha={len(alpha.permissions)}, sql_lab={len(sql_lab.permissions)}, "
          f"union={len(editor_perms)} permissions.")

    editor_role = ensure_role(sm, "superset_editor")
    set_role_permissions(sm, db, editor_role, editor_perms)
    print("  Done.\\n")

    # ── superset_viewer  (Gamma minus write permissions) ───────────────────
    print("=" * 56)
    print("Building superset_viewer  (Gamma - write permissions)")
    print("=" * 56)

    gamma = sm.find_role("Gamma")
    if not gamma:
        print("ERROR: Gamma role not found. Run 'superset init' first.")
        sys.exit(1)

    viewer_perms = []
    dropped = []
    for p in gamma.permissions:
        if p.permission.name.startswith(VIEWER_WRITE_PREFIXES):
            dropped.append(f"  - REMOVED  ({p.permission.name}, {p.view_menu.name})")
        else:
            viewer_perms.append(p)
    for msg in dropped:
        print(msg)
    removed = len(gamma.permissions) - len(viewer_perms)
    print(f"  Gamma has {len(gamma.permissions)} permissions, removed {removed} write permissions.")

    viewer_role = ensure_role(sm, "superset_viewer")
    set_role_permissions(sm, db, viewer_role, viewer_perms)
    print("  Done.\\n")

    print("=" * 56)
    print("Done.")
    print("=" * 56)
    print()
    print("Roles created:")
    print("  superset_editor  - Alpha + sql_lab (full access)")
    print("  superset_viewer  - Gamma minus write/add/edit/delete permissions")
    print()
    print("AUTH_ROLES_MAPPING in superset_config.py should have:")
    print('  "superset_editor": ["superset_editor"],')
    print('  "superset_viewer": ["superset_viewer"],')
"""
)


# ── Host-side runner ────────────────────────────────────────────────────────────


def main():
    print(f"Bootstrapping Superset roles inside container '{CONTAINER}'...")

    # Verify the container is running
    result = subprocess.run(
        ["docker", "ps", "--format", "{{.Names}}"],
        capture_output=True,
        text=True,
    )
    running = result.stdout.splitlines()
    if CONTAINER not in running:
        print(f"\nERROR: Container '{CONTAINER}' is not running.")
        print(f"  Running containers: {', '.join(running) or '(none)'}")
        print(
            f"\n  Set SUPERSET_CONTAINER env var if your container has a different name."
        )
        sys.exit(1)

    print(f"  Container found. Injecting and running role bootstrap...\n")

    # Pipe the inner script via stdin to avoid any quoting issues.
    # Use bytes + UTF-8 to avoid Windows cp1252 encoding errors.
    proc = subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "python", "-"],
        input=_INNER.encode("utf-8"),
    )
    sys.exit(proc.returncode)


if __name__ == "__main__":
    main()
