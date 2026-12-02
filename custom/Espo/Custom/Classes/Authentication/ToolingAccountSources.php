<?php

namespace Espo\Custom\Classes\Authentication;

use Espo\Core\Api\Request;
use Espo\Core\Api\Util;
use Espo\Core\Authentication\AuthenticationData;
use Espo\Core\Authentication\Hook\OnLogin;
use Espo\Core\Authentication\Result;
use Espo\Core\Authentication\Util\IpAddressUtil;
use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Utils\Config;
use Espo\Core\Utils\Metadata;

/**
 * CRM-ACC-001B (item 9): the named non-human tooling accounts (metadata app.toolingAccounts) sign in from
 * the host only: the loopback address, and the addresses of the configuration setting toolingAccountSources
 * (the host's own address as the application sees it; empty unless the operator sets it). Any other source is
 * refused, whatever the credential, on every request. It runs on the platform's own login hook, for
 * every route (web, API key, API password), and has no exemption.
 */
class ToolingAccountSources implements OnLogin
{
    public const LOOPBACK = ['127.0.0.0/8', '::1'];

    public function __construct(
        private Metadata $metadata,
        private Config $config,
        private Util $util,
        private IpAddressUtil $ipAddressUtil,
    ) {}

    public function process(Result $result, AuthenticationData $data, Request $request): void
    {
        // The stored name of the account that signed in, not the text typed: the database compares names without
        // regard to case, so "ER-Tooling" signs in as er-tooling and must be treated as it.
        $user = $result->getUser();
        $name = $user ? $user->getUserName() : $data->getUsername();

        if (!is_string($name) || !$this->isToolingAccount($name)) {
            return;
        }

        $ipAddress = $this->util->obtainIpFromRequest($request);

        $sources = $this->config->get('toolingAccountSources') ?? [];

        if (!is_array($sources)) {
            $sources = [];
        }

        if ($ipAddress && $this->ipAddressUtil->isInWhitelist($ipAddress, [...self::LOOPBACK, ...$sources])) {
            return;
        }

        throw new Forbidden("The tooling account $name does not sign in from " . ($ipAddress ?: '?') . '.');
    }

    private function isToolingAccount(string $name): bool
    {
        $accounts = $this->metadata->get(['app', 'toolingAccounts']);

        return is_array($accounts) && in_array(strtolower($name), array_map('strtolower', array_keys($accounts)), true);
    }
}
