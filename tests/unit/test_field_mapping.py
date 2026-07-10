"""Unit tests for normalization field mapping."""

from __future__ import annotations

import pytest

from saudi_open_data_mcp.connectors.base import RawPayload, SnapshotMetadata
from saudi_open_data_mcp.normalization import field_mapping as field_mapping_module
from saudi_open_data_mcp.normalization.errors import UnknownNormalizationSourceError
from saudi_open_data_mcp.normalization.field_mapping import (
    JSON_UNSUPPORTED_RECORD_SHAPE_LIMITATION,
    SAMA_EXCHANGE_RATES_CURRENT_SNAPSHOT_REFRESH_REQUIRED_LIMITATION,
    SNAPSHOT_INCOMPATIBLE_WITH_CURRENT_NORMALIZATION_LIMITATION,
    SNAPSHOT_STORAGE_SCHEMA_VERSION_UNSUPPORTED_LIMITATION,
    FieldMappingResult,
    MappingBodyKind,
    RawResponseMetadata,
    RecordExtractionShape,
    get_field_mapping,
)
from saudi_open_data_mcp.normalization.mof_budget_balance_quarterly import (
    MOF_BUDGET_BALANCE_QUARTERLY_JSON_LIMITATION,
)
from saudi_open_data_mcp.normalization.sama_deposits_core import (
    SAMA_DEPOSITS_CORE_JSON_ROWS_LIMITATION,
)
from saudi_open_data_mcp.normalization.sama_exchange_rates_current import (
    SAMA_EXCHANGE_RATES_CURRENT_JSON_BUNDLE_LIMITATION,
    SAMA_EXCHANGE_RATES_CURRENT_SANITY_VALIDATION_LIMITATION,
)
from saudi_open_data_mcp.normalization.sama_money_supply_weekly import (
    SAMA_MONEY_SUPPLY_WEEKLY_HTML_TABLE_LIMITATION,
)
from saudi_open_data_mcp.normalization.sama_policy_rates import (
    SAMA_POLICY_RATE_HTML_LIMITATION,
    SAMA_POLICY_RATE_SANITY_VALIDATION_LIMITATION,
)
from saudi_open_data_mcp.normalization.sama_pos_by_city import (
    SAMA_POS_BY_CITY_JSON_REPORT_BUNDLE_LIMITATION,
    SAMA_POS_BY_CITY_SANITY_VALIDATION_LIMITATION,
)
from saudi_open_data_mcp.normalization.sama_pos_weekly import (
    SAMA_POS_WEEKLY_HTML_TABLE_LIMITATION,
    SAMA_POS_WEEKLY_JSON_REPORT_BUNDLE_LIMITATION,
    SAMA_POS_WEEKLY_SANITY_VALIDATION_LIMITATION,
)
from saudi_open_data_mcp.normalization.stats_gov_sa_cpi_headline_monthly import (
    STATS_GOV_SA_CPI_HEADLINE_MONTHLY_HTML_LIMITATION,
)
from saudi_open_data_mcp.normalization.stats_gov_sa_real_gdp_growth_quarterly import (
    STATS_GOV_SA_REAL_GDP_GROWTH_QUARTERLY_HTML_LIMITATION,
)
from saudi_open_data_mcp.normalization.stats_gov_sa_unemployment_rate_total_quarterly import (
    STATS_GOV_SA_UNEMPLOYMENT_RATE_TOTAL_QUARTERLY_HTML_LIMITATION,
)


def test_json_raw_payload_maps_to_structured_field_mapping_result() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="report.aspx?cid=55",
        content={
            "url": "https://www.sama.gov.sa/en-US/Publications/EconomicReports/Pages/report.aspx?cid=55",
            "status_code": 200,
            "content_type": "application/json",
            "body": {"rows": [{"period": "2026-01", "value": 1}]},
        },
    )

    result = get_field_mapping(raw_payload)

    assert isinstance(result, FieldMappingResult)
    assert result.body_kind is MappingBodyKind.JSON
    assert result.dataset_locator == "report.aspx?cid=55"
    assert result.can_derive_records is True
    assert result.limitations == ()


def test_legacy_exchange_rates_html_snapshot_is_explicitly_incompatible() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Currency/FinExc/Pages/Currency.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": "<html><body><h1>Currency Rate</h1></body></html>",
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="sama-exchange-rates-current",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        field_mapping_module.TEXT_HTML_EXTRACTION_LIMITATION,
        SNAPSHOT_INCOMPATIBLE_WITH_CURRENT_NORMALIZATION_LIMITATION,
        SAMA_EXCHANGE_RATES_CURRENT_SNAPSHOT_REFRESH_REQUIRED_LIMITATION,
    )


def test_future_snapshot_storage_schema_version_is_explicitly_incompatible() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Currency/FinExc/Pages/Currency.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "results_page_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                "current_date_text": "21/03/2026",
                "total_results_count": 1,
                "pages": [
                    {
                        "page_number": 1,
                        "page_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                        "body": "<html></html>",
                    }
                ],
            },
        },
        snapshot_metadata=SnapshotMetadata(storage_schema_version=99),
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="sama-exchange-rates-current",
    )

    assert result.body_kind is MappingBodyKind.JSON
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        JSON_UNSUPPORTED_RECORD_SHAPE_LIMITATION,
        SNAPSHOT_INCOMPATIBLE_WITH_CURRENT_NORMALIZATION_LIMITATION,
        SNAPSHOT_STORAGE_SCHEMA_VERSION_UNSUPPORTED_LIMITATION,
    )
    assert result.response_metadata.status_code == 200
    assert result.canonical_fields == {
        "dataset_locator": "/en-US/Currency/FinExc/Pages/Currency.aspx",
        "response_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
        "response_status_code": 200,
        "response_content_type": "application/json",
        "structured_body": {
            "results_page_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
            "current_date_text": "21/03/2026",
            "total_results_count": 1,
            "pages": [
                {
                    "page_number": 1,
                    "page_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                    "body": "<html></html>",
                }
            ],
        },
    }


def test_html_raw_payload_maps_to_limited_explicit_result() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="report.aspx?cid=55",
        content={
            "url": "https://www.sama.gov.sa/en-US/Publications/EconomicReports/Pages/report.aspx?cid=55",
            "status_code": 200,
            "content_type": "text/html",
            "body": "<html><body>official sama page</body></html>",
        },
    )

    result = get_field_mapping(raw_payload)

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.raw_body == "<html><body>official sama page</body></html>"
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
    )
    assert result.canonical_fields == {
        "dataset_locator": "report.aspx?cid=55",
        "response_url": "https://www.sama.gov.sa/en-US/Publications/EconomicReports/Pages/report.aspx?cid=55",
        "response_status_code": 200,
        "response_content_type": "text/html",
    }


def test_sama_pos_weekly_html_can_map_to_structured_weekly_rows() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/POS.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <table>
                    <caption>Weekly POS Summary</caption>
                    <tr>
                      <th>Week</th>
                      <th>Transactions</th>
                      <th>Value (SAR)</th>
                    </tr>
                    <tr>
                      <td>2026-03-01 to 2026-03-07</td>
                      <td>1,234</td>
                      <td>246,800.00</td>
                    </tr>
                  </table>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-pos-weekly")

    assert result.body_kind is MappingBodyKind.HTML
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"] == {
        "rows": [
            {
                "week_start_date": "2026-03-01",
                "week_end_date": "2026-03-07",
                "transaction_count": 1234,
                "transaction_value_sar": 246800.0,
                "average_ticket_sar": 200.0,
                "source_locator": "/en-US/Statistics/Indices/Pages/POS.aspx",
                "source_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
                "source_period_text": "2026-03-01 to 2026-03-07",
                "source_table_title": "Weekly POS Summary",
            }
        ]
    }


def test_sama_pos_weekly_html_without_supported_table_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/POS.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": "<html><body><p>No supported weekly table</p></body></html>",
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-pos-weekly")

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        SAMA_POS_WEEKLY_HTML_TABLE_LIMITATION,
    )


def test_sama_pos_weekly_html_with_reversed_period_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/POS.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <table>
                    <caption>Weekly POS Summary</caption>
                    <tr>
                      <th>Week</th>
                      <th>Transactions</th>
                      <th>Value (SAR)</th>
                    </tr>
                    <tr>
                      <td>2026-03-07 to 2026-03-01</td>
                      <td>1,234</td>
                      <td>246,800.00</td>
                    </tr>
                  </table>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-pos-weekly")

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        SAMA_POS_WEEKLY_HTML_TABLE_LIMITATION,
        SAMA_POS_WEEKLY_SANITY_VALIDATION_LIMITATION,
    )


