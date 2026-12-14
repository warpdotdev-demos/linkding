"""Fetch bookmark resources with an address policy for direct connections.

Requests still honors its usual proxy settings. With a proxy, the connection
goes to the proxy, not the final host. The proxy must block internal destinations.
"""

import ipaddress
import logging
import socket
import sys
from dataclasses import dataclass
from functools import cache
from threading import Lock

import requests
from django.conf import settings
from requests import RequestException as RequestException
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import (
    ConnectTimeoutError,
    NameResolutionError,
    NewConnectionError,
)

logger = logging.getLogger(__name__)
_allowlist_lock = Lock()


class BlockedRequest(Exception):
    """The destination did not pass the outbound address policy."""


@dataclass(frozen=True)
class _Allowlist:
    disabled: bool
    hosts: frozenset[str]
    domains: frozenset[str]
    networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]

    def allows_host(self, host: str) -> bool:
        host = host.rstrip(".").lower()
        return host in self.hosts or any(
            host == domain or host.endswith("." + domain) for domain in self.domains
        )

    def allows_address(self, raw_address: str) -> bool:
        address = ipaddress.ip_address(raw_address)
        if isinstance(address, ipaddress.IPv6Address):
            address = address.ipv4_mapped or address
        return any(address in network for network in self.networks) or (
            address.is_global
            and not address.is_multicast
            and not address.is_reserved
            and not (
                isinstance(address, ipaddress.IPv6Address) and address.is_site_local
            )
        )


@cache
def _parse_allowlist(value: str) -> _Allowlist:
    entries = dict.fromkeys(
        entry.strip() for entry in value.split(",") if entry.strip()
    )
    hosts = set()
    domains = set()
    networks = []
    for entry in entries:
        if entry == "*":
            continue
        normalized = entry.lower().rstrip(".")
        if normalized.startswith("[") and normalized.endswith("]"):
            normalized = normalized[1:-1]
        try:
            network = ipaddress.ip_network(normalized)
        except ValueError:
            if any(char in entry for char in "/:[]*") or not normalized.lstrip("."):
                logger.warning(
                    "Ignoring invalid host, address, or CIDR in LD_ALLOWED_INTERNAL_HOSTS"
                )
            elif normalized.startswith("."):
                domains.add(normalized[1:])
            else:
                hosts.add(normalized)
        else:
            if isinstance(network, ipaddress.IPv6Network) and (
                mapped := network.network_address.ipv4_mapped
            ):
                network = ipaddress.ip_network((mapped, network.prefixlen - 96))
            networks.append(network)
    return _Allowlist(
        "*" in entries, frozenset(hosts), frozenset(domains), tuple(networks)
    )


def _get_allowlist() -> _Allowlist:
    with _allowlist_lock:
        return _parse_allowlist(settings.LD_ALLOWED_INTERNAL_HOSTS)


class _GuardedConnection:
    def _new_conn(self) -> socket.socket:
        allowlist = _get_allowlist()
        if allowlist.allows_host(self.host):
            return super()._new_conn()

        try:
            addresses = socket.getaddrinfo(
                self._dns_host.strip("[]"), self.port, type=socket.SOCK_STREAM
            )
        except socket.gaierror as error:
            raise NameResolutionError(self.host, self, error) from error

        if not addresses or any(
            not allowlist.allows_address(sockaddr[0])
            for _, _, _, _, sockaddr in addresses
        ):
            logger.warning(
                "Blocked outbound request to %r: non-public destination", self.host
            )
            raise BlockedRequest(f"Outbound request to {self.host!r} blocked")

        # Connect to a checked socket address without resolving the hostname again.
        # The HTTP connection still owns the hostname for Host and TLS verification.
        last_error = None
        for family, socktype, protocol, _, sockaddr in addresses:
            sock = None
            try:
                sock = socket.socket(family, socktype, protocol)
                for option in self.socket_options or ():
                    sock.setsockopt(*option)
                sock.settimeout(self.timeout)
                if self.source_address:
                    sock.bind(self.source_address)
                sock.connect(sockaddr)
                sys.audit("http.client.connect", self, self.host, self.port)
                return sock
            except BaseException as error:
                if sock is not None:
                    sock.close()
                if not isinstance(error, OSError):
                    raise
                last_error = error

        if isinstance(last_error, TimeoutError):
            raise ConnectTimeoutError(
                self,
                f"Connection to {self.host} timed out (connect timeout={self.timeout})",
            ) from last_error
        raise NewConnectionError(
            self, f"Failed to establish a connection: {last_error}"
        ) from last_error


class _GuardedHTTPConnection(_GuardedConnection, HTTPConnection):
    pass


class _GuardedHTTPSConnection(_GuardedConnection, HTTPSConnection):
    pass


class _GuardedHTTPPool(HTTPConnectionPool):
    ConnectionCls = _GuardedHTTPConnection


class _GuardedHTTPSPool(HTTPSConnectionPool):
    ConnectionCls = _GuardedHTTPSConnection


class _GuardedAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {
            "http": _GuardedHTTPPool,
            "https": _GuardedHTTPSPool,
        }

    def get_connection_with_tls_context(self, request, verify, proxies=None, cert=None):
        # Resolve and check each direct hop, even on a same-host redirect.
        self.poolmanager.clear()
        return super().get_connection_with_tls_context(request, verify, proxies, cert)


def _request(method: str, url: str, **kwargs) -> requests.Response:
    with requests.Session() as session:
        if not _get_allowlist().disabled:
            adapter = _GuardedAdapter()
            session.mount("http://", adapter)
            session.mount("https://", adapter)
        return session.request(method, url, **kwargs)


def get(url: str, **kwargs) -> requests.Response:
    return _request("GET", url, **kwargs)


def head(url: str, *, allow_redirects: bool = False, **kwargs) -> requests.Response:
    return _request("HEAD", url, allow_redirects=allow_redirects, **kwargs)
