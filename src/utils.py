import yaml
import shutil
import logging
import argparse
from datetime import date
from pathlib import Path

def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(funcName)s %(message)s"
    )
logger = logging.getLogger(__name__)

def build_args(description: str):
    parser  = argparse.ArgumentParser(description)
    group   = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dataset", help="Ingest named dataset (datasets.yaml)")
    group.add_argument("--all", action="store_true", help="Ingest all (datasets.yaml)")
    parser.add_argument("--dry-run", action="store_true", help="Preview actions without performing")
    return parser.parse_args()

def get_scoped_datasets(args, datasets):
    if args.all:
        return datasets["datasets"]
    return {args.dataset: datasets["datasets"][args.dataset]}

PROJECT_ROOT        = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "datasets.yaml"

def load_datasets(config_path=DEFAULT_CONFIG_PATH) -> dict:
    with open(config_path, "r") as f:
        return yaml.safe_load(f)

KNOWN_TAGS = {"processing", "uploaded"}

def tag_file(file_path: Path, tag: str) -> Path:
    #add underscore tag to untagged filename
    return file_path.with_name(f"{file_path.stem}_{tag}{file_path.suffix}")

def retag_file(file_path: Path, new_tag: str) -> Path:
    #replace existing underscore tags with new ones
    require_tag(file_path)
    tagless_stem    = file_path.stem.rsplit("_", 1)[0]
    return file_path.with_name(f"{tagless_stem}_{new_tag}{file_path.suffix}")

def strip_tag(file_path: Path) -> Path:
    #remove any underscore tags
    require_tag(file_path)
    tagless_stem = file_path.stem.rsplit("_", 1)[0]
    return file_path.with_name(f"{tagless_stem}{file_path.suffix}")

def get_tag(file_path: Path) -> str | None:
    #return any underscore tags that match KNOWN_TAGS
    file_parts = file_path.stem.rsplit("_", 1)
    if len(file_parts) == 2 and file_parts[1] in KNOWN_TAGS:
        return file_parts[1]
    return None

def require_tag(file_path: Path) -> str:
    #return tag on a filename or raise if untagged
    tag = get_tag(file_path)
    if tag is None:
        raise ValueError(f"require_tag: expected tag on {file_path}, none found")
    return tag

def get_unprocessed_files(local_dir: Path) -> list[Path]:
    files = []
    for file_path in local_dir.glob("*"):
        if not file_path.is_file():
            continue
        if get_tag(file_path) is not None:
            continue
        files.append(file_path)
    return files

def get_uploaded_files(local_dir: Path) -> list[Path]:
    files   = []
    for file_path in local_dir.glob("*"):
        if not file_path.is_file():
            continue
        if get_tag(file_path) == "uploaded":
            files.append(file_path)
    return files

def archive_dataset(dataset_name: str, dropzone_path: str, archive_dir: str, unique_id: str) -> bool:
    """
    -copies file from dropzone into archive directory
    -promote script will move dropzone copy into project
    """
    try:
        src = Path(dropzone_path)
        if not src.exists():
            logger.error(f"archive_dataset: source file missing for {dataset_name}: {dropzone_path}")
            return False

        dataset_archive_dir = Path(archive_dir) / dataset_name
        dataset_archive_dir.mkdir(parents=True, exist_ok=True)

        copy = dataset_archive_dir / f"{unique_id}_{src.name}"

        #retention cleanup script requirecopy (not copy2)
            #files are sorted by archive date (date when copied)
            #copy updates metadata upon copy, copy2 keeps original
        shutil.copy(src, copy) 
        logger.info(f"archive_dataset: copied {src} -> {copy}")
        return True

    except Exception as e:
        logger.error(f"archive_dataset: failed for {dataset_name}: {e}")
        return False