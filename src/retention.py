from pathlib import Path
import utils
import logging
import stat
import sys

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_ROOT = PROJECT_ROOT / "data" / "archive"

def get_prunable_files(archive_dir: Path) -> list[Path]:
    #return files in archive_dir sorted by newest (st_mtime)
    stats = [(f, f.stat()) for f in archive_dir.iterdir()]
    files = [(f, s.st_mtime) for f, s in stats if stat.S_ISREG(s.st_mode)]
    files.sort(key=lambda f: f[1], reverse=True)
    return [f[0] for f in files]

def prune_dataset(dataset_name: str, archive_dir: Path, retention_count: int, dry_run: bool) -> dict:
    #delete files beyond count, keeping newest, return outcome counts

    if not archive_dir.exists():
        logger.error(f"[{dataset_name}] archive_dir missing: {archive_dir}")
        return {"kept":0, "deleted":0, "failed":0}

    files       = get_prunable_files(archive_dir)
    to_delete   = files[retention_count:]

    deleted = 0
    failed  = 0

    for f in to_delete:
        try:
            if dry_run:
                logger.info(f"[{dataset_name}] would delete: {f.name}")
            else:
                f.unlink()
                logger.info(f"[{dataset_name}] deleted: {f.name}")
            deleted += 1
        except OSError as e:
            failed += 1
            logger.error(f"[{dataset_name}] failed to delete {f.name}: {e}")

    kept = len(files) - deleted
    logger.info(
        f"[{dataset_name}] retention_count={retention_count} "
        f"kept={kept} deleted={deleted} failed={failed}"
    )
    return {"kept": kept, "deleted": deleted, "failed": failed}

def run_retention() -> None:
    args        = utils.build_args("Prune archived files beyond retention count")
    mode        = "--all" if args.all else f"--dataset {args.dataset}"
    datasets    = utils.load_datasets()
    summary     = {}

    logger.info(f"Run as {mode}{' [dry-run]' if args.dry_run else ''}")

    if args.dataset and args.dataset not in datasets["datasets"]:
        logger.error(f"Unknown dataset {args.dataset}")
        sys.exit(f"run_retention: unknown dataset {args.dataset}")

    to_prune    = utils.get_scoped_datasets(args, datasets)

    for name, dataset_config in to_prune.items():
        retention_count = dataset_config["retention_count"]
        if retention_count is None:
            logger.info(f"[{name}] retention_count unset, defaulting to unlimited")
            continue

        archive_dir     = ARCHIVE_ROOT / name
        summary[name]   = prune_dataset(name, archive_dir, retention_count, args.dry_run)

    total_kept      = sum(s["kept"] for s in summary.values())
    total_deleted   = sum(s["deleted"] for s in summary.values())
    total_failed    = sum(s["failed"] for s in summary.values())
    logger.info(
        f"Complete: datasets_total={len(to_prune)} datasets_evaluated={len(summary)} "
        f"total_kept={total_kept} total_deleted={total_deleted} total_failed={total_failed}")

if __name__ == "__main__":
    utils.configure_logging()
    run_retention()
