# Firm groups (CRM-FG-001)

A **firm group** ties together firms that belong to the same business (for example a network of practices). The group's identifier, **GroupID**, is `FirmGroup.id`: a permanent, unique, platform-assigned value that is never reused and never changed. Together with FirmID (`Account.id`) it is the integration spine of Estate Research's systems.

## Rules

| Rule | How it is kept |
|---|---|
| A firm is in **one group or none** | `Account.firmGroupId` (one stored value; empty = independent) |
| Membership is **separate from parent and branch** | `firmGroupId` is its own field. A group move never touches `parentId`; a branch does not take its head office's group. The browser journey and the live suite compare every firm's parent, successor and status before and after |
| Both user types **manage groups and membership** | `ER User` has `FirmGroup` create/read/edit; administrators bypass role ACL. `ER Import` and `ER Reader` read groups only, so **nothing can be grouped from legacy data**: the importer cannot choose a group, at creation or afterwards |
| A group is **chosen when a firm is created** | the Group field is editable on the create form and read-only afterwards |
| Membership changes are **controlled and audited** | see below |
| A contact's **GroupID derives from its primary firm** | `Contact.groupId` / `groupName` are `notStorable`, read-only and filled by a read loader (`Classes/FirmGroup/Loaders/ContactGroup.php`) on every read and list. No column exists; the live suite checks the table has none |
| **No hard deletion, no merging** | `DELETE`, mass delete, mass update and the merge action are refused for groups; groups are retired or superseded |
| **No automatic population** | a fresh deploy has 0 groups and 0 memberships; no script or migration assigns a group |

## The one way to change an existing firm's group

`POST Account/action/moveToGroup` with `{"id": <firm>, "expectedGroupId": <group or null>, "groupId": <group or null>}` (`Controllers/Account.php`, `Classes/FirmGroup/MembershipMover.php`):

1. runs in one transaction and locks the firm row, then the target group row (`SELECT ... FOR UPDATE`);
2. refuses (**409**, nothing changed) if the firm is no longer in `expectedGroupId`, so of several simultaneous moves exactly one wins and the others learn the firm moved;
3. refuses (**400**) a target group that is retired or superseded, or does not exist;
4. needs edit access to the firm **and** to groups (403 otherwise);
5. saves the firm with a server-only option; the identity guard then writes one `IdentityAudit` record (relationship `firmGroup`, previous and new group) and **refuses the change if it cannot store that record**.

Every other route is refused and changes nothing: editing a firm's group, mass update, link and unlink from either side (record and mass forms), editing a group's `members`. `Hooks/Account/FirmGroupBeforeSave.php` refuses any change to `firmGroupId` that does not carry the server-only option; the relation hooks of `FirmGroup` are a backstop for code that relates through the ORM. Creating a firm with a group is audited the same way (previous value empty).

## Retirement and supersession

A group has `identityStatus` (`active`, `retired`, `superseded`) and `successor`, as firms and contacts do.

- A group that has members cannot be retired or superseded: move its firms out first. The check locks the group row before counting, as a move does before adding, so a move and a retirement cannot interleave (the live suite races them).
- A superseded group names an active-or-superseded successor; no cycles, not itself; a retired group is not a successor.
- A retired or superseded group takes no new members. Its identifier keeps resolving (`GET FirmGroup/<id>`), and its history stays.
- A group is never deleted, so a GroupID once issued always resolves.

## Screens

- **Firm → Group Members panel** (first tab): the firm's group (linked), the other firms in it (name, postcode, tier, phone; ten at a time), "Not part of a group" and "No other firms in this group" empty states; for a user who may edit the firm and manage groups: **Add to group**, **Change group**, **Remove from group** (each confirms). A move made from a stale screen is refused and the screen reloads.
- **Group page**: status, successor, and the member firms. The list offers no create, unlink or remove. **Add firms** (CRM-UX-001, `docs/CONTACT-FIRM-WORKFLOW.md`) adds several firms at once, each by its own guarded move with its own audit record.
- **Group list**: the picker offers the **Active groups** filter only.
- **Contact**: read-only Group and GroupID beside the firm.

## Roles (`config/access/roles.json`)

| Role | FirmGroup |
|---|---|
| `ER User` | create yes, read all, edit all, **delete no** |
| `ER Import` | read all; create, edit, delete no |
| `ER Reader` | read all; create, edit, delete no |

## Backup, restore, upgrade and rollback

- `scripts/backup.sh` dumps the whole database: the `firm_group` table and `account.firm_group_id` are in every backup made from this version on (checked in the dev backup taken at deploy). Identifiers and memberships are database rows, so a restore returns them as they were.
- Upgrading from a version without groups adds an empty table and an empty column: no existing identifier, relationship or row is rewritten.
- **Rollback to a version without FirmGroup keeps the group table and the column**: they are not dropped, so the identity data (GroupIDs and memberships) is preserved and returns on roll-forward. The older version simply does not read them. Do not drop the table to "clean up".

## Tests

| Where | What |
|---|---|
| `tests/unit/` | scope, role, hook, metadata and client-asset policy; role fixtures |
| `tests/acceptance/test_firmgroup.py` (live, dev) | F1-F8: permanence, lifecycle, every refused route for both user types, audit, stale and simultaneous moves (eight workers, barrier-started, six rounds), a move racing a retirement, contact GroupID, parent graph unchanged, ER Import/Reader denial |
| browser journey J10 | the screens above, for both user types |

## Not done or not proven here

- The live suite makes groups and firms it cannot delete (that is the product rule): `fg-test-*` groups and firms accumulate on dev.
- Audit-unwritable for a group move (as proven for exports) was not run: the identity guard's audit-or-fail is the existing, separately proven mechanism, and the move reuses it unchanged.
- A restore of a backup was not exercised for memberships; the backup contents were checked, not a restore.
- Release assurance on a seeded stack, the independent privilege review, and production assurance remain open.