def test_sama_pos_weekly_json_report_bundle_can_map_to_structured_weekly_rows() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/POS.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "reports_page_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
                "reports": [
                    {
                        "report_url": (
                            "https://www.sama.gov.sa/en-US/Statistics/Indices/POS_EN/"
                            "Weekly_Points_of_Sale_Transactions_Report_04-Apr-2026.pdf"
                        ),
                        "report_text": (
                            "Weekly Points of Sale Transactions Table 1: By Activities "
                            "Value of Transactions: In Thousand "
                            "Number of Transactions: In Thousand "
                            "8 Mar,26 - 14 Mar,26 15 Mar,26 - 21 Mar,26 "
                            "22 Mar,26 - 28 Mar,26 29 Mar,26 - 04 Apr,26 "
                            "Total 226,928 16,149,247 223,899 14,793,365 "
                            "219,827 12,969,718 246,506 14,707,441 12.1 13.4 "
                            "Table 2.1: By Cities"
                        ),
                    }
                ],
            },
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-pos-weekly")

    assert result.body_kind is MappingBodyKind.JSON
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    rows = result.canonical_fields["structured_body"]["rows"]
    assert len(rows) == 4
    assert rows[-1] == {
        "week_start_date": "2026-03-29",
        "week_end_date": "2026-04-04",
        "transaction_count": 246506000,
        "transaction_value_sar": 14707441000.0,
        "average_ticket_sar": 59.66,
        "source_locator": "/en-US/Statistics/Indices/Pages/POS.aspx",
        "source_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
        "source_period_text": "29 Mar,26 - 04 Apr,26",
        "source_table_title": "Table 1: By Activities",
        "source_report_url": (
            "https://www.sama.gov.sa/en-US/Statistics/Indices/POS_EN/"
            "Weekly_Points_of_Sale_Transactions_Report_04-Apr-2026.pdf"
        ),
        "source_release_title": "Weekly Points of Sale Transactions",
    }


def test_sama_pos_weekly_json_bundle_without_supported_report_text_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/POS.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "reports_page_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
                "reports": [
                    {
                        "report_url": "https://www.sama.gov.sa/report.pdf",
                        "report_text": "",
                    }
                ],
            },
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-pos-weekly")

    assert result.body_kind is MappingBodyKind.JSON
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        JSON_UNSUPPORTED_RECORD_SHAPE_LIMITATION,
        SAMA_POS_WEEKLY_JSON_REPORT_BUNDLE_LIMITATION,
    )


def test_sama_pos_weekly_json_bundle_without_thousand_units_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/POS.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "reports_page_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
                "reports": [
                    {
                        "report_url": "https://www.sama.gov.sa/report.pdf",
                        "report_text": (
                            "Weekly Points of Sale Transactions Table 1: By Activities "
                            "8 Mar,26 - 14 Mar,26 15 Mar,26 - 21 Mar,26 "
                            "22 Mar,26 - 28 Mar,26 29 Mar,26 - 04 Apr,26 "
                            "Total 226,928 16,149,247 223,899 14,793,365 "
                            "219,827 12,969,718 246,506 14,707,441 12.1 13.4 "
                            "Table 2.1: By Cities"
                        ),
                    }
                ],
            },
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-pos-weekly")

    assert result.body_kind is MappingBodyKind.JSON
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        JSON_UNSUPPORTED_RECORD_SHAPE_LIMITATION,
        SAMA_POS_WEEKLY_JSON_REPORT_BUNDLE_LIMITATION,
    )


def test_sama_pos_weekly_json_bundle_with_partial_report_failure_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/POS.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "reports_page_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
                "reports": [
                    {
                        "report_url": "https://www.sama.gov.sa/valid-report.pdf",
                        "report_text": (
                            "Weekly Points of Sale Transactions Table 1: By Activities "
                            "Value of Transactions: In Thousand "
                            "Number of Transactions: In Thousand "
                            "8 Mar,26 - 14 Mar,26 15 Mar,26 - 21 Mar,26 "
                            "22 Mar,26 - 28 Mar,26 29 Mar,26 - 04 Apr,26 "
                            "Total 226,928 16,149,247 223,899 14,793,365 "
                            "219,827 12,969,718 246,506 14,707,441 12.1 13.4 "
                            "Table 2.1: By Cities"
                        ),
                    },
                    {
                        "report_url": "https://www.sama.gov.sa/invalid-report.pdf",
                        "report_text": "",
                    },
                ],
            },
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-pos-weekly")

    assert result.body_kind is MappingBodyKind.JSON
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        JSON_UNSUPPORTED_RECORD_SHAPE_LIMITATION,
        SAMA_POS_WEEKLY_JSON_REPORT_BUNDLE_LIMITATION,
    )


def test_sama_pos_weekly_json_bundle_with_conflicting_duplicate_period_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/POS.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "reports_page_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
                "reports": [
                    {
                        "report_url": "https://www.sama.gov.sa/weekly-1.pdf",
                        "report_text": (
                            "Weekly Points of Sale Transactions Table 1: By Activities "
                            "Value of Transactions: In Thousand "
                            "Number of Transactions: In Thousand "
                            "29 Mar,26 - 04 Apr,26 "
                            "Total 246,506 14,707,441 12.1 13.4 "
                            "Table 2.1: By Cities"
                        ),
                    },
                    {
                        "report_url": "https://www.sama.gov.sa/weekly-2.pdf",
                        "report_text": (
                            "Weekly Points of Sale Transactions Table 1: By Activities "
                            "Value of Transactions: In Thousand "
                            "Number of Transactions: In Thousand "
                            "29 Mar,26 - 04 Apr,26 "
                            "Total 240,000 14,100,000 12.1 13.4 "
                            "Table 2.1: By Cities"
                        ),
                    },
                ],
            },
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-pos-weekly")

    assert result.body_kind is MappingBodyKind.JSON
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        JSON_UNSUPPORTED_RECORD_SHAPE_LIMITATION,
        SAMA_POS_WEEKLY_JSON_REPORT_BUNDLE_LIMITATION,
        SAMA_POS_WEEKLY_SANITY_VALIDATION_LIMITATION,
    )


def test_sama_pos_by_city_json_report_bundle_can_map_to_structured_city_rows() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/POS.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "reports_page_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
                "reports": [
                    {
                        "report_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/POS_EN/report.pdf",
                        "report_text": (
                            "Weekly Points of Sale Transactions\n"
                            "Table 2.1: By Cities\n"
                            "Value of Transactions: In Thousand\n"
                            "Number of Transactions: In Thousand\n"
                            "8 Mar,26 - 14 Mar,26 15 Mar,26 - 21 Mar,26 "
                            "22 Mar,26 - 28 Mar,26 29 Mar,26 - 04 Apr,26\n"
                            "Riyadhالرياض69,308 5,328,904 66,217 4,698,782 "
                            "66,115 4,156,638 78,055 4,970,461 18.1 19.6\n"
                            "Table 2.2: By Cities\n"
                            "Value of Transactions: In Thousand\n"
                            "Number of Transactions: In Thousand\n"
                            "8 Mar,26 - 14 Mar,26 15 Mar,26 - 21 Mar,26 "
                            "22 Mar,26 - 28 Mar,26 29 Mar,26 - 04 Apr,26\n"
                            "Jeddahجدة28,197 2,421,418 26,625 2,174,940 "
                            "25,579 1,814,450 28,230 2,000,003 10.4 10.2\n"
                            "Note: Points of sale transactions by activity for cities "
                            "are available on Saudi Central Bank Portal for Open Data.\n"
                        ),
                    }
                ],
            },
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-pos-by-city")

    assert result.body_kind is MappingBodyKind.JSON
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    rows = result.canonical_fields["structured_body"]["rows"]
    assert len(rows) == 8
    assert rows[0] == {
        "week_start_date": "2026-03-08",
        "week_end_date": "2026-03-14",
        "city_name": "Jeddah",
        "city_name_ar": "جدة",
        "transaction_count": 28197000,
        "transaction_value_sar": 2421418000.0,
        "source_locator": "/en-US/Statistics/Indices/Pages/POS.aspx",
        "source_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
        "source_report_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/POS_EN/report.pdf",
        "source_period_text": "8 Mar,26 - 14 Mar,26",
        "source_table_title": "Table 2.2: By Cities",
        "source_release_title": "Weekly Points of Sale Transactions",
    }
    assert rows[-1] == {
        "week_start_date": "2026-03-29",
        "week_end_date": "2026-04-04",
        "city_name": "Riyadh",
        "city_name_ar": "الرياض",
        "transaction_count": 78055000,
        "transaction_value_sar": 4970461000.0,
        "source_locator": "/en-US/Statistics/Indices/Pages/POS.aspx",
        "source_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
        "source_report_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/POS_EN/report.pdf",
        "source_period_text": "29 Mar,26 - 04 Apr,26",
        "source_table_title": "Table 2.1: By Cities",
        "source_release_title": "Weekly Points of Sale Transactions",
    }


