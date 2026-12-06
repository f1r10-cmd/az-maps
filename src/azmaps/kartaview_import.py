"""Normalize a reviewed local KartaView photo export, without network retrieval."""
from .mapillary_import import reported_point
from .local_import import prepare

def normalize(item, review, source_root, geom):
    if not item.get("id") or str(item["id"]) != str(review.get("id")):
        raise ValueError("Review does not match KartaView photo ID")
    if not review.get("reviewed_sha256"):
        raise ValueError("Reviewed file hash required")
    if not isinstance(review.get("coordinate_evidence"),str) or not review["coordinate_evidence"].strip():
        raise ValueError("Coordinate evidence required")
    location = reported_point({"type":"Point","coordinates":[item.get("lng"),item.get("lat")]},"geometry")
    if location is None:
        raise ValueError("Invalid KartaView source coordinates")
    location["source"]="kartaview_photo_lat_lng"
    row=dict(review)
    row["id"]=str(item["id"])
    row["reported_camera_location"]=location
    # Preserve only documented technical metadata, not contributor profiles.
    row["reported_capture_date"]=item.get("date_added")
    return prepare(row,"kartaview",source_root,geom)
