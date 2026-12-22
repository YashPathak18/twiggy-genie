from app.core.config import Settings
from scripts.seed import read_dataset

DATA_DIR = Settings.model_fields["data_dir"].default


def test_dataset_matches_the_published_shape() -> None:
    restaurants, dishes = read_dataset(DATA_DIR)

    assert len(restaurants) == 120
    assert len(dishes) == 3000
    assert sum(not r.is_open for r in restaurants) == 9


def test_overnight_hours_are_preserved() -> None:
    restaurants, _ = read_dataset(DATA_DIR)

    overnight = [r.to_record() for r in restaurants if r.open_hours == "18:00-02:00"]

    assert len(overnight) == 12
    assert all(r["closes_at"] < r["opens_at"] for r in overnight)
