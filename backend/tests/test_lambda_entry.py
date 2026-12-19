import base64
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lambda_entry


class HttpApiAdapterTests(unittest.TestCase):
    def test_v2_translates_request_and_decodes_body(self):
        event = {"version": "2.0", "rawPath": "/api/assignments",
                 "requestContext": {"http": {"method": "POST"}},
                 "body": base64.b64encode(b'{"asset_id":"demo"}').decode(),
                 "isBase64Encoded": True}
        with patch.object(lambda_entry, "lambda_handler", return_value={"statusCode": 201}) as handler:
            self.assertEqual(lambda_entry.handler(event, None)["statusCode"], 201)
        request = handler.call_args.args[0]
        self.assertEqual((request["httpMethod"], request["path"]), ("POST", "/api/assignments"))
        self.assertEqual(request["body"], '{"asset_id":"demo"}')

    def test_invalid_encoded_body_returns_400(self):
        with patch.object(lambda_entry, "lambda_handler") as handler:
            response = lambda_entry.handler({"version": "2.0", "body": "!", "isBase64Encoded": True}, None)
        self.assertEqual(response["statusCode"], 400)
        handler.assert_not_called()

    def test_v1_is_forwarded_unchanged(self):
        event = {"httpMethod": "GET", "path": "/api/dashboard"}
        with patch.object(lambda_entry, "lambda_handler", return_value={}) as handler:
            lambda_entry.handler(event, None)
        handler.assert_called_once_with(event, None)
