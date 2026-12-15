from scripts.rights_decision_agent import decide


def _candidate():
    return {
        "title": "Example",
        "artist": "Example Artist",
        "source_url": "https://example.test/track",
        "license_name": "CC BY 4.0",
        "license_evidence_url": "https://example.test/license",
        "creator_authority": "creator-confirmed",
        "composition_rights": "documented",
        "performance_rights": "documented",
        "recording_rights": "documented",
        "commercial_use": "allowed",
        "attribution": "Example Artist",
    }


def test_rights_evidence_does_not_bypass_quality_gate():
    result = decide(_candidate())
    assert result["rights_verified"] is True
    assert result["eligible_for_video_assembly"] is False
    assert result["quality_approval_required"] is True


def test_incomplete_rights_remain_blocked():
    result = decide({"title": "Incomplete", "license_name": "CC BY 4.0"})
    assert result["rights_verified"] is False
    assert result["eligible_for_video_assembly"] is False
