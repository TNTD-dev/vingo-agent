"""Client gọi vingo-backend /api/v1 (V2.3 mục 5.1, G6).

- Mỗi request: Authorization: Bearer <agent token>.
- Chỉ gọi operation có trong OPERATIONS (path cố định), host lấy từ config, không theo redirect.
- Đọc: thử lại tối đa 2 lần với 429/5xx, tôn trọng Retry-After. Ghi: không tự thử lại (xem actions/lookup.py).
- Không log body, token.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from string import Formatter
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from opentelemetry.trace import StatusCode

from vingo_agent.config import Settings
from vingo_agent.observability.tracing import set_content, span
from vingo_agent.schemas.errors import BackendErrorCode


@dataclass(frozen=True)
class Operation:
    method: str
    path: str  # template, ví dụ "/showtimes/{showtime_id}/holds"
    write: bool = False
    idempotent_key: bool = False  # gửi Idempotency-Key
    staging: bool = False  # chỉ tạo hoặc sửa nháp nhập sơ đồ


OPERATIONS: dict[str, Operation] = {
    # Buyer đọc
    "searchEvents": Operation("GET", "/events"),
    "getEvent": Operation("GET", "/events/{event_id}"),
    "listEventShowtimes": Operation("GET", "/events/{event_id}/showtimes"),
    "getAvailability": Operation("GET", "/showtimes/{showtime_id}/availability"),
    "getSeatmap": Operation("GET", "/showtimes/{showtime_id}/seatmap"),
    "suggestSeats": Operation("GET", "/showtimes/{showtime_id}/seat-suggestions"),
    "getMe": Operation("GET", "/me"),
    "listMyOrders": Operation("GET", "/orders"),
    "getOrder": Operation("GET", "/orders/{order_id}"),
    "getPayment": Operation("GET", "/orders/{order_id}/payment"),
    "listMyTickets": Operation("GET", "/tickets"),
    # Admin đọc
    "getAdminDashboard": Operation("GET", "/admin/dashboard"),
    "queryMetric": Operation("GET", "/admin/reports/metrics"),
    "listVenues": Operation("GET", "/admin/venues"),
    "getAdminVenue": Operation("GET", "/admin/venues/{venue_id}"),
    "listSeatLayouts": Operation("GET", "/admin/venues/{venue_id}/seat-layouts"),
    "getSeatLayout": Operation("GET", "/admin/seat-layouts/{layout_id}"),
    "getSeatLayoutZone": Operation("GET", "/admin/seat-layouts/{layout_id}/zones/{zone_id}"),
    "getAdminLayoutTree": Operation("GET", "/admin/venues/{venue_id}/layout-tree"),
    "listAdminEvents": Operation("GET", "/admin/events"),
    "getAdminEvent": Operation("GET", "/admin/events/{event_id}"),
    "previewZonePrices": Operation("POST", "/admin/events/{event_id}/zone-prices/preview"),
    "previewVenueImport": Operation("POST", "/admin/venue-imports/{session_id}/preview"),
    "createVenueImport": Operation("POST", "/admin/venue-imports", staging=True),
    "updateVenueImport": Operation("PATCH", "/admin/venue-imports/{session_id}", staging=True),
    "uploadVenueImportFiles": Operation("POST", "/admin/venue-imports/{session_id}/files", staging=True),
    "adminListTickets": Operation("GET", "/admin/tickets"),
    "adminListOrders": Operation("GET", "/admin/orders"),
    "adminGetOrder": Operation("GET", "/admin/orders/{order_id}"),
    "listShowtimeCheckins": Operation("GET", "/admin/showtimes/{showtime_id}/checkins"),
    "listAuditLogs": Operation("GET", "/admin/audit-logs"),
    # Ghi (chỉ actions/execution.py gọi)
    "holdSeats": Operation("POST", "/showtimes/{showtime_id}/holds", write=True, idempotent_key=True),
    "createPayment": Operation("POST", "/orders/{order_id}/payments", write=True, idempotent_key=True),
    "cancelOrder": Operation("POST", "/orders/{order_id}/cancel", write=True),
    "resendMyTicket": Operation("POST", "/tickets/{ticket_id}/resend", write=True),
    "createEvent": Operation("POST", "/admin/events", write=True),
    "createShowtime": Operation("POST", "/admin/events/{event_id}/showtimes", write=True),
    "publishEvent": Operation("POST", "/admin/events/{event_id}/publish", write=True),
    "blockSeats": Operation("POST", "/admin/showtimes/{showtime_id}/seats/block", write=True),
    "unblockSeats": Operation("POST", "/admin/showtimes/{showtime_id}/seats/unblock", write=True),
    "adminResendTicket": Operation("POST", "/admin/tickets/{ticket_id}/resend", write=True),
    # Admin
    "createVenue": Operation("POST", "/admin/venues", write=True),
    "updateVenue": Operation("PATCH", "/admin/venues/{venue_id}", write=True),
    "updateEvent": Operation("PATCH", "/admin/events/{event_id}", write=True),
    "updateShowtime": Operation("PATCH", "/admin/showtimes/{showtime_id}", write=True),
    "putPriceTiers": Operation("PUT", "/admin/events/{event_id}/price-tiers", write=True),
    "addSkuPrice": Operation("POST", "/admin/events/{event_id}/price-tiers/{tier_id}/prices", write=True),
    "putZonePrices": Operation("PUT", "/admin/events/{event_id}/zone-prices", write=True),
    "cancelEvent": Operation("POST", "/admin/events/{event_id}/cancel", write=True),
    "cancelShowtime": Operation("POST", "/admin/showtimes/{showtime_id}/cancel", write=True),
    "completeVenueImport": Operation("POST", "/admin/venue-imports/{session_id}/complete", write=True),
    "updateEventVisibility": Operation("PUT", "/admin/events/{event_id}/visibility", write=True),
    "updateZoneSales": Operation("PATCH", "/admin/events/{event_id}/zones/sales", write=True),
}


class BackendClient:
    def __init__(self, settings: Settings, agent_token: str, http: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._token = agent_token
        self._http = http or httpx.AsyncClient(base_url=settings.backend_url, follow_redirects=False, timeout=10)

    async def read(
        self,
        operation: str,
        *,
        path: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
        body: dict[str, Any] | list[dict[str, Any]] | None = None,
        _draft: bool = False,
        _files: list[tuple[str, tuple[str, bytes, str]]] | None = None,
        _form: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Gọi operation đọc; lỗi chuyển thành ToolError theo mã backend (ProblemDetail.code)."""
        from vingo_agent.tools.base import ToolError

        spec = OPERATIONS.get(operation)
        if spec is None or spec.write or spec.staging != _draft:
            raise ToolError("INVALID_ARGUMENT")
        fields = {name for _, name, _, _ in Formatter().parse(spec.path) if name}
        if set(path or {}) != fields:
            raise ToolError("INVALID_ARGUMENT")
        try:
            safe_path = {key: str(UUID(str(value))) for key, value in (path or {}).items()}
        except (ValueError, TypeError, AttributeError):
            raise ToolError("INVALID_ARGUMENT") from None
        url = self._settings.backend_url.rstrip("/") + spec.path.format(**safe_path)
        for attempt in range(1 if _draft else 3):
            try:
                response = await self._request(
                    operation,
                    spec,
                    url,
                    retry_count=attempt,
                    params=query,
                    json=body,
                    **({"files": _files, "data": _form} if _files is not None else {}),
                    headers={
                        "Authorization": f"Bearer {self._token}",
                    },
                    follow_redirects=False,
                )
            except httpx.RequestError:
                raise ToolError("BACKEND_UNAVAILABLE", retryable=True) from None
            retryable = response.status_code == 429 or response.status_code >= 500
            if retryable and not _draft and attempt < 2:
                delay = 0.25 * (2**attempt)
                retry_after = response.headers.get("Retry-After")
                if retry_after:
                    try:
                        delay = max(delay, float(retry_after))
                    except ValueError:
                        try:
                            delay = max(delay, (parsedate_to_datetime(retry_after) - datetime.now(UTC)).total_seconds())
                        except (ValueError, TypeError, OverflowError):
                            pass
                await asyncio.sleep(delay)
                continue
            if not response.is_success:
                code = (
                    "BACKEND_UNAVAILABLE"
                    if response.status_code >= 500
                    else {404: "NOT_FOUND", 429: "RATE_LIMITED"}.get(response.status_code, "INVALID_TOOL_RESULT")
                )
                if not retryable:
                    try:
                        candidate = response.json().get("code")
                        if isinstance(candidate, str) and candidate in {item.value for item in BackendErrorCode}:
                            code = candidate
                    except (ValueError, AttributeError):
                        pass
                raise ToolError(code, retryable=retryable, http_status=response.status_code)
            try:
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError
                return data
            except ValueError:
                raise ToolError("INVALID_TOOL_RESULT") from None
        raise ToolError("BACKEND_UNAVAILABLE", retryable=True)

    async def stage_import(self, operation: str, *, path=None, body=None, files=None, form=None) -> dict[str, Any]:
        """Chuẩn bị phiên nhập. Lệnh hoàn tất chỉ qua write sau xác nhận."""
        return await self.read(operation, path=path, body=body, _draft=True, _files=files, _form=form)

    async def write(
        self,
        operation: str,
        *,
        path: dict[str, Any] | None = None,
        body: dict[str, Any] | list[dict[str, Any]] | None = None,
        idempotency_key: UUID | None = None,
    ) -> httpx.Response:
        """Gọi operation ghi đúng một lần; timeout/5xx để caller quyết định UNKNOWN."""
        from vingo_agent.tools.base import ToolError

        spec = OPERATIONS.get(operation)
        if spec is None or not spec.write:
            raise ToolError("INVALID_ARGUMENT")
        fields = {name for _, name, _, _ in Formatter().parse(spec.path) if name}
        if set(path or {}) != fields or (spec.idempotent_key and idempotency_key is None):
            raise ToolError("INVALID_ARGUMENT")
        try:
            safe_path = {key: str(UUID(str(value))) for key, value in (path or {}).items()}
        except (ValueError, TypeError, AttributeError):
            raise ToolError("INVALID_ARGUMENT") from None
        headers = {
            "Authorization": f"Bearer {self._token}",
        }
        if spec.idempotent_key:
            headers["Idempotency-Key"] = str(idempotency_key)
        return await self._request(
            operation,
            spec,
            self._settings.backend_url.rstrip("/") + spec.path.format(**safe_path),
            json=body,
            headers=headers,
            follow_redirects=False,
            timeout=10,
        )

    async def _request(self, operation, spec, url, *, retry_count=0, **kwargs):
        with span(
            "backend.http",
            kind="TOOL",
            operation=operation,
            retry_count=retry_count,
            **{"http.method": spec.method, "http.route": spec.path},
        ) as trace:
            # Chỉ ghi path, query, body, form và tên file; không bao giờ ghi header (chứa agent token).
            files = kwargs.get("files")
            sent = {
                "path": urlsplit(url).path,
                "query": kwargs.get("params"),
                "body": kwargs.get("json"),
                "form": kwargs.get("data"),
                "files": [f"{name}: {meta[0]}" for name, meta in files] if files else None,
            }
            set_content(trace, input={key: value for key, value in sent.items() if value})
            try:
                response = await self._http.request(spec.method, url, **kwargs)
            except httpx.RequestError:
                trace.set_attribute("outcome", "NETWORK_ERROR")
                raise
            set_content(trace, output=response.text)
            trace.set_attribute("http.status_code", response.status_code)
            trace.set_attribute("outcome", str(response.status_code))
            if response.is_error:
                trace.set_status(StatusCode.ERROR)
            return response

    async def aclose(self) -> None:
        await self._http.aclose()
