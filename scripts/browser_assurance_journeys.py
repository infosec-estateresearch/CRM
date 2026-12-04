"""Journey steps J1 to J6 (CRM-BROWSER-001). Runs INSIDE the runner container only (never on
the host), driven by browser_assurance_runner.py. A step function takes a context `c` and
returns (observed, entity, record id, stored data it expects to read back by API).
`observed` is "performed", "not offered", "refused" (or "timeout"); the expectation is never
derived here: it comes from tests/browser/expectations.json.

Platform facts relied on (reference /srv/CRM/wo/CRM-BROWSER-001/reference/espocrm/client):
  res/templates/record/panel-actions.tpl (panel `.dropdown-toggle`, `data-action`);
  res/templates/fields/link-multiple/edit.tpl (input.main-element, data-action=clearLink);
  lib/original/espo-main.js: views/record/list (massActionList remove, merge, massUpdate),
  views/record/merge (button[data-action=merge]), relationship panel actions selectRelated,
  removeRelated, unlinkRelated, modal button[data-name=select]; the merge request goes to
  `Action`; access denied is shown by controller error403 after Espo.Exceptions.AccessDenied.
Selectors confirmed at runtime by operator gate 2 are noted in docs/BUILD.md."""

import re
import time
import urllib.error
import urllib.request

import account_setup
import browser_assurance_core as core
import crm_api
import totp

STEP_MS = 20000
LOGIN_MS = 60000
SECRET_TEXT = re.compile(r"\b[A-Z2-7]{16,}\b")  # an authenticator secret as the security dialog shows it
REFUSAL = "#notification.alert-danger, .field.has-error, .modal .alert-danger"
DENIED = "You don't have access to this area"


QUIET_S = 0.6  # S-1: no request in flight for this long means the screen has settled


class Tracker:
    """Requests in flight on one page, from the request, requestfinished and requestfailed events."""

    def __init__(self, page):
        self.pending = set()
        page.on("request", lambda r: self.pending.add(id(r)))
        page.on("requestfinished", lambda r: self.pending.discard(id(r)))
        page.on("requestfailed", lambda r: self.pending.discard(id(r)))


class Ctx:
    def __init__(self, page, base, tag, kind, user, admin):
        self.page, self.base, self.tag, self.kind, self.user, self.admin = page, base, tag, kind, user, admin
        self.fx = {}  # fixtures and records of this account kind
        self.tracker = Tracker(page)
        self.password = self.secret = self.shot_dir = self.step = None  # set by the runner; never written out

    def shot(self, page, label):
        """A screenshot of a screen that holds no secret (the runner names the folder and the step)."""
        if self.shot_dir and self.step:
            import os
            os.makedirs(self.shot_dir, exist_ok=True)
            page.screenshot(path=os.path.join(self.shot_dir, f"{self.step}-{label}.png"))


def settle(c):
    """S-1: wait until no request has been in flight for QUIET_S, bounded by the step time limit.
    A page load state proves nothing once the first document has loaded."""
    deadline = time.time() + STEP_MS / 1000
    quiet = None
    while time.time() < deadline:
        if c.tracker.pending:
            quiet = None
        elif quiet is None:
            quiet = time.time()
        elif time.time() - quiet >= QUIET_S:
            return
        c.page.wait_for_timeout(100)
    raise RuntimeError("the page never became idle: requests still in flight at the time bound")


def open_menu(c, toggle, holding):
    """V-1: open a menu and wait until it is shown with an entry this account does have."""
    c.page.locator(f"{toggle}:visible").first.click(timeout=STEP_MS)
    c.page.locator(f"{holding}:visible").first.wait_for(state="visible", timeout=STEP_MS)


def snapshot(c, entity, ids):
    """V-2: the whole stored answer of every involved record, read by API, lists in a fixed order."""
    def norm(v):
        if isinstance(v, dict):
            return {k: norm(x) for k, x in sorted(v.items())}
        if isinstance(v, list):
            return sorted((norm(x) for x in v), key=lambda x: repr(x))
        return v
    snap = {}
    for rid in ids:
        snap[f"{entity}/{rid}"] = norm(c.admin.call("GET", f"{entity}/{rid}"))
        if entity == "Account":
            snap[f"{entity}/{rid}/contacts"] = norm(c.admin.call("GET", f"{entity}/{rid}/contacts"))
    return snap


def prove_unchanged(c, entity, ids, before):
    """V-2: after a refusal every involved record is unchanged and the page is usable."""
    if snapshot(c, entity, ids) != before:
        raise RuntimeError("a refused step changed a stored record")
    c.page.goto(f"{c.base}/#{entity}", wait_until="load")
    c.page.wait_for_selector("tr[data-id]", timeout=STEP_MS)
    settle(c)
    c.page.goto(f"{c.base}/#{entity}/view/{ids[0]}", wait_until="load")
    c.page.wait_for_selector(".detail-button-container", timeout=STEP_MS)
    settle(c)
    if c.page.locator(".modal:visible").count():
        raise RuntimeError("a dialog remains after the refusal")


# --- helpers -------------------------------------------------------------------------

def refuse_direct(c, entity, ids, before, method, path, data=None):
    """CRM-ACC-001A item 13: an action no screen offers is still refused by the server. The request
    is sent directly (API, as the run's administrator: the identity controls bind every account);
    it must be answered 403 and every involved record must be unchanged."""
    from crm_api import ApiError
    try:
        c.admin.call(method, path, data=data)
    except ApiError as err:
        if err.status != 403:
            raise RuntimeError(f"direct {method} {path} was answered {err.status}, not refused with 403")
    else:
        raise RuntimeError(f"direct {method} {path} was accepted")
    prove_unchanged(c, entity, ids, before)


def denied(page):
    try:
        return DENIED in page.inner_text("body")
    except Exception:
        return False


def goto(c, route):
    c.page.goto(f"{c.base}/#{route}", wait_until="load")


def open_screen(c, route, ready):
    """'ready' when the awaited marker of THIS screen is there; 'denied' when the access-denied
    screen shows. The runner starts every step from a blank page, so no earlier screen can match."""
    goto(c, route)
    deadline = time.time() + STEP_MS / 1000
    while time.time() < deadline:
        if c.page.query_selector(ready):
            settle(c)
            return "ready"
        if denied(c.page):
            settle(c)
            return "denied"
        c.page.wait_for_timeout(250)
    raise RuntimeError(f"neither {ready} nor the access-denied screen appeared on #{route}")


def offered(page, selector):
    """True when at least one VISIBLE element matches (hidden duplicates of menu items exist)."""
    return page.locator(f"{selector}:visible").count() > 0


def click_visible(page, selector):
    page.locator(f"{selector}:visible").first.click(timeout=STEP_MS)


def choose(page, scope, text):
    """R-1: a used suggestion list stays in the page hidden, so click the VISIBLE suggestion that
    carries the wanted name."""
    page.fill(f"{scope} input.main-element, {scope} input[type=text]", text)
    page.locator(".autocomplete-suggestion:visible").filter(has_text=text).first.click(timeout=STEP_MS)


def outcome(page, entity, rid=None):
    """performed: the record route is shown; refused: an error message, field error or dialog
    error is shown. A 'Saving...' notice is neither."""
    pattern = re.compile(rf"#{entity}/view/([A-Za-z0-9]+)")
    deadline = time.time() + STEP_MS / 1000
    while time.time() < deadline:
        m = pattern.search(page.url)
        if m and (rid is None or m.group(1) == rid):
            return "performed", m.group(1)
        if page.query_selector(REFUSAL):
            return "refused", None
        page.wait_for_timeout(250)
    return "timeout", None


def refusal_shown(page):
    """refused when an error message appears; timeout when nothing happens."""
    deadline = time.time() + STEP_MS / 1000
    while time.time() < deadline:
        if page.query_selector(REFUSAL):
            return "refused"
        page.wait_for_timeout(250)
    return "timeout"


def slug(c):
    return c.kind.replace("-", "")


def name(c, label):
    return f"BR {label} {c.tag}{slug(c)}"


def save(c, entity, rid=None):
    c.page.click("button[data-action=save]")
    return outcome(c.page, entity, rid)


def make_record(c, entity, data):
    return c.admin.create(entity, data)["id"]


def put(c, entity, rid, data):
    """Setup of a step's starting data, by API as administrator (not a step)."""
    c.admin.call("PUT", f"{entity}/{rid}", data=data)


def fixtures(c):
    """Records every journey after J1 works on, made by API as administrator (setup, not a step)."""
    if c.fx.get("ready"):
        return
    uid = c.admin.call("GET", "User", params={"where[0][type]": "equals", "where[0][attribute]": "userName",
                                               "where[0][value]": c.user})["list"]
    owner = uid[0]["id"] if uid else None
    f = c.fx
    f["firm"] = {"id": make_record(c, "Account", {"name": name(c, "FxFirm")}), "name": name(c, "FxFirm")}
    f["firm2"] = {"id": make_record(c, "Account", {"name": name(c, "FxFirm2")}), "name": name(c, "FxFirm2")}
    f["branch"] = {"id": make_record(c, "Account", {"name": name(c, "FxBranch")}), "name": name(c, "FxBranch")}
    f["contact"] = {"id": make_record(c, "Contact", {"firstName": "Browser", "lastName": f"BRC{c.tag}{slug(c)}",
                                                     "accountsIds": [f["firm"]["id"]]}),
                    "name": f"Browser BRC{c.tag}{slug(c)}"}
    f["contact2"] = {"id": make_record(c, "Contact", {"firstName": "Browser", "lastName": f"BRD{c.tag}{slug(c)}"}),
                     "name": f"Browser BRD{c.tag}{slug(c)}"}
    close = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 86400 * 30))
    for key, label in (("enquiry", "Enquiry"), ("enquiry2", "Enquiry2")):
        f[key] = {"id": make_record(c, "Opportunity", {"name": name(c, label), "accountId": f["firm"]["id"],
                                                       "closeDate": close, "amount": 1000, "amountCurrency": "GBP",
                                                       "assignedUserId": owner}), "name": name(c, label)}
    f["ready"] = True


def need(c, *keys):
    for k in keys:
        if not c.fx.get(k, {}).get("id"):
            raise RuntimeError(f"prerequisite missing: {k}")


def list_open(c, entity):
    """Open a list and wait until it has rendered (typing earlier cancels its first request)."""
    if open_screen(c, entity, "input[data-name=textFilter]") == "denied":
        return False
    c.page.wait_for_selector("tr[data-id]", timeout=STEP_MS)
    return True


def list_search(c, text):
    """Also waits for the search's own response (GET with textFilter), then for the page to settle."""
    with c.page.expect_response(lambda r: r.request.method == "GET" and "textFilter" in r.url, timeout=STEP_MS):
        c.page.fill("input[data-name=textFilter]", text)
        c.page.press("input[data-name=textFilter]", "Enter")
    settle(c)


def link_contact_to_enquiry(c, enquiry_id, contact):
    """The enquiry record's contacts panel: select the contact in the dialog."""
    p = c.page
    p.wait_for_selector(".panel[data-name=contacts]", timeout=STEP_MS)
    sel = ".panel[data-name=contacts] [data-action=selectRelated]"
    if not offered(p, sel):
        p.locator(".panel[data-name=contacts] .dropdown-toggle:visible").first.click()
    click_visible(p, sel)
    p.wait_for_selector(".modal tr[data-id]", timeout=STEP_MS)
    settle(c)
    list_in_dialog = ".modal input[data-name=textFilter]"
    with p.expect_response(lambda r: r.request.method == "GET" and "textFilter" in r.url, timeout=STEP_MS):
        p.fill(list_in_dialog, contact["name"])
        p.press(list_in_dialog, "Enter")
    settle(c)
    p.check(f".modal tr[data-id='{contact['id']}'] input.record-checkbox", timeout=STEP_MS)
    p.click(".modal button[data-name=select]")
    p.wait_for_selector(f".panel[data-name=contacts] tr[data-id='{contact['id']}']", timeout=STEP_MS)


# --- J1 create -----------------------------------------------------------------------

def create_screen(c, entity):
    return open_screen(c, f"{entity}/create", "button[data-action=save]")


def j1_create_firm(c):
    n = name(c, "Firm")
    if create_screen(c, "Account") == "denied":
        return "not offered", "Account", None, None
    c.page.fill(".field[data-name=name] input", n)
    observed, rid = save(c, "Account")
    c.fx["j1firm"] = {"id": rid, "name": n}
    return observed, "Account", rid, {"name": n}


def j1_create_branch(c):
    need(c, "j1firm")
    n = name(c, "Branch")
    if create_screen(c, "Account") == "denied":
        return "not offered", "Account", None, None
    c.page.fill(".field[data-name=name] input", n)
    choose(c.page, ".field[data-name=parent]", c.fx["j1firm"]["name"])
    observed, rid = save(c, "Account")
    return observed, "Account", rid, {"name": n, "parentId": c.fx["j1firm"]["id"]}


def j1_create_contact(c):
    need(c, "j1firm")
    last = f"BRContact{c.tag}{slug(c)}"
    if create_screen(c, "Contact") == "denied":
        return "not offered", "Contact", None, None
    c.page.fill("input[data-name=firstName]", "Browser")
    c.page.fill("input[data-name=lastName]", last)
    choose(c.page, ".field[data-name=accounts]", c.fx["j1firm"]["name"])
    observed, rid = save(c, "Contact")
    c.fx["j1contact"] = {"id": rid, "name": f"Browser {last}"}
    return observed, "Contact", rid, {"lastName": last, "accountsIds": [c.fx["j1firm"]["id"]]}


