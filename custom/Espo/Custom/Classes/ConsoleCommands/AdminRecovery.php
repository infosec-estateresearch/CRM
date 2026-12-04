<?php

namespace Espo\Custom\Classes\ConsoleCommands;

use Espo\Core\Console\Command;
use Espo\Core\Console\Command\Params;
use Espo\Core\Console\IO;
use Espo\Core\ORM\EntityManager;
use Espo\Core\Utils\PasswordHash;
use Espo\Entities\User;
use Espo\Entities\UserData;
use Espo\Repositories\UserData as UserDataRepository;
use Espo\Tools\UserSecurity\Password\Checker;

/**
 * CRM-ACC-001C (item 8): the recovery of an account that cannot sign in (a lost password, a lost authenticator or
 * both), including the last administrator. It exists only as a command run inside the application container, so it
 * needs control of the server, and no network route reaches it.
 *
 *     php bin/command admin-recovery <userName>      the new temporary password is read from standard input
 *
 * The password must meet the same strength rules as any other (length 14 and the strength settings). The command
 * sets it, removes the account's second-factor enrolment and reactivates nothing else: the account can then sign in
 * with the temporary password only far enough to enrol an authenticator and choose its own password
 * (Classes/Authentication/AccountGate.php). The password write is recorded by the same hook as every other
 * (Hooks/User/PasswordEvents.php: kind passwordConsole, ending the earlier sessions), and so is the removal of the
 * second factor. Nothing is printed that is secret. scripts/admin_recovery.sh is the operator's way to run it.
 */
class AdminRecovery implements Command
{
    public function __construct(
        private EntityManager $entityManager,
        private PasswordHash $passwordHash,
        private Checker $checker,
    ) {}

    public function run(Params $params, IO $io): void
    {
        $userName = $params->getArgument(0);

        if (!$userName) {
            $io->writeLine('The account name must be given as the first argument.');
            $io->setExitStatus(1);

            return;
        }

        $user = $this->entityManager->getRDBRepositoryByClass(User::class)->where(['userName' => $userName])->findOne();

        if (!$user) {
            $io->writeLine("Account '$userName' was not found.");
            $io->setExitStatus(1);

            return;
        }

        if ($user->isApi() || $user->isSystem() || $user->isPortal()) {
            $io->writeLine("Account '$userName' is not a person's account; it has no password to recover.");
            $io->setExitStatus(1);

            return;
        }

        $password = $io->readSecretLine();

        if (!$password || !$this->checker->checkStrength($password)) {
            $io->writeLine('The password is empty or does not meet the password strength rules. Nothing was changed.');
            $io->setExitStatus(1);

            return;
        }

        $this->removeSecondFactor($user);

        $user->set(User::FIELD_PASSWORD, $this->passwordHash->hash($password));
        $this->entityManager->saveEntity($user);

        $io->writeLine(
            "Account '$userName': password set and second factor removed. It must enrol an authenticator " .
            'and choose its own password at its next sign-in.'
        );

        if (!$user->isActive()) {
            $io->writeLine('The account is not active; it cannot sign in until an administrator activates it.');
        }
    }

    private function removeSecondFactor(User $user): void
    {
        /** @var UserDataRepository $repository */
        $repository = $this->entityManager->getRepository(UserData::ENTITY_TYPE);

        $data = $repository->getByUserId($user->getId());

        if (!$data) {
            return;
        }

        $data->set('auth2FA', false);
        $data->set('auth2FAMethod', null);
        $data->set('auth2FATotpSecret', null);

        $this->entityManager->saveEntity($data);
    }
}
