"""Command-line interfaces for Mann Memory."""
from __future__ import annotations

import argparse
from contextvars import ContextVar
import json
import os
import sys
from pathlib import Path

_CLI_OPTIONS: ContextVar[argparse.Namespace | None] = ContextVar("mann_memory_cli_options", default=None)
_CLI_FAILED = ContextVar("mann_memory_cli_failed", default=False)


def _provider():
    options = _CLI_OPTIONS.get()
    if options is not None:
        from . import LocalSQLiteMemoryProvider
        home = options.home.expanduser().resolve()
        config = {"access_mode": "administrator"} if options.admin else {}
        if options.database is not None:
            config["db_path"] = str(options.database.expanduser().resolve())
        p = LocalSQLiteMemoryProvider(config=config)
        p.initialize(session_id="cli", platform="cli", hermes_home=str(home))
        return p
    # Native Hermes commands preserve the configured provider and any transport
    # authorization wrapper rather than silently replacing it with an admin.
    from plugins.memory import load_memory_provider
    p = load_memory_provider("mann_memory")
    if not p:
        raise SystemExit("mann_memory provider could not be loaded")
    p.initialize(session_id="cli", platform="cli")
    return p


def _call(provider, tool_name, arguments):
    arguments = dict(arguments)
    if arguments.get("namespace", ...) is None:
        arguments.pop("namespace")
    result = provider.handle_tool_call(tool_name, arguments)
    try:
        if json.loads(result).get("success") is False:
            _CLI_FAILED.set(True)
    except (TypeError, ValueError):
        _CLI_FAILED.set(True)
    return result


