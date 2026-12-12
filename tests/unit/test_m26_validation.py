import asyncio

import pytest

from providers.research.mail_validation import (
    DNSMailRouting,
    DnsOutcome,
    mailbox_status,
)
from sdk.core.enums import DeliverabilityStatus


@pytest.mark.parametrize(
    ("records", "expected"),
    [
        (("0 .",), "null_mx"),
        (("10 mx.example.org.",), "mx"),
        (("0 .", "10 mx.example.org."), "inconclusive"),
    ],
)
def test_dns_never_maps_domain_to_mailbox(
    records: tuple[str, ...], expected: str
) -> None:
    async def resolver(domain: str, kind: str) -> tuple[DnsOutcome, tuple[str, ...]]:
        assert domain == "example.org" and kind == "MX"
        return DnsOutcome.ANSWER, records

    assert (
        asyncio.run(DNSMailRouting(lookup=resolver).assess("example.org")) == expected
    )


@pytest.mark.parametrize(
    ("provider", "expected"),
    [
        ("valid", DeliverabilityStatus.VALID),
        ("unknown", DeliverabilityStatus.UNKNOWN),
        ("catch-all", DeliverabilityStatus.ACCEPT_ALL),
        ("do_not_mail", DeliverabilityStatus.INVALID),
    ],
)
def test_fixture_provider_mapping(
    provider: str, expected: DeliverabilityStatus
) -> None:
    payload = {
        "email_batch": [
            {"address": "jobs@example.org", "status": provider, "sub_status": ""}
        ]
    }
    assert mailbox_status(payload, "jobs@example.org") == expected
    assert (
        mailbox_status(payload, "careers@example.org")
        == DeliverabilityStatus.PROVIDER_UNAVAILABLE
    )
