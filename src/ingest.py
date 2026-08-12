import sys
import logging
import boto3
import utils
from pathlib import Path
from datetime import date


logger = logging.getLogger(__name__)


def upload_dataset(s3_client, dataset_name: str, processing_path: Path, tagless_path: Path, s3_bucket: str, s3_prefix: str, ingest_date: str) -> bool:
    try:
        s3_key = f"{s3_prefix}ingest_date={ingest_date}/{tagless_path.name}"
        s3_client.upload_file(str(processing_path), s3_bucket, s3_key)
        logger.info(f"Completed {tagless_path}")
        return True
    except Exception as e:
        logger.error(f"Failed to upload {tagless_path}: {e}")
        return False

def run_ingestion():
    args        = utils.build_args(description="Ingest dataset(s) to S3")
    mode        = "--all" if args.all else f"--dataset {args.dataset}"
    logger.info(f"Run as {mode}{' [dry-run]' if args.dry_run else ''}")
    datasets    = utils.load_datasets()

    if args.dataset and args.dataset not in datasets["datasets"]:
        logger.error(f"Unknown dataset {args.dataset}")
        sys.exit(f"run_ingestion: unknown dataset {args.dataset}")

    #set S3 variables
    bucket      = datasets["s3"]["bucket"]
    session     = boto3.Session(profile_name="ngc-nvp")
    s3          = session.client("s3")
    ingest_date = date.today().isoformat()

    #gather datasets for upload
    to_ingest   = utils.get_scoped_datasets(args, datasets)

    #set upload result counters for logger
    files_succeeded   = []
    files_failed      = []

    for name, dataset_config in to_ingest.items():
        local_dir = Path(dataset_config["local_dir"])

        for file_path in utils.get_unprocessed_files(local_dir):
            if args.dry_run:
                s3_key  = f"{dataset_config['s3_prefix']}ingest_date={ingest_date}/{file_path.name}"
                logger.info(f"[dry-run] would upload {file_path} -> s3://{bucket}/{s3_key}")
                files_succeeded.append(file_path.name)
                continue

            tagless_path    = file_path
            processing_path = utils.tag_file(file_path, "processing")
            file_path.rename(processing_path)

            if upload_dataset(s3, name, processing_path, tagless_path, bucket, dataset_config["s3_prefix"], ingest_date):
                uploaded_path = utils.retag_file(processing_path, "uploaded")
                processing_path.rename(uploaded_path)
                files_succeeded.append(tagless_path.name)
            else:
                processing_path.rename(tagless_path)
                files_failed.append(tagless_path.name)

    logger.info(f"Complete! {len(files_succeeded)} succeeded; {len(files_failed)} failed")
    if files_failed:
        logger.warning(f"Failed files = {files_failed}")

if __name__ == "__main__":
    utils.configure_logging()
    run_ingestion()
