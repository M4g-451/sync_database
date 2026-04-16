"""
cli/main.py
-----------
Command-line interface for the database system.

Usage examples:
  python -m cli.main user create alice alice@example.com
  python -m cli.main project create 1 "My Project"
  python -m cli.main task add 1 "Write tests" --priority 3 --tag backend
  python -m cli.main task list 1
  python -m cli.main task done 1
  python -m cli.main backup now
  python -m cli.main backup list
  python -m cli.main sync
"""

import argparse
import json
import logging

from service import AppService

logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")


def print_json(data):
    print(json.dumps(data, indent=2, default=str))


def cmd_user(args, svc):
    if args.user_cmd == "create":
        print_json(svc.register_user(args.username, args.email))
    elif args.user_cmd == "get":
        result = svc.get_user(args.id)
        print_json(result or {"error": "User not found"})


def cmd_project(args, svc):
    if args.project_cmd == "create":
        print_json(svc.create_project(args.owner_id, args.name, args.description or ""))
    elif args.project_cmd == "list":
        print_json(svc.get_project_summary(args.owner_id))
    elif args.project_cmd == "archive":
        result = svc.archive_project(args.id)
        print_json(result or {"error": "Project not found"})


def cmd_task(args, svc):
    if args.task_cmd == "add":
        print_json(svc.add_task(
            args.project_id, args.title,
            description=args.description or "",
            priority=args.priority,
            assigned_to=args.assign,
            due_date=args.due,
            tags=args.tag or [],
        ))
    elif args.task_cmd == "list":
        print_json(svc.tasks.list_by_project(args.project_id, status=getattr(args, "status", None)))
    elif args.task_cmd == "done":
        result = svc.complete_task(args.id)
        print_json(result or {"error": "Task not found"})
    elif args.task_cmd == "overdue":
        print_json(svc.get_overdue_tasks())


def cmd_backup(args, svc):
    if args.backup_cmd == "now":
        path = svc.backup_now()
        print(f"Backup created: {path}" if path else "Backup failed.")
    elif args.backup_cmd == "list":
        backups = svc.list_backups()
        if backups:
            for b in backups:
                print(b)
        else:
            print("No backups found.")


def cmd_sync(args, svc):
    result = svc.sync_to_cloud()
    if result:
        print_json(result)
    else:
        print("Sync skipped — Firebase not configured.")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dbsystem",
        description="Database System with Backup & Cloud Integration",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    # user
    user_p = sub.add_parser("user")
    user_sub = user_p.add_subparsers(dest="user_cmd", required=True)
    uc = user_sub.add_parser("create")
    uc.add_argument("username")
    uc.add_argument("email")
    ug = user_sub.add_parser("get")
    ug.add_argument("id", type=int)

    # project
    proj_p = sub.add_parser("project")
    proj_sub = proj_p.add_subparsers(dest="project_cmd", required=True)
    pc = proj_sub.add_parser("create")
    pc.add_argument("owner_id", type=int)
    pc.add_argument("name")
    pc.add_argument("description", nargs="?", default="")
    pl = proj_sub.add_parser("list")
    pl.add_argument("owner_id", type=int)
    pa = proj_sub.add_parser("archive")
    pa.add_argument("id", type=int)

    # task
    task_p = sub.add_parser("task")
    task_sub = task_p.add_subparsers(dest="task_cmd", required=True)
    ta = task_sub.add_parser("add")
    ta.add_argument("project_id", type=int)
    ta.add_argument("title")
    ta.add_argument("--description", "-d", default="")
    ta.add_argument("--priority", "-p", type=int, default=2, choices=range(1, 6))
    ta.add_argument("--assign", type=int, default=None)
    ta.add_argument("--due", default=None, metavar="YYYY-MM-DD")
    ta.add_argument("--tag", action="append", default=[])
    tl = task_sub.add_parser("list")
    tl.add_argument("project_id", type=int)
    tl.add_argument("--status", default=None)
    td = task_sub.add_parser("done")
    td.add_argument("id", type=int)
    task_sub.add_parser("overdue")

    # backup
    backup_p = sub.add_parser("backup")
    backup_sub = backup_p.add_subparsers(dest="backup_cmd", required=True)
    backup_sub.add_parser("now")
    backup_sub.add_parser("list")

    # sync
    sub.add_parser("sync")

    return parser


def main():
    parser = build_parser()
    args   = parser.parse_args()

    with AppService(db_path="data/app.db", backup_dir="backups") as svc:
        dispatch = {
            "user":    cmd_user,
            "project": cmd_project,
            "task":    cmd_task,
            "backup":  cmd_backup,
            "sync":    cmd_sync,
        }
        handler = dispatch.get(args.cmd)
        if handler:
            handler(args, svc)


if __name__ == "__main__":
    main()