def _print(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def mann_memory_command(args):
    cmd = getattr(args, "mann_memory_command", None)
    p = _provider()
    if cmd == "status":
        _print(json.loads(_call(p, "mann_memory_status", {})))
    elif cmd == "search":
        _print(json.loads(_call(p, "mann_memory_search", {
            "query": args.query,
            "namespace": args.namespace,
            "limit": args.limit,
            "include_turns": args.turns,
        })))
    elif cmd == "remember":
        _print(json.loads(_call(p, "mann_memory_store", {
            "content": args.content,
            "namespace": args.namespace,
            "memory_type": args.memory_type,
            "importance": args.importance,
            "confidence": args.confidence,
        })))
    elif cmd == "review":
        if args.review_action in {"approve", "reject"}:
            payload = {"action": args.review_action, "proposal_id": args.proposal_id, "namespace": args.namespace}
        elif args.review_action == "propose":
            payload = {"action": "propose", "content": args.content, "namespace": args.namespace, "memory_type": args.memory_type}
        else:
            payload = {"action": "list", "namespace": args.namespace, "limit": args.limit, "status": args.status}
        _print(json.loads(_call(p, "mann_memory_review", payload)))
    elif cmd == "memories":
        action = args.memory_action
        if action == "list":
            payload = {
                "action": "list",
                "namespace": args.namespace,
                "status": args.status,
                "query": args.query,
                "limit": args.limit,
            }
        elif action == "show":
            payload = {"action": "show", "memory_id": args.memory_id}
        elif action == "update":
            payload = {"action": "update", "memory_id": args.memory_id}
            if args.content is not None:
                payload["content"] = args.content
            if args.memory_type is not None:
                payload["memory_type"] = args.memory_type
            if args.importance is not None:
                payload["importance"] = args.importance
            if args.confidence is not None:
                payload["confidence"] = args.confidence
        else:
            payload = {"action": action, "memory_id": args.memory_id}
        _print(json.loads(_call(p, "mann_memory_manage", payload)))
    elif cmd == "forget":
        _print(json.loads(_call(p, "mann_memory_forget", {
            "memory_id": args.memory_id,
            "mode": args.mode,
        })))
    elif cmd == "dream":
        _print(json.loads(_call(p, "mann_memory_graph", {
            "action": "dream",
            "namespace": args.namespace,
            "peer_id": args.peer_id,
            "limit": args.limit,
        })))
    elif cmd == "cleanup":
        _print(json.loads(_call(p, "mann_memory_graph", {
            "action": "cleanup_hygiene",
            "namespace": args.namespace,
            "dry_run": args.dry_run,
        })))
    elif cmd == "conclusion":
        payload = {
            "action": "add_conclusion",
            "content": args.content,
            "namespace": args.namespace,
            "session_id": args.session_id,
            "peer_id": args.peer_id,
            "scope": args.scope,
            "confidence": args.confidence,
            "certainty": args.certainty,
            "support_summary": args.support_summary,
            "caveats": args.caveats,
            "supersedes": args.supersedes,
            "extraction_method": args.extraction_method,
            "review_required": args.review_required,
        }
        if args.premise:
            premises = []
            for raw in args.premise:
                parts = raw.split(":", 2)
                if len(parts) >= 2:
                    premise = {"type": parts[0], "id": parts[1]}
                    if len(parts) == 3:
                        premise["quote"] = parts[2]
                    premises.append(premise)
            payload["premises"] = premises
        _print(json.loads(_call(p, "mann_memory_graph", payload)))
    elif cmd == "extract":
        _print(json.loads(_call(p, "mann_memory_graph", {
            "action": "extract_conclusions",
            "namespace": args.namespace,
            "session_id": args.session_id,
            "peer_id": args.peer_id,
            "limit": args.limit,
            "dry_run": args.dry_run,
        })))
    elif cmd == "reason":
        _print(json.loads(_call(p, "mann_memory_graph", {
            "action": "reason_context",
            "namespace": args.namespace,
            "query": args.query,
            "limit": args.limit,
        })))
    elif cmd == "triage":
        _print(json.loads(_call(p, "mann_memory_graph", {
            "action": "triage_review_queue",
            "namespace": args.namespace,
            "limit": args.limit,
            "dry_run": args.dry_run,
        })))
    elif cmd == "portability":
        payload = {"action": args.portability_action}
        if getattr(args, "full", False):
            payload["full"] = True
        if getattr(args, "path", None):
            payload["path"] = str(args.path)
        if getattr(args, "namespace", None) is not None:
            payload["namespace"] = args.namespace
        if hasattr(args, "include_archived"):
            payload["include_archived"] = args.include_archived
        if hasattr(args, "dry_run"):
            payload["dry_run"] = args.dry_run
        if hasattr(args, "overwrite"):
            payload["overwrite"] = args.overwrite
        _print(json.loads(_call(p, "mann_memory_portability", payload)))
    else:
        print("Usage: hermes mann_memory {status|search|remember|review|memories|forget|dream|cleanup|conclusion|extract|reason|triage|portability}")


def _legacy_recovery(args):
    # Never initialize the provider on an offline source, even for preview.
    from .compatibility import legacy_recovery
    if _CLI_OPTIONS.get() is not args or args.database is None:
        raise PermissionError("explicit standalone database required")
    report = legacy_recovery(args.database, admin=args.admin, apply=args.apply, output=args.output)
    _print(report)
    if report['blocked']:
        _CLI_FAILED.set(True)


def register_cli(subparser, *, standalone=False) -> None:
    subs = subparser.add_subparsers(dest="mann_memory_command")
    if standalone:
        recovery = subs.add_parser('legacy-recovery', allow_abbrev=False,
                                   help='Inspect a closed legacy database; admin only')
        recovery.add_argument('--apply', action='store_true', help='Publish a repaired full backup')
        recovery.add_argument('--output', type=Path, help='New backup path; requires --apply')
        recovery.set_defaults(func=_legacy_recovery)

    status = subs.add_parser("status", help="Show Mann Memory status and authorized record counts")
    status.set_defaults(func=mann_memory_command)

    search = subs.add_parser("search", help="Search local memories")
    search.add_argument("query")
    search.add_argument("--namespace", default=None)
    search.add_argument("--limit", type=int, default=8)
    search.add_argument("--turns", action="store_true", help="Include synced conversation turns")
    search.set_defaults(func=mann_memory_command)

    remember = subs.add_parser("remember", help="Store a durable memory")
    remember.add_argument("content")
    remember.add_argument("--namespace", default=None)
    remember.add_argument("--memory-type", default="fact", choices=["fact", "preference", "decision", "project", "infrastructure", "handoff", "identity", "other"])
    remember.add_argument("--importance", type=float, default=0.6)
    remember.add_argument("--confidence", type=float, default=0.7)
    remember.set_defaults(func=mann_memory_command)

    review = subs.add_parser("review", help="List/propose/approve/reject memory proposals")
    review.add_argument("review_action", nargs="?", default="list", choices=["list", "propose", "approve", "reject"])
    review.add_argument("proposal_id", nargs="?")
    review.add_argument("--content", default="")
    review.add_argument("--namespace", default=None)
    review.add_argument("--memory-type", default="fact", choices=["fact", "preference", "decision", "project", "infrastructure", "handoff", "identity", "other"])
    review.add_argument("--limit", type=int, default=20)
    review.add_argument("--status", default="pending", choices=["pending", "quarantined", "approved", "rejected", "all"], help="Proposal status filter for review list")
    review.set_defaults(func=mann_memory_command)


    memories = subs.add_parser("memories", help="Inspect/control durable memories")
    memory_subs = memories.add_subparsers(dest="memory_action", required=True)
    memory_list = memory_subs.add_parser("list", help="List durable memories")
    memory_list.add_argument("--namespace", default=None)
    memory_list.add_argument("--status", default="active", choices=["active", "archived", "deleted", "all"])
    memory_list.add_argument("--query", default="", help="Optional substring filter")
    memory_list.add_argument("--limit", type=int, default=50)
    memory_list.set_defaults(func=mann_memory_command)
    memory_show = memory_subs.add_parser("show", help="Show one memory by ID")
    memory_show.add_argument("memory_id")
    memory_show.set_defaults(func=mann_memory_command)
    memory_update = memory_subs.add_parser("update", help="Update one memory by ID")
    memory_update.add_argument("memory_id")
    memory_update.add_argument("--content")
    memory_update.add_argument("--memory-type", choices=["fact", "preference", "decision", "project", "infrastructure", "handoff", "identity", "other"])
    memory_update.add_argument("--importance", type=float)
    memory_update.add_argument("--confidence", type=float)
    memory_update.set_defaults(func=mann_memory_command)
    memory_archive = memory_subs.add_parser("archive", help="Archive one memory by ID")
    memory_archive.add_argument("memory_id")
    memory_archive.set_defaults(func=mann_memory_command)
    memory_delete = memory_subs.add_parser("delete", help="Logically delete a memory; retained copies may remain")
    memory_delete.add_argument("memory_id")
    memory_delete.set_defaults(func=mann_memory_command)

    forget = subs.add_parser("forget", help="Remove a memory from active recall without erasing backups")
    forget.add_argument("memory_id")
    forget.add_argument("--mode", default="archive", choices=["archive", "delete"])
    forget.set_defaults(func=mann_memory_command)

    dream = subs.add_parser("dream", help="Run deterministic automated memory consolidation")
    dream.add_argument("--namespace", default=None)
    dream.add_argument("--peer-id", default="", help="Optional peer id to dream for; blank means workspace")
    dream.add_argument("--limit", type=int, default=24, help="Recent messages to inspect")
    dream.set_defaults(func=mann_memory_command)

    cleanup = subs.add_parser("cleanup", help="Preview/apply conservative memory hygiene cleanup")
    cleanup.add_argument("--namespace", default=None)
    cleanup.add_argument("--dry-run", dest="dry_run", action="store_true", default=True, help="Preview without writing (default)")
    cleanup.add_argument("--apply", dest="dry_run", action="store_false", help="Reject duplicate or irrelevant proposals and archive duplicate active memories")
    cleanup.set_defaults(func=mann_memory_command)

    conclusion = subs.add_parser("conclusion", help="Add a connected-knowledge conclusion with evidence metadata")
    conclusion.add_argument("content")
    conclusion.add_argument("--namespace", default=None)
    conclusion.add_argument("--session-id", default="")
    conclusion.add_argument("--peer-id", default="")
    conclusion.add_argument("--scope", default="workspace", choices=["workspace", "peer", "session", "message"])
    conclusion.add_argument("--confidence", type=float, default=0.7)
    conclusion.add_argument("--certainty", default="unspecified", choices=["unspecified", "explicit", "deductive", "inductive", "abductive"])
    conclusion.add_argument("--premise", action="append", default=[], help="Evidence reference as type:id[:quote]; repeatable")
    conclusion.add_argument("--support-summary", default="")
    conclusion.add_argument("--caveats", default="")
    conclusion.add_argument("--supersedes", default="")
    conclusion.add_argument("--extraction-method", default="manual", choices=["unspecified", "deterministic", "llm", "manual", "dream_cycle", "imported"])
    conclusion.add_argument("--review-required", action="store_true", default=False)
    conclusion.set_defaults(func=mann_memory_command)

    extract = subs.add_parser("extract", help="Extract conservative explicit/deductive conclusions from recent graph messages")
    extract.add_argument("--namespace", default=None)
    extract.add_argument("--session-id", default="")
    extract.add_argument("--peer-id", default="")
    extract.add_argument("--limit", type=int, default=24)
    extract.add_argument("--dry-run", action="store_true", default=False, help="Preview proposed conclusions without storing")
    extract.set_defaults(func=mann_memory_command)

    reason = subs.add_parser("reason", help="Inspect read-only evidence-linked context for a task/query")
    reason.add_argument("query")
    reason.add_argument("--namespace", default=None)
    reason.add_argument("--limit", type=int, default=8)
    reason.set_defaults(func=mann_memory_command)

    triage = subs.add_parser("triage", help="Triage pending review-queue proposals conservatively")
    triage.add_argument("--namespace", default=None)
    triage.add_argument("--limit", type=int, default=50)
    triage.add_argument("--dry-run", dest="dry_run", action="store_true", default=True, help="Preview without writing (default)")
    triage.add_argument("--apply", dest="dry_run", action="store_false", help="Reject duplicates/noise and promote eligible explicit proposals with verified matching evidence")
    triage.set_defaults(func=mann_memory_command)

    portability = subs.add_parser("portability", help="Export, back up, restore, import, and inspect migrations")
    portability_subs = portability.add_subparsers(dest="portability_action", required=True)
    export_jsonl = portability_subs.add_parser("export-jsonl", help="Export authorized Mann Memory records as JSONL")
    export_jsonl.set_defaults(portability_action="export_jsonl", func=mann_memory_command)
    export_jsonl.add_argument("path", type=Path)
    export_jsonl.add_argument("--namespace", default=None, help="Optional namespace filter")
    export_jsonl.add_argument("--include-archived", action="store_true", default=True, help="Include archived/deleted rows (default)")
    export_jsonl.add_argument("--active-only", dest="include_archived", action="store_false", help="Export only active status rows where supported")
    backup_sqlite = portability_subs.add_parser("backup-sqlite", help="Create a consistent SQLite backup")
    backup_sqlite.set_defaults(portability_action="backup_sqlite", func=mann_memory_command)
    backup_sqlite.add_argument("path", type=Path)
    export_backup = portability_subs.add_parser("export-backup", help="Create a portable bundle: JSONL export, SQLite backup, manifest, and checksums")
    export_backup.set_defaults(portability_action="export_backup", func=mann_memory_command)
    export_backup.add_argument("path", type=Path, help="Output directory or bundle path")
    export_backup.add_argument("--include-archived", action="store_true", default=True, help="Include archived/deleted rows (default)")
    export_backup.add_argument("--active-only", dest="include_archived", action="store_false", help="Export only active status rows where supported")
    migrations = portability_subs.add_parser("migrations", help="Show schema migration history")
    migrations.set_defaults(portability_action="migrations", func=mann_memory_command)
    restore_sqlite = portability_subs.add_parser("restore-sqlite", help="Restore the SQLite DB from a backup file")
    restore_sqlite.set_defaults(portability_action="restore_sqlite", func=mann_memory_command)
    restore_sqlite.add_argument("path", type=Path)
    for command in (backup_sqlite, export_backup, restore_sqlite):
        scope = command.add_mutually_exclusive_group()
        scope.add_argument("--namespace", help="Exact namespace (default: configured namespace)")
        scope.add_argument("--full", action="store_true", help="All namespaces; administrator only")
    mode = restore_sqlite.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", dest="dry_run", action="store_true", default=True, help="Preview replacement (default)")
    mode.add_argument("--apply", dest="dry_run", action="store_false", help="Replace the verified scope after a pre-restore snapshot")
    import_jsonl = portability_subs.add_parser("import-jsonl", help="Import JSONL export; dry-run previews conflicts by default")
    import_jsonl.set_defaults(portability_action="import_jsonl", func=mann_memory_command)
    import_jsonl.add_argument("path", type=Path)
    import_jsonl.add_argument("--namespace", default=None, help="Override namespace while importing")
    import_jsonl.add_argument("--dry-run", dest="dry_run", action="store_true", default=True, help="Preview without writing (default)")
    import_jsonl.add_argument("--apply", dest="dry_run", action="store_false", help="Actually import rows")
    import_jsonl.add_argument("--overwrite", action="store_true", help="Replace rows with matching IDs")

    subparser.set_defaults(func=mann_memory_command)


def main(argv=None) -> int:
    """Run the standalone interface; native Hermes registration remains supported."""
    parser = argparse.ArgumentParser(prog="mann-memory", description="Mann Memory: local-first persistent AI memory")
    parser.add_argument("--home", type=Path,
                        default=Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes"))),
                        help="Selected Hermes home (no gateway is started)")
    parser.add_argument("--database", type=Path, default=None, help="Explicit operator-selected SQLite database")
    parser.add_argument("--admin", action="store_true", help="Explicit trusted OS-operator administration")
    register_cli(parser, standalone=True)
    args = parser.parse_args(argv)
    if not args.mann_memory_command:
        parser.print_help()
        return 0
    token = _CLI_OPTIONS.set(args)
    failed_token = _CLI_FAILED.set(False)
    try:
        args.func(args)
        return 1 if _CLI_FAILED.get() else 0
    except Exception:
        print("Operation failed; verify the parameters and operator configuration.", file=sys.stderr)
        return 2
    finally:
        _CLI_FAILED.reset(failed_token)
        _CLI_OPTIONS.reset(token)


if __name__ == "__main__":
    raise SystemExit(main())
