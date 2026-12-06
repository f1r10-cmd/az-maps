from azmaps.commons import reported_camera_location

def ext(lat,lon):
    return {"GPSLatitude":{"value":lat},"GPSLongitude":{"value":lon}}

def test_reported_location_not_verified():
    r=reported_camera_location(ext("40.4","49.8"))
    assert r["latitude"]==40.4
    assert r["longitude"]==49.8
    assert r["verified"] is False

def test_missing_invalid_coordinates():
    for data in ({},ext("nan","49.8"),ext("91","49.8"),ext("40.4","181"),ext("not-a-number","49.8")):
        assert reported_camera_location(data) is None