def j1_create_enquiry(c):
    need(c, "j1firm", "j1contact")
    n = name(c, "Enquiry")
    if create_screen(c, "Opportunity") == "denied":
        return "not offered", "Opportunity", None, None
    c.page.fill(".field[data-name=name] input", n)
    c.page.fill(".field[data-name=closeDate] input", time.strftime("%Y-%m-%d", time.gmtime(time.time() + 86400 * 30)))
    c.page.fill(".field[data-name=amount] input[data-name=amount]", "1000")
    choose(c.page, ".field[data-name=account]", c.fx["j1firm"]["name"])
    # CRM-ACC-001A item 15: Assigned User is already the signed-in user; this step never sets it.
    me = c.admin.call("GET", "User", params={"where[0][type]": "equals", "where[0][attribute]": "userName",
                                               "where[0][value]": c.user})["list"][0]
    shown = c.page.input_value(".field[data-name=assignedUser] input[data-name=assignedUserName]",
                               timeout=STEP_MS)
    if shown != me["name"]:
        raise RuntimeError(f"Assigned User is {shown!r} on the create screen, not the signed-in user")
    observed, rid = save(c, "Opportunity")
    if observed == "performed":
        # the creator can open and edit what they saved without touching the field
        if not offered(c.page, ".detail-button-container [data-action=edit]"):
            raise RuntimeError("the creator is not offered Edit on the enquiry they saved")
        # A19: the creator saves an edit on the enquiry they just created, field untouched
        click_visible(c.page, ".detail-button-container [data-action=edit]")
        c.page.wait_for_selector("button[data-action=save]", timeout=STEP_MS)
        edited = f"edited by its creator {c.tag}"
        c.page.fill(".field[data-name=description] textarea", edited)
        if save(c, "Opportunity", rid)[0] != "performed":
            raise RuntimeError("the creator could not save an edit on the enquiry they created")
        link_contact_to_enquiry(c, rid, c.fx["j1contact"])
    return observed, "Opportunity", rid, {"name": n, "accountId": c.fx["j1firm"]["id"],
                                         "contactsIds": [c.fx["j1contact"]["id"]], "description": edited,
                                         "assignedUserId": me["id"]}


# --- J2 edit -------------------------------------------------------------------------

def edit_description(c, entity, key):
    fixtures(c)
    rec = c.fx[key]
    text = f"edited by browser assurance {c.tag}"
    if open_screen(c, f"{entity}/edit/{rec['id']}", "button[data-action=save]") == "denied":
        return "not offered", entity, rec["id"], None
    c.page.fill(".field[data-name=description] textarea", text)
    observed, rid = save(c, entity, rec["id"])
    return observed, entity, rec["id"], {"description": text} if observed == "performed" else None


def j2_edit_firm(c):
    return edit_description(c, "Account", "firm")


def j2_edit_contact(c):
    return edit_description(c, "Contact", "contact")


def j2_edit_enquiry(c):
    return edit_description(c, "Opportunity", "enquiry")


# --- J3 search -----------------------------------------------------------------------

def search_open(c, entity, key):
    fixtures(c)
    rec = c.fx[key]
    if not list_open(c, entity):
        return "not offered", entity, None, None
    list_search(c, rec["name"])
    c.page.click(f"tr[data-id='{rec['id']}'] a.link[data-id='{rec['id']}']", timeout=STEP_MS)
    observed, rid = outcome(c.page, entity, rec["id"])
    return observed, entity, rec["id"], {"id": rec["id"]}


def j3_search_firm(c):
    return search_open(c, "Account", "firm")


def j3_search_contact(c):
    return search_open(c, "Contact", "contact")


def j3_search_enquiry(c):
    return search_open(c, "Opportunity", "enquiry")


# --- J4 relationships ----------------------------------------------------------------

def edit_link(c, entity, key, scope, target, stored, replace=False):
    rec = c.fx[key]
    if open_screen(c, f"{entity}/edit/{rec['id']}", "button[data-action=save]") == "denied":
        return "not offered", entity, rec["id"], None
    if replace:
        c.page.click(f"{scope} [data-action=clearLink]")
    choose(c.page, scope, c.fx[target]["name"])
    observed, _ = save(c, entity, rec["id"])
    return observed, entity, rec["id"], stored if observed == "performed" else None


def j4_set_branch_parent(c):
    fixtures(c)
    return edit_link(c, "Account", "branch", ".field[data-name=parent]", "firm", {"parentId": c.fx["firm"]["id"]})


def j4_change_branch_parent(c):
    fixtures(c)
    put(c, "Account", c.fx["branch"]["id"], {"parentId": c.fx["firm"]["id"]})
    return edit_link(c, "Account", "branch", ".field[data-name=parent]", "firm2",
                     {"parentId": c.fx["firm2"]["id"]}, replace=True)


def j4_link_second_firm(c):
    fixtures(c)
    put(c, "Contact", c.fx["contact"]["id"], {"accountsIds": [c.fx["firm"]["id"]]})
    return edit_link(c, "Contact", "contact", ".field[data-name=accounts]", "firm2",
                     {"accountsIds": [c.fx["firm"]["id"], c.fx["firm2"]["id"]]})


def j4_switch_primary_firm(c):
    """Contact edit form: the second linked firm's menu, 'Set primary' (there is no account field)."""
    fixtures(c)
    f = c.fx
    put(c, "Contact", f["contact"]["id"], {"accountsIds": [f["firm"]["id"], f["firm2"]["id"]],
                                           "accountId": f["firm"]["id"]})
    if open_screen(c, f"Contact/edit/{f['contact']['id']}", "button[data-action=save]") == "denied":
        return "not offered", "Contact", f["contact"]["id"], None
    item = f".field[data-name=accounts] .list-group-item[data-id='{f['firm2']['id']}']"
    c.page.click(f"{item} .dropdown-toggle", timeout=STEP_MS)
    click_visible(c.page, f"{item} [data-action=setPrimary]")
    c.page.locator(".dialog-confirm:visible button[data-name=confirm]").first.click(timeout=STEP_MS)  # CRM-UX-001
    settle(c)
    observed, _ = save(c, "Contact", f["contact"]["id"])
    return observed, "Contact", f["contact"]["id"], {"accountId": f["firm2"]["id"]} if observed == "performed" else None


def j4_change_enquiry_firm(c):
    fixtures(c)
    return edit_link(c, "Opportunity", "enquiry", ".field[data-name=account]", "firm2",
                     {"accountId": c.fx["firm2"]["id"]}, replace=True)


def account_tab(c, firm_id):
    """The firm screen on its Account tab, where the contacts and enquiries panels are."""
    state = open_screen(c, f"Account/view/{firm_id}", ".detail-button-container")
    if state == "ready":
        c.page.locator("button[data-tab]").filter(has_text="Account").first.click(timeout=STEP_MS)
        settle(c)
    return state


def panel_row(panel, rid):
    return f".panel[data-name={panel}] tr[data-id='{rid}']"


def j4_related_panels(c):
    """Firm 2 shows its contact and enquiry on the Account tab's related panels."""
    fixtures(c)
    f = c.fx
    put(c, "Contact", f["contact"]["id"], {"accountsIds": [f["firm"]["id"], f["firm2"]["id"]]})
    put(c, "Opportunity", f["enquiry"]["id"], {"accountId": f["firm2"]["id"]})
    if account_tab(c, f["firm2"]["id"]) == "denied":
        return "not offered", "Account", f["firm2"]["id"], None
    for panel, key in (("contacts", "contact"), ("opportunities", "enquiry")):
        c.page.wait_for_selector(panel_row(panel, f[key]["id"]), timeout=STEP_MS)
    return "performed", "Account", f["firm2"]["id"], {"id": f["firm2"]["id"]}


def j4_branch_parent_screen(c):
    """The branch's parent is shown on the branch's own screen and agrees with the stored data."""
    fixtures(c)
    f = c.fx
    put(c, "Account", f["branch"]["id"], {"parentId": f["firm"]["id"]})
    if open_screen(c, f"Account/view/{f['branch']['id']}", ".detail-button-container") == "denied":
        return "not offered", "Account", f["branch"]["id"], None
    c.page.wait_for_selector(f".field[data-name=parent] a[href$='#Account/view/{f['firm']['id']}']", timeout=STEP_MS)
    return "performed", "Account", f["branch"]["id"], {"parentId": f["firm"]["id"]}


def j4_branches_panel(c):
    """CRM-UX-001: the firm screen's Account tab shows the branches panel with the firm's branch, and offers neither
    Select nor Unlink nor Remove (decision D1: the panel creates branches; an existing firm is attached by editing its
    Head Office)."""
    fixtures(c)
    f = c.fx
    put(c, "Account", f["branch"]["id"], {"parentId": f["firm"]["id"]})
    if account_tab(c, f["firm"]["id"]) == "denied":
        return "not offered", "Account", f["firm"]["id"], None
    c.page.wait_for_selector(panel_row("branches", f["branch"]["id"]), timeout=STEP_MS)
    for action in ("selectRelated", "unlinkRelated", "removeRelated"):
        if c.page.locator(f".panel[data-name=branches] [data-action={action}]").count():
            raise RuntimeError(f"the branches panel offers {action}")
    return "performed", "Account", f["firm"]["id"], {"id": f["firm"]["id"]}


# --- J5 identity integrity -----------------------------------------------------------

def unchanged_usable(c, entity, rid, stored):
    """The record is still stored as declared and the page still works."""
    c.page.goto(f"{c.base}/#{entity}/view/{rid}", wait_until="load")
    c.page.wait_for_selector(".detail-button-container", timeout=STEP_MS)
    return stored


def delete_record(c, entity, key):
    fixtures(c)
    rec = c.fx[key]
    before = snapshot(c, entity, [rec["id"]])
    if open_screen(c, f"{entity}/view/{rec['id']}", ".detail-button-container") == "denied":
        return "not offered", entity, rec["id"], {"deleted": False}
    p = c.page
    open_menu(c, ".detail-button-container .dropdown-toggle", "[data-action=viewUserAccess]")  # V-1
    if not offered(p, "[data-action=delete]"):
        refuse_direct(c, entity, [rec["id"]], before, "DELETE", f"{entity}/{rec['id']}")
        return "not offered", entity, rec["id"], {"deleted": False}
    click_visible(p, "[data-action=delete]")
    p.click(".modal [data-name=confirm]")
    observed = outcome_refused(p)
    if observed == "refused":
        prove_unchanged(c, entity, [rec["id"]], before)
    return observed, entity, rec["id"], {"deleted": False}


def outcome_refused(page):
    deadline = time.time() + STEP_MS / 1000
    while time.time() < deadline:
        if page.query_selector(REFUSAL):
            return "refused"
        if "/view/" not in page.url:
            return "performed"
        page.wait_for_timeout(250)
    return "timeout"


def list_selection(c, entity, keys):
    """Open the list, search this kind's own fixtures, tick the rows; None when not offered.
    The text filter is starts-with: '%' makes it a contains search."""
    fixtures(c)
    if not list_open(c, entity):
        return None
    list_search(c, f"%{c.tag}{slug(c)}")
    for k in keys:
        c.page.check(f"tr[data-id='{c.fx[k]['id']}'] input.record-checkbox", timeout=STEP_MS)
    return True


def list_action(c, entity, keys, action):
    fixtures(c)
    ids = [c.fx[k]["id"] for k in keys]
    rid = ids[0]
    before = snapshot(c, entity, ids)
    if action == "remove":
        direct = ("POST", "MassAction", {"entityType": entity, "action": "delete", "params": {"ids": ids}})
    else:
        direct = ("POST", "Action", {"entityType": entity, "action": "merge", "id": ids[0],
                                     "data": {"sourceIdList": ids[1:], "attributes": {}}})
    if list_selection(c, entity, keys) is None:
        return "not offered", entity, rid, {"deleted": False}
    p = c.page
    if not offered(p, f"a[data-action={action}]:visible") and not offered(p, ".actions-button"):
        refuse_direct(c, entity, ids, before, *direct)
        return "not offered", entity, rid, {"deleted": False}
    open_menu(c, ".actions-button", "a[data-action=follow]")  # V-1
    if not offered(p, f"a[data-action={action}]"):
        refuse_direct(c, entity, ids, before, *direct)
        return "not offered", entity, rid, {"deleted": False}
    click_visible(p, f"a[data-action={action}]")
    if action == "remove":
        p.click(".modal [data-name=confirm]")
    else:
        p.click("button[data-action=merge]", timeout=STEP_MS)
    observed = refusal_shown(p)
    if observed == "refused":
        prove_unchanged(c, entity, ids, before)
    return observed, entity, rid, {"deleted": False}


def j5_delete_firm_record(c):
    return delete_record(c, "Account", "firm")


def j5_delete_contact_record(c):
    return delete_record(c, "Contact", "contact")


def j5_delete_firm_list(c):
    return list_action(c, "Account", ["firm"], "remove")


def j5_delete_contact_list(c):
    return list_action(c, "Contact", ["contact"], "remove")


def panel_action(c, action, direct=lambda c: None):
    """The firm's contacts panel: the contact's row menu, then the action; 'not offered' when the
    menu has no such entry. Returns (observed, firm id) with the dialog confirmed."""
    f = c.fx
    before = snapshot(c, "Contact", [f["contact"]["id"]])
    firms = snapshot(c, "Account", [f["firm"]["id"], f["firm2"]["id"]])
    if account_tab(c, f["firm"]["id"]) == "denied":
        return "not offered"
    row = panel_row("contacts", f["contact"]["id"])
    c.page.wait_for_selector(row, timeout=STEP_MS)
    if not c.page.locator(f"{row} .dropdown-toggle:visible").count():
        direct(c)
        return "not offered"
    open_menu(c, f"{row} .dropdown-toggle", f"{row} [data-action=quickEdit]")  # V-1
    if not offered(c.page, f"[data-action={action}]"):
        direct(c)
        return "not offered"
    click_visible(c.page, f"[data-action={action}]")
    c.page.click(".modal [data-name=confirm]")
    observed = refusal_shown(c.page)
    if observed == "refused":
        if snapshot(c, "Account", [f["firm"]["id"], f["firm2"]["id"]]) != firms:
            raise RuntimeError("a refused step changed a firm")
        prove_unchanged(c, "Contact", [f["contact"]["id"]], before)
    return observed


def j5_delete_contact_related(c):
    """Contacts panel Remove (administrator only is offered it)."""
    fixtures(c)
    observed = panel_action(c, "removeRelated", lambda c: refuse_direct(
        c, "Contact", [c.fx["contact"]["id"]], snapshot(c, "Contact", [c.fx["contact"]["id"]]),
        "DELETE", f"Contact/{c.fx['contact']['id']}"))
    return observed, "Contact", c.fx["contact"]["id"], {"deleted": False}


def j5_unlink_primary_firm(c):
    """Contacts panel Unlink of the contact's primary firm; the step sets which firm is primary."""
    fixtures(c)
    f = c.fx
    put(c, "Contact", f["contact"]["id"], {"accountsIds": [f["firm"]["id"], f["firm2"]["id"]],
                                           "accountId": f["firm"]["id"]})
    observed = panel_action(c, "unlinkRelated", lambda c: refuse_direct(
        c, "Contact", [f["contact"]["id"]], snapshot(c, "Contact", [f["contact"]["id"]]),
        "DELETE", f"Account/{f['firm']['id']}/contacts", {"id": f["contact"]["id"]}))
    return observed, "Contact", f["contact"]["id"], {"accountId": f["firm"]["id"]}


