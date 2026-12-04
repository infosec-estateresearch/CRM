# Contact and firm workflow (CRM-UX-001)

How staff create a contact at a firm, find the right firm among similar names, make a missing firm without losing what they typed, and see firms, branches and groups. Everything here uses the platform's own screens and dialogs; no identifier is ever typed (FirmID and GroupID are assigned by the platform).

## New Contact

1. **New Contact**, fill in the name, then click in **Accounts** and type part of the firm's name. Each suggestion shows the firm's name and, under it, its **postcode**, whether it is a **branch of** another firm, and its **group**: `ZZ9 9ZZ · Not a branch · Group: Smith Network`, `AB1 2CD · Branch of Smith Head Office · No group`. Two firms with the same name are told apart by those three facts. (The Select button opens the full list, which has the same columns.)
2. **Firm not found:** press **+** beside the field. A window opens **over** the contact form (the contact is not touched, nothing is saved yet) with the typed text as the firm's name. Enter the postcode and address, optionally a head office, tier and **group**:
   - choose an **existing active group** from the Group box;
   - press **+** beside Group to **create a new group** in a second window (name, description); it comes back selected;
   - or leave Group empty: the firm is **independent**.
3. Save the window. You are back on the contact form with the new firm selected (and primary, if it is the first). Save the contact: it is stored against that firm's FirmID, and its Group and GroupID show the firm's group.
4. If the new firm would duplicate another (same name and postcode) the platform shows its **"might already exist"** dialog first; Cancel creates nothing.

A contact can also be created **from a firm's page** (Account tab, Contacts panel, Create): it belongs to that firm.

## Changing a contact's primary firm

Replacing the **primary** firm is always confirmed, naming both firms: by **Set Primary**, or by **removing the primary firm** while others remain (the next firm becomes primary, and the dialog says which). Cancel changes nothing.

## Firm screen

Two tabs: **Overview** (details, Group Members, stream) and **Account** (Branches, Contacts, Enquiries, Documents). The unused Support tab and Cases panel are gone.

- **Branches** lists the firm's branches. **Create** makes a branch with this firm as its head office (the window shows it). There is no Select, Unlink or Remove on the panel (decision D1); attaching an existing firm to a head office is done by editing that firm's **Head Office** field, which is audited as before.
- **Group Members** is unchanged (Add to group, Change group, Remove from group).

## Group page: Add firms

**Members → Add firms** opens the firm list; tick any number of firms and Select. One confirmation names the firms that are in **another group** (and which) and will be moved. Each firm is then moved by its **own guarded request** (the same move as the firm's own panel, stating the group the firm is in *now*), so each leaves its own audit record, and a firm moved by someone else meanwhile is refused (409) without stopping the others. A result dialog lists every firm: added, moved here, already in this group, or not moved and why.

## Lists

- **Firms:** a **Group** column and a **Group** filter (Add Field → Group → type the group).
- **Contacts:** Firm and **Group** columns (the group is the primary firm's group, never stored). The Group column cannot be sorted and there is no contact filter by group: use the firm list's group filter, then open the contacts.

## Known limits (recorded)

- A group created in the firm window stays if the firm window is then cancelled: groups cannot be deleted. It is an empty active group, found in the group list.
- The contact's firm search and Select window offer **active firms only**. The server itself does not refuse a direct request that links a contact to a retired or superseded firm (found on crm-dev while building this; unchanged here, for the Product Owner to decide).
- A head office can still be set so that two firms are each other's head office (the platform's parent link has no cycle check; only successor chains are checked). This is how the base worked before this change.
- Salesforce data is not loaded by any of this.

## Tests

`tests/unit/test_ux.py` (configuration and the two views' rules, each shown to bite); `tests/acceptance/test_ux_live.py` (the server side: N adds leave N audit records, a stale firm is refused, a branch is created with its head office, the contact is stored against the FirmID, the two-tab layout); browser journey **J11** (`tests/browser/expectations.json`): search tells similar firms apart, new firm with a new group, an existing group and no group, the duplicate dialog, a contact from a firm's page, primary replacement confirmed (cancel and confirm), a branch created from the panel with no Select/Unlink/Remove offered, two tabs, add three firms to a group (one from another group), list column and filter. J4 `branches-panel` is now a positive check.
