"""The processor's one network path: the CRM's own address, nothing else.

The loader's transport insists on 127.0.0.1. The dev application is published on the host's private address, so the
worker may also use a private (RFC 1918) IPv4 literal. A name, a public address, a redirect, any other scheme or
any path outside the API is still refused; the service unit further restricts the process to that one address.
"""

import ipaddress

from crm_load.errors import TransportError
from crm_load.transport import LoopbackHttpTransport


class AppTransport(LoopbackHttpTransport):
    def __init__(self, host, port, api_key, timeout=60):
        try:
            address = ipaddress.IPv4Address(host)
        except ValueError:
            raise TransportError("host_refused") from None
        if not (address.is_loopback or address.is_private) or address.is_unspecified or address.is_multicast or address.is_link_local:
            raise TransportError("host_refused")
        super().__init__("127.0.0.1", port, api_key, timeout)
        self.host = str(address)
