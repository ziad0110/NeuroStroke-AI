from fastapi import HTTPException
from starlette.responses import JSONResponse


class RequestSizeLimit:
    """Bound the body before the multipart parser can spool an unlimited upload."""

    def __init__(self, app, max_bytes):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        try:
            declared = int(headers.get(b"content-length", b"0"))
        except ValueError:
            return await JSONResponse({"detail": "Invalid content length"}, 400)(scope, receive, send)
        if declared < 0 or declared > self.max_bytes:
            return await JSONResponse({"detail": "Request body exceeds the upload limit"}, 413)(
                scope, receive, send
            )
        consumed = 0

        async def limited_receive():
            nonlocal consumed
            message = await receive()
            if message["type"] == "http.request":
                consumed += len(message.get("body", b""))
                if consumed > self.max_bytes:
                    raise HTTPException(413, "Request body exceeds the upload limit")
            return message

        await self.app(scope, limited_receive, send)