def j5_delete_enquiry_list(c):
    return list_action(c, "Opportunity", ["enquiry"], "remove")


def j5_wip_absent(c):
    """CRM-ACC-001A item 12: the firm page offers no WIP menu item to either user type."""
    fixtures(c)
    fid = c.fx["firm"]["id"]
    if open_screen(c, f"Account/view/{fid}", ".detail-button-container") == "denied":
        return "not offered", "Account", fid, None
    open_menu(c, ".detail-button-container .dropdown-toggle", "[data-action=viewUserAccess]")  # V-1
    if offered(c.page, "[data-action=openWip]") or c.page.locator(".detail-button-container").filter(has_text="WIP").count():
        raise RuntimeError("the firm page offers the WIP action")
    return "not offered", "Account", fid, None


def j5_merge_firm(c):
    return list_action(c, "Account", ["firm", "firm2"], "merge")


def j5_merge_contact(c):
    return list_action(c, "Contact", ["contact", "contact2"], "merge")


def j5_merge_enquiry(c):
    return list_action(c, "Opportunity", ["enquiry", "enquiry2"], "merge")


def audit_record(c):
    """First identity audit record's view screen; None when the list is not offered."""
    if open_screen(c, "IdentityAudit", "tr[data-id]") == "denied":
        return None
    rid = c.page.get_attribute("tr[data-id]", "data-id")
    open_screen(c, f"IdentityAudit/view/{rid}", ".detail-button-container")
    return rid


def j5_audit_edit(c):
    """Identity audit record: Edit, then Save with nothing changed (the record has no name field).
    The administrator is offered it and the server refuses; the screen stays in edit mode."""
    fixtures(c)
    rid = audit_record(c)
    if rid is None:
        return "not offered", "IdentityAudit", rid, None
    before = snapshot(c, "IdentityAudit", [rid])
    open_menu(c, ".detail-button-container .dropdown-toggle", "[data-action=viewUserAccess]")  # V-1
    c.page.keyboard.press("Escape")
    if not offered(c.page, ".detail-button-container [data-action=edit]"):
        refuse_direct(c, "IdentityAudit", [rid], before, "PUT", f"IdentityAudit/{rid}",
                      {"recordType": "Contact" if before[f"IdentityAudit/{rid}"].get("recordType") != "Contact" else "Account"})
        return "not offered", "IdentityAudit", rid, None
    click_visible(c.page, ".detail-button-container [data-action=edit]")
    settle(c)
    c.page.click("button[data-action=save]")
    observed = refusal_shown(c.page)
    if observed == "refused":
        c.page.locator("[data-action=cancelEdit]:visible").first.click(timeout=STEP_MS)
        c.page.locator(".detail-button-container [data-action=edit]:visible").first.wait_for(timeout=STEP_MS)
        prove_unchanged(c, "IdentityAudit", [rid], before)
    return observed, "IdentityAudit", rid, {"id": rid}


def j5_audit_remove(c):
    """Identity audit record: Remove. The administrator is offered it and the server refuses."""
    fixtures(c)
    rid = audit_record(c)
    if rid is None:
        return "not offered", "IdentityAudit", rid, None
    before = snapshot(c, "IdentityAudit", [rid])
    open_menu(c, ".detail-button-container .dropdown-toggle", "[data-action=viewUserAccess]")  # V-1
    if not offered(c.page, "[data-action=delete]"):
        refuse_direct(c, "IdentityAudit", [rid], before, "DELETE", f"IdentityAudit/{rid}")
        return "not offered", "IdentityAudit", rid, {"id": rid}
    click_visible(c.page, "[data-action=delete]")
    c.page.click(".modal [data-name=confirm]")
    observed = outcome_refused(c.page)
    if observed == "refused":
        prove_unchanged(c, "IdentityAudit", [rid], before)
    return observed, "IdentityAudit", rid, {"id": rid}


# --- J6 permissions ------------------------------------------------------------------

def area(c, route, ready):
    if open_screen(c, route, ready) == "denied":
        return "not offered", "User", None, None
    return "performed", "User", None, None


def j6_administration(c):
    return area(c, "Admin", "#main .admin-content")


def j6_import(c):
    return area(c, "Import", "#main .import-container")


def j6_user_create_screen(c):
    return area(c, "User/create", "button[data-action=save]")


def direct_request(c, method, path, data):
    """A request from the signed-in session, through the platform's own request object."""
    c.page.goto(c.base + "/#", wait_until="load")
    c.page.wait_for_selector("#main", timeout=STEP_MS)
    return c.page.evaluate(
        """async ([m, p, d]) => { try { const r = await Espo.Ajax.request(p, m, JSON.stringify(d));
              return {status: 200, id: r && r.id}; } catch (e) { return {status: e.status || -1}; } }""",
        [method, path, data])


def user_exists(c, uname):
    return c.admin.call("GET", "User", params={"where[0][type]": "equals", "where[0][attribute]": "userName",
                                                "where[0][value]": uname})["list"]


def session_usable(c):
    """The signed-in session's own page still works after the refused request: its home page loads and
    no access-denied or login screen appears (independent of any access to User screens)."""
    c.page.goto(c.base + "/#", wait_until="load")
    c.page.wait_for_selector("#main", timeout=STEP_MS)
    settle(c)
    if c.page.locator("#login").count():
        raise RuntimeError("the signed-in session was lost after the refused request")


def j6_request_create_user(c):
    uname = f"br-new-{slug(c)}-{c.tag}"
    res = direct_request(c, "POST", "User", {"userName": uname, "lastName": "Created", "type": "regular"})
    exists = user_exists(c, uname)
    if res["status"] >= 400:
        if exists:
            raise RuntimeError("a refused request created a user")
        session_usable(c)
        return "refused", "User", None, None
    return "performed", "User", res.get("id"), {"userName": uname}


def j6_request_edit_user(c):
    target = make_record(c, "User", {"userName": f"br-target-{slug(c)}-{c.tag}", "lastName": "Target", "type": "regular"})
    before = snapshot(c, "User", [target])
    res = direct_request(c, "PUT", f"User/{target}", {"title": "changed"})
    if res["status"] >= 400:
        if snapshot(c, "User", [target]) != before:
            raise RuntimeError("a refused request changed the stored user")
        session_usable(c)
        return "refused", "User", target, {"title": before[f"User/{target}"].get("title")}
    return "performed", "User", target, {"title": "changed"}


# --- J7 admin section (CRM-ACC-001A item 3 and 14) ---------------------------------------

NAV_GROUP = "#navbar .tab-group:has(a.nav-link-group)"
USERS_LINK = "#navbar a.nav-link[href='#Admin/users']"
USER_LIST = "#main .list-container"
USER_LIST_SEARCH = "#main .search-container"


def wait_user_list(page):
    """The screen the route #Admin/users renders: the user list with its search bar (observed on the running
    application; `.admin-content` is the panel of the route #Admin, which this route does not render)."""
    page.wait_for_selector(USER_LIST, timeout=STEP_MS)
    page.wait_for_selector(USER_LIST_SEARCH, timeout=STEP_MS)


def nav_entry(c):
    """The left navigation's Admin section and its one entry, Users: an administrator sees both and
    the entry is a relative route that opens the user list; anyone else sees neither."""
    c.page.goto(c.base + "/#", wait_until="load")
    c.page.wait_for_selector("#navbar .tabs", state="attached", timeout=STEP_MS)
    settle(c)
    groups = c.page.locator("#navbar a.nav-link-group:visible").filter(has_text="Admin")
    if not groups.count():
        if c.page.locator(f"{USERS_LINK}").count():
            raise RuntimeError("the Users entry is in the page though the Admin section is not offered")
        return "not offered", "User", None, None
    groups.first.click(timeout=STEP_MS)
    link = c.page.locator(f"{USERS_LINK}:visible")
    link.first.wait_for(timeout=STEP_MS)
    if c.page.locator("#navbar li.in-group:visible").count() != 1:
        raise RuntimeError("the Admin section does not hold exactly one entry")
    if link.first.get_attribute("href") != "#Admin/users":
        raise RuntimeError("the Users entry is not the relative route #Admin/users")
    link.first.click(timeout=STEP_MS)
    wait_user_list(c.page)
    settle(c)
    return "performed", "User", None, None


def users_route(c):
    """#Admin/users after a refresh: the administrator lands on user administration, others are refused."""
    if open_screen(c, "Admin/users", "#main .admin-content, #main .list-container") == "denied":
        return "not offered", "User", None, None
    c.page.reload(wait_until="load")
    c.page.wait_for_selector("#main .admin-content, #main .list-container", timeout=STEP_MS)
    settle(c)
    if not c.page.url.endswith("#Admin/users"):
        raise RuntimeError("the route did not survive a refresh")
    return "performed", "User", None, None


def users_api(c):
    """The user administration API from the signed-in session: creating a user. Refused for a User."""
    uname = f"br-adm-{slug(c)}-{c.tag}"
    res = direct_request(c, "POST", "User", {"userName": uname, "lastName": "AdminApi", "type": "regular"})
    exists = user_exists(c, uname)
    if res["status"] >= 400:
        if exists:
            raise RuntimeError("a refused request created a user")
        session_usable(c)
        return "refused", "User", None, None
    return "performed", "User", res.get("id"), {"userName": uname}


def other_host_name(c):
    """A2: the Admin entry also works under a second name of the same application, resolvable only
    on the run network. A new browser context signs in under that name (cookies are per host) and
    opens #Admin/users, which survives a refresh; any request to a host other than that name fails."""
    if c.kind != "administrator":
        return "not offered", "User", None, None
    alt = c.base.replace("//crm-app", "//crm-app-alt", 1)
    if alt == c.base:
        raise RuntimeError("the application is not under the expected run-network name")
    host = alt.split("//", 1)[1]
    ctx = c.page.context.browser.new_context()
    try:
        page = ctx.new_page()
        page.set_default_timeout(STEP_MS)
        foreign = []
        page.on("request", lambda r: foreign.append(r.url.split("/")[2]) if r.url.startswith("http")
                and r.url.split("/")[2] != host else None)
        login(page, alt, c.user, c.password, STEP_MS)
        page.goto(alt + "/#Admin/users", wait_until="load")
        wait_user_list(page)
        page.reload(wait_until="load")
        wait_user_list(page)
        if not page.url.startswith(alt) or not page.url.endswith("#Admin/users"):
            raise RuntimeError("the route did not hold under the second host name")
        if foreign:
            raise RuntimeError("a request went to another host while under the second name")
    finally:
        ctx.close()
    return "performed", "User", None, None


def admin_page_has_no_frame(c):
    """The administration page renders no frame to another site and requests no other host."""
    if open_screen(c, "Admin", "#main .admin-content") == "denied":
        return "not offered", "User", None, None
    if c.page.locator("#main iframe").count():
        raise RuntimeError("the administration page renders a frame")
    for frame in c.page.frames:
        if frame != c.page.main_frame and frame.url not in ("", "about:blank"):
            raise RuntimeError("the administration page holds another document")
    return "performed", "User", None, None


# --- J8 passwords and the second factor (CRM-ACC-001C) -----------------------------------
# Every human account holds a password of at least 14 characters and an authenticator. A new account, and an account
# whose password an administrator reset, may only set itself up until it has enrolled an authenticator and chosen its
# own password. Fixtures (accounts to sign in as) are made by API as administrator, like any other step's starting
# data; what is judged is what the signed-in screens do. No password, secret or code is written to the evidence: the
# runner checks every evidence file for each one it noted, and the steps end on screens that show none.

def login(page, base, user, password, timeout=LOGIN_MS):
    """Sign in through the login form: the password, then for an account with an authenticator the code of the
    second step."""
    page.goto("about:blank")  # the same address would only change the route inside a page that is signed out
    page.goto(base + "/#", wait_until="load")
    page.fill("#field-userName", user)
    page.fill("#field-password", str(password))
    page.press("#field-password", "Enter")
    secret = getattr(password, "totp_secret", None)
    if secret:
        page.wait_for_selector("#field-code", timeout=timeout)
        page.fill("#field-code", totp.code(secret))
        page.press("#field-code", "Enter")
        page.wait_for_selector("#login", state="detached", timeout=timeout)
    else:
        page.wait_for_selector("#field-userName", state="detached", timeout=timeout)


def human_fixture(c, label, onboard=False):
    """An account of this run's kind (an administrator, or a regular user with the ER User role) that holds a
    temporary password; with onboard it has also set itself up (authenticator and own password)."""
    uname = f"br-{label}-{slug(c)}-{c.tag}"
    temporary = account_setup.strong_password(16)
    data = {"userName": uname, "lastName": "Journey", "isActive": True, "password": temporary,
            "passwordConfirm": temporary, "type": "admin" if c.kind == "administrator" else "regular"}
    if c.kind != "administrator":
        role = c.admin.call("GET", "Role", params={"where[0][type]": "equals", "where[0][attribute]": "name",
                                                   "where[0][value]": "ER User"})["list"]
        data["rolesIds"] = [role[0]["id"]]
    rid = make_record(c, "User", data)
    core.note_secret(temporary)
    acct = {"name": uname, "id": rid, "temporary": temporary}
    if onboard:
        own, secret = account_setup.onboard(c.base, uname, temporary)
        core.note_secret(own, secret)
        acct.update(password=own, secret=secret)
    return acct


def credentials(acct):
    return crm_api.ToolSecret(acct["password"], acct["secret"])


def fresh_page(c):
    """A new browser context and page (no session of this step's account), with the step's time limit."""
    context = c.page.context.browser.new_context()
    page = context.new_page()
    page.set_default_timeout(STEP_MS)
    return context, page


def ajax_status(page, method, path):
    """The status of one request from the signed-in screen, through the platform's own request object."""
    return page.evaluate(
        """async ([m, p]) => { try { await Espo.Ajax.request(p, m); return 200; } catch (e) { return e.status || -1; } }""",
        [method, path])


