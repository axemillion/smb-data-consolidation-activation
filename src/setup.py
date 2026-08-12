import logging
import utils
from pathlib import Path

logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parent.parent

def provision_directories(datasets: dict) -> None:
    for dataset_name, dataset_config in datasets["datasets"].items():
        dropzone_dir = PROJECT_ROOT / "data" / "dropzone" / dataset_name
        archive_dir = PROJECT_ROOT / "data" / "archive" / dataset_name
        local_dir = PROJECT_ROOT / Path(dataset_config["local_dir"])

        for d in (dropzone_dir, archive_dir, local_dir):
            d.mkdir(parents=True, exist_ok=True)
            logger.info(f"Ensured {d} exists")

if __name__ == "__main__":
    utils.configure_logging()
    datasets = utils.load_datasets()
    provision_directories(datasets)