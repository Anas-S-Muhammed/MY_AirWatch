from src.settings import locations, thresholds


def test_locations_are_malaysian_defaults():
    assert len(locations()) >= 5
    assert all(-90 <= x.latitude <= 90 and -180 <= x.longitude <= 180 for x in locations())

def test_thresholds_are_present():
    assert thresholds()["pollutants"]["pm25"]["unhealthy"] > thresholds()["pollutants"]["pm25"]["advisory"]
