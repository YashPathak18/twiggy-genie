from app.domain.eta import distance_km, eta_minutes


def test_one_degree_of_latitude_is_about_111_km() -> None:
    assert round(distance_km(12, 77, 13, 77)) == 111
    assert distance_km(12, 77, 12, 77) == 0


def test_eta_adds_travel_to_prep_and_rounds_up() -> None:
    assert eta_minutes(10, 0, 1.3, 25) == 10
    assert eta_minutes(10, 5, 1.3, 25) == 26  # 10 + 15.6
