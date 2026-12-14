import io
import os
import socket
import ssl
from types import SimpleNamespace
from unittest import TestCase, mock

import pytest

from bookmarks.services import http_client

OK = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"


def resolved(*addresses, port=80):
    return [
        (
            socket.AF_INET6 if ":" in address else socket.AF_INET,
            socket.SOCK_STREAM,
            socket.IPPROTO_TCP,
            "",
            (address, port, 0, 0) if ":" in address else (address, port),
        )
        for address in addresses
    ]


@pytest.fixture
def transport(monkeypatch, settings, tmp_path):
    settings.LD_ALLOWED_INTERNAL_HOSTS = ""
    for key in os.environ.copy():
        if key.lower() in {"http_proxy", "https_proxy", "all_proxy", "no_proxy"}:
            monkeypatch.delenv(key)
    monkeypatch.setenv("NETRC", str(tmp_path / "netrc"))

    responses = []
    dns = mock.Mock()
    dial = mock.Mock()
    write = mock.Mock()

    def open_socket(*args):
        sock = mock.Mock()
        sock.connect.side_effect = dial
        sock.sendall.side_effect = write
        sock.makefile.side_effect = lambda *args, **kwargs: io.BytesIO(
            responses.pop(0) if responses else OK
        )
        return sock

    monkeypatch.setattr(socket, "getaddrinfo", dns)
    monkeypatch.setattr(socket, "socket", open_socket)
    return SimpleNamespace(dns=dns, dial=dial, write=write, responses=responses)


@pytest.mark.parametrize(
    "address",
    [
        "0.0.0.0",
        "10.0.0.7",
        "100.64.0.1",
        "127.0.0.1",
        "169.254.0.1",
        "224.0.0.1",
        "240.0.0.1",
        "::1",
        "::ffff:127.0.0.1",
        "fd00::1",
        "fe80::1",
        "fec0::1",
        "ff02::1",
    ],
)
def test_blocks_non_public_addresses_before_opening_connection(transport, address):
    transport.dns.return_value = resolved(address)

    with pytest.raises(http_client.BlockedRequest):
        http_client.get("http://destination.test/")

    transport.dial.assert_not_called()


def test_checks_every_resolved_address_and_logs_only_the_host(transport):
    transport.dns.return_value = resolved("8.8.8.8", "fd00::1")

    with (
        TestCase().assertLogs(http_client.__name__, "WARNING") as logs,
        pytest.raises(http_client.BlockedRequest),
    ):
        http_client.get("http://user:password@destination.test/path?token=private")

    transport.dial.assert_not_called()
    messages = [record.getMessage() for record in logs.records]
    assert len(messages) == 1
    assert "destination.test" in messages[0]
    assert all(
        value not in messages[0] for value in ("user", "password", "/path", "token")
    )


def test_direct_connection_uses_only_validated_addresses_and_keeps_host(transport):
    first = ("2606:4700::1111", 80, 0, 0)
    second = ("8.8.8.8", 80)
    transport.dns.return_value = resolved(first[0], second[0])
    transport.dial.side_effect = [OSError("IPv6 unavailable"), None]

    with http_client.get("http://destination.test/", stream=True) as response:
        assert b"".join(response.iter_content()) == b"ok"

    transport.dns.assert_called_once_with(
        "destination.test", 80, type=socket.SOCK_STREAM
    )
    assert transport.dial.call_args_list == [mock.call(first), mock.call(second)]
    assert b"Host: destination.test\r\n" in transport.write.call_args.args[0]


def test_tls_verifies_original_hostname_after_dialing_checked_ip(transport):
    transport.dns.return_value = resolved("8.8.8.8", port=443)

    with mock.patch(
        "urllib3.connection._ssl_wrap_socket_and_match_hostname",
        side_effect=lambda sock, **kwargs: SimpleNamespace(
            socket=sock, is_verified=True
        ),
    ) as wrap:
        assert http_client.get("https://destination.test/").status_code == 200

    transport.dial.assert_called_once_with(("8.8.8.8", 443))
    assert wrap.call_args.kwargs["server_hostname"] == "destination.test"
    assert wrap.call_args.kwargs["cert_reqs"] in ("CERT_REQUIRED", ssl.CERT_REQUIRED)


def test_checks_redirect_to_another_host_even_if_first_host_is_allowlisted(
    transport, settings
):
    settings.LD_ALLOWED_INTERNAL_HOSTS = "start.test"
    transport.responses.append(
        b"HTTP/1.1 302 Found\r\nLocation: http://other.test/page\r\nContent-Length: 0\r\n\r\n"
    )
    transport.dns.side_effect = [resolved("10.0.0.1"), resolved("10.0.0.2")]

    with pytest.raises(http_client.BlockedRequest):
        http_client.head("http://start.test/", allow_redirects=True)

    assert [call.args[0] for call in transport.dns.call_args_list] == [
        "start.test",
        "other.test",
    ]
    transport.dial.assert_called_once_with(("10.0.0.1", 80))


