import sys
import logging
from pathlib import Path
import utils

logger  = logging.getLogger(__name__)

def delete_file(file_path: Path, dry_run: bool) -> bool:
    try:
        if dry_run:
            logger.info(f"[dry_run] would delete: {file_path}")
            return True

        file_path.unlink()
        logger.info(f"Deleted: {file_path}")
        return True

    except OSError as e:
        logger.error(f"Failed to delete {file_path}: {e}")
        return False

def run_cleanup():
    args        = utils.build_args("Delete _uploaded-tagged files from local_dir")
    mode        = "--all" if args.all else f"--dataset {args.dataset}"
    datasets    = utils.load_datasets()

    logger.info(f"Run as {mode}{' [dry_run]' if args.dry_run else ''}")

    if args.dataset and args,dataset not in datasets["datasets"]:
        logger.error(f"Unknown dataset {args.datasets["datasets"]}")
        sys.exit(f"run_cleanup: unknown dataset {args.dataset}")

    to_clean        = utils.get_scoped_datasets(args, datasets)

    files_succeeded = []
    files_failed    = []

    for name, dataset_config in to_clean.items():
        local_dir = Path(dataset_config["local_dir"])

        for file_path in utils.get_unprocessed_files(local_dir):
            if delete_file(file_path, args.dry_run):
                files_succeeded.append(file_path.name)
            else:
                files_failed.append(file_path.name)

    logger.info(f"Complete! {len(files_succeeded)} succeeded; {len(files_failed)} failed")

    if files_failed:
        logger.warning(f"Failed files = {files_failed}")

if __name__ == "__main__":
    utils.configure_logging()
    run_cleanup()