def generated_in_form(c):
    """Press Generate on the open user form; the form then holds one password in both fields. Returns it (kept in
    memory only), after checking its length and character classes against the policy."""
    c.page.locator('[data-action="generatePassword"]').first.click(timeout=STEP_MS)
    deadline = time.time() + STEP_MS / 1000
    first = second = ""
    while time.time() < deadline:
        first = c.page.locator('input[data-name="password"]').first.input_value()
        second = c.page.locator('input[data-name="passwordConfirm"]').first.input_value()
        if first:
            break
        c.page.wait_for_timeout(200)
    core.note_secret(first)
    if first != second:
        raise RuntimeError("the generated password and its confirmation differ")
    if len(first) < 16:
        raise RuntimeError(f"the generated password is shorter than the release setting ({len(first)})")
    if not (any(ch.islower() for ch in first) and any(ch.isupper() for ch in first)
            and any(ch.isdigit() for ch in first)):
        raise RuntimeError("the generated password does not meet the strength rules")
    return first


def enrol_in_dialog(page, temporary):
    """The security dialog the first sign-in leads to: enable the authenticator, confirm with the temporary password,
    read the secret the dialog shows and enter the code. Returns the secret."""
    page.locator('[data-action="proceed"]').first.click(timeout=STEP_MS)
    page.wait_for_selector('.modal-dialog input[data-name="auth2FA"]', timeout=STEP_MS)
    page.click('.modal-dialog input[data-name="auth2FA"]')
    page.locator('.modal-dialog button[data-name="apply"]').first.click()
    page.wait_for_selector('.modal-dialog input[type="password"]', timeout=STEP_MS)
    page.locator('.modal-dialog input[type="password"]').last.fill(temporary)
    page.locator('.modal-dialog button[data-name="apply"]').last.click()
    secret, deadline = None, time.time() + STEP_MS / 1000
    while time.time() < deadline and secret is None:
        found = SECRET_TEXT.search(page.locator(".modal-dialog").last.inner_text())
        if found:
            secret = found.group(0)
        else:
            page.wait_for_timeout(250)
    if secret is None:
        raise RuntimeError("the security dialog did not show an authenticator secret")
    core.note_secret(secret)
    page.fill('.modal-dialog input[data-name="code"]', totp.code(secret))
    page.locator('.modal-dialog button[data-name="apply"]').last.click()
    deadline = time.time() + STEP_MS / 1000
    while page.locator(".modal-dialog").count() and time.time() < deadline:
        page.wait_for_timeout(250)
    if page.locator(".modal-dialog").count():
        raise RuntimeError("the security dialog did not close after the code")
    return secret


def change_own_password(c, page, uid, current, new):
    """Own profile, Change Password. The platform ends every session of the account at once, this one too, so the
    screen returns to the login form."""
    page.goto(f"{c.base}/#User/view/{uid}", wait_until="load")
    page.wait_for_selector('[data-action="changePassword"]', state="attached", timeout=STEP_MS)
    for toggle in page.query_selector_all(".detail-button-container .dropdown-toggle"):
        try:
            toggle.click(timeout=2000)
        except Exception:
            continue
        page.wait_for_timeout(300)
        if page.locator('[data-action="changePassword"]').first.is_visible():
            break
    page.locator('[data-action="changePassword"]').first.click(timeout=STEP_MS)
    for field, value in (("currentPassword", current), ("password", new), ("passwordConfirm", new)):
        page.fill(f'.modal-dialog input[data-name="{field}"]', value)
    page.locator('.modal-dialog button[data-name="change"]').first.click()
    try:
        page.wait_for_selector("#field-userName", timeout=15000)
    except Exception:  # the session is gone either way; the next load shows the login form
        page.goto("about:blank")
        page.goto(c.base + "/#", wait_until="load")
        page.wait_for_selector("#field-userName", timeout=STEP_MS)


def api_token(c, acct):
    """A live session of the account, by API (password and code)."""
    return crm_api.EspoClient(c.base, acct["name"], credentials(acct)).call("GET", "App/user")["token"]


def token_status(c, acct, token):
    import base64
    request = urllib.request.Request(
        c.base.rstrip("/") + "/api/v1/App/user",
        headers={"Espo-Authorization": base64.b64encode(f"{acct['name']}:{token}".encode()).decode(),
                 "Espo-Authorization-By-Token": "true"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status
    except urllib.error.HTTPError as err:
        return err.code


def j8_generate_for_new_user(c):
    if open_screen(c, "User/create", "button[data-action=save]") == "denied":
        return "not offered", "User", None, None
    generated_in_form(c)
    c.page.goto("about:blank")  # nothing is saved, and no screen keeps the password
    return "performed", "User", None, None


def j8_create_user_generated(c):
    if open_screen(c, "User/create", "button[data-action=save]") == "denied":
        return "not offered", "User", None, None
    uname = f"br-gen-{slug(c)}-{c.tag}"
    c.page.fill('input[data-name="userName"]', uname)
    c.page.fill('input[data-name="lastName"]', "Generated")
    temporary = generated_in_form(c)
    result, rid = save(c, "User")
    if result != "performed":
        return result, "User", None, None
    c.fx["generated"] = {"name": uname, "id": rid, "temporary": temporary}
    return "performed", "User", rid, {"userName": uname, "passwordChangeRequired": True}


def j8_first_sign_in_change(c):
    acct = c.fx.get("generated") or human_fixture(c, "forced")
    context, page = fresh_page(c)
    try:
        login(page, c.base, acct["name"], acct["temporary"])  # the password alone: no code is asked yet
        page.wait_for_selector('[data-action="proceed"]', timeout=STEP_MS)  # the set-up prompt
        c.shot(page, "restricted")
        for path in ("Account", "User", "Settings", f"Preferences/{acct['id']}"):
            if ajax_status(page, "GET", path) != 403:
                raise RuntimeError(f"a restricted account reached {path.split('/')[0]}")
        secret = enrol_in_dialog(page, acct["temporary"])
        if ajax_status(page, "GET", f"Preferences/{acct['id']}") != 403:
            raise RuntimeError("the account was cleared by the authenticator alone")
        own = account_setup.strong_password(16)
        core.note_secret(own)
        change_own_password(c, page, acct["id"], acct["temporary"], own)
        c.shot(page, "signed-out-after-change")
        acct.update(password=own, secret=secret)
        login(page, c.base, acct["name"], credentials(acct))  # now the password and the code
        page.wait_for_selector("#main", timeout=STEP_MS)
        if ajax_status(page, "GET", f"Preferences/{acct['id']}") != 200:
            raise RuntimeError("the set-up account is still restricted")
        c.shot(page, "signed-in")
    finally:
        context.close()
    return "performed", "User", acct["id"], {"passwordChangeRequired": False}


def j8_reset_ends_sessions(c):
    target = c.fx.get("generated") or human_fixture(c, "reset", onboard=True)
    if open_screen(c, f"User/edit/{target['id']}", "button[data-action=save]") == "denied":
        return "not offered", "User", None, None
    token = api_token(c, target)  # a live session of the account, which the reset must end
    if token_status(c, target, token) != 200:
        raise RuntimeError("the session to be ended was not usable")
    temporary = generated_in_form(c)
    c.page.click("button[data-action=save]")
    result, rid = outcome(c.page, "User", target["id"])
    if result != "performed":
        return result, "User", None, None
    if token_status(c, target, token) != 401:
        raise RuntimeError("an earlier session survived the reset")
    old = crm_api.EspoClient(c.base, target["name"], credentials(target))
    try:
        old.call("GET", "App/user")
        raise RuntimeError("the old password still signs in")
    except crm_api.ApiError as err:
        if err.status != 401:
            raise
    target["temporary"] = temporary
    c.page.goto("about:blank")
    return "performed", "User", target["id"], {"passwordChangeRequired": True}


def j8_second_factor(c):
    acct = human_fixture(c, "tfa", onboard=True)
    context, page = fresh_page(c)
    try:
        page.goto(c.base + "/#", wait_until="load")
        page.fill("#field-userName", acct["name"])
        page.fill("#field-password", acct["password"])
        page.press("#field-password", "Enter")
        page.wait_for_selector("#field-code", timeout=STEP_MS)  # the password alone is not a sign-in
        c.shot(page, "code-asked")
        wrong = totp.code(acct["secret"], now=time.time() + 7200)
        page.fill("#field-code", wrong)
        page.press("#field-code", "Enter")
        page.wait_for_timeout(1500)
        if page.locator("#main").count() or not page.locator("#field-code").count():
            raise RuntimeError("a wrong code signed in")
        page.fill("#field-code", totp.code(acct["secret"]))
        page.press("#field-code", "Enter")
        page.wait_for_selector("#login", state="detached", timeout=STEP_MS)
        page.wait_for_selector("#main", timeout=STEP_MS)
        if ajax_status(page, "GET", f"Preferences/{acct['id']}") != 200:
            raise RuntimeError("the account with its code is still restricted")
        c.shot(page, "signed-in")
    finally:
        context.close()
    return "performed", "User", acct["id"], {"passwordChangeRequired": False}


# --- J9 audit (CRM-AUDIT) ----------------------------------------------------------------------------------
# Both user types export business records, delete and restore enquiries, read the change history; security and
# operational logs are administrator-only; the audit records themselves can be neither changed nor deleted. Each step
# that acts counts the business audit records of the acting account before and after, by API as administrator: the
# action must have left exactly one.

def audit_ids(c, kind, record_id=None, actor=True):
    params = {"maxSize": 200, "where[0][type]": "equals", "where[0][attribute]": "kind", "where[0][value]": kind}
    n = 1
    if actor:
        params.update({f"where[{n}][type]": "equals", f"where[{n}][attribute]": "actorName", f"where[{n}][value]": c.user})
        n += 1
    if record_id:
        params.update({f"where[{n}][type]": "equals", f"where[{n}][attribute]": "recordId", f"where[{n}][value]": record_id})
    return {r["id"] for r in c.admin.call("GET", "BusinessAudit", params=params)["list"]}


def exactly_one_new(before, after, what):
    new = after - before
    if len(new) != 1:
        raise RuntimeError(f"{what}: {len(new)} audit records were made, not 1")
    return next(iter(new))


def j9_export(c):
    fixtures(c)
    need(c, "firm")
    before = audit_ids(c, "exportCompleted")
    if not list_open(c, "Account"):
        return "not offered", "Account", None, None
    list_search(c, f"%{c.tag}{slug(c)}")
    p = c.page
    p.check(f"tr[data-id='{c.fx['firm']['id']}'] input.record-checkbox", timeout=STEP_MS)
    open_menu(c, ".actions-button", "a[data-action=follow]")  # V-1
    if not offered(p, "a[data-action=export]"):
        return "not offered", "Account", c.fx["firm"]["id"], None
    click_visible(p, "a[data-action=export]")
    p.wait_for_selector(".modal button[data-name=export]", timeout=STEP_MS)
    # The client starts the download by navigating the page to the file's address; the browser reports that as a
    # failed request when it turns the answer into a download, which no declaration can express. So the navigation
    # is answered "no content" (the page stays where it is) and the file is fetched by the browser's own request
    # context, which holds the same session: it must be delivered whole (200, a real size).
    addresses = []

    def intercept(route):
        addresses.append(route.request.url)
        route.fulfill(status=204)

    p.route("**/?entryPoint=download*", intercept)
    p.click(".modal button[data-name=export]")
    deadline = time.time() + STEP_MS * 2 / 1000
    while not addresses and time.time() < deadline:
        p.wait_for_timeout(250)
    if not addresses:
        raise RuntimeError("the export did not start a download")
    file = p.context.request.get(addresses[0])
    body = file.body()
    if file.status != 200 or len(body) < 50:
        raise RuntimeError(f"the exported file was not delivered whole: {file.status}, {len(body)} bytes")
    exactly_one_new(before, audit_ids(c, "exportCompleted"), "export")
    return "performed", "Account", c.fx["firm"]["id"], None


def j9_enquiry(c, label):
    close = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 86400 * 30))
    owner = c.admin.call("GET", "User", params={"where[0][type]": "equals", "where[0][attribute]": "userName",
                                                "where[0][value]": c.user})["list"][0]["id"]
    return make_record(c, "Opportunity", {"name": name(c, label), "accountId": c.fx["firm"]["id"], "closeDate": close,
                                          "amount": 1000, "amountCurrency": "GBP", "assignedUserId": owner})


def j9_delete_enquiry(c):
    fixtures(c)
    need(c, "firm")
    rid = j9_enquiry(c, "J9Delete")
    before = audit_ids(c, "enquiryDeleted", rid)
    if open_screen(c, f"Opportunity/view/{rid}", ".detail-button-container") == "denied":
        return "not offered", "Opportunity", rid, {"deleted": False}
    p = c.page
    open_menu(c, ".detail-button-container .dropdown-toggle", "[data-action=viewUserAccess]")  # V-1
    if not offered(p, "[data-action=delete]"):
        return "not offered", "Opportunity", rid, {"deleted": False}
    click_visible(p, "[data-action=delete]")
    p.click(".modal [data-name=confirm]")
    observed = outcome_refused(p)
    if observed != "performed":
        return observed, "Opportunity", rid, {"deleted": False}
    exactly_one_new(before, audit_ids(c, "enquiryDeleted", rid), "enquiry deletion")
    return "performed", "Opportunity", rid, {"deleted": True}


def j9_restore_from_audit(c):
    """A deleted enquiry cannot be opened by a standard user, so it is found and restored from its audit record."""
    fixtures(c)
    need(c, "firm")
    rid = j9_enquiry(c, "J9Restore")
    c.admin.call("DELETE", f"Opportunity/{rid}")
    deleted = audit_ids(c, "enquiryDeleted", rid, actor=False)
    if len(deleted) != 1:
        raise RuntimeError("the setup deletion left no single audit record")
    audit = next(iter(deleted))
    before = audit_ids(c, "enquiryRestored", rid)
    if not list_open(c, "BusinessAudit"):
        return "not offered", "Opportunity", rid, {"deleted": True}
    p = c.page
    row = f"tr[data-id='{audit}']"
    p.wait_for_selector(row, timeout=STEP_MS)  # discoverable in the list, newest first
    goto(c, f"BusinessAudit/view/{audit}")
    p.wait_for_selector(".detail-button-container", timeout=STEP_MS)
    settle(c)
    if not offered(p, "[data-action=restoreEnquiry]"):
        return "not offered", "Opportunity", rid, {"deleted": True}
    click_visible(p, "[data-action=restoreEnquiry]")
    p.click(".modal [data-name=confirm]")
    deadline = time.time() + STEP_MS / 1000
    while time.time() < deadline:
        if not c.admin.call("GET", f"Opportunity/{rid}").get("deleted"):
            break
        p.wait_for_timeout(300)
    else:
        return "timeout", "Opportunity", rid, {"deleted": True}
    exactly_one_new(before, audit_ids(c, "enquiryRestored", rid), "enquiry restoration")
    return "performed", "Opportunity", rid, {"deleted": False}