def test_checks_same_host_on_next_redirect_hop(transport):
    transport.responses.append(
        b"HTTP/1.1 302 Found\r\nLocation: /next\r\nContent-Length: 0\r\n\r\n"
    )
    transport.dns.side_effect = [resolved("8.8.8.8"), resolved("10.0.0.1")]

    with pytest.raises(http_client.BlockedRequest):
        http_client.get("http://destination.test/")

    assert transport.dns.call_count == 2
    transport.dial.assert_called_once_with(("8.8.8.8", 80))


@pytest.mark.parametrize(
    ("entry", "hostname", "allowed"),
    [
        ("NaS.HOME.arpa.", "NAS.home.ARPA.", True),
        ("nas.home.arpa", "sub.nas.home.arpa", False),
        (".home.arpa", "home.arpa", True),
        (".home.arpa", "nas.home.arpa", True),
        (".home.arpa", "nothome.arpa", False),
    ],
)
def test_hostname_exceptions(transport, settings, entry, hostname, allowed):
    settings.LD_ALLOWED_INTERNAL_HOSTS = entry
    transport.dns.return_value = resolved("10.0.0.1")

    if allowed:
        assert http_client.get(f"http://{hostname}/").status_code == 200
        transport.dial.assert_called_once_with(("10.0.0.1", 80))
    else:
        with pytest.raises(http_client.BlockedRequest):
            http_client.get(f"http://{hostname}/")
        transport.dial.assert_not_called()


@pytest.mark.parametrize(
    ("entry", "address"),
    [
        ("10.0.0.1", "10.0.0.1"),
        ("[fd00::1]", "fd00::1"),
        ("fd00::/64", "fd00::2"),
        ("10.0.0.0/24", "::ffff:10.0.0.1"),
    ],
)
def test_ip_and_cidr_exceptions_apply_to_resolved_address(
    transport, settings, entry, address
):
    settings.LD_ALLOWED_INTERNAL_HOSTS = f" , {entry} ,"
    transport.dns.return_value = resolved(address)

    assert http_client.get("http://destination.test/").status_code == 200
    transport.dial.assert_called_once_with(resolved(address)[0][-1])


def test_ip_exception_does_not_allow_other_addresses_for_same_host(transport, settings):
    settings.LD_ALLOWED_INTERNAL_HOSTS = "10.0.0.0/24"
    transport.dns.return_value = resolved("10.0.0.1", "10.0.1.1")

    with pytest.raises(http_client.BlockedRequest):
        http_client.get("http://destination.test/")

    transport.dial.assert_not_called()


def test_invalid_cidr_is_ignored_and_logged_once(transport, settings):
    settings.LD_ALLOWED_INTERNAL_HOSTS = "10.0.0.0/33"
    transport.dns.return_value = resolved("10.0.0.1")

    with TestCase().assertLogs(http_client.__name__, "WARNING") as logs:
        for _ in range(2):
            with pytest.raises(http_client.BlockedRequest):
                http_client.get("http://destination.test/")

    warnings = [
        record
        for record in logs.records
        if "LD_ALLOWED_INTERNAL_HOSTS" in record.getMessage()
    ]
    assert len(warnings) == 1


def test_wildcard_disables_address_checks(transport, settings):
    settings.LD_ALLOWED_INTERNAL_HOSTS = "*"
    transport.dns.return_value = resolved("10.0.0.1")

    assert http_client.get("http://destination.test/").status_code == 200
    transport.dial.assert_called_once_with(("10.0.0.1", 80))


def test_honors_environment_proxy_and_checks_direct_no_proxy_requests(
    transport, monkeypatch
):
    monkeypatch.setenv("http_proxy", "http://forward.test:8080")
    transport.dns.return_value = resolved("10.0.0.1", port=8080)

    assert http_client.get("http://destination.test/page").status_code == 200
    assert transport.dns.call_args.args[:2] == ("forward.test", 8080)
    assert b"GET http://destination.test/page " in transport.write.call_args.args[0]
    transport.dial.assert_called_once_with(("10.0.0.1", 8080))
    transport.dial.reset_mock()

    monkeypatch.setenv("no_proxy", "destination.test")
    transport.dns.return_value = resolved("10.0.0.2")

    with pytest.raises(http_client.BlockedRequest):
        http_client.get("http://destination.test/page")

    transport.dial.assert_not_called()
