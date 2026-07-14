"""SAMA raw payload connector."""

from __future__ import annotations

import asyncio
import http.client
import json
import math
import re
import socket
import ssl
from io import BytesIO
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx
from pypdf import PdfReader

from .base import Connector, RawPayload, RawPayloadSnapshotWriter, RequestPolicy
from .errors import (
    InvalidSourceResponseError,
    SourceAccessPolicyViolationError,
)

_POS_PAGE_PATH = "/en-US/Statistics/Indices/Pages/POS.aspx"
_EXCHANGE_RATES_PAGE_PATH = "/en-US/Currency/FinExc/Pages/Currency.aspx"
_POS_REPORTS_PREFIX = "/en-US/Statistics/Indices/POS_EN/"
_POS_REPORT_LINK_PATTERN = re.compile(
    r"""href=(?:"|')(?P<href>(?:https://www\.sama\.gov\.sa)?"""
    r"""/en-US/Statistics/Indices/POS_EN/[^"']+\.pdf)(?:"|')""",
    flags=re.IGNORECASE,
)
_REPORT_ROUTE_PATH = "/en-US/Publications/EconomicReports/Pages/report.aspx"
_REPORT_ROUTE_PREFIX = "/en-US/Publications/EconomicReports/Pages/"
_PORTAL_API_PATH = "/en-US/_LAYOUTS/15/SAMA.Portal/PortalHandler.ashx"
_EXCHANGE_RATES_API_OP = "filterCurrenciesWithCount"
_EXCHANGE_RATES_API_PAGE_SIZE = 500
_MAX_GENERIC_RESPONSE_BYTES = 5 * 1024 * 1024
_MAX_HTML_RESPONSE_BYTES = 2 * 1024 * 1024
_MAX_PDF_RESPONSE_BYTES = 10 * 1024 * 1024
_MAX_POS_REPORTS_PER_BUNDLE = 12
_MAX_EXCHANGE_RATES_PAGE_COUNT = 20
_MAX_EXCHANGE_RATES_PAGE_REQUESTS = 20