def j9_history(c):
    fixtures(c)
    need(c, "firm", "enquiry")
    put(c, "Account", c.fx["firm"]["id"], {"type": "Tier 2"})  # an audited field, so the history has an entry
    for entity, key in (("Account", "firm"), ("Opportunity", "enquiry")):
        rid = c.fx[key]["id"]
        if open_screen(c, f"{entity}/view/{rid}", ".detail-button-container") == "denied":
            return "not offered", entity, rid, None
        open_menu(c, ".detail-button-container .dropdown-toggle", "[data-action=viewUserAccess]")  # V-1
        if not offered(c.page, "[data-action=viewAuditLog]"):
            return "not offered", entity, rid, None
        click_visible(c.page, "[data-action=viewAuditLog]")
        c.page.wait_for_selector(".modal .record, .modal .list-container", timeout=STEP_MS)
        settle(c)
        if c.page.query_selector(REFUSAL):
            return "refused", entity, rid, None
    return "performed", "Opportunity", c.fx["enquiry"]["id"], None


def j9_security_logs(c):
    """Sign-in records and security events: the administrator reads them, a standard user is turned away."""
    result = open_screen(c, "Admin/authLog", "tr[data-id]")
    return ("performed" if result == "ready" else "not offered"), "AuthLogRecord", None, None


def j9_audit_records_protected(c):
    if not list_open(c, "BusinessAudit"):
        return "not offered", "BusinessAudit", None, None
    rid = c.page.get_attribute("tr[data-id]", "data-id")
    before = snapshot(c, "BusinessAudit", [rid])
    open_screen(c, f"BusinessAudit/view/{rid}", ".detail-button-container")
    p = c.page
    if p.locator(".detail-button-container").first.locator("[data-action=edit]:visible").count():
        raise RuntimeError("an audit record offers Edit")
    if p.locator(".dropdown-toggle:visible").count():
        p.locator(".detail-button-container .dropdown-toggle:visible").first.click(timeout=STEP_MS)
        if offered(p, "[data-action=delete]") or offered(p, "[data-action=edit]"):
            raise RuntimeError("an audit record offers Edit or Remove")
    refuse_direct(c, "BusinessAudit", [rid], before, "DELETE", f"BusinessAudit/{rid}")
    refuse_direct(c, "BusinessAudit", [rid], before, "PUT", f"BusinessAudit/{rid}", {"rowCount": 99})
    return "not offered", "BusinessAudit", rid, None


# --- J10 firm groups (CRM-FG-001) --------------------------------------------------------------------------------
# Both user types manage groups and membership on the screens: create a group, choose it when creating a firm, read
# the Group Members panel, add, move and remove a firm, and see a stale move refused. Writes that no screen offers
# (editing a firm's group, linking from the group, deleting a group) are refused by the server. A group's firms are
# listed on the group's own page, and a contact's GroupID is its primary firm's group.

def fg_group(c, label):
    n = name(c, label)
    return {"id": make_record(c, "FirmGroup", {"name": n}), "name": n}


def fg_firm(c, label, group=None, parent=None):
    n = name(c, label)
    data = {"name": n}
    if group:
        data["firmGroupId"] = group["id"]
    if parent:
        data["parentId"] = parent["id"]
    return {"id": make_record(c, "Account", data), "name": n}


def fg_of(c, firm):
    return c.admin.call("GET", f"Account/{firm['id']}").get("firmGroupId")


def fg_audits(c, firm):
    return c.admin.call("GET", "IdentityAudit", params={
        "maxSize": 50, "where[0][type]": "equals", "where[0][attribute]": "recordId", "where[0][value]": firm["id"],
        "where[1][type]": "equals", "where[1][attribute]": "relationship", "where[1][value]": "firmGroup"})["total"]


def fg_open_firm(c, firm):
    if open_screen(c, f"Account/view/{firm['id']}", ".panel[data-name=groupMembers] .fg-head, "
                                                    ".panel[data-name=groupMembers] .fg-state") == "denied":
        return False
    try:
        c.page.wait_for_selector(".panel[data-name=groupMembers] .fg-head", timeout=STEP_MS)
    except Exception:
        html = c.page.evaluate("""() => { const all = Array.from(document.querySelectorAll('.panel[data-name]')).map(
                e => e.getAttribute('data-name') + '=' + e.getAttribute('data-tab') + (e.className.includes('tab-hidden') ? 'H' : ''));
            const t = document.querySelector('.tabs');
            return all.join(' ; ') + ' | tabs=' + (t ? t.innerText.replace(/\\s+/g, ' ').slice(0, 120) : 'none'); }""")
        raise RuntimeError("the Group Members panel did not show: " + html)
    settle(c)
    return True


def fg_confirm(c):
    c.page.locator(".modal:visible [data-name=confirm]").first.click(timeout=STEP_MS)


def fg_wait_group(c, firm, expected):
    deadline = time.time() + STEP_MS / 1000
    while time.time() < deadline:
        if fg_of(c, firm) == expected:
            return True
        c.page.wait_for_timeout(300)
    return False


def fg_pick(c, group):
    """The group picker dialog: search by name and choose the row."""
    p = c.page
    p.wait_for_selector(".modal tr[data-id]", timeout=STEP_MS)
    settle(c)
    with p.expect_response(lambda r: r.request.method == "GET" and "textFilter" in r.url, timeout=STEP_MS):
        p.fill(".modal input[data-name=textFilter]", group["name"])
        p.press(".modal input[data-name=textFilter]", "Enter")
    settle(c)
    p.locator(f".modal tr[data-id='{group['id']}'] a[data-action=select], "
              f".modal tr[data-id='{group['id']}'] a.link").first.click(timeout=STEP_MS)


def j10_create_group(c):
    n = name(c, "Group")
    if create_screen(c, "FirmGroup") == "denied":
        return "not offered", "FirmGroup", None, None
    c.page.fill(".field[data-name=name] input", n)
    observed, rid = save(c, "FirmGroup")
    if observed == "performed":
        record = c.admin.call("GET", f"FirmGroup/{rid}")
        if (record["identityStatus"], record["name"]) != ("active", n):
            raise RuntimeError("the new group is not active or not named as typed")
    return observed, "FirmGroup", rid, {"name": n}


def j10_create_firm_in_group(c):
    g = fg_group(c, "CreateGroup")
    n = name(c, "FirmInGroup")
    if create_screen(c, "Account") == "denied":
        return "not offered", "Account", None, None
    c.page.fill(".field[data-name=name] input", n)
    choose(c.page, ".field[data-name=firmGroup]", g["name"])
    observed, rid = save(c, "Account")
    if observed == "performed":
        if c.admin.call("GET", f"Account/{rid}").get("firmGroupId") != g["id"]:
            raise RuntimeError("the firm was not created in the chosen group")
        if fg_audits(c, {"id": rid}) != 1:
            raise RuntimeError("the creation in a group left no single audit record")
    return observed, "Account", rid, {"name": n}


def j10_group_members_panel(c):
    g = fg_group(c, "PanelGroup")
    a, b = fg_firm(c, "PanelA", g), fg_firm(c, "PanelB", g)
    fg_firm(c, "PanelAlone")
    if not fg_open_firm(c, a):
        return "not offered", "Account", a["id"], None
    p = c.page
    link = p.locator(".panel[data-name=groupMembers] .fg-group-link").first
    if link.inner_text().strip() != g["name"] or f"FirmGroup/view/{g['id']}" not in (link.get_attribute("href") or ""):
        raise RuntimeError("the panel does not name and link the firm's group")
    rows = p.locator(".panel[data-name=groupMembers] tr.fg-peer")
    if [rows.nth(i).get_attribute("data-id") for i in range(rows.count())] != [b["id"]]:
        raise RuntimeError("the panel does not list exactly the other member")
    if "1 other firm" not in p.locator(".panel[data-name=groupMembers] .fg-count").inner_text():
        raise RuntimeError("the panel does not count the other members")
    c.shot(p, "firm-panel")
    # the group's own page lists both members
    if open_screen(c, f"FirmGroup/view/{g['id']}", ".panel[data-name=members]") == "denied":
        return "not offered", "FirmGroup", g["id"], None
    p.wait_for_selector(f".panel[data-name=members] tr[data-id='{a['id']}']", timeout=STEP_MS)
    p.wait_for_selector(f".panel[data-name=members] tr[data-id='{b['id']}']", timeout=STEP_MS)
    settle(c)
    for sel in ("[data-action=create]", "[data-action=selectRelated]", "[data-action=unlinkRelated]",
                "[data-action=removeRelated]"):
        if offered(p, f".panel[data-name=members] {sel}"):
            raise RuntimeError(f"the group's member list offers {sel}")
    c.shot(p, "group-page")
    return "performed", "FirmGroup", g["id"], None


def j10_remove_from_group(c):
    g = fg_group(c, "RemoveGroup")
    a, b = fg_firm(c, "RemoveA", g), fg_firm(c, "RemoveB", g)
    before = fg_audits(c, a)
    if not fg_open_firm(c, a):
        return "not offered", "Account", a["id"], None
    p = c.page
    if not offered(p, ".panel[data-name=groupMembers] [data-action=fgRemove]"):
        return "not offered", "Account", a["id"], None
    click_visible(p, ".panel[data-name=groupMembers] [data-action=fgRemove]")
    fg_confirm(c)
    if not fg_wait_group(c, a, None):
        return "timeout", "Account", a["id"], None
    p.wait_for_selector(".panel[data-name=groupMembers] .fg-none", timeout=STEP_MS)
    if fg_audits(c, a) != before + 1:
        raise RuntimeError("the removal did not leave exactly one audit record")
    if fg_of(c, b) != g["id"]:
        raise RuntimeError("the other member was changed")
    # the last member sees the empty state
    fg_open_firm(c, b)
    p.wait_for_selector(".panel[data-name=groupMembers] .fg-empty", timeout=STEP_MS)
    c.shot(p, "empty-state")
    return "performed", "Account", a["id"], None


def j10_add_to_group(c):
    g = fg_group(c, "AddGroup")
    fg_firm(c, "AddPeer", g)
    a = fg_firm(c, "AddA")
    before = fg_audits(c, a)
    if not fg_open_firm(c, a):
        return "not offered", "Account", a["id"], None
    p = c.page
    p.wait_for_selector(".panel[data-name=groupMembers] .fg-none", timeout=STEP_MS)
    if not offered(p, ".panel[data-name=groupMembers] [data-action=fgAdd]"):
        return "not offered", "Account", a["id"], None
    click_visible(p, ".panel[data-name=groupMembers] [data-action=fgAdd]")
    fg_pick(c, g)
    fg_confirm(c)
    if not fg_wait_group(c, a, g["id"]):
        return "timeout", "Account", a["id"], None
    p.wait_for_selector(".panel[data-name=groupMembers] tr.fg-peer", timeout=STEP_MS)
    if fg_audits(c, a) != before + 1:
        raise RuntimeError("the addition did not leave exactly one audit record")
    return "performed", "Account", a["id"], None


def j10_move_between_groups(c):
    g1, g2 = fg_group(c, "MoveFrom"), fg_group(c, "MoveTo")
    a = fg_firm(c, "MoveA", g1)
    before = fg_audits(c, a)
    if not fg_open_firm(c, a):
        return "not offered", "Account", a["id"], None
    p = c.page
    if not offered(p, ".panel[data-name=groupMembers] [data-action=fgChange]"):
        return "not offered", "Account", a["id"], None
    click_visible(p, ".panel[data-name=groupMembers] [data-action=fgChange]")
    fg_pick(c, g2)
    fg_confirm(c)
    if not fg_wait_group(c, a, g2["id"]):
        return "timeout", "Account", a["id"], None
    if fg_audits(c, a) != before + 1:
        raise RuntimeError("the move did not leave exactly one audit record")
    return "performed", "Account", a["id"], None


def j10_stale_move_refused(c):
    """Someone else moves the firm while this screen is open: the move from the stale screen changes nothing."""
    g1, g2 = fg_group(c, "StaleFrom"), fg_group(c, "StaleTo")
    a = fg_firm(c, "StaleA", g1)
    if not fg_open_firm(c, a):
        return "not offered", "Account", a["id"], None
    p = c.page
    if not offered(p, ".panel[data-name=groupMembers] [data-action=fgRemove]"):
        return "not offered", "Account", a["id"], None
    c.admin.call("POST", "Account/action/moveToGroup",
                 data={"id": a["id"], "expectedGroupId": g1["id"], "groupId": g2["id"]})
    before = fg_audits(c, a)
    click_visible(p, ".panel[data-name=groupMembers] [data-action=fgRemove]")
    fg_confirm(c)
    try:
        p.get_by_text("changed by someone else").first.wait_for(state="visible", timeout=STEP_MS)
    except Exception:
        return "timeout", "Account", a["id"], None
    if fg_of(c, a) != g2["id"] or fg_audits(c, a) != before:
        raise RuntimeError("a refused stale move changed the firm or left an audit record")
    return "refused", "Account", a["id"], None


def j10_contact_group(c):
    g = fg_group(c, "ContactGroup")
    a = fg_firm(c, "ContactFirm", g)
    contact = make_record(c, "Contact", {"firstName": "Browser", "lastName": f"BRG{c.tag}{slug(c)}",
                                         "accountsIds": [a["id"]]})
    if open_screen(c, f"Contact/view/{contact}", ".detail-button-container") == "denied":
        return "not offered", "Contact", contact, None
    p = c.page
    p.wait_for_selector(".field[data-name=groupName]", timeout=STEP_MS)
    settle(c)
    if g["name"] not in p.locator(".field[data-name=groupName]").inner_text() or \
            g["id"] not in p.locator(".field[data-name=groupId]").inner_text():
        raise RuntimeError("the contact does not show its primary firm's group")
    stored = c.admin.call("GET", f"Contact/{contact}")
    if "firmGroupId" in stored:
        raise RuntimeError("the contact carries a stored group")
    c.shot(p, "contact-group")
    return "performed", "Contact", contact, None