def test_sama_pos_by_city_json_bundle_without_both_city_tables_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/POS.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "reports_page_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
                "reports": [
                    {
                        "report_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/POS_EN/report.pdf",
                        "report_text": (
                            "Weekly Points of Sale Transactions\n"
                            "Table 2.1: By Cities\n"
                            "Value of Transactions: In Thousand\n"
                            "Number of Transactions: In Thousand\n"
                            "8 Mar,26 - 14 Mar,26 15 Mar,26 - 21 Mar,26 "
                            "22 Mar,26 - 28 Mar,26 29 Mar,26 - 04 Apr,26\n"
                            "Riyadhالرياض69,308 5,328,904 66,217 4,698,782 "
                            "66,115 4,156,638 78,055 4,970,461 18.1 19.6\n"
                        ),
                    }
                ],
            },
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-pos-by-city")

    assert result.body_kind is MappingBodyKind.JSON
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        JSON_UNSUPPORTED_RECORD_SHAPE_LIMITATION,
        SAMA_POS_BY_CITY_JSON_REPORT_BUNDLE_LIMITATION,
    )


def test_sama_pos_by_city_json_bundle_with_conflicting_duplicate_rows_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/POS.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "reports_page_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/POS.aspx",
                "reports": [
                    {
                        "report_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/POS_EN/report-1.pdf",
                        "report_text": (
                            "Weekly Points of Sale Transactions\n"
                            "Table 2.1: By Cities\n"
                            "Value of Transactions: In Thousand\n"
                            "Number of Transactions: In Thousand\n"
                            "8 Mar,26 - 14 Mar,26 15 Mar,26 - 21 Mar,26 "
                            "22 Mar,26 - 28 Mar,26 29 Mar,26 - 04 Apr,26\n"
                            "Riyadhالرياض69,308 5,328,904 66,217 4,698,782 "
                            "66,115 4,156,638 78,055 4,970,461 18.1 19.6\n"
                            "Table 2.2: By Cities\n"
                            "Value of Transactions: In Thousand\n"
                            "Number of Transactions: In Thousand\n"
                            "8 Mar,26 - 14 Mar,26 15 Mar,26 - 21 Mar,26 "
                            "22 Mar,26 - 28 Mar,26 29 Mar,26 - 04 Apr,26\n"
                            "Jeddahجدة28,197 2,421,418 26,625 2,174,940 "
                            "25,579 1,814,450 28,230 2,000,003 10.4 10.2\n"
                        ),
                    },
                    {
                        "report_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/POS_EN/report-2.pdf",
                        "report_text": (
                            "Weekly Points of Sale Transactions\n"
                            "Table 2.1: By Cities\n"
                            "Value of Transactions: In Thousand\n"
                            "Number of Transactions: In Thousand\n"
                            "8 Mar,26 - 14 Mar,26 15 Mar,26 - 21 Mar,26 "
                            "22 Mar,26 - 28 Mar,26 29 Mar,26 - 04 Apr,26\n"
                            "Riyadhالرياض69,308 5,328,904 66,217 4,698,782 "
                            "66,115 4,156,638 79,000 4,970,461 18.1 19.6\n"
                            "Table 2.2: By Cities\n"
                            "Value of Transactions: In Thousand\n"
                            "Number of Transactions: In Thousand\n"
                            "8 Mar,26 - 14 Mar,26 15 Mar,26 - 21 Mar,26 "
                            "22 Mar,26 - 28 Mar,26 29 Mar,26 - 04 Apr,26\n"
                            "Jeddahجدة28,197 2,421,418 26,625 2,174,940 "
                            "25,579 1,814,450 28,230 2,000,003 10.4 10.2\n"
                        ),
                    },
                ],
            },
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-pos-by-city")

    assert result.body_kind is MappingBodyKind.JSON
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        JSON_UNSUPPORTED_RECORD_SHAPE_LIMITATION,
        SAMA_POS_BY_CITY_JSON_REPORT_BUNDLE_LIMITATION,
        SAMA_POS_BY_CITY_SANITY_VALIDATION_LIMITATION,
    )


def test_sama_money_supply_weekly_html_can_map_to_structured_weekly_rows() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/WeeklyMoneySupply.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/WeeklyMoneySupply.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <table>
                    <caption>Weekly Money Supply</caption>
                    <tr>
                      <th>Week End</th>
                      <th>M0</th>
                      <th>M1</th>
                      <th>M2</th>
                    </tr>
                    <tr>
                      <td>2026-03-07</td>
                      <td>120,000.50</td>
                      <td>245,300.75</td>
                      <td>380,450.00</td>
                    </tr>
                  </table>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="sama-money-supply-weekly",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"] == {
        "rows": [
            {
                "week_end_date": "2026-03-07",
                "monetary_aggregate_code": "m0",
                "monetary_aggregate_name": "M0",
                "amount_sar": 120000.5,
                "source_locator": "/en-US/Statistics/Indices/Pages/WeeklyMoneySupply.aspx",
                "source_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/WeeklyMoneySupply.aspx",
                "source_series_name": "M0",
                "source_week_end_text": "2026-03-07",
                "source_table_title": "Weekly Money Supply",
            },
            {
                "week_end_date": "2026-03-07",
                "monetary_aggregate_code": "m1",
                "monetary_aggregate_name": "M1",
                "amount_sar": 245300.75,
                "source_locator": "/en-US/Statistics/Indices/Pages/WeeklyMoneySupply.aspx",
                "source_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/WeeklyMoneySupply.aspx",
                "source_series_name": "M1",
                "source_week_end_text": "2026-03-07",
                "source_table_title": "Weekly Money Supply",
            },
            {
                "week_end_date": "2026-03-07",
                "monetary_aggregate_code": "m2",
                "monetary_aggregate_name": "M2",
                "amount_sar": 380450.0,
                "source_locator": "/en-US/Statistics/Indices/Pages/WeeklyMoneySupply.aspx",
                "source_url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/WeeklyMoneySupply.aspx",
                "source_series_name": "M2",
                "source_week_end_text": "2026-03-07",
                "source_table_title": "Weekly Money Supply",
            },
        ]
    }


def test_sama_money_supply_weekly_html_without_supported_table_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Statistics/Indices/Pages/WeeklyMoneySupply.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Statistics/Indices/Pages/WeeklyMoneySupply.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": "<html><body><p>No supported money-supply table</p></body></html>",
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="sama-money-supply-weekly",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        SAMA_MONEY_SUPPLY_WEEKLY_HTML_TABLE_LIMITATION,
    )