class SAMAConnector(Connector):
    """Connector for raw payload retrieval from the official SAMA open-data portal."""

    source_name = "sama"
    approved_base_url = "https://www.sama.gov.sa"
    fallback_request_headers = {
        "Accept": "*/*",
        "Connection": "close",
        "User-Agent": "saudi-open-data-mcp/0.1",
    }
    approved_page_paths = frozenset(
        {
            "/en-US/Currency/FinExc/Pages/Currency.aspx",
            "/en-US/Statistics/Indices/Pages/POS.aspx",
            "/en-US/Statistics/Indices/Pages/WeeklyMoneySupply.aspx",
            "/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
            "/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/ReverseRepoRate.aspx",
        }
    )

    def __init__(
        self,
        base_url: str = "https://www.sama.gov.sa",
        *,
        request_policy: RequestPolicy | None = None,
        snapshot_store: RawPayloadSnapshotWriter | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.approved_base_url = base_url.rstrip("/")
        self.snapshot_store = snapshot_store
        self._client = client
        if request_policy is not None:
            self.request_policy = request_policy

    async def fetch_dataset_payload(self, dataset_id: str) -> RawPayload:
        """Fetch a raw SAMA payload from an approved report or page locator."""

        dataset_locator = dataset_id
        source_url = self._build_source_url(dataset_locator)
        path = urlparse(source_url).path
        if path == _POS_PAGE_PATH:
            payload = await self._fetch_pos_report_bundle(
                dataset_locator=dataset_locator,
                source_url=source_url,
            )
        elif path == _EXCHANGE_RATES_PAGE_PATH:
            payload = await self._fetch_exchange_rates_current_bundle(
                dataset_locator=dataset_locator,
                source_url=source_url,
            )
        else:
            response = await self._send_request(source_url, dataset_locator)
            payload = self._build_raw_payload(dataset_locator, response)

        if self.snapshot_store is not None:
            self.snapshot_store.write_snapshot(payload)

        return payload

    def _build_source_url(self, dataset_locator: str) -> str:
        """Build and validate the approved SAMA source URL for a locator."""

        normalized = dataset_locator.strip()
        if not normalized:
            raise ValueError("dataset_id must not be empty")

        if normalized.startswith(("http://", "https://")):
            candidate = normalized
        elif normalized.startswith("/"):
            candidate = f"{self.approved_base_url}{normalized}"
        elif normalized.startswith("en-US/"):
            candidate = f"{self.approved_base_url}/{normalized}"
        else:
            candidate = f"{self.approved_base_url}{_REPORT_ROUTE_PREFIX}{normalized}"

        approved_url = self.ensure_approved_url(candidate)
        approved_parts = urlparse(self.approved_base_url)
        candidate_parts = urlparse(approved_url)

        if (
            candidate_parts.scheme != approved_parts.scheme
            or candidate_parts.netloc != approved_parts.netloc
        ):
            raise SourceAccessPolicyViolationError(
                source_name=self.source_name,
                message="SAMA connector URL must resolve to the approved official host",
                dataset_id=dataset_locator,
            )

        if candidate_parts.path == _REPORT_ROUTE_PATH:
            if not candidate_parts.query:
                raise SourceAccessPolicyViolationError(
                    source_name=self.source_name,
                    message=(
                        "SAMA report payload requests must include a dataset query string"
                    ),
                    dataset_id=dataset_locator,
                )
            return approved_url

        if candidate_parts.query or candidate_parts.fragment:
            raise SourceAccessPolicyViolationError(
                source_name=self.source_name,
                message="SAMA page payload requests must not include query or fragment data",
                dataset_id=dataset_locator,
            )

        if candidate_parts.path not in self.approved_page_paths:
            raise SourceAccessPolicyViolationError(
                source_name=self.source_name,
                message=(
                    "SAMA connector only fetches report.aspx payload routes and the "
                    "approved page locators"
                ),
                dataset_id=dataset_locator,
            )

        return approved_url

    async def _send_request(
        self,
        url: str,
        dataset_locator: str,
        *,
        method: str = "GET",
        form_data: dict[str, str] | None = None,
    ) -> httpx.Response:
        """Send a timeout-aware request to the approved SAMA URL with bounded retries."""

        timeout = self.build_timeout()

        async def send_with(client_instance: httpx.AsyncClient) -> httpx.Response:
            try:
                return await self.send_request_with_redirect_revalidation(
                    client_instance,
                    method=method,
                    url=url,
                    timeout=timeout,
                    dataset_id=dataset_locator,
                    data=form_data,
                )
            except httpx.RequestError as exc:
                if not self._should_use_standard_library_fallback(exc):
                    raise
                return await self._send_request_via_standard_library(
                    url=url,
                    timeout_seconds=self.request_policy.timeout_seconds,
                    method=method,
                    form_data=form_data,
                )

        client = self._client
        if client is not None:
            return await self.execute_request_with_retries(
                lambda: send_with(client),
                dataset_id=dataset_locator,
                source_label="SAMA",
            )

        async with self.build_async_client() as managed_client:
            return await self.execute_request_with_retries(
                lambda: send_with(managed_client),
                dataset_id=dataset_locator,
                source_label="SAMA",
            )

    def _should_use_standard_library_fallback(self, error: httpx.RequestError) -> bool:
        """Return whether the current transport error should try the SAMA fallback."""

        return isinstance(error, (httpx.ReadError, httpx.RemoteProtocolError))

    async def _send_request_via_standard_library(
        self,
        *,
        url: str,
        timeout_seconds: float,
        method: str = "GET",
        form_data: dict[str, str] | None = None,
    ) -> httpx.Response:
        """Use a minimal HTTPS fallback when the current transport is rejected by SAMA."""

        request = httpx.Request(method, url)
        try:
            return await asyncio.to_thread(
                self._send_request_via_standard_library_sync,
                url=url,
                timeout_seconds=timeout_seconds,
                request=request,
                method=method,
                form_data=form_data,
            )
        except httpx.RequestError:
            raise

    def _send_request_via_standard_library_sync(
        self,
        *,
        url: str,
        timeout_seconds: float,
        request: httpx.Request,
        method: str,
        form_data: dict[str, str] | None,
    ) -> httpx.Response:
        """Send one direct HTTPS request using the standard library."""

        parsed = urlparse(url)
        host = parsed.netloc
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"

        connection = http.client.HTTPSConnection(
            host,
            timeout=timeout_seconds,
            context=ssl.create_default_context(),
        )
        try:
            body = None
            headers = dict(self.fallback_request_headers)
            if form_data is not None:
                body = urlencode(form_data).encode("utf-8")
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            connection.request(
                method,
                path,
                body=body,
                headers=headers,
            )
            response = connection.getresponse()
            response_body = response.read()
            return httpx.Response(
                status_code=response.status,
                headers=list(response.getheaders()),
                content=response_body,
                request=request,
            )
        except (socket.timeout, TimeoutError) as exc:
            raise httpx.ReadTimeout(
                "SAMA standard-library fallback timed out",
                request=request,
            ) from exc
        except (http.client.HTTPException, OSError, ssl.SSLError) as exc:
            raise httpx.ReadError(
                "SAMA standard-library fallback failed",
                request=request,
            ) from exc
        finally:
            connection.close()

    def _build_raw_payload(self, dataset_locator: str, response: httpx.Response) -> RawPayload:
        """Convert an HTTP response into a typed raw payload."""

        content = self._build_response_content(dataset_locator, response)
        return RawPayload(
            source=self.source_name,
            # v0.1 preserves the incoming SAMA locator as the raw payload ID.
            dataset_id=dataset_locator,
            content=content,
        )

    async def _fetch_pos_report_bundle(
        self,
        *,
        dataset_locator: str,
        source_url: str,
    ) -> RawPayload:
        """Fetch the POS reports page and the approved linked report PDFs."""

        page_response = await self._send_request(source_url, dataset_locator)
        page_content = self._build_html_response_content(dataset_locator, page_response)
        report_urls = self._extract_pos_report_pdf_urls(
            html=page_content["body"],
            dataset_locator=dataset_locator,
        )
        if len(report_urls) > _MAX_POS_REPORTS_PER_BUNDLE:
            raise InvalidSourceResponseError(
                source_name=self.source_name,
                dataset_id=dataset_locator,
                message=(
                    "SAMA POS page exposed more approved report PDFs than the current "
                    f"safety ceiling allows ({_MAX_POS_REPORTS_PER_BUNDLE})"
                ),
            )

        reports = []
        for report_url in report_urls:
            report_response = await self._send_request(report_url, dataset_locator)
            report_body = self._build_pdf_text_response_content(
                dataset_locator,
                report_response,
            )
            reports.append(
                {
                    "report_url": report_body["url"],
                    "report_text": report_body["body"],
                }
            )

        return RawPayload(
            source=self.source_name,
            dataset_id=dataset_locator,
            content={
                "url": page_content["url"],
                "status_code": page_content["status_code"],
                "content_type": "application/json",
                "body": {
                    "reports_page_url": page_content["url"],
                    "reports": reports,
                },
            },
        )

    async def _fetch_exchange_rates_current_bundle(
        self,
        *,
        dataset_locator: str,
        source_url: str,
    ) -> RawPayload:
        """Fetch the latest-date SAMA exchange-rate rows from the official portal API."""

        landing_response = await self._send_request(source_url, dataset_locator)
        landing_content = self._build_html_response_content(dataset_locator, landing_response)

        probe_body = await self._fetch_exchange_rates_api_page(
            dataset_locator=dataset_locator,
            date_text="",
            page_number=0,
            limit=1,
        )
        probe_rows = self._require_exchange_rates_api_rows(probe_body, dataset_locator)
        current_date_iso = self._require_exchange_rates_row_date(
            probe_rows[0],
            dataset_locator,
        )
        current_date_text = (
            f"{current_date_iso[8:10]}/{current_date_iso[5:7]}/{current_date_iso[0:4]}"
        )

        rows: list[dict[str, Any]] = []
        total_results_count: int | None = None
        page_requests_issued = 0
        page_number = 0
        seen_page_content: set[str] = set()
        seen_row_identifiers: set[str] = set()
        while True:
            if page_requests_issued >= _MAX_EXCHANGE_RATES_PAGE_REQUESTS:
                raise InvalidSourceResponseError(
                    source_name=self.source_name,
                    dataset_id=dataset_locator,
                    message=(
                        "SAMA exchange-rates pagination request count reached the "
                        "current safety ceiling "
                        f"({_MAX_EXCHANGE_RATES_PAGE_REQUESTS}) before completion"
                    ),
                )
            page_body = await self._fetch_exchange_rates_api_page(
                dataset_locator=dataset_locator,
                date_text=current_date_text,
                page_number=page_number,
                limit=_EXCHANGE_RATES_API_PAGE_SIZE,
            )
            page_requests_issued += 1
            items_count = page_body.get("itemsCount")
            if not isinstance(items_count, int) or items_count < 1:
                raise InvalidSourceResponseError(
                    source_name=self.source_name,
                    dataset_id=dataset_locator,
                    message=(
                        "SAMA exchange-rates API returned an empty latest-date result set"
                    ),
                )
            if total_results_count is None:
                total_results_count = items_count
                expected_page_count = math.ceil(
                    items_count / _EXCHANGE_RATES_API_PAGE_SIZE
                )
                if expected_page_count > _MAX_EXCHANGE_RATES_PAGE_COUNT:
                    raise InvalidSourceResponseError(
                        source_name=self.source_name,
                        dataset_id=dataset_locator,
                        message=(
                            "SAMA exchange-rates page count exceeded the current safety "
                            f"ceiling ({_MAX_EXCHANGE_RATES_PAGE_COUNT})"
                        ),
                    )
            elif items_count != total_results_count:
                raise InvalidSourceResponseError(
                    source_name=self.source_name,
                    dataset_id=dataset_locator,
                    message=(
                        "SAMA exchange-rates API pagination drifted while collecting "
                        "the latest-date rows"
                    ),
                )

            raw_page_rows = page_body.get("data")
            if isinstance(raw_page_rows, list) and not raw_page_rows:
                raise InvalidSourceResponseError(
                    source_name=self.source_name,
                    dataset_id=dataset_locator,
                    message=(
                        "SAMA exchange-rates API returned an empty page before the "
                        "declared total was collected"
                    ),
                )
            page_rows = self._require_exchange_rates_api_rows(page_body, dataset_locator)
            page_content = json.dumps(
                page_rows,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            if page_content in seen_page_content:
                raise InvalidSourceResponseError(
                    source_name=self.source_name,
                    dataset_id=dataset_locator,
                    message="SAMA exchange-rates API repeated page content",
                )
            seen_page_content.add(page_content)

            unique_rows_before_page = len(seen_row_identifiers)
            for row in page_rows:
                row_date_iso = self._require_exchange_rates_row_date(row, dataset_locator)
                if row_date_iso != current_date_iso:
                    raise InvalidSourceResponseError(
                        source_name=self.source_name,
                        dataset_id=dataset_locator,
                        message=(
                            "SAMA exchange-rates pagination drifted outside the latest date"
                        ),
                    )
                row_identifier = row.get("CurrencyCode")
                if not isinstance(row_identifier, str) or not row_identifier.strip():
                    raise InvalidSourceResponseError(
                        source_name=self.source_name,
                        dataset_id=dataset_locator,
                        message=(
                            "SAMA exchange-rates API rows must expose currency identifiers"
                        ),
                    )
                if row_identifier in seen_row_identifiers:
                    raise InvalidSourceResponseError(
                        source_name=self.source_name,
                        dataset_id=dataset_locator,
                        message=(
                            "SAMA exchange-rates API repeated a currency identifier "
                            "during pagination"
                        ),
                    )
                seen_row_identifiers.add(row_identifier)
                rows.append(row)

            if len(seen_row_identifiers) == unique_rows_before_page:
                raise InvalidSourceResponseError(
                    source_name=self.source_name,
                    dataset_id=dataset_locator,
                    message=(
                        "SAMA exchange-rates API pagination made no progress in unique rows"
                    ),
                )

            if len(rows) >= total_results_count:
                break
            page_number += 1

        if len(rows) != total_results_count:
            raise InvalidSourceResponseError(
                source_name=self.source_name,
                dataset_id=dataset_locator,
                message=(
                    "SAMA exchange-rates API returned more rows than the declared total"
                ),
            )

        return RawPayload(
            source=self.source_name,
            dataset_id=dataset_locator,
            content={
                "url": landing_content["url"],
                "status_code": landing_content["status_code"],
                "content_type": "application/json",
                "body": {
                    "results_page_url": landing_content["url"],
                    "current_date_text": current_date_text,
                    "total_results_count": total_results_count,
                    "rows": rows,
                },
            },
        )

    async def _fetch_exchange_rates_api_page(
        self,
        *,
        dataset_locator: str,
        date_text: str,
        page_number: int,
        limit: int,
    ) -> dict[str, Any]:
        """Fetch one filtered exchange-rates result page from the SAMA portal API."""

        query = urlencode(
            {
                "op": _EXCHANGE_RATES_API_OP,
                "isArabic": "false",
                "code": "",
                "date": date_text,
                "page": str(page_number),
                "limit": str(limit),
            },
            safe="/",
        )
        api_url = f"{self.approved_base_url}{_PORTAL_API_PATH}?{query}"
        response = await self._send_request(api_url, dataset_locator)
        content = self._build_response_content(dataset_locator, response)
        body = content["body"]
        if not isinstance(body, dict):
            raise InvalidSourceResponseError(
                source_name=self.source_name,
                dataset_id=dataset_locator,
                message="SAMA exchange-rates API must return a JSON result object",
            )
        return body

    def _require_exchange_rates_api_rows(
        self,
        body: dict[str, Any],
        dataset_locator: str,
    ) -> list[dict[str, Any]]:
        rows = body.get("data")
        if (
            not isinstance(rows, list)
            or not rows
            or not all(isinstance(row, dict) for row in rows)
        ):
            raise InvalidSourceResponseError(
                source_name=self.source_name,
                dataset_id=dataset_locator,
                message="SAMA exchange-rates API did not expose visible result rows",
            )
        return rows

    def _require_exchange_rates_row_date(
        self,
        row: dict[str, Any],
        dataset_locator: str,
    ) -> str:
        row_date = row.get("CurrencyDate")
        if not isinstance(row_date, str) or len(row_date) < 10:
            raise InvalidSourceResponseError(
                source_name=self.source_name,
                dataset_id=dataset_locator,
                message="SAMA exchange-rates API rows must expose a currency date",
            )
        return row_date[:10]

    def _extract_pos_report_pdf_urls(self, *, html: str, dataset_locator: str) -> tuple[str, ...]:
        """Extract approved POS report PDF URLs from the reports page HTML."""

        discovered_urls: list[str] = []
        seen_urls: set[str] = set()
        approved_parts = urlparse(self.approved_base_url)

        for match in _POS_REPORT_LINK_PATTERN.finditer(html):
            href = match.group("href")
            candidate = href
            if candidate.startswith("/"):
                candidate = f"{self.approved_base_url}{candidate}"

            approved_url = self.ensure_approved_url(candidate)
            candidate_parts = urlparse(approved_url)
            if (
                candidate_parts.scheme != approved_parts.scheme
                or candidate_parts.netloc != approved_parts.netloc
                or not candidate_parts.path.startswith(_POS_REPORTS_PREFIX)
                or candidate_parts.query
                or candidate_parts.fragment
            ):
                continue

            if approved_url in seen_urls:
                continue

            seen_urls.add(approved_url)
            discovered_urls.append(approved_url)

        if not discovered_urls:
            raise InvalidSourceResponseError(
                source_name=self.source_name,
                dataset_id=dataset_locator,
                message="SAMA POS page did not expose approved POS report PDF links",
            )

        return tuple(discovered_urls)

    def _build_html_response_content(
        self,
        dataset_locator: str,
        response: httpx.Response,
    ) -> dict[str, Any]:
        """Build a raw HTML response body for a supported SAMA page."""

        self._require_response_body_size(
            response,
            dataset_locator=dataset_locator,
            max_body_bytes=_MAX_HTML_RESPONSE_BYTES,
            response_label="HTML",
        )
        content_type = response.headers.get("content-type", "").split(";", maxsplit=1)[0].strip()
        if content_type.lower() != "text/html":
            raise InvalidSourceResponseError(
                source_name=self.source_name,
                dataset_id=dataset_locator,
                message="SAMA page responses must return HTML content",
            )

        body = response.text
        if not body.strip():
            raise InvalidSourceResponseError(
                source_name=self.source_name,
                dataset_id=dataset_locator,
                message="SAMA page returned an empty response body",
            )

        return {
            "url": str(response.url),
            "status_code": response.status_code,
            "content_type": content_type,
            "body": body,
        }

    def _build_pdf_text_response_content(
        self,
        dataset_locator: str,
        response: httpx.Response,
    ) -> dict[str, Any]:
        """Build extracted text content for an approved SAMA POS report PDF."""

        self._require_response_body_size(
            response,
            dataset_locator=dataset_locator,
            max_body_bytes=_MAX_PDF_RESPONSE_BYTES,
            response_label="PDF",
        )
        content_type = response.headers.get("content-type", "").split(";", maxsplit=1)[0].strip()
        if content_type.lower() != "application/pdf":
            raise InvalidSourceResponseError(
                source_name=self.source_name,
                dataset_id=dataset_locator,
                message="SAMA POS report links must return PDF content",
            )

        body = self._extract_pdf_text(response.content, dataset_id=dataset_locator)
        if not body.strip():
            raise InvalidSourceResponseError(
                source_name=self.source_name,
                dataset_id=dataset_locator,
                message="SAMA POS report PDF did not expose extractable text",
            )

        return {
            "url": str(response.url),
            "status_code": response.status_code,
            "content_type": content_type,
            "body": body,
        }

    @staticmethod
    def _extract_pdf_text(pdf_bytes: bytes, *, dataset_id: str) -> str:
        """Extract text from an approved SAMA POS report PDF."""

        try:
            reader = PdfReader(BytesIO(pdf_bytes))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as exc:
            raise InvalidSourceResponseError(
                source_name="sama",
                dataset_id=dataset_id,
                message="SAMA POS report PDF text extraction failed",
            ) from exc

    def _build_response_content(
        self,
        dataset_locator: str,
        response: httpx.Response,
    ) -> dict[str, Any]:
        """Build the raw response content without normalization."""

        self._require_response_body_size(
            response,
            dataset_locator=dataset_locator,
            max_body_bytes=_MAX_GENERIC_RESPONSE_BYTES,
            response_label="raw response",
        )
        content_type = response.headers.get("content-type", "").split(";", maxsplit=1)[0].strip()
        body: Any

        if "json" in content_type.lower():
            try:
                body = response.json()
            except ValueError as exc:
                raise InvalidSourceResponseError(
                    source_name=self.source_name,
                    dataset_id=dataset_locator,
                    message="SAMA source returned invalid JSON content",
                ) from exc
            if not isinstance(body, (dict, list)):
                raise InvalidSourceResponseError(
                    source_name=self.source_name,
                    dataset_id=dataset_locator,
                    message="SAMA JSON payload must be an object or array",
                )
        else:
            body = response.text
            if not body.strip():
                raise InvalidSourceResponseError(
                    source_name=self.source_name,
                    dataset_id=dataset_locator,
                    message="SAMA source returned an empty response body",
                )

        return {
            "url": str(response.url),
            "status_code": response.status_code,
            "content_type": content_type,
            "body": body,
        }

    def _require_response_body_size(
        self,
        response: httpx.Response,
        *,
        dataset_locator: str,
        max_body_bytes: int,
        response_label: str,
    ) -> None:
        body_bytes = response.content
        if len(body_bytes) <= max_body_bytes:
            return

        raise InvalidSourceResponseError(
            source_name=self.source_name,
            dataset_id=dataset_locator,
            message=(
                f"SAMA {response_label} exceeded the current safety ceiling of "
                f"{max_body_bytes} bytes"
            ),
        )