def j10_direct_writes_refused(c):
    g = fg_group(c, "DirectGroup")
    a, other = fg_firm(c, "DirectA", g), fg_firm(c, "DirectOther")
    before = snapshot(c, "Account", [a["id"], other["id"]])
    refuse_direct(c, "Account", [a["id"], other["id"]], before, "PUT", f"Account/{a['id']}", {"firmGroupId": None})
    refuse_direct(c, "Account", [a["id"], other["id"]], before, "PUT", f"Account/{other['id']}",
                  {"firmGroupId": g["id"]})
    refuse_direct(c, "Account", [a["id"], other["id"]], before, "POST", f"FirmGroup/{g['id']}/members",
                  {"id": other["id"]})
    refuse_direct(c, "Account", [a["id"], other["id"]], before, "DELETE", f"FirmGroup/{g['id']}/members",
                  {"id": a["id"]})
    refuse_direct(c, "Account", [a["id"], other["id"]], before, "PUT", f"FirmGroup/{g['id']}",
                  {"membersIds": [other["id"]]})
    return "not offered", "Account", a["id"], None


def j10_group_not_deletable(c):
    g = fg_group(c, "KeepGroup")
    before = snapshot(c, "FirmGroup", [g["id"]])
    if open_screen(c, f"FirmGroup/view/{g['id']}", ".detail-button-container") == "denied":
        return "not offered", "FirmGroup", g["id"], None
    p = c.page
    if p.locator(".dropdown-toggle:visible").count():
        p.locator(".detail-button-container .dropdown-toggle:visible").first.click(timeout=STEP_MS)
    if offered(p, "[data-action=delete]") or offered(p, "[data-action=merge]"):
        raise RuntimeError("a group offers Remove or Merge")
    refuse_direct(c, "FirmGroup", [g["id"]], before, "DELETE", f"FirmGroup/{g['id']}")
    return "not offered", "FirmGroup", g["id"], None


def j10_graph_and_panels_preserved(c):
    """Group membership is separate from the head office and branch relationship: moving a head office changes
    nothing about its branches (the branches panel itself is the usability work that follows)."""
    g = fg_group(c, "GraphGroup")
    head = fg_firm(c, "GraphHead")
    branch = fg_firm(c, "GraphBranch", parent=head)
    shape = lambda: {k: (v.get("parentId"), v.get("successorId"), v.get("identityStatus"))
                     for k, v in ((r, c.admin.call("GET", f"Account/{r}")) for r in (head["id"], branch["id"]))}
    before = shape()
    if not fg_open_firm(c, head):
        return "not offered", "Account", head["id"], None
    p = c.page
    p.wait_for_selector(".panel[data-name=groupMembers]", timeout=STEP_MS)
    if not offered(p, ".panel[data-name=groupMembers] [data-action=fgAdd]"):
        return "not offered", "Account", head["id"], None
    click_visible(p, ".panel[data-name=groupMembers] [data-action=fgAdd]")
    fg_pick(c, g)
    fg_confirm(c)
    if not fg_wait_group(c, head, g["id"]):
        return "timeout", "Account", head["id"], None
    if shape() != before:
        raise RuntimeError("a group move changed the parent, successor or status of a firm")
    if fg_of(c, branch) is not None:
        raise RuntimeError("a branch took its head office's group")
    return "performed", "Account", head["id"], None


# --- J11 contact and firm workflow (CRM-UX-001) -------------------------------------------------------------------

def ux_firm(c, label, postcode=None, group=None, parent=None, full_name=None):
    n = full_name or name(c, label)
    data = {"name": n}
    if postcode:
        data["billingAddressPostalCode"] = postcode
    if group:
        data["firmGroupId"] = group["id"]
    if parent:
        data["parentId"] = parent["id"]
    return {"id": make_record(c, "Account", data), "name": n}


def ux_find(c, entity, field, value):
    rows = c.admin.call("GET", entity, params={"maxSize": 5, "where[0][type]": "equals", "where[0][attribute]": field,
                                               "where[0][value]": value})["list"]
    if len(rows) != 1:
        raise RuntimeError(f"expected one {entity} with {field}={value}, found {len(rows)}")
    return rows[0]


def ux_modals(c, count):
    c.page.wait_for_function(f"document.querySelectorAll('.modal-dialog').length === {count}", timeout=STEP_MS)


def ux_modal(c):
    return c.page.locator(".modal-dialog").last


def ux_suggestions(c, expected):
    """The visible suggestions of the open search box, once there are `expected` of them."""
    deadline = time.time() + STEP_MS / 1000
    texts = []
    while time.time() < deadline:
        texts = [t.inner_text() for t in c.page.locator(".autocomplete-suggestion:visible").all()]
        if len(texts) == expected:
            return texts
        c.page.wait_for_timeout(250)
    raise RuntimeError(f"expected {expected} suggestions, saw {texts}")


def ux_contact_form(c, last):
    if create_screen(c, "Contact") == "denied":
        return False
    c.page.fill("input[data-name=firstName]", "Browser")
    c.page.fill("input[data-name=lastName]", last)
    return True


def j11_search_existing_firm(c):
    """New Contact: two firms with the same name are told apart by postcode, branch and group in the search."""
    g = fg_group(c, "UxGroup")
    head = ux_firm(c, "UxHead", "AB1 2CD")
    shared = name(c, "UxSimilar")
    ux_firm(c, None, "AB1 2CD", parent=head, full_name=shared)
    b = ux_firm(c, None, "ZZ9 9ZZ", group=g, full_name=shared)
    # A superseded firm of the same name is not offered (only active firms are).
    old = ux_firm(c, None, "SS1 1SS", full_name=shared)
    put(c, "Account", old["id"], {"identityStatus": "superseded", "successorId": b["id"]})
    last = f"BRSearch{c.tag}{slug(c)}"
    if not ux_contact_form(c, last):
        return "not offered", "Contact", None, None
    p = c.page
    p.fill(".field[data-name=accounts] input.main-element", shared)
    texts = ux_suggestions(c, 2)
    if any("SS1 1SS" in t for t in texts):
        raise RuntimeError("the firm search offered a superseded firm")
    plain = [t for t in texts if "AB1 2CD" in t]
    grouped = [t for t in texts if "ZZ9 9ZZ" in t]
    if len(plain) != 1 or len(grouped) != 1 or f"Branch of {head['name']}" not in plain[0] or "No group" not in plain[0] \
            or "Not a branch" not in grouped[0] or f"Group: {g['name']}" not in grouped[0]:
        raise RuntimeError(f"the firm search does not tell similarly named firms apart: {texts}")
    p.locator(".autocomplete-suggestion:visible").filter(has_text="ZZ9 9ZZ").first.click(timeout=STEP_MS)
    p.wait_for_selector(f".field[data-name=accounts] .list-group-item[data-id='{b['id']}']", timeout=STEP_MS)
    observed, rid = save(c, "Contact")
    if observed == "performed" and c.admin.call("GET", f"Contact/{rid}").get("groupId") != g["id"]:
        raise RuntimeError("the contact did not show the group of the firm chosen from the search")
    return observed, "Contact", rid, {"lastName": last, "accountId": b["id"], "accountsIds": [b["id"]]}


def ux_new_firm_in_modal(c, label, mode):
    """New Contact, firm missing: create it in a window over the form (what was typed is kept), choose its group
    (a new one, an existing one, or none), return to the form with the firm selected, save the contact."""
    p = c.page
    last = f"BR{label}{c.tag}{slug(c)}"
    firm_name = name(c, label + "Firm")
    existing = fg_group(c, label + "Group") if mode == "existing-group" else None
    if not ux_contact_form(c, last):
        return "not offered", "Contact", None, None
    p.fill(".field[data-name=accounts] input.main-element", firm_name)
    p.wait_for_timeout(800)
    p.locator(".field[data-name=accounts] [data-action=createLink]:visible").first.click(timeout=STEP_MS)
    ux_modals(c, 1)
    m = ux_modal(c)
    m.locator("input[data-name=name]").wait_for(timeout=STEP_MS)
    if m.locator("input[data-name=name]").input_value() != firm_name:
        raise RuntimeError("the new-firm window did not carry the typed name")
    m.locator("input[data-name=billingAddressPostalCode]").fill("QQ1 1QQ")
    group_name = None
    if mode == "new-group":
        group_name = name(c, label + "NewGroup")
        m.locator(".field[data-name=firmGroup] [data-action=createLink]").first.click(timeout=STEP_MS)
        ux_modals(c, 2)
        note = ux_modal(c).locator(".field[data-name=permanenceNote]").inner_text()
        if "permanent" not in note or "never deleted" not in note or "cancel" not in note:
            raise RuntimeError("the new-group window does not say that a saved group is permanent")
        ux_modal(c).locator("input[data-name=name]").fill(group_name)
        ux_modal(c).locator("button[data-name=save]").click(timeout=STEP_MS)
        ux_modals(c, 1)
        if ux_modal(c).locator("input[data-name=firmGroupName]").input_value() != group_name:
            raise RuntimeError("the new group was not selected in the firm window")
    elif mode == "existing-group":
        group_name = existing["name"]
        choose(p, ".modal-dialog .field[data-name=firmGroup]", group_name)
    ux_modal(c).locator("button[data-name=save]").click(timeout=STEP_MS)
    ux_modals(c, 0)
    if p.locator("input[data-name=lastName]").input_value() != last:
        raise RuntimeError("creating the firm lost what was already entered on the contact")
    p.wait_for_selector(f".field[data-name=accounts] .list-group-item:has-text('{firm_name}')", timeout=STEP_MS)
    observed, rid = save(c, "Contact")
    firm = ux_find(c, "Account", "name", firm_name)
    if firm.get("firmGroupName") != group_name or firm.get("billingAddressPostalCode") != "QQ1 1QQ":
        raise RuntimeError("the firm made in the window has the wrong group or postcode")
    if mode == "existing-group" and firm.get("firmGroupId") != existing["id"]:
        raise RuntimeError("the firm was not put in the chosen group")
    return observed, "Contact", rid, {"lastName": last, "accountId": firm["id"], "accountsIds": [firm["id"]]}


def j11_new_firm_new_group(c):
    return ux_new_firm_in_modal(c, "UxA", "new-group")


def j11_new_firm_existing_group(c):
    return ux_new_firm_in_modal(c, "UxB", "existing-group")


def j11_new_firm_independent(c):
    return ux_new_firm_in_modal(c, "UxC", "independent")


def j11_duplicate_firm_in_modal(c):
    """A firm that would duplicate another (same name and postcode) is offered the platform's duplicate check, and
    nothing is created until it is confirmed."""
    existing = ux_firm(c, "UxDup", "DU1 1UP")
    last = f"BRDup{c.tag}{slug(c)}"
    if not ux_contact_form(c, last):
        return "not offered", "Contact", None, None
    p = c.page
    p.fill(".field[data-name=accounts] input.main-element", existing["name"])
    p.wait_for_timeout(800)
    p.locator(".field[data-name=accounts] [data-action=createLink]:visible").first.click(timeout=STEP_MS)
    ux_modals(c, 1)
    ux_modal(c).locator("input[data-name=billingAddressPostalCode]").fill("DU1 1UP")
    ux_modal(c).locator("button[data-name=save]").click(timeout=STEP_MS)
    ux_modals(c, 2)
    try:
        p.get_by_text("might already exist").first.wait_for(state="visible", timeout=STEP_MS)
    except Exception:
        return "timeout", "Contact", None, None
    ux_modal(c).locator("button[data-name=cancel]").click(timeout=STEP_MS)
    ux_modals(c, 1)
    ux_modal(c).locator("button[data-name=cancel]").click(timeout=STEP_MS)
    ux_modals(c, 0)
    if len(c.admin.call("GET", "Account", params={"maxSize": 5, "where[0][type]": "equals", "where[0][attribute]": "name",
                                                  "where[0][value]": existing["name"]})["list"]) != 1:
        raise RuntimeError("a duplicate firm was created without being confirmed")
    return "refused", "Contact", None, None


def j11_contact_from_firm_page(c):
    """A contact created from its firm's page belongs to that firm (the same FirmID), as before."""
    firm = ux_firm(c, "UxFromFirm", "FR1 1FR")
    last = f"BRFromFirm{c.tag}{slug(c)}"
    if account_tab(c, firm["id"]) == "denied":
        return "not offered", "Contact", None, None
    p = c.page
    p.wait_for_selector(".panel[data-name=contacts]", timeout=STEP_MS)
    p.locator(".panel[data-name=contacts] [data-action=createRelated]:visible").first.click(timeout=STEP_MS)
    ux_modals(c, 1)
    ux_modal(c).locator("input[data-name=lastName]").fill(last)
    ux_modal(c).locator("button[data-name=save]").click(timeout=STEP_MS)
    ux_modals(c, 0)
    contact = ux_find(c, "Contact", "lastName", last)
    p.wait_for_selector(panel_row("contacts", contact["id"]), timeout=STEP_MS)
    return "performed", "Contact", contact["id"], {"accountId": firm["id"], "accountsIds": [firm["id"]]}


def ux_edit_contact(c, contact_id):
    return open_screen(c, f"Contact/edit/{contact_id}", "button[data-action=save]")


def ux_confirm_text(c):
    d = c.page.locator(".dialog-confirm:visible").first
    d.wait_for(state="visible", timeout=STEP_MS)
    return d.inner_text()


