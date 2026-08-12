import sys
import uuid
import logging
from pathlib import Path
import utils

logger = logging.getLogger(__name__)

PROJECT_ROOT    = Path(__file__).resolve().parent.parent
DROPZONE_DIR    = PROJECT_ROOT / "data" / "dropzone"
ARCHIVE_DIR     = PROJECT_ROOT / "data" / "archive"


def promote_file(file_path: Path, dataset_name: str, local_dir: Path, dry_run: bool) -> bool:
    try:
        unique_id   = uuid.uuid4().hex
        dest = local_dir / f"{unique_id}_{file_path.name}"

        if dry_run:
            logger.info(f"[dry-run] would archive+promote {file_path} -> {dest}")
            return True

        archived    = utils.archive_dataset(dataset_name, str(file_path), str(ARCHIVE_DIR), unique_id)
        if not archived:
            logger.error(f"Archive failed, move not completed for {file_path}")
            return False

        #uuid makes it unlikely for a collision but safety first!
        if dest.exists():
            logger.error(f"Destination collision, move not completes for {file_path}")
            return False

        file_path.rename(dest)
        logger.info(f"Promoted {file_path} -> {dest}")
        return True

    except Exception as e:
        logger.error(f"Failed for {file_path}: {e}")
        return False

def run_promotion():
    args        = utils.build_args("Promote dataset(s) from dropzone")
    mode        = "--all" if args.all else f"--dataset {args.dataset}"
    datasets    = utils.load_datasets()    

    logger.info(f"Run as {mode}{' [dry-run]' if args.dry_run else ''}")

    if args.dataset and args.dataset not in datasets["datasets"]:
        logger.error(f"Unknown dataset {args.dataset}")
        sys.exit(f"run_promotion: unknown dataset {args.dataset}")

    to_promote = utils.get_scoped_datasets(args, datasets)

    files_succeeded = []
    files_failed    = []

    for name, dataset_config in to_promote.items():
        dropzone_dir        = DROPZONE_DIR / name
        local_dir           = Path(dataset_config["local_dir"])

        for file_path in dropzone_dir.glob("*"):
            if not file_path.is_file():
                continue

            if promote_file(file_path, name, local_dir, args.dry_run):
                files_succeeded.append(file_path.name)
            else:
                files_failed.append(file_path.name)

    logger.info(f"Complete! {len(files_succeeded)} succeeded; {len(files_failed)} failed")
    if files_failed:
        logger.warning(f"Failed files = {files_failed}")

if __name__ == "__main__":
    utils.configure_logging()
    run_promotion()