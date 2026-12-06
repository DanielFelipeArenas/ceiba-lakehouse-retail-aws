import base64
import hashlib
import unittest
from unittest.mock import MagicMock

from handler import ingest, validate_event


class S3Conflict(Exception):
    response = {'ResponseMetadata': {'HTTPStatusCode': 412}}


class Tests(unittest.TestCase):
    def setUp(self):
        self.raw = b'cod_tienda,total\nTEST001,123\n'
        self.sha = hashlib.sha256(self.raw).hexdigest()
        self.checksum = base64.b64encode(bytes.fromhex(self.sha)).decode('ascii')
        self.event = {'file_id': 'test_file', 'filename': 'facturas.csv', 'dry_run': False}
        self.drive = MagicMock()
        self.metadata = {'name': 'facturas.csv', 'size': str(len(self.raw)),
                         'mimeType': 'text/csv', 'capabilities': {'canDownload': True},
                         'md5Checksum': hashlib.md5(self.raw, usedforsecurity=False).hexdigest()}
        self.meta = MagicMock()
        self.meta.__enter__.return_value = self.meta
        self.meta.json.return_value = self.metadata
        self.media = MagicMock()
        self.media.__enter__.return_value = self.media
        self.media.iter_content.return_value = [self.raw]
        self.drive.get.side_effect = [self.meta, self.media]
        self.s3 = MagicMock()

    def run_ingest(self, event=None, maximum=1000):
        return ingest(self.event if event is None else event, self.drive, self.s3,
                      'test-bucket', 'landing/lotes/lote_3', maximum)

    def test_upload(self):
        result = self.run_ingest()
        self.assertEqual(result['status'], 'uploaded')
        self.assertEqual(result['s3_uri'], 's3://test-bucket/landing/lotes/lote_3/facturas.csv')
        args = self.s3.put_object.call_args.kwargs
        self.assertEqual(args['IfNoneMatch'], '*')
        self.assertEqual(args['ChecksumSHA256'], self.checksum)
        self.assertEqual(result['sha256'], self.sha)

    def test_dry_run(self):
        result = self.run_ingest(dict(self.event, dry_run=True))
        self.assertEqual(result['status'], 'validated')
        self.s3.put_object.assert_not_called()

    def test_default_dry_run(self):
        event = {k: v for k, v in self.event.items() if k != 'dry_run'}
        self.assertTrue(self.run_ingest(event)['dry_run'])
        self.s3.put_object.assert_not_called()

    def test_repeat_same_file(self):
        self.s3.put_object.side_effect = S3Conflict()
        self.s3.head_object.return_value = {'ContentLength': len(self.raw), 'ChecksumSHA256': self.checksum}
        self.assertEqual(self.run_ingest()['status'], 'already_exists')
        self.s3.put_object.assert_called_once()

    def test_conflict_different_file(self):
        self.s3.put_object.side_effect = S3Conflict()
        self.s3.head_object.return_value = {'ContentLength': len(self.raw), 'ChecksumSHA256': 'different'}
        with self.assertRaisesRegex(ValueError, 'Conflicto'):
            self.run_ingest()
        self.s3.put_object.assert_called_once()

    def test_bad_checksum(self):
        self.metadata['md5Checksum'] = 'wrong'
        with self.assertRaisesRegex(ValueError, 'Integridad'):
            self.run_ingest()
        self.s3.put_object.assert_not_called()

    def test_too_large(self):
        with self.assertRaisesRegex(ValueError, 'limite'):
            self.run_ingest(maximum=1)
        self.s3.put_object.assert_not_called()

    def test_incomplete(self):
        self.media.iter_content.return_value = [self.raw[:-1]]
        with self.assertRaisesRegex(ValueError, 'Integridad'):
            self.run_ingest()
        self.s3.put_object.assert_not_called()

    def test_permission(self):
        self.metadata['capabilities']['canDownload'] = False
        with self.assertRaisesRegex(ValueError, 'descargable'):
            self.run_ingest()
        self.s3.put_object.assert_not_called()

    def test_native_doc(self):
        self.metadata['mimeType'] = 'application/vnd.google-apps.spreadsheet'
        with self.assertRaisesRegex(ValueError, 'nativo'):
            self.run_ingest()
        self.s3.put_object.assert_not_called()

    def test_bad_inputs(self):
        for changes in ({'filename': '../x.csv'}, {'filename': 'x.zip'},
                        {'file_id': 'https://evil.test'}, {'dry_run': 'false'},
                        {'bucket': 'another'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_event(dict(self.event, **changes))

    def test_different_extension(self):
        with self.assertRaisesRegex(ValueError, 'coincidir'):
            self.run_ingest(dict(self.event, filename='facturas.jsonl'))
        self.s3.put_object.assert_not_called()

    def test_resource_key(self):
        self.run_ingest(dict(self.event, resource_key='resource_key'))
        for call in self.drive.get.call_args_list:
            self.assertEqual(call.kwargs['headers']['X-Goog-Drive-Resource-Keys'],
                             'test_file/resource_key')


if __name__ == '__main__':
    unittest.main()