def j11_confirm_primary_replacement(c):
    """The primary firm of a contact is replaced only after a confirmation that names the firms: by Set Primary
    (cancel keeps it, confirm replaces it) and by removing the primary firm while another remains."""
    f1, f2 = ux_firm(c, "UxPrimA"), ux_firm(c, "UxPrimB")
    last = f"BRPrimary{c.tag}{slug(c)}"
    cid = make_record(c, "Contact", {"firstName": "Browser", "lastName": last, "accountsIds": [f1["id"], f2["id"]],
                                     "accountId": f1["id"]})
    p = c.page
    item2 = f".field[data-name=accounts] .list-group-item[data-id='{f2['id']}']"
    if ux_edit_contact(c, cid) == "denied":
        return "not offered", "Contact", cid, None
    p.click(f"{item2} .dropdown-toggle", timeout=STEP_MS)
    click_visible(p, f"{item2} [data-action=setPrimary]")
    text = ux_confirm_text(c)
    if f1["name"] not in text or f2["name"] not in text:
        raise RuntimeError(f"the confirmation does not name both firms: {text}")
    p.locator(".dialog-confirm:visible button[data-name=cancel]").first.click(timeout=STEP_MS)
    settle(c)
    p.click(f"{item2} .dropdown-toggle", timeout=STEP_MS)
    if p.locator(f"{item2} li.set-primary-list-item.hidden").count():
        raise RuntimeError("cancelling the confirmation still changed the primary firm")
    click_visible(p, f"{item2} [data-action=setPrimary]")
    ux_confirm_text(c)
    p.locator(".dialog-confirm:visible button[data-name=confirm]").first.click(timeout=STEP_MS)
    settle(c)
    observed, _ = save(c, "Contact", cid)
    if observed != "performed" or c.admin.call("GET", f"Contact/{cid}").get("accountId") != f2["id"]:
        raise RuntimeError("the confirmed replacement of the primary firm was not stored")
    if ux_edit_contact(c, cid) == "denied":
        return "not offered", "Contact", cid, None
    p.click(f"{item2} [data-action=clearLink]", timeout=STEP_MS)
    text = ux_confirm_text(c)
    if "Removing it makes" not in text or f1["name"] not in text:
        raise RuntimeError(f"removing the primary firm was not confirmed with the new primary named: {text}")
    p.locator(".dialog-confirm:visible button[data-name=confirm]").first.click(timeout=STEP_MS)
    settle(c)
    observed, _ = save(c, "Contact", cid)
    return observed, "Contact", cid, {"accountId": f1["id"], "accountsIds": [f1["id"]]} if observed == "performed" else None


def j11_branches_panel_create(c):
    """The branches panel lists a firm's branches, offers Create (the head office is preset) and offers neither
    Select nor Unlink nor Remove."""
    head = ux_firm(c, "UxBrHead", "BR1 1BR")
    old = ux_firm(c, "UxBrOld", parent=head)
    n = name(c, "UxBrNew")
    if account_tab(c, head["id"]) == "denied":
        return "not offered", "Account", head["id"], None
    p = c.page
    panel = ".panel[data-name=branches]"
    p.wait_for_selector(f"{panel} tr[data-id='{old['id']}']", timeout=STEP_MS)
    if p.locator(f"{panel} [data-action=selectRelated]").count() or p.locator(f"{panel} [data-action=unlinkRelated]").count() \
            or p.locator(f"{panel} [data-action=removeRelated]").count():
        raise RuntimeError("the branches panel offers Select, Unlink or Remove, which decision D1 leaves out")
    p.locator(f"{panel} [data-action=createRelated]:visible").first.click(timeout=STEP_MS)
    ux_modals(c, 1)
    m = ux_modal(c)
    if head["name"] not in m.locator(".field[data-name=parent], .cell[data-name=parent]").first.inner_text():
        raise RuntimeError("the new branch window does not show its head office")
    m.locator("input[data-name=name]").fill(n)
    m.locator("input[data-name=billingAddressPostalCode]").fill("BR2 2BR")
    m.locator("button[data-name=save]").click(timeout=STEP_MS)
    ux_modals(c, 0)
    branch = ux_find(c, "Account", "name", n)
    p.wait_for_selector(f"{panel} tr[data-id='{branch['id']}']", timeout=STEP_MS)
    return "performed", "Account", branch["id"], {"name": n, "parentId": head["id"]}


def j11_two_tabs(c):
    """The firm screen has two tabs, Overview (the group, the stream) and Account (branches, contacts, enquiries)."""
    firm = ux_firm(c, "UxTabs")
    if open_screen(c, f"Account/view/{firm['id']}", ".detail-button-container") == "denied":
        return "not offered", "Account", firm["id"], None
    p = c.page
    p.wait_for_selector(".panel[data-name=groupMembers]", timeout=STEP_MS)
    labels = [" ".join(t.inner_text().split()) for t in p.locator("button[data-tab]:visible").all()]
    if labels != ["Overview", "Account"]:
        raise RuntimeError(f"the firm screen tabs are {labels}")
    p.locator("button[data-tab]").filter(has_text="Account").first.click(timeout=STEP_MS)
    settle(c)
    for panel in ("branches", "contacts", "opportunities", "documents"):
        p.wait_for_selector(f".panel[data-name={panel}]:visible", timeout=STEP_MS)
    return "performed", "Account", firm["id"], {"id": firm["id"]}


def j11_add_many_to_group(c):
    """Several firms are added to a group in one go; each is moved by its own guarded request and has its own
    audit record; a firm from another group is confirmed first."""
    g, other = fg_group(c, "AddManyGroup"), fg_group(c, "AddManyOther")
    shared = name(c, "AddMany")
    a = ux_firm(c, None, "AM1 1AM", full_name=shared)
    b = ux_firm(c, None, "AM2 2AM", group=other, full_name=shared)
    d = ux_firm(c, None, "AM3 3AM", full_name=shared)
    firms = (a, b, d)
    before = {f["id"]: fg_audits(c, f) for f in firms}
    if open_screen(c, f"FirmGroup/view/{g['id']}", ".panel[data-name=members]") == "denied":
        return "not offered", "FirmGroup", g["id"], None
    p = c.page
    if not offered(p, ".panel[data-name=members] [data-action=addFirms]"):
        return "not offered", "FirmGroup", g["id"], None
    click_visible(p, ".panel[data-name=members] [data-action=addFirms]")
    p.wait_for_selector(".modal input[data-name=textFilter]", timeout=STEP_MS)
    settle(c)
    with p.expect_response(lambda r: r.request.method == "GET" and "textFilter" in r.url, timeout=STEP_MS):
        p.fill(".modal input[data-name=textFilter]", shared)
        p.press(".modal input[data-name=textFilter]", "Enter")
    settle(c)
    for f in firms:
        p.locator(f".modal tr[data-id='{f['id']}'] input.record-checkbox").check(timeout=STEP_MS)
    p.locator(".modal button[data-name=select]").first.click(timeout=STEP_MS)
    text = ux_confirm_text(c)
    if "Add 3 firms" not in text or other["name"] not in text or "will be moved" not in text:
        raise RuntimeError(f"the confirmation does not name the firm that is moved, and its group: {text}")
    p.locator(".dialog-confirm:visible button[data-name=confirm]").first.click(timeout=STEP_MS)
    p.get_by_text("3 of 3 firms added").first.wait_for(state="visible", timeout=STEP_MS)
    for f in firms:
        if fg_of(c, f) != g["id"]:
            raise RuntimeError("a chosen firm was not added to the group")
        if fg_audits(c, f) != before[f["id"]] + 1:
            raise RuntimeError("a move did not leave exactly one audit record of its own")
    return "performed", "FirmGroup", g["id"], {"name": g["name"]}


def j11_lists_group_column_and_filter(c):
    """The firm list shows a Group column and can be filtered by group; the contact list shows the group."""
    g = fg_group(c, "ListGroup")
    inn = ux_firm(c, "ListIn", group=g)
    out = ux_firm(c, "ListOut")
    if not list_open(c, "Account"):
        return "not offered", "Account", None, None
    p = c.page
    headers = [" ".join(h.inner_text().split()) for h in p.locator("table.table th").all()]
    if "Group" not in headers:
        raise RuntimeError(f"the firm list has no Group column: {headers}")
    p.locator(".add-filter-button").first.click(timeout=STEP_MS)
    p.locator("a[data-action=addFilter][data-name=firmGroup]").first.click(timeout=STEP_MS)
    p.fill(".filter[data-name=firmGroup] input[data-name=firmGroupName]", g["name"])
    p.locator(".autocomplete-suggestion:visible").filter(has_text=g["name"]).first.click(timeout=STEP_MS)
    with p.expect_response(lambda r: r.request.method == "GET" and "where" in r.url, timeout=STEP_MS):
        p.locator("button[data-action=search]").first.click(timeout=STEP_MS)
    settle(c)
    p.wait_for_selector(f"tr[data-id='{inn['id']}']", timeout=STEP_MS)
    if p.locator(f"tr[data-id='{out['id']}']").count():
        raise RuntimeError("the group filter listed a firm that is not in the group")
    contact = make_record(c, "Contact", {"firstName": "Browser", "lastName": f"BRList{c.tag}{slug(c)}",
                                         "accountsIds": [inn["id"]], "accountId": inn["id"]})
    if not list_open(c, "Contact"):
        return "not offered", "Contact", None, None
    headers = [" ".join(h.inner_text().split()) for h in p.locator("table.table th").all()]
    if "Group" not in headers:
        raise RuntimeError(f"the contact list has no Group column: {headers}")
    list_search(c, f"BRList{c.tag}{slug(c)}")
    p.wait_for_selector(f"tr[data-id='{contact}']", timeout=STEP_MS)
    if g["name"] not in p.locator(f"tr[data-id='{contact}']").inner_text():
        raise RuntimeError("the contact list does not show the group of the contact's primary firm")
    return "performed", "Account", inn["id"], {"firmGroupId": g["id"]}


# --- J12 Salesforce Sync (CRM-SYNC-001) -----------------------------------------------------------------------------
# The administrator-only page under Admin: start a preview from a sealed synthetic source, review counts and reasons,
# confirm, read the result and the history, and decide a conflict record by record. The background worker service
# (crm-sync-worker) does the host-side work; nobody runs a command during the journey, and the journey never starts the
# worker and never touches Salesforce. A standard user is turned away. The two synthetic sources named
# brsync-selftest.run-1 and brsyncb-selftest.run-1 (one source identity, the second a later extract in which the one
# firm's name differs) are prepared and staged to the service user before the run (see docs/SYNC.md).

SYNC_SOURCE = "brsync-selftest.run-1"
SYNC_SOURCE_LATER = "brsyncb-selftest.run-1"
SYNC_STEP_MS = 90000


def sync_page(c):
    """The page, or None when it is denied (every step opens it from a blank page)."""
    if open_screen(c, "SalesforceSync", "[data-name=startPanel]") == "denied":
        return None
    return c.page


def sync_source(c, p, name=SYNC_SOURCE):
    values = p.locator("[data-name=source] option").evaluate_all("els => els.map(e => e.value)")
    if name not in values:
        raise RuntimeError("prerequisite missing: the synthetic source for the journey is not published")
    return name


def sync_start(c, p, mode, name=SYNC_SOURCE):
    p.select_option("[data-name=source]", sync_source(c, p, name))
    p.select_option("[data-name=mode]", mode)
    p.click("button[data-action=startPreview]")


def sync_wait(c, p, selector, text=None, ms=SYNC_STEP_MS):
    deadline = time.time() + ms / 1000
    while time.time() < deadline:
        loc = p.locator(selector)
        if loc.count() and (text is None or text in loc.first.inner_text()):
            return
        p.wait_for_timeout(500)
    raise RuntimeError(f"timed out waiting for {selector} {text or ''}")


def sync_rows(p, panel):
    return {tr.locator("th").inner_text(): tr.locator("td").inner_text() for tr in p.locator(f"[data-name={panel}] table.salesforce-sync-table tr").all()}


def sync_runs(c):
    return c.admin.call("GET", "SalesforceSync/state")["runs"]


def j12_entry_and_page(c):
    """The Admin menu offers Salesforce Sync to an administrator; the page opens; nothing is offered to anyone else."""
    result = open_screen(c, "Admin", ".admin-content")
    if result == "denied":
        return "not offered", "SyncRun", None, None
    entry = c.page.locator("a[href='#SalesforceSync']:visible").count()
    p = sync_page(c)
    if p is None:
        if entry:
            raise RuntimeError("the Admin menu offers Salesforce Sync to someone it turns away")
        return "not offered", "SyncRun", None, None
    if not entry:
        raise RuntimeError("the Admin menu does not offer Salesforce Sync")
    text = p.inner_text("[data-name=salesforceSync]")
    for needle in ("Start a preview", "History", "Nothing is deleted"):
        if needle not in text:
            raise RuntimeError(f"the Salesforce Sync page does not say '{needle}'")
    return "performed", "SyncRun", None, None


def j12_preview_and_cancel(c):
    p = sync_page(c)
    if p is None:
        return "not offered", "SyncRun", None, None
    sync_wait(c, p, "button[data-action=startPreview]:not([disabled])")
    sync_start(c, p, "full")
    # Cancel is offered while a preview waits for the processor, but the processor may take it first (the server then
    # refuses the cancel); so cancel the finished preview, which only the administrator can move on.
    sync_wait(c, p, "[data-name=runPanel] h4", "Preview ready for review")
    p.click("[data-name=runPanel] button[data-action=cancelRun]")
    sync_wait(c, p, "[data-name=historyTable] tbody tr:first-child td:nth-child(3)", "Cancelled")
    if sync_runs(c)[0]["status"] != "cancelled":
        raise RuntimeError("the cancelled preview is not recorded as cancelled")
    return "performed", "SyncRun", None, None


def j12_review_confirm_apply(c):
    p = sync_page(c)
    if p is None:
        return "not offered", "SyncRun", None, None
    sync_wait(c, p, "button[data-action=startPreview]:not([disabled])")
    sync_start(c, p, "full")
    sync_wait(c, p, "[data-name=runPanel] h4", "Preview ready for review")
    rows = sync_rows(p, "runPanel")
    if rows.get("Status") != "Preview ready" or not rows.get("Planned") or int(rows["Planned"]) < 1:
        raise RuntimeError(f"the preview does not show its planned changes: {rows}")
    page_text = p.inner_text("[data-name=salesforceSync]")
    if "Browser Sync Firm" in page_text or "example.test" in page_text:
        raise RuntimeError("the preview shows record content, not counts")
    p.click("button[data-action=confirmApply]")
    p.locator(".modal:visible [data-name=confirm]").first.click(timeout=STEP_MS)
    sync_wait(c, p, "[data-name=historyTable] tbody tr:first-child td:nth-child(3)", "Completed")
    run = sync_runs(c)[0]
    if run["status"] != "completed" or run["kind"] != "apply" or (run["tally"] or {}).get("created", 0) < 1:
        raise RuntimeError(f"the apply did not complete as planned: {run['status']} {run['tally']}")
    created = c.admin.call("GET", "Account", params={"maxSize": 5, "where[0][type]": "startsWith", "where[0][attribute]": "name",
                                                    "where[0][value]": "Browser Sync Firm"})["list"]
    if not created:
        raise RuntimeError("the applied sync created no firm")
    def audited(run_id):
        rows = c.admin.call("GET", "BusinessAudit", params={"maxSize": 50, "where[0][type]": "equals", "where[0][attribute]": "recordId",
                                                              "where[0][value]": run_id})["list"]
        return sorted(r["kind"] for r in rows)

    if audited(run["previewRunId"]) != ["syncPreviewReady", "syncPreviewRequested"]:
        raise RuntimeError(f"the preview was not audited step by step: {audited(run['previewRunId'])}")
    if audited(run["id"]) != ["syncApplyStarted", "syncConfirmed", "syncRunCompleted"]:
        raise RuntimeError(f"the apply was not audited step by step: {audited(run['id'])}")
    return "performed", "SyncRun", None, None


