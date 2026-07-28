import argparse
import logging
from datetime import datetime, timezone

from syncer.config import get_settings, load_field_mapping
from syncer.crm_client import CrmClient
from syncer.db import ReviewQueueEntry, SyncRun, init_db, make_engine, make_session_factory
from syncer.sync import run_sync

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def _build_client(settings) -> CrmClient:
    return CrmClient(
        base_url=settings.crm_base_url,
        client_id=settings.crm_client_id,
        client_secret=settings.crm_client_secret,
        rate_limit_per_min=settings.crm_rate_limit_per_min,
    )


def cmd_init_db(args) -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    init_db(engine)
    print("Database tables created.")


def cmd_sync(args) -> None:
    settings = get_settings()
    mapping = load_field_mapping()
    engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)
    client = _build_client(settings)

    results = run_sync(session_factory, client, mapping, full=args.full)
    for object_type, counts in results.items():
        logger.info(
            "%s: fetched=%d upserted=%d soft_deleted=%d flagged=%d",
            object_type, counts["fetched"], counts["upserted"], counts["soft_deleted"], counts["flagged"],
        )


def cmd_review_list(args) -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)
    with session_factory() as session:
        rows = session.query(ReviewQueueEntry).filter(ReviewQueueEntry.status == "open").all()
        if not rows:
            print("Review queue is empty.")
            return
        for row in rows:
            print(f"[{row.id}] {row.object_type} crm_id={row.crm_id} missing={row.missing_fields}")


def cmd_review_resolve(args) -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)
    with session_factory() as session:
        entry = session.get(ReviewQueueEntry, args.id)
        if entry is None:
            print(f"No review_queue entry with id={args.id}")
            return
        entry.status = "resolved"
        entry.resolved_at = datetime.now(timezone.utc)
        session.commit()
        print(f"Resolved review_queue entry {args.id}.")


def cmd_runs_list(args) -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)
    with session_factory() as session:
        rows = session.query(SyncRun).order_by(SyncRun.id.desc()).limit(args.limit).all()
        for row in rows:
            print(
                f"[{row.id}] {row.object_type:<10} {row.status:<8} "
                f"fetched={row.records_fetched} upserted={row.records_upserted} "
                f"soft_deleted={row.records_soft_deleted} flagged={row.records_flagged} "
                f"started={row.started_at} finished={row.finished_at}"
            )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m syncer.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="Create the internal database tables").set_defaults(func=cmd_init_db)

    sync_p = sub.add_parser("sync", help="Run a sync (incremental unless --full)")
    sync_p.add_argument("--full", action="store_true", help="Force a full sync of all objects")
    sync_p.set_defaults(func=cmd_sync)

    review_p = sub.add_parser("review", help="Inspect/resolve the manual review queue")
    review_sub = review_p.add_subparsers(dest="review_command", required=True)
    review_sub.add_parser("list", help="List open review_queue entries").set_defaults(func=cmd_review_list)
    review_resolve_p = review_sub.add_parser("resolve", help="Mark a review_queue entry resolved")
    review_resolve_p.add_argument("id", type=int)
    review_resolve_p.set_defaults(func=cmd_review_resolve)

    runs_p = sub.add_parser("runs", help="Inspect sync run history")
    runs_sub = runs_p.add_subparsers(dest="runs_command", required=True)
    runs_list_p = runs_sub.add_parser("list", help="List recent sync runs")
    runs_list_p.add_argument("--limit", type=int, default=10)
    runs_list_p.set_defaults(func=cmd_runs_list)

    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
