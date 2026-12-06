import httpx
from shapely.geometry import box, MultiPolygon
from azmaps.country_coverage import tiles,survey,sequence_count,lonlat,ZOOM
import mapbox_vector_tile

def test_disjoint_boundary():
    g=MultiPolygon([box(44.8,39.0,45.0,39.2),box(49.6,40.2,49.8,40.4)])
    a=set(tiles(g))
    assert a==set(tiles(g.geoms[0]))|set(tiles(g.geoms[1]))
    with httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(204))) as client:
        result=survey(client,g,"fixture-token")
    assert result["survey_complete"]
    assert result["tiles_planned"]==len(a)
    assert result["tiles_with_coverage"]==0

def test_sequence_tile():
    x,y=320,190
    payload=mapbox_vector_tile.encode({"name":"sequence","features":[{"geometry":{"type":"LineString","coordinates":[[1000,1000],[2000,2000]]},"properties":{"id":"fixture"}}]},default_options={"y_coord_down":True})
    w,n=lonlat(x,y)
    e,s=lonlat(x+1,y+1)
    assert sequence_count(payload,box(w,s,e,n),x,y)==1

def test_rate_limit_stop():
    g=box(44,39,46,41)
    with httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(429))) as client:
        result=survey(client,g,"fixture-token")
    assert not result["survey_complete"]
    assert result["tiles_checked"]==1
    assert result["tiles"][0]["http_status"]==429
