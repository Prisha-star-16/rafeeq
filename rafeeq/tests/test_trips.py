from app import trips

OPTIONS = [{'mode': 'taxi', 'duration_min': 25, 'walk_m': 0},
           {'mode': 'accessible_taxi', 'duration_min': 40, 'walk_m': 0},
           {'mode': 'transit', 'duration_min': 50, 'walk_m': 300}]


def test_wheelchair_gets_accessible_taxi():
    choice, _ = trips.choose_option({'wheelchair': True}, OPTIONS, 30)
    assert choice['mode'] == 'accessible_taxi'


def test_heat_blocks_walking():
    choice, reasons = trips.choose_option({'max_walk_m': 400}, OPTIONS, 44)
    assert choice['mode'] == 'taxi' and any('hot' in r for r in reasons)


def test_find_place_arabic_alias():
    assert trips.find_place('مستشفى راشد')['id'] == 'rashid-hospital'


def test_resolve_home_without_maps_key():
    assert trips.resolve_home('Al Nahda Sharjah')['lat'] > 25