def j12_second_preview_is_empty(c):
    p = sync_page(c)
    if p is None:
        return "not offered", "SyncRun", None, None
    sync_wait(c, p, "button[data-action=startPreview]:not([disabled])")
    sync_start(c, p, "full")
    sync_wait(c, p, "[data-name=runPanel] h4", "Preview ready for review")
    rows = sync_rows(p, "runPanel")
    if int(rows.get("Planned", "0")) != 0 or rows.get("Create") not in (None, "0"):
        raise RuntimeError(f"a repeated preview still plans changes: {rows}")
    p.click("[data-name=runPanel] button[data-action=cancelRun]")
    sync_wait(c, p, "[data-name=historyTable] tbody tr:first-child td:nth-child(3)", "Cancelled")
    return "performed", "SyncRun", None, None


def j12_conflict_review(c):
    """A firm edited here and changed in Salesforce is held; the administrator decides it on the page, for that record only."""
    p = sync_page(c)
    if p is None:
        return "not offered", "SyncRun", None, None
    firms = c.admin.call("GET", "Account", params={"maxSize": 1, "orderBy": "createdAt", "order": "desc", "where[0][type]": "startsWith",
                                                  "where[0][attribute]": "name", "where[0][value]": "Browser Sync Firm 1"})["list"]
    if len(firms) != 1:
        raise RuntimeError("prerequisite missing: the applied sync did not leave a 'Browser Sync Firm 1'")
    firm = firms[0]
    ours = firm["name"] + " ours"
    c.admin.call("PUT", f"Account/{firm['id']}", data={"name": ours})
    sync_wait(c, p, "button[data-action=startPreview]:not([disabled])")
    sync_start(c, p, "full", SYNC_SOURCE_LATER)
    sync_wait(c, p, "[data-name=runPanel] h4", "Preview ready for review")
    rows = sync_rows(p, "runPanel")
    if rows.get("Conflict") != "1":
        raise RuntimeError(f"the preview does not hold the conflicting firm back: {rows}")
    if p.locator("[data-name=conflictTable] tbody tr").count() != 1:
        raise RuntimeError("the conflict is not listed for review")
    listed = p.inner_text("[data-name=conflictPanel]")
    for needle in ("Open the firm", "Name"):
        if needle not in listed:
            raise RuntimeError(f"the conflict list does not say '{needle}'")
    page_text = p.inner_text("[data-name=salesforceSync]")
    if firm["name"] in page_text or "example.test" in page_text:
        raise RuntimeError("the conflict list shows record values, not field names")
    held = c.admin.call("GET", f"Account/{firm['id']}")["name"]
    if held != ours:
        raise RuntimeError("the conflicting firm was changed before anything was chosen")
    p.select_option("[data-name=conflictTable] [data-name=choice]", "use")
    p.click("button[data-action=confirmApply]")
    p.locator(".modal:visible [data-name=confirm]").first.click(timeout=STEP_MS)
    sync_wait(c, p, "[data-name=historyTable] tbody tr:first-child td:nth-child(3)", "Completed")
    run = sync_runs(c)[0]
    if run["status"] != "completed" or (run["counts"] or {}).get("resolved_use") != 1:
        raise RuntimeError(f"the chosen resolution was not applied as one 'use': {run['status']} {run['counts']}")
    after = c.admin.call("GET", f"Account/{firm['id']}")["name"]
    if after == ours or "ours" in after:
        raise RuntimeError("the firm still has the CRM's value after 'use Salesforce's values'")
    sync_start(c, p, "full", SYNC_SOURCE_LATER)
    sync_wait(c, p, "[data-name=runPanel] h4", "Preview ready for review")
    again = sync_rows(p, "runPanel")
    if int(again.get("Planned", "0")) != 0 or again.get("Conflict") not in (None, "0") or p.locator("[data-name=conflictPanel]").count():
        raise RuntimeError(f"the decided conflict comes back: {again}")
    p.click("[data-name=runPanel] button[data-action=cancelRun]")
    sync_wait(c, p, "[data-name=historyTable] tbody tr:first-child td:nth-child(3)", "Cancelled")
    return "performed", "SyncRun", None, None


def ef_page(c):
    """The File email page, or None when it is not offered (every step opens it from a blank page)."""
    if open_screen(c, "EmailFiling", "[data-name=emailFiling] [data-name=useSample]") == "denied":
        return None
    return c.page


def ef_enquiry(c):
    import datetime
    import secrets
    close = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
    me = c.admin.call("GET", "App/user")["user"]["id"]
    name = f"Browser Filing {c.tag} {secrets.token_hex(3)}"
    record = c.admin.create("Opportunity", {"name": name, "closeDate": close, "amount": 1, "assignedUserId": me})
    return record["id"], name


def ef_choose(c, p, sample, enquiry_name, same_id=False):
    p.select_option("[data-name=sample]", str(sample))
    if same_id:
        p.check("[data-name=again]")
    p.click("[data-name=useSample]")
    p.wait_for_selector("text=Selected: Sample", timeout=STEP_MS)
    if not p.locator("[data-name=results] input[name=enquiry]").count():
        p.fill("[data-name=search]", enquiry_name)
        p.click("[data-name=find]")
        p.locator("[data-name=results] input[name=enquiry]").first.wait_for(timeout=STEP_MS)
        p.locator("[data-name=results] input[name=enquiry]").first.click()


def ef_file(c, p):
    p.wait_for_selector("[data-name=file]:not([disabled])", timeout=STEP_MS)
    p.click("[data-name=file]")
    p.locator("[data-name=outcome]").first.wait_for(timeout=STEP_MS)
    return p.inner_text("[data-name=outcome]")


def ef_emails(c, enquiry_id):
    return c.admin.call("GET", "Email", params={"maxSize": 20, "where[0][type]": "equals", "where[0][attribute]": "parentId",
                                                "where[0][value]": enquiry_id})["list"]


def j13_page_and_tab(c):
    p = ef_page(c)
    if p is None:
        raise RuntimeError("the File email page is not offered to a signed-in person")
    text = p.inner_text("[data-name=emailFiling]")
    for needle in ("File an email against an enquiry", "1. Choose the email", "2. Choose the enquiry", "3. File it", "does not connect to Outlook"):
        if needle not in text:
            raise RuntimeError(f"the File email page does not say '{needle}'")
    if not p.locator("a[href='#EmailFiling']").count():
        raise RuntimeError("the File email tab is missing from the navigation")
    return "performed", "Email", None, None


def j13_file_a_message(c):
    p = ef_page(c)
    enquiry, name = ef_enquiry(c)
    ef_choose(c, p, 0, name)
    said = ef_file(c, p)
    if "Filed." not in said or name not in said:
        raise RuntimeError(f"filing did not say it was filed on the enquiry: {said}")
    stored = ef_emails(c, enquiry)
    if len(stored) != 1 or stored[0]["status"] != "Archived" or stored[0]["isHtml"]:
        raise RuntimeError(f"the filed email is not one archived plain email on the enquiry: {stored}")
    return "performed", "Email", stored[0]["id"], None


def j13_same_message_twice(c):
    p = ef_page(c)
    enquiry, name = ef_enquiry(c)
    ef_choose(c, p, 0, name)
    if "Filed." not in ef_file(c, p):
        raise RuntimeError("the first filing did not file")
    ef_choose(c, p, 0, name, same_id=True)
    said = ef_file(c, p)
    if "Already filed." not in said or "no copy was made" not in said:
        raise RuntimeError(f"the second filing did not say it was already filed: {said}")
    if len(ef_emails(c, enquiry)) != 1:
        raise RuntimeError("a second copy of the email exists")
    return "performed", "Email", None, None


def j13_message_without_an_id_is_refused(c):
    p = ef_page(c)
    enquiry, name = ef_enquiry(c)
    ef_choose(c, p, 4, name)
    said = ef_file(c, p)
    if "Not filed." not in said or "Message-ID" not in said:
        raise RuntimeError(f"the refusal does not explain itself: {said}")
    if ef_emails(c, enquiry):
        raise RuntimeError("a refused message was stored")
    return "performed", "Email", None, None


def j13_unknown_sender_creates_no_contact(c):
    p = ef_page(c)
    enquiry, name = ef_enquiry(c)
    before = c.admin.call("GET", "Contact", params={"maxSize": 1})["total"]
    ef_choose(c, p, 1, name)
    if "Filed." not in ef_file(c, p):
        raise RuntimeError("a message from an unknown sender was not filed")
    if c.admin.call("GET", "Contact", params={"maxSize": 1})["total"] != before:
        raise RuntimeError("filing created a contact")
    return "performed", "Email", None, None


def j13_html_and_attachment_are_disclosed(c):
    p = ef_page(c)
    enquiry, name = ef_enquiry(c)
    ef_choose(c, p, 2, name)
    said = ef_file(c, p)
    if "Filed." not in said or "formatting was removed" not in said:
        raise RuntimeError(f"an HTML-only message was not disclosed as reduced to text: {said}")
    ef_choose(c, p, 3, name)
    said = ef_file(c, p)
    if "Filed." not in said or "attachment(s) were not filed" not in said:
        raise RuntimeError(f"an attachment was not disclosed as left out: {said}")
    for email in ef_emails(c, enquiry):
        body = c.admin.call("GET", f"Email/{email['id']}")
        if "<script" in (body.get("body") or "") or "alert(1)" in (body.get("body") or "") or body.get("hasAttachment"):
            raise RuntimeError("something active or an attachment was stored")
    return "performed", "Email", None, None


JOURNEY_STEPS = {
    "J1": {"create-firm": j1_create_firm, "create-branch": j1_create_branch,
           "create-contact": j1_create_contact, "create-enquiry": j1_create_enquiry},
    "J2": {"edit-firm": j2_edit_firm, "edit-contact": j2_edit_contact, "edit-enquiry": j2_edit_enquiry},
    "J3": {"search-firm": j3_search_firm, "search-contact": j3_search_contact, "search-enquiry": j3_search_enquiry},
    "J4": {"set-branch-parent": j4_set_branch_parent, "change-branch-parent": j4_change_branch_parent,
           "link-second-firm": j4_link_second_firm, "switch-primary-firm": j4_switch_primary_firm,
           "change-enquiry-firm": j4_change_enquiry_firm, "related-panels": j4_related_panels,
           "branch-parent-screen": j4_branch_parent_screen, "branches-panel": j4_branches_panel},
    "J5": {"delete-firm-record": j5_delete_firm_record, "delete-contact-record": j5_delete_contact_record,
           "delete-firm-list": j5_delete_firm_list, "delete-contact-list": j5_delete_contact_list,
           "delete-contact-related": j5_delete_contact_related,
           "delete-enquiry-list": j5_delete_enquiry_list,
           "wip-absent": j5_wip_absent,
           "merge-firm": j5_merge_firm, "merge-contact": j5_merge_contact, "merge-enquiry": j5_merge_enquiry,
           "unlink-primary-firm": j5_unlink_primary_firm,
           "audit-edit": j5_audit_edit, "audit-remove": j5_audit_remove},
    "J6": {"administration-area": j6_administration, "import-area": j6_import,
           "user-create-screen": j6_user_create_screen, "request-create-user": j6_request_create_user,
           "request-edit-user": j6_request_edit_user},
    "J7": {"nav-entry": nav_entry, "users-route": users_route, "administer-users-request": users_api,
           "admin-page-no-frame": admin_page_has_no_frame,
           "other-host-name": other_host_name},
    "J8": {"generate-for-new-user": j8_generate_for_new_user, "create-user-generated": j8_create_user_generated,
           "first-sign-in-change": j8_first_sign_in_change, "reset-ends-sessions": j8_reset_ends_sessions,
           "second-factor": j8_second_factor},
    "J9": {"export": j9_export, "delete-enquiry": j9_delete_enquiry, "restore-from-audit": j9_restore_from_audit,
           "history": j9_history, "security-logs": j9_security_logs,
           "audit-records-protected": j9_audit_records_protected},
    "J10": {"create-group": j10_create_group, "create-firm-in-group": j10_create_firm_in_group,
            "group-members-panel": j10_group_members_panel, "remove-from-group": j10_remove_from_group,
            "add-to-group": j10_add_to_group, "move-between-groups": j10_move_between_groups,
            "stale-move-refused": j10_stale_move_refused, "contact-group": j10_contact_group,
            "direct-writes-refused": j10_direct_writes_refused, "group-not-deletable": j10_group_not_deletable,
            "graph-and-panels-preserved": j10_graph_and_panels_preserved},
    "J11": {"search-existing-firm": j11_search_existing_firm, "new-firm-new-group": j11_new_firm_new_group,
            "new-firm-existing-group": j11_new_firm_existing_group, "new-firm-independent": j11_new_firm_independent,
            "duplicate-firm-in-modal": j11_duplicate_firm_in_modal,
            "contact-from-firm-page": j11_contact_from_firm_page,
            "confirm-primary-replacement": j11_confirm_primary_replacement,
            "branches-panel-create": j11_branches_panel_create, "two-tabs": j11_two_tabs,
            "add-many-to-group": j11_add_many_to_group,
            "lists-group-column-and-filter": j11_lists_group_column_and_filter},
    "J12": {"entry-and-page": j12_entry_and_page, "preview-and-cancel": j12_preview_and_cancel,
            "review-confirm-apply": j12_review_confirm_apply, "second-preview-is-empty": j12_second_preview_is_empty,
            "conflict-review": j12_conflict_review},
    "J13": {"page-and-tab": j13_page_and_tab, "file-a-message": j13_file_a_message, "same-message-twice": j13_same_message_twice,
            "message-without-an-id-is-refused": j13_message_without_an_id_is_refused,
            "unknown-sender-creates-no-contact": j13_unknown_sender_creates_no_contact,
            "html-and-attachment-are-disclosed": j13_html_and_attachment_are_disclosed},
}
