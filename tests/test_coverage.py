from shapely.geometry import box
from azmaps.coverage import report

def test_counts():
    regions=[("A",box(0,0,1,1)),("B",box(1,0,2,1))]
    a={"longitude":0.5,"latitude":0.5,"sha256":"same"}
    data=[a,a,{"longitude":1,"latitude":0.5,"sha256":"boundary"},{"longitude":4,"latitude":4,"sha256":"outside"}]
    r=report(data,regions)
    assert r["regions"]==[{"region":"A","records":2,"unique_images":1},{"region":"B","records":0,"unique_images":0}]
    assert r["unassigned_or_ambiguous"]==2
