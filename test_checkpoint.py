"""Regressões da camada 3, sem rede ou pesos reais."""

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import prepare_models as models


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.root / "download.pt"
        self.file.write_bytes(b"checkpoint")
        self.enterContext(
            patch.dict(os.environ, RADAR_MODELS=str(self.root), RADAR_C3_URL="")
        )
        self.enterContext(patch.object(models, "CHECKPOINT", self.root))
        self.enterContext(
            patch.object(models, "C3_SHA256", hashlib.sha256(b"checkpoint").hexdigest())
        )
        self.cache = self.enterContext(
            patch("huggingface_hub.try_to_load_from_cache", return_value=None)
        )
        self.download = self.enterContext(
            patch("huggingface_hub.hf_hub_download", return_value=str(self.file))
        )

    def get(self, offline=False):
        return models.checkpoint(lambda _: None, offline)

    def test_public_revision_without_token(self):
        self.assertEqual(self.get(), self.file)
        self.download.assert_called_once_with(
            repo_id="Thraaxxxx/radarodio-nli-camada3",
            revision="48cef242b69b073c024b56797395ecc9e997a239",
            filename="model.pt",
            token=False,
        )

    def test_transport_error(self):
        self.download.side_effect = OSError("sensitive")
        with self.assertRaisesRegex(RuntimeError, "conexão") as error:
            self.get()
        self.assertNotIn("sensitive", str(error.exception))

    def test_legacy_cache_offline(self):
        self.cache.side_effect = [None, str(self.file)]
        self.assertEqual(self.get(offline=True), self.file)
        self.download.assert_not_called()

    def test_cache_without_token(self):
        self.cache.return_value = str(self.file)
        self.assertEqual(self.get(offline=True), self.file)
        self.download.assert_not_called()

    def test_offline_cache_miss(self):
        with self.assertRaisesRegex(FileNotFoundError, "HF_HUB_OFFLINE"):
            self.get(offline=True)
        self.download.assert_not_called()

    def test_reject_invalid_download(self):
        self.file.write_bytes(b"invalid")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.get()

    def test_bundled_first(self):
        bundled = self.root / "model.pt"
        self.file.rename(bundled)
        self.assertEqual(self.get(), bundled)
        self.cache.assert_not_called()
        self.download.assert_not_called()


if __name__ == "__main__":
    unittest.main()