def test_sama_exchange_rates_current_json_bundle_can_map_to_realistic_quote_rows() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Currency/FinExc/Pages/Currency.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "results_page_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                "current_date_text": "21/03/2026",
                "total_results_count": 3,
                "pages": [
                    {
                        "page_number": 1,
                        "page_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                        "body": """
                            <html><body>
                              <select name="ctl00$ctl50$ctl00$ddlCurrencies">
                                <option selected="selected" value="-1">All</option>
                                <option value="USD=">US DOLLAR</option>
                                <option value="EUR=">EURO</option>
                                <option value="JPY=">JAPANESE YEN</option>
                              </select>
                              <span id="ctl00_ctl50_ctl00_lblItemsCount">
                                Number of result is 3
                              </span>
                              <table class="tableCurrency grid" id="ctl00_ctl50_ctl00_dgResults">
                                <tr class="headerstyle gridhead">
                                  <td>Currency Against S.R</td>
                                  <td>Closing Price</td>
                                  <td>Last Updated Date</td>
                                </tr>
                                <tr>
                                  <td>US DOLLAR</td><td>3.750000</td><td>21/03/2026</td>
                                </tr>
                                <tr class="AlternatingGridStyle gridalter">
                                  <td>EURO</td><td>4.050000</td><td>21/03/2026</td>
                                </tr>
                                <tr class="PagerStyle" align="center">
                                  <td colspan="3"><span>1</span></td>
                                </tr>
                              </table>
                            </body></html>
                        """,
                    },
                    {
                        "page_number": 2,
                        "page_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                        "body": """
                            <html><body>
                              <select name="ctl00$ctl50$ctl00$ddlCurrencies">
                                <option selected="selected" value="-1">All</option>
                                <option value="USD=">US DOLLAR</option>
                                <option value="EUR=">EURO</option>
                                <option value="JPY=">JAPANESE YEN</option>
                              </select>
                              <span id="ctl00_ctl50_ctl00_lblItemsCount">
                                Number of result is 3
                              </span>
                              <table class="tableCurrency grid" id="ctl00_ctl50_ctl00_dgResults">
                                <tr class="headerstyle gridhead">
                                  <td>Currency Against S.R</td>
                                  <td>Closing Price</td>
                                  <td>Last Updated Date</td>
                                </tr>
                                <tr>
                                  <td>JAPANESE YEN</td><td>0.025300</td><td>21/03/2026</td>
                                </tr>
                              </table>
                            </body></html>
                        """,
                    },
                ],
            },
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="sama-exchange-rates-current",
    )

    assert result.body_kind is MappingBodyKind.JSON
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"] == {
        "rows": [
            {
                "as_of_date": "2026-03-21",
                "currency_code": "USD",
                "currency_name": "US DOLLAR",
                "quote_currency_code": "SAR",
                "quote_currency_name": "Saudi Riyal",
                "closing_rate_sar": 3.75,
                "source_locator": "/en-US/Currency/FinExc/Pages/Currency.aspx",
                "source_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                "source_currency_text": "US DOLLAR",
                "source_last_updated_date_text": "21/03/2026",
                "source_page_number": 1,
            },
            {
                "as_of_date": "2026-03-21",
                "currency_code": "EUR",
                "currency_name": "EURO",
                "quote_currency_code": "SAR",
                "quote_currency_name": "Saudi Riyal",
                "closing_rate_sar": 4.05,
                "source_locator": "/en-US/Currency/FinExc/Pages/Currency.aspx",
                "source_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                "source_currency_text": "EURO",
                "source_last_updated_date_text": "21/03/2026",
                "source_page_number": 1,
            },
            {
                "as_of_date": "2026-03-21",
                "currency_code": "JPY",
                "currency_name": "JAPANESE YEN",
                "quote_currency_code": "SAR",
                "quote_currency_name": "Saudi Riyal",
                "closing_rate_sar": 0.0253,
                "source_locator": "/en-US/Currency/FinExc/Pages/Currency.aspx",
                "source_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                "source_currency_text": "JAPANESE YEN",
                "source_last_updated_date_text": "21/03/2026",
                "source_page_number": 2,
            },
        ]
    }


def test_sama_exchange_rates_current_html_without_full_pagination_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Currency/FinExc/Pages/Currency.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <select name="ctl00$ctl50$ctl00$ddlCurrencies">
                    <option selected="selected" value="-1">All</option>
                    <option value="USD=">US DOLLAR</option>
                    <option value="EUR=">EURO</option>
                  </select>
                  <span id="ctl00_ctl50_ctl00_lblItemsCount">Number of result is 27</span>
                  <table class="tableCurrency grid" id="ctl00_ctl50_ctl00_dgResults">
                    <tr class="headerstyle gridhead">
                      <td>Currency Against S.R</td><td>Closing Price</td><td>Last Updated Date</td>
                    </tr>
                    <tr>
                      <td>US DOLLAR</td><td>3.750000</td><td>21/03/2026</td>
                    </tr>
                    <tr class="AlternatingGridStyle gridalter">
                      <td>EURO</td><td>4.050000</td><td>21/03/2026</td>
                    </tr>
                    <tr class="PagerStyle" align="center">
                      <td colspan="3">
                        <span>1</span>&nbsp;
                        <a href="javascript:__doPostBack('next','')">2</a>
                      </td>
                    </tr>
                  </table>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="sama-exchange-rates-current",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        SNAPSHOT_INCOMPATIBLE_WITH_CURRENT_NORMALIZATION_LIMITATION,
        SAMA_EXCHANGE_RATES_CURRENT_SNAPSHOT_REFRESH_REQUIRED_LIMITATION,
    )


def test_sama_exchange_rates_current_json_bundle_with_unmapped_currency_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Currency/FinExc/Pages/Currency.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "results_page_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                "current_date_text": "21/03/2026",
                "total_results_count": 1,
                "pages": [
                    {
                        "page_number": 1,
                        "page_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                        "body": """
                            <html><body>
                              <select name="ctl00$ctl50$ctl00$ddlCurrencies">
                                <option selected="selected" value="-1">All</option>
                                <option value="USD=">US DOLLAR</option>
                              </select>
                              <span id="ctl00_ctl50_ctl00_lblItemsCount">
                                Number of result is 1
                              </span>
                              <table class="tableCurrency grid" id="ctl00_ctl50_ctl00_dgResults">
                                <tr class="headerstyle gridhead">
                                  <td>Currency Against S.R</td>
                                  <td>Closing Price</td>
                                  <td>Last Updated Date</td>
                                </tr>
                                <tr>
                                  <td>UNKNOWN CURRENCY</td><td>1.234500</td><td>21/03/2026</td>
                                </tr>
                              </table>
                            </body></html>
                        """,
                    }
                ],
            },
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="sama-exchange-rates-current",
    )

    assert result.body_kind is MappingBodyKind.JSON
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        JSON_UNSUPPORTED_RECORD_SHAPE_LIMITATION,
        SAMA_EXCHANGE_RATES_CURRENT_JSON_BUNDLE_LIMITATION,
    )


def test_sama_exchange_rates_current_json_bundle_with_non_positive_rate_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/Currency/FinExc/Pages/Currency.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "results_page_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                "current_date_text": "21/03/2026",
                "total_results_count": 1,
                "pages": [
                    {
                        "page_number": 1,
                        "page_url": "https://www.sama.gov.sa/en-US/Currency/FinExc/Pages/Currency.aspx",
                        "body": """
                            <html><body>
                              <select name="ctl00$ctl50$ctl00$ddlCurrencies">
                                <option selected="selected" value="-1">All</option>
                                <option value="USD=">US DOLLAR</option>
                              </select>
                              <span id="ctl00_ctl50_ctl00_lblItemsCount">
                                Number of result is 1
                              </span>
                              <table class="tableCurrency grid" id="ctl00_ctl50_ctl00_dgResults">
                                <tr class="headerstyle gridhead">
                                  <td>Currency Against S.R</td>
                                  <td>Closing Price</td>
                                  <td>Last Updated Date</td>
                                </tr>
                                <tr>
                                  <td>US DOLLAR</td><td>0</td><td>21/03/2026</td>
                                </tr>
                              </table>
                            </body></html>
                        """,
                    }
                ],
            },
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="sama-exchange-rates-current",
    )

    assert result.body_kind is MappingBodyKind.JSON
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        JSON_UNSUPPORTED_RECORD_SHAPE_LIMITATION,
        SAMA_EXCHANGE_RATES_CURRENT_JSON_BUNDLE_LIMITATION,
        SAMA_EXCHANGE_RATES_CURRENT_SANITY_VALIDATION_LIMITATION,
    )


def test_sama_repo_rate_html_can_map_to_structured_policy_rate_rows() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <h1>Repo Rate</h1>
                  <nav>Reverse Repo Rate</nav>
                  <table summary="Official Repo Rate">
                    <thead>
                      <tr>
                        <th></th>
                        <th>Publish Date</th>
                        <th>Rate (%)</th>
                        <th>Change Points(Bps)</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td></td><td>10/12/2025</td><td>4.25</td><td>-25</td>
                      </tr>
                      <tr>
                        <td></td><td>29/10/2025</td><td>4.5</td><td>-25</td>
                      </tr>
                    </tbody>
                  </table>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-repo-rate")

    assert result.body_kind is MappingBodyKind.HTML
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"] == {
        "rows": [
            {
                "effective_date": "2025-12-10",
                "policy_rate_code": "repo_rate",
                "policy_rate_name": "Official Repo Rate",
                "rate_percent": 4.25,
                "source_locator": "/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
                "source_url": "https://www.sama.gov.sa/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
                "source_publish_date_text": "10/12/2025",
                "source_rate_text": "4.25",
                "source_change_points_text": "-25",
            },
            {
                "effective_date": "2025-10-29",
                "policy_rate_code": "repo_rate",
                "policy_rate_name": "Official Repo Rate",
                "rate_percent": 4.5,
                "source_locator": "/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
                "source_url": "https://www.sama.gov.sa/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
                "source_publish_date_text": "29/10/2025",
                "source_rate_text": "4.5",
                "source_change_points_text": "-25",
            }
        ]
    }


def test_sama_reverse_repo_rate_html_can_map_to_structured_policy_rate_rows() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/ReverseRepoRate.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/ReverseRepoRate.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <title>Reverse Repo Rate</title>
                  <nav>Official Repo Rate</nav>
                  <table summary="Reverse Repo Rate">
                    <thead>
                      <tr>
                        <th></th>
                        <th>Publish Date</th>
                        <th>Rate (%)</th>
                        <th>Change Points(Bps)</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td></td><td>10/12/2025</td><td>3.75</td><td>-25</td>
                      </tr>
                      <tr>
                        <td></td><td>29/10/2025</td><td>4</td><td>-25</td>
                      </tr>
                    </tbody>
                  </table>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="sama-reverse-repo-rate",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"] == {
        "rows": [
            {
                "effective_date": "2025-12-10",
                "policy_rate_code": "reverse_repo_rate",
                "policy_rate_name": "Reverse Repo Rate",
                "rate_percent": 3.75,
                "source_locator": (
                    "/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/ReverseRepoRate.aspx"
                ),
                "source_url": (
                    "https://www.sama.gov.sa"
                    "/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/ReverseRepoRate.aspx"
                ),
                "source_publish_date_text": "10/12/2025",
                "source_rate_text": "3.75",
                "source_change_points_text": "-25",
            },
            {
                "effective_date": "2025-10-29",
                "policy_rate_code": "reverse_repo_rate",
                "policy_rate_name": "Reverse Repo Rate",
                "rate_percent": 4.0,
                "source_locator": (
                    "/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/ReverseRepoRate.aspx"
                ),
                "source_url": (
                    "https://www.sama.gov.sa"
                    "/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/ReverseRepoRate.aspx"
                ),
                "source_publish_date_text": "29/10/2025",
                "source_rate_text": "4",
                "source_change_points_text": "-25",
            }
        ]
    }


def test_sama_policy_rate_html_without_supported_text_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": "<html><body><p>Official Repo Rate page</p></body></html>",
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-repo-rate")

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        SAMA_POLICY_RATE_HTML_LIMITATION,
    )


def test_sama_repo_rate_html_with_incomplete_history_row_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <h1>Repo Rate</h1>
                  <nav>Reverse Repo Rate</nav>
                  <table summary="Official Repo Rate">
                    <tr>
                      <th></th>
                      <th>Publish Date</th>
                      <th>Rate (%)</th>
                      <th>Change Points(Bps)</th>
                    </tr>
                    <tr>
                      <td></td><td>10/12/2025</td><td>4.25</td><td>-25</td>
                    </tr>
                    <tr>
                      <td></td><td>29/10/2025</td><td></td><td>-25</td>
                    </tr>
                  </table>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-repo-rate")

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        SAMA_POLICY_RATE_HTML_LIMITATION,
    )


def test_sama_repo_rate_html_with_implausible_rate_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/RepoRate.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <h1>Repo Rate</h1>
                  <nav>Reverse Repo Rate</nav>
                  <table summary="Official Repo Rate">
                    <tr>
                      <th></th>
                      <th>Publish Date</th>
                      <th>Rate (%)</th>
                      <th>Change Points(Bps)</th>
                    </tr>
                    <tr>
                      <td></td><td>10/12/2025</td><td>425</td><td>-25</td>
                    </tr>
                  </table>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-repo-rate")

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        SAMA_POLICY_RATE_HTML_LIMITATION,
        SAMA_POLICY_RATE_SANITY_VALIDATION_LIMITATION,
    )


def test_sama_reverse_repo_rate_html_with_incomplete_history_row_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/ReverseRepoRate.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/ReverseRepoRate.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <title>Reverse Repo Rate</title>
                  <table summary="Reverse Repo Rate">
                    <tr>
                      <th></th>
                      <th>Publish Date</th>
                      <th>Rate (%)</th>
                      <th>Change Points(Bps)</th>
                    </tr>
                    <tr>
                      <td></td><td>10/12/2025</td><td>3.75</td><td>-25</td>
                    </tr>
                    <tr>
                      <td></td><td>29/10/2025</td><td></td><td>-25</td>
                    </tr>
                  </table>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-reverse-repo-rate")

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        SAMA_POLICY_RATE_HTML_LIMITATION,
    )


def test_sama_reverse_repo_rate_html_with_implausible_rate_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/ReverseRepoRate.aspx",
        content={
            "url": "https://www.sama.gov.sa/en-US/MonetaryPolicy/MonetaryPolicyTools/Pages/ReverseRepoRate.aspx",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <title>Reverse Repo Rate</title>
                  <table summary="Reverse Repo Rate">
                    <tr>
                      <th></th>
                      <th>Publish Date</th>
                      <th>Rate (%)</th>
                      <th>Change Points(Bps)</th>
                    </tr>
                    <tr>
                      <td></td><td>10/12/2025</td><td>-25</td><td>-25</td>
                    </tr>
                  </table>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-reverse-repo-rate")

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        SAMA_POLICY_RATE_HTML_LIMITATION,
        SAMA_POLICY_RATE_SANITY_VALIDATION_LIMITATION,
    )


def test_sama_deposits_core_json_can_map_to_structured_monthly_bundle_rows() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="report.aspx?cid=55",
        content={
            "url": "https://www.sama.gov.sa/en-US/Publications/EconomicReports/Pages/report.aspx?cid=55",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "rows": [
                    {
                        "month": "2026-03",
                        "series": "Demand Deposits",
                        "value": "123,400.50",
                    },
                    {
                        "month": "2026-03",
                        "series": "Time and Savings Deposits",
                        "value": "250,000.75",
                    },
                    {
                        "month": "2026-03",
                        "series": "Other Quasi-Money Deposits",
                        "value": "380,500.00",
                    },
                ]
            },
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-deposits-core")

    assert result.body_kind is MappingBodyKind.JSON
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"] == {
        "rows": [
            {
                "observation_month": "2026-03",
                "deposit_category_code": "demand_deposits",
                "deposit_category_name": "Demand Deposits",
                "related_monetary_aggregate_code": "m1",
                "related_monetary_aggregate_name": "M1",
                "amount_sar": 123400.5,
                "source_locator": "report.aspx?cid=55",
                "source_url": "https://www.sama.gov.sa/en-US/Publications/EconomicReports/Pages/report.aspx?cid=55",
                "source_series_name": "Demand Deposits",
                "source_observation_month_text": "2026-03",
            },
            {
                "observation_month": "2026-03",
                "deposit_category_code": "time_and_savings_deposits",
                "deposit_category_name": "Time and Savings Deposits",
                "related_monetary_aggregate_code": "m2",
                "related_monetary_aggregate_name": "M2",
                "amount_sar": 250000.75,
                "source_locator": "report.aspx?cid=55",
                "source_url": "https://www.sama.gov.sa/en-US/Publications/EconomicReports/Pages/report.aspx?cid=55",
                "source_series_name": "Time and Savings Deposits",
                "source_observation_month_text": "2026-03",
            },
            {
                "observation_month": "2026-03",
                "deposit_category_code": "other_quasi_money_deposits",
                "deposit_category_name": "Other Quasi-Money Deposits",
                "related_monetary_aggregate_code": "m3",
                "related_monetary_aggregate_name": "M3",
                "amount_sar": 380500.0,
                "source_locator": "report.aspx?cid=55",
                "source_url": "https://www.sama.gov.sa/en-US/Publications/EconomicReports/Pages/report.aspx?cid=55",
                "source_series_name": "Other Quasi-Money Deposits",
                "source_observation_month_text": "2026-03",
            },
        ]
    }


def test_sama_deposits_core_json_without_supported_component_rows_remains_limited() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="report.aspx?cid=55",
        content={
            "url": "https://www.sama.gov.sa/en-US/Publications/EconomicReports/Pages/report.aspx?cid=55",
            "status_code": 200,
            "content_type": "application/json",
            "body": {"rows": [{"month": "2026-03", "series": "Loans", "value": 10}]},
        },
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="sama-deposits-core")

    assert result.body_kind is MappingBodyKind.JSON
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "json_body_requires_supported_object_list_shape_for_record_normalization",
        SAMA_DEPOSITS_CORE_JSON_ROWS_LIMITATION,
    )


def test_stats_gov_sa_cpi_headline_monthly_html_can_map_to_structured_monthly_rows() -> None:
    raw_payload = RawPayload(
        source="stats-gov-sa",
        dataset_id="/en/news?q=inflation&delta=20&start=0",
        content={
            "url": "https://www.stats.gov.sa/en/news?q=inflation&delta=20&start=0",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT holds a workshop on developing the Consumer Price Index (CPI)
                      </h3>
                      <p class="card-date my-3">01-04-2026</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>The workshop reviewed the developmental journey of the CPI.</p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/176">
                        Read More
                      </a>
                    </div>
                  </div>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT: Saudi Arabia’s inflation rate records 2.1% in December 2025
                      </h3>
                      <p class="card-date my-3">15-01-2026</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>
                          The annual inflation rate in Saudi Arabia reached 2.1% in December 2025,
                          compared to December 2024, while it recorded a monthly increase of 0.1%
                          compared to November 2025. It is worth noting that the Consumer Price
                          Index (CPI) reflects changes in prices paid by consumers.
                        </p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/155">
                        Read More
                      </a>
                    </div>
                  </div>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT: Inflation in Saudi Arabia reaches 1.9% in November 2025
                      </h3>
                      <p class="card-date my-3">15-12-2025</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>
                          The annual inflation rate of the Consumer Price Index (CPI) in Saudi
                          Arabia reached 1.9% in November 2025, compared with November 2024,
                          recording relative stability on a monthly basis at 0.1% compared with
                          October 2025. It is noteworthy that CPI reflects changes in the prices
                          paid by consumers.
                        </p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/136">
                        Read More
                      </a>
                    </div>
                  </div>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="stats-gov-sa-cpi-headline-monthly",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"] == {
        "rows": [
            {
                "observation_month": "2025-12",
                "inflation_series_code": "headline_cpi_all_items",
                "inflation_series_name": "Headline CPI",
                "release_date": "2026-01-15",
                "yoy_rate_percent": 2.1,
                "mom_rate_percent": 0.1,
                "source_locator": "/en/news?q=inflation&delta=20&start=0",
                "source_url": "https://www.stats.gov.sa/en/news?q=inflation&delta=20&start=0",
                "source_release_url": "https://www.stats.gov.sa/en/w/news/155",
                "source_release_title": (
                    "GASTAT: Saudi Arabia's inflation rate records 2.1% in "
                    "December 2025"
                ),
                "source_release_date_text": "15-01-2026",
                "source_summary_text": (
                    "The annual inflation rate in Saudi Arabia reached 2.1% in "
                    "December 2025, compared to December 2024, while it recorded "
                    "a monthly increase of 0.1% compared to November 2025. It is "
                    "worth noting that the Consumer Price Index (CPI) reflects "
                    "changes in prices paid by consumers."
                ),
            },
            {
                "observation_month": "2025-11",
                "inflation_series_code": "headline_cpi_all_items",
                "inflation_series_name": "Headline CPI",
                "release_date": "2025-12-15",
                "yoy_rate_percent": 1.9,
                "mom_rate_percent": 0.1,
                "source_locator": "/en/news?q=inflation&delta=20&start=0",
                "source_url": "https://www.stats.gov.sa/en/news?q=inflation&delta=20&start=0",
                "source_release_url": "https://www.stats.gov.sa/en/w/news/136",
                "source_release_title": (
                    "GASTAT: Inflation in Saudi Arabia reaches 1.9% in "
                    "November 2025"
                ),
                "source_release_date_text": "15-12-2025",
                "source_summary_text": (
                    "The annual inflation rate of the Consumer Price Index (CPI) in "
                    "Saudi Arabia reached 1.9% in November 2025, compared with "
                    "November 2024, recording relative stability on a monthly basis "
                    "at 0.1% compared with October 2025. It is noteworthy that CPI "
                    "reflects changes in the prices paid by consumers."
                ),
            },
        ]
    }


def test_stats_gov_sa_cpi_headline_monthly_html_without_supported_release_cards_remains_limited(
) -> None:
    raw_payload = RawPayload(
        source="stats-gov-sa",
        dataset_id="/en/news?q=inflation&delta=20&start=0",
        content={
            "url": "https://www.stats.gov.sa/en/news?q=inflation&delta=20&start=0",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT holds a workshop on developing the Consumer Price Index (CPI)
                      </h3>
                      <p class="card-date my-3">01-04-2026</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>The workshop reviewed the developmental journey of the CPI.</p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/176">
                        Read More
                      </a>
                    </div>
                  </div>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="stats-gov-sa-cpi-headline-monthly",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        STATS_GOV_SA_CPI_HEADLINE_MONTHLY_HTML_LIMITATION,
    )


def test_stats_gov_sa_cpi_headline_monthly_html_without_parseable_monthly_rate_degrades_to_limited(
) -> None:
    raw_payload = RawPayload(
        source="stats-gov-sa",
        dataset_id="/en/news?q=inflation&delta=20&start=0",
        content={
            "url": "https://www.stats.gov.sa/en/news?q=inflation&delta=20&start=0",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT: Saudi Arabia’s inflation rate records 2.1% in December 2025
                      </h3>
                      <p class="card-date my-3">15-01-2026</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>
                          The annual inflation rate in Saudi Arabia reached 2.1% in December 2025,
                          compared to December 2024. It is worth noting that the Consumer Price
                          Index (CPI) reflects changes in prices paid by consumers.
                        </p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/155">
                        Read More
                      </a>
                    </div>
                  </div>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="stats-gov-sa-cpi-headline-monthly",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        STATS_GOV_SA_CPI_HEADLINE_MONTHLY_HTML_LIMITATION,
    )


def test_stats_gov_sa_cpi_headline_monthly_html_without_parseable_yoy_degrades_to_limited(
) -> None:
    raw_payload = RawPayload(
        source="stats-gov-sa",
        dataset_id="/en/news?q=inflation&delta=20&start=0",
        content={
            "url": "https://www.stats.gov.sa/en/news?q=inflation&delta=20&start=0",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT: Saudi Arabia’s inflation rate remains under review
                      </h3>
                      <p class="card-date my-3">15-01-2026</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>
                          The annual inflation rate of the Consumer Price Index (CPI) in Saudi
                          Arabia remained under review this month, while it recorded a monthly
                          increase of 0.1% compared to November 2025.
                        </p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/155">
                        Read More
                      </a>
                    </div>
                  </div>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="stats-gov-sa-cpi-headline-monthly",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        STATS_GOV_SA_CPI_HEADLINE_MONTHLY_HTML_LIMITATION,
    )


def test_stats_gov_sa_cpi_headline_monthly_html_with_monthly_decrease_still_extracts(
) -> None:
    raw_payload = RawPayload(
        source="stats-gov-sa",
        dataset_id="/en/news?q=inflation&delta=20&start=0",
        content={
            "url": "https://www.stats.gov.sa/en/news?q=inflation&delta=20&start=0",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT: Saudi Arabia’s inflation rate records 2.1% in December 2025
                      </h3>
                      <p class="card-date my-3">15-01-2026</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>
                          The annual inflation rate in Saudi Arabia reached 2.1% in December 2025,
                          compared to December 2024, while it recorded a monthly decrease of 0.2%
                          compared to November 2025. It is worth noting that the Consumer Price
                          Index (CPI) reflects changes in prices paid by consumers.
                        </p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/155">
                        Read More
                      </a>
                    </div>
                  </div>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="stats-gov-sa-cpi-headline-monthly",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is True
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"]["rows"][0]["mom_rate_percent"] == -0.2


def test_stats_gov_sa_unemployment_rate_total_quarterly_html_can_map_to_structured_quarterly_rows(
) -> None:
    raw_payload = RawPayload(
        source="stats-gov-sa",
        dataset_id="/en/news?q=unemployment&delta=20&start=0",
        content={
            "url": "https://www.stats.gov.sa/en/news?q=unemployment&delta=20&start=0",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT holds a labor-market workshop with regional partners
                      </h3>
                      <p class="card-date my-3">01-10-2025</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>The workshop reviewed labor-market measurement concepts.</p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/301">
                        Read More
                      </a>
                    </div>
                  </div>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        Unemployment rate of total population reaches 2.8% in Q1 2025
                      </h3>
                      <p class="card-date my-3">29-06-2025</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>
                          The General Authority for Statistics (GASTAT) released today the
                          Labor Market Statistics Publication for Q1 of 2025. According to the
                          results, the overall unemployment rate (including Saudis and non-Saudis)
                          stood at 2.8%, while the overall labor force participation rate reached
                          68.2%.
                        </p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/201">
                        Read More
                      </a>
                    </div>
                  </div>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT publishes Labor Market Statistics for Q2 of 2025
                      </h3>
                      <p class="card-date my-3">30-09-2025</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>
                          GASTAT released Labor Market Statistics Publication for Q2 of 2025.
                          Overall labor force participation rate (for Saudis and non-Saudis)
                          reached 67.1%, while the overall unemployment rate (for Saudis and
                          non-Saudis) reached 3.2%.
                        </p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/202">
                        Read More
                      </a>
                    </div>
                  </div>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="stats-gov-sa-unemployment-rate-total-quarterly",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"] == {
        "rows": [
            {
                "observation_quarter": "2025-Q1",
                "labor_series_code": "unemployment_rate_total_population_15_plus",
                "labor_series_name": "Unemployment Rate of Total Population (15+)",
                "release_date": "2025-06-29",
                "value_percent": 2.8,
                "source_locator": "/en/news?q=unemployment&delta=20&start=0",
                "source_url": "https://www.stats.gov.sa/en/news?q=unemployment&delta=20&start=0",
                "source_release_url": "https://www.stats.gov.sa/en/w/news/201",
                "source_release_title": (
                    "Unemployment rate of total population reaches 2.8% in Q1 2025"
                ),
                "source_release_date_text": "29-06-2025",
                "source_summary_text": (
                    "The General Authority for Statistics (GASTAT) released today the "
                    "Labor Market Statistics Publication for Q1 of 2025. According to the "
                    "results, the overall unemployment rate (including Saudis and "
                    "non-Saudis) stood at 2.8%, while the overall labor force "
                    "participation rate reached 68.2%."
                ),
            },
            {
                "observation_quarter": "2025-Q2",
                "labor_series_code": "unemployment_rate_total_population_15_plus",
                "labor_series_name": "Unemployment Rate of Total Population (15+)",
                "release_date": "2025-09-30",
                "value_percent": 3.2,
                "source_locator": "/en/news?q=unemployment&delta=20&start=0",
                "source_url": "https://www.stats.gov.sa/en/news?q=unemployment&delta=20&start=0",
                "source_release_url": "https://www.stats.gov.sa/en/w/news/202",
                "source_release_title": "GASTAT publishes Labor Market Statistics for Q2 of 2025",
                "source_release_date_text": "30-09-2025",
                "source_summary_text": (
                    "GASTAT released Labor Market Statistics Publication for Q2 of 2025. "
                    "Overall labor force participation rate (for Saudis and non-Saudis) "
                    "reached 67.1%, while the overall unemployment rate (for Saudis and "
                    "non-Saudis) reached 3.2%."
                ),
            },
        ]
    }


def test_stats_gov_sa_unemployment_release_cards_without_supported_rows_remain_limited(
) -> None:
    raw_payload = RawPayload(
        source="stats-gov-sa",
        dataset_id="/en/news?q=unemployment&delta=20&start=0",
        content={
            "url": "https://www.stats.gov.sa/en/news?q=unemployment&delta=20&start=0",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT holds a labor-market workshop with regional partners
                      </h3>
                      <p class="card-date my-3">01-10-2025</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>The workshop reviewed labor-market measurement concepts.</p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/301">
                        Read More
                      </a>
                    </div>
                  </div>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="stats-gov-sa-unemployment-rate-total-quarterly",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        STATS_GOV_SA_UNEMPLOYMENT_RATE_TOTAL_QUARTERLY_HTML_LIMITATION,
    )


def test_stats_gov_sa_real_gdp_growth_quarterly_html_can_map_to_structured_rows() -> None:
    raw_payload = RawPayload(
        source="stats-gov-sa",
        dataset_id="/en/news?q=gdp&delta=20&start=0",
        content={
            "url": "https://www.stats.gov.sa/en/news?q=gdp&delta=20&start=0",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT launches a workshop on national accounts development
                      </h3>
                      <p class="card-date my-3">01-08-2025</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>The workshop reviewed GDP methodology improvements.</p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/499">
                        Read More
                      </a>
                    </div>
                  </div>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT Real GDP grows by 3.9% in Q2 of 2025
                      </h3>
                      <p class="card-date my-3">31-07-2025</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>
                          The General Authority for Statistics (GASTAT) released flash
                          estimates for the Gross Domestic Product (GDP) for Q2 of 2025.
                          The real GDP grew by 3.9% compared to the same period in 2024.
                          Non-oil activities recorded a growth of 4.7%, oil activities
                          grew by 3.8%, while government activities increased by 0.6%.
                        </p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/401">
                        Read More
                      </a>
                    </div>
                  </div>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT Real GDP contracts by 0.8% in Q4 of 2024
                      </h3>
                      <p class="card-date my-3">30-01-2025</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>
                          The General Authority for Statistics (GASTAT) released flash
                          estimates for the Gross Domestic Product (GDP) for Q4 of 2024.
                          The real GDP contracted by 0.8% compared to the same period in
                          2023, while non-oil activities grew by 4.1%.
                        </p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/402">
                        Read More
                      </a>
                    </div>
                  </div>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="stats-gov-sa-real-gdp-growth-quarterly",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"] == {
        "rows": [
            {
                "observation_quarter": "2025-Q2",
                "gdp_series_code": "real_gdp_growth_rate_yoy",
                "gdp_series_name": "Real GDP Growth Rate (Year-on-Year)",
                "release_date": "2025-07-31",
                "value_percent": 3.9,
                "source_locator": "/en/news?q=gdp&delta=20&start=0",
                "source_url": "https://www.stats.gov.sa/en/news?q=gdp&delta=20&start=0",
                "source_release_url": "https://www.stats.gov.sa/en/w/news/401",
                "source_release_title": "GASTAT Real GDP grows by 3.9% in Q2 of 2025",
                "source_release_date_text": "31-07-2025",
                "source_summary_text": (
                    "The General Authority for Statistics (GASTAT) released flash "
                    "estimates for the Gross Domestic Product (GDP) for Q2 of 2025. "
                    "The real GDP grew by 3.9% compared to the same period in 2024. "
                    "Non-oil activities recorded a growth of 4.7%, oil activities "
                    "grew by 3.8%, while government activities increased by 0.6%."
                ),
            },
            {
                "observation_quarter": "2024-Q4",
                "gdp_series_code": "real_gdp_growth_rate_yoy",
                "gdp_series_name": "Real GDP Growth Rate (Year-on-Year)",
                "release_date": "2025-01-30",
                "value_percent": -0.8,
                "source_locator": "/en/news?q=gdp&delta=20&start=0",
                "source_url": "https://www.stats.gov.sa/en/news?q=gdp&delta=20&start=0",
                "source_release_url": "https://www.stats.gov.sa/en/w/news/402",
                "source_release_title": "GASTAT Real GDP contracts by 0.8% in Q4 of 2024",
                "source_release_date_text": "30-01-2025",
                "source_summary_text": (
                    "The General Authority for Statistics (GASTAT) released flash "
                    "estimates for the Gross Domestic Product (GDP) for Q4 of 2024. "
                    "The real GDP contracted by 0.8% compared to the same period in "
                    "2023, while non-oil activities grew by 4.1%."
                ),
            },
        ]
    }


def test_stats_gov_sa_real_gdp_release_cards_without_supported_rows_remain_limited(
) -> None:
    raw_payload = RawPayload(
        source="stats-gov-sa",
        dataset_id="/en/news?q=gdp&delta=20&start=0",
        content={
            "url": "https://www.stats.gov.sa/en/news?q=gdp&delta=20&start=0",
            "status_code": 200,
            "content_type": "text/html",
            "body": """
                <html><body>
                  <div class="card card-box media-card mb-0">
                    <div class="card-body">
                      <h3 class="card-title fw-700 max-lines-2">
                        GASTAT publishes a national-accounts methodology note
                      </h3>
                      <p class="card-date my-3">01-08-2025</p>
                      <div class="card-text max-lines-3 mt-2">
                        <p>The note reviewed GDP compilation methodology updates.</p>
                      </div>
                    </div>
                    <div class="card-footer-link m-4">
                      <a class="dl-btn dl-btn-default" href="https://www.stats.gov.sa/en/w/news/403">
                        Read More
                      </a>
                    </div>
                  </div>
                </body></html>
            """,
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="stats-gov-sa-real-gdp-growth-quarterly",
    )

    assert result.body_kind is MappingBodyKind.HTML
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
        STATS_GOV_SA_REAL_GDP_GROWTH_QUARTERLY_HTML_LIMITATION,
    )


def test_mof_budget_balance_quarterly_json_can_map_to_structured_rows() -> None:
    raw_payload = RawPayload(
        source="mof",
        dataset_id="/en/financialreport/2025/Pages/default.aspx",
        content={
            "url": "https://www.mof.gov.sa/en/financialreport/2025/Pages/default.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "reports_page_url": (
                    "https://www.mof.gov.sa/en/financialreport/2025/Pages/default.aspx"
                ),
                "reports": [
                    {
                        "report_url": (
                            "https://www.mof.gov.sa/en/financialreport/2025/Documents/"
                            "Q1E%202025-%20Final.pdf"
                        ),
                        "report_text": (
                            "Results of Surplus/(Deficit) and financing sources in "
                            "Q1 of FY 2025 Item Q1 2025 Total Surplus/(Deficit) "
                            "(58,701) Financing Sources Government Reserves 0"
                        ),
                    },
                    {
                        "report_url": (
                            "https://www.mof.gov.sa/en/financialreport/2025/Documents/"
                            "Q2E%202025-%20Final.pdf"
                        ),
                        "report_text": (
                            "Results of Surplus/(Deficit) and financing sources in "
                            "H1 of FY 2025 Item Q1 2025 Q2 2025 Total "
                            "Surplus/(Deficit) (58,701) (34,534) Financing Sources "
                            "Government Reserves 0 0"
                        ),
                    },
                ],
            },
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="mof-budget-balance-quarterly",
    )

    assert result.body_kind is MappingBodyKind.JSON
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.can_derive_records is True
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"] == {
        "rows": [
            {
                "observation_quarter": "2025-Q1",
                "fiscal_series_code": "headline_budget_balance",
                "fiscal_series_name": "Headline Budget Balance",
                "value_sar_bn": -58.701,
                "source_locator": "/en/financialreport/2025/Pages/default.aspx",
                "source_url": "https://www.mof.gov.sa/en/financialreport/2025/Pages/default.aspx",
                "source_report_url": (
                    "https://www.mof.gov.sa/en/financialreport/2025/Documents/"
                    "Q1E%202025-%20Final.pdf"
                ),
                "source_release_title": "Quarterly Budget Performance Q1 of FY 2025",
            },
            {
                "observation_quarter": "2025-Q2",
                "fiscal_series_code": "headline_budget_balance",
                "fiscal_series_name": "Headline Budget Balance",
                "value_sar_bn": -34.534,
                "source_locator": "/en/financialreport/2025/Pages/default.aspx",
                "source_url": "https://www.mof.gov.sa/en/financialreport/2025/Pages/default.aspx",
                "source_report_url": (
                    "https://www.mof.gov.sa/en/financialreport/2025/Documents/"
                    "Q2E%202025-%20Final.pdf"
                ),
                "source_release_title": "Quarterly Budget Performance Q2 of FY 2025",
            },
        ]
    }


def test_mof_budget_balance_quarterly_json_without_supported_report_bundle_remains_limited(
) -> None:
    raw_payload = RawPayload(
        source="mof",
        dataset_id="/en/financialreport/2025/Pages/default.aspx",
        content={
            "url": "https://www.mof.gov.sa/en/financialreport/2025/Pages/default.aspx",
            "status_code": 200,
            "content_type": "application/json",
            "body": {
                "reports_page_url": (
                    "https://www.mof.gov.sa/en/financialreport/2025/Pages/default.aspx"
                ),
                "reports": [
                    {
                        "report_url": (
                            "https://www.mof.gov.sa/en/financialreport/2025/Documents/"
                            "Q1E%202025-%20Final.pdf"
                        ),
                        "report_text": "Unsupported fiscal summary text without a balance table.",
                    }
                ],
            },
        },
    )

    result = get_field_mapping(
        raw_payload,
        canonical_dataset_id="mof-budget-balance-quarterly",
    )

    assert result.body_kind is MappingBodyKind.JSON
    assert result.can_derive_records is False
    assert result.record_extraction_shape is RecordExtractionShape.NONE
    assert result.limitations == (
        "json_body_requires_supported_object_list_shape_for_record_normalization",
        MOF_BUDGET_BALANCE_QUARTERLY_JSON_LIMITATION,
    )


def test_field_mapping_dispatches_by_source(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_payload = RawPayload(
        source="source-2",
        dataset_id="dataset-1",
        content={
            "url": "https://example.com/dataset-1",
            "status_code": 200,
            "content_type": "application/json",
            "body": {"rows": []},
        },
    )
    sentinel_result = FieldMappingResult(
        source="source-2",
        dataset_locator="dataset-1",
        response_metadata=RawResponseMetadata(
            url="https://example.com/dataset-1",
            status_code=200,
            content_type="application/json",
        ),
        body_kind=MappingBodyKind.JSON,
        raw_body={"rows": []},
        canonical_fields={
            "dataset_locator": "dataset-1",
            "response_url": "https://example.com/dataset-1",
            "response_status_code": 200,
            "response_content_type": "application/json",
            "structured_body": {"rows": []},
        },
        record_extraction_shape=RecordExtractionShape.ROWS_OBJECT_LIST,
        can_derive_records=True,
        limitations=(),
    )
    seen_sources: list[str] = []

    def _source_two_mapper(
        payload: RawPayload,
        canonical_dataset_id: str | None = None,
    ) -> FieldMappingResult:
        assert canonical_dataset_id is None
        seen_sources.append(payload.source)
        return sentinel_result

    monkeypatch.setitem(
        field_mapping_module._FIELD_MAPPERS,
        "source-2",
        _source_two_mapper,
    )

    result = get_field_mapping(raw_payload)

    assert result is sentinel_result
    assert seen_sources == ["source-2"]


def test_field_mapping_dispatches_structured_extractors_by_registry_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="dataset-1",
        content={
            "url": "https://example.com/dataset-1",
            "status_code": 200,
            "content_type": "text/html",
            "body": "<html>dataset-1</html>",
        },
    )
    seen_calls: list[tuple[str, str, str]] = []

    def _structured_extractor(raw_body: object, source_locator: str, source_url: str):
        assert isinstance(raw_body, str)
        seen_calls.append((raw_body, source_locator, source_url))
        return [{"record_id": 1}]

    monkeypatch.setitem(
        field_mapping_module._STRUCTURED_EXTRACTOR_REGISTRY,
        ("sama", "dataset-structured", MappingBodyKind.HTML),
        field_mapping_module._StructuredExtractorRegistration(
            extractor=_structured_extractor,
            accepted_body_types=(str,),
            limitations=(
                "text_or_html_body_requires_source_specific_extraction_before_record_normalization",
                "dataset_specific_html_requires_supported_structure",
            ),
        ),
    )

    result = get_field_mapping(raw_payload, canonical_dataset_id="dataset-structured")

    assert seen_calls == [
        ("<html>dataset-1</html>", "dataset-1", "https://example.com/dataset-1")
    ]
    assert result.can_derive_records is True
    assert result.record_extraction_shape is RecordExtractionShape.ROWS_OBJECT_LIST
    assert result.limitations == ()
    assert result.canonical_fields["structured_body"] == {"rows": [{"record_id": 1}]}


def test_field_mapping_fails_explicitly_for_unsupported_source() -> None:
    raw_payload = RawPayload(
        source="other-source",
        dataset_id="dataset-1",
        content={
            "url": "https://example.com/dataset-1",
            "status_code": 200,
            "content_type": "application/json",
            "body": {},
        },
    )

    with pytest.raises(
        UnknownNormalizationSourceError,
        match="No field mapping registered for source 'other-source'",
    ):
        get_field_mapping(raw_payload)


def test_field_mapping_rejects_incomplete_raw_payload_content() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="report.aspx?cid=55",
        content={
            "url": "https://www.sama.gov.sa/en-US/Publications/EconomicReports/Pages/report.aspx?cid=55",
            "status_code": 200,
            "content_type": "application/json",
        },
    )

    with pytest.raises(ValueError, match="missing required keys: body"):
        get_field_mapping(raw_payload)


def test_field_mapping_rejects_invalid_content_type_body_combinations() -> None:
    raw_payload = RawPayload(
        source="sama",
        dataset_id="report.aspx?cid=55",
        content={
            "url": "https://www.sama.gov.sa/en-US/Publications/EconomicReports/Pages/report.aspx?cid=55",
            "status_code": 200,
            "content_type": "application/json",
            "body": "<html>not json</html>",
        },
    )

    with pytest.raises(ValueError, match="json content_type requires a dict or list body"):
        get_field_mapping(raw_payload)
