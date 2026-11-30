import unittest
from scripts.rights_metadata_reconciliation import reconcile

class RightsMetadataReconciliationTests(unittest.TestCase):
    def test_pending_fields_are_incomplete_and_never_approved(self):
        result=reconcile([{"title":"CI","author":"Synthetic","source_catalog":"CI_SYNTHETIC","sha256":"0"*64,"duration_seconds":10}])
        self.assertEqual(result["approval_count"],0)
        self.assertEqual(result["eligible_count"],0)
        self.assertEqual(result["rows"][0]["status"],"INCOMPLETE")
        self.assertFalse(result["audio_bytes_opened"])

    def test_duplicate_identity_is_detected_without_audio_access(self):
        row={"title":"Track","author":"Author","source_catalog":"Official","official_individual_url":"https://official.example/track","official_download_url":"https://official.example/download","license_url":"https://official.example/license","attribution_exact":"Track by Author","permission_commercial_monetization":"yes","composition_rights":"verified","recording_master_rights":"verified","sync_rights":"verified","commercial_monetization":"verified","content_id":"clear","sha256":"1"*64,"duration_seconds":100}
        result=reconcile([row,row])
        self.assertEqual(result["counts"]["DUPLICATE_IDENTITY"],1)
        self.assertEqual(result["approval_count"],0)

if __name__=="__main__": unittest.main()
