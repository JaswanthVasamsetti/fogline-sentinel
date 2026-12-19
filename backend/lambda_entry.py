"""HTTP API payload v2 adapter for the existing Lambda-compatible handler."""
import base64
import binascii

if __package__:
    from .app import lambda_handler
else:
    from app import lambda_handler


def handler(event, context):
    if event.get("version") != "2.0":
        return lambda_handler(event, context)
    request = dict(event)
    request["httpMethod"] = (event.get("requestContext", {}).get("http") or {}).get("method", "GET")
    request["path"] = event.get("rawPath", "/")
    if event.get("isBase64Encoded") and event.get("body"):
        try:
            request["body"] = base64.b64decode(event["body"], validate=True).decode("utf-8")
        except (ValueError, UnicodeError, binascii.Error):
            return {"statusCode": 400, "headers": {"Content-Type": "application/json"},
                    "body": '{"error":"Invalid request body"}'}
    return lambda_handler(request, context)
