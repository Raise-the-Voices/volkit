"""The asks a started can put to a company: the list, the words one person
wrote for one of them, and the card they sit in. An editor is the staff of this
app; a started reads."""

import json
import re
import subprocess
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.utils import IntegrityError

from conftest import EMBED
from dashboard.models import (ASK_FACT_MAX, ASK_FACTS_MAX, COMPANY_MAX, DRAFT_MAX,
                              REASON_MAX, REGION_MAX,
                              QUOTE_MAX, CompanyAsk, CompanyAskDraft,
                              CompanyAskShare)
from sources import page_css

LIST = "/api/asks/"
ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
SCHEMA = (STATIC / "ask" / "schema.mjs").as_uri()


@pytest.fixture
def editor(db):
    """Someone who may change the asks."""
    from conftest import finished_list
    user = get_user_model().objects.create_user(
        username="e@example.com", email="e@example.com", is_staff=True)
    return finished_list(user)


@pytest.fixture
def ask(db):
    """An ask there is to put to a company."""
    return CompanyAsk.objects.create(
        company="A company with business in the region",
        facts=["Regional operations", "Publicly listed"],
        quote="We are asking, politely and publicly, for your help with the people affected.",
        link="https://example.org/where-the-facts-came-from")


def body(**over):
    """An ask as the form sends it."""
    one = {
        "company": "A company with business in the region",
        "facts": ["Regional operations", "Publicly listed"],
        "quote": "We are asking, politely and publicly, for your help with the people affected.",
        "link": "https://example.org/where-the-facts-came-from",
    }
    one.update(over)
    return one


# --- The list: what there is to ask. ---

def test_signed_out_is_told_to_sign_in(client, db):
    assert client.get(LIST).status_code == 401
    assert client.post(LIST, body(), content_type="application/json", **EMBED).status_code == 401
    assert client.post(LIST + "1/draft/", {"text": "hello"},
                       content_type="application/json", **EMBED).status_code == 401


def test_a_volunteer_reads_the_asks(client, person, ask):
    client.force_login(person)
    got = client.get(LIST).json()
    assert [a["company"] for a in got["asks"]] == [ask.company]
    assert got["asks"][0]["quote"] == ask.quote
    assert got["asks"][0]["draft"] == ""
    assert got["can_edit"] is False


def test_an_ask_that_is_not_offered_is_not_in_the_list(client, person, ask):
    ask.active = False
    ask.save()
    client.force_login(person)
    assert client.get(LIST).json()["asks"] == []


def test_the_list_says_where_to_sign_in(client, person, ask):
    """The card offers a way back in when the session has ended, so it needs
    to know where signing in is."""
    client.force_login(person)
    got = client.get(LIST).json()
    assert got["login_url"] == "http://testserver/auth/login/"


def test_the_sign_in_address_is_the_one_the_nav_bar_gives(client, person, ask):
    """One place decides where signing in is."""
    client.force_login(person)
    assert client.get(LIST).json()["login_url"] == client.get("/api/nav/").json()["login_url"]


def test_a_volunteer_cannot_write_the_asks(client, person, ask):
    client.force_login(person)
    assert client.post(LIST, body(), content_type="application/json", **EMBED).status_code == 403
    assert client.put(LIST + f"{ask.id}/", body(), content_type="application/json",
                      **EMBED).status_code == 403
    assert client.delete(LIST + f"{ask.id}/", **EMBED).status_code == 403
    assert CompanyAsk.objects.count() == 1


def test_an_editor_adds_an_ask(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(), content_type="application/json", **EMBED).status_code == 201
    one = CompanyAsk.objects.get()
    assert one.company == "A company with business in the region"
    assert one.facts == ["Regional operations", "Publicly listed"]
    assert client.get(LIST).json()["can_edit"] is True


def test_an_editor_changes_an_ask(client, editor, ask):
    client.force_login(editor)
    assert client.put(LIST + f"{ask.id}/", body(company="Another company"),
                       content_type="application/json", **EMBED).status_code == 200
    ask.refresh_from_db()
    assert ask.company == "Another company"


def test_an_editor_deletes_an_ask(client, editor, ask):
    client.force_login(editor)
    assert client.delete(LIST + f"{ask.id}/", **EMBED).status_code == 204
    assert not CompanyAsk.objects.exists()


@pytest.mark.parametrize("used", ["draft", "share"])
def test_an_ask_a_volunteer_used_is_taken_off_and_their_record_kept(client, editor, person, ask, used):
    if used == "draft":
        row = CompanyAskDraft.objects.create(user=person, ask=ask, text="My own words")
    else:
        row = CompanyAskShare.objects.create(user=person, ask=ask)
    client.force_login(editor)
    answer = client.delete(LIST + f"{ask.id}/", **EMBED)
    assert answer.status_code == 200 and answer.json() == {"id": ask.id, "archived": True}
    assert type(row).objects.filter(pk=row.pk).exists()
    assert client.get(LIST).json()["asks"] == []


def test_the_admin_keeps_an_ask_a_volunteer_used_and_names_nobody(client, person, ask):
    CompanyAskDraft.objects.create(user=person, ask=ask, text="My own words")
    client.force_login(get_user_model().objects.create_superuser("root", "root@example.com", "x"))
    page = client.get(f"/admin/dashboard/companyask/{ask.id}/delete/").content.decode()
    assert "untick Active" in page and person.username not in page and "My own words" not in page
    client.post(f"/admin/dashboard/companyask/{ask.id}/delete/", {"post": "yes"})
    assert CompanyAsk.objects.filter(pk=ask.pk).exists() and CompanyAskDraft.objects.exists()


def test_an_ask_that_is_wrong_is_refused_with_the_field(client, editor):
    client.force_login(editor)
    got = client.post(LIST, body(company="  "), content_type="application/json", **EMBED)
    assert got.status_code == 400
    assert "company" in got.json()


def test_a_link_to_the_facts_has_to_be_https(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(link="http://example.org/where"),
                       content_type="application/json", **EMBED).status_code == 400
    assert client.post(LIST, body(link="javascript:alert(1)"),
                       content_type="application/json", **EMBED).status_code == 400


def test_an_ask_may_have_no_link_of_its_own(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(link=""), content_type="application/json",
                       **EMBED).status_code == 201
    assert CompanyAsk.objects.get().link == ""


def test_the_facts_are_held_to_the_limits(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(facts=["a"] * (ASK_FACTS_MAX + 1)),
                       content_type="application/json", **EMBED).status_code == 400
    assert client.post(LIST, body(facts=["x" * (ASK_FACT_MAX + 1)]),
                       content_type="application/json", **EMBED).status_code == 400
    assert client.post(LIST, body(facts=["a"] * ASK_FACTS_MAX),
                       content_type="application/json", **EMBED).status_code == 201


def test_the_model_holds_the_facts_to_the_limit():
    one = CompanyAsk(company="A company", quote="A quote.", facts=["one"] * 7)
    with pytest.raises(ValidationError):
        one.full_clean()


def test_the_model_will_not_take_a_link_that_is_not_https():
    one = CompanyAsk(company="A company", quote="A quote.", link="http://example.org/where")
    with pytest.raises(ValidationError):
        one.full_clean()


def test_the_company_is_held_to_its_limit(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(company="x" * (COMPANY_MAX + 1)),
                       content_type="application/json", **EMBED).status_code == 400


def test_the_quote_is_held_to_its_limit(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(quote="x" * (QUOTE_MAX + 1)),
                       content_type="application/json", **EMBED).status_code == 400


def test_the_asks_come_in_the_editors_order(client, person):
    CompanyAsk.objects.create(company="The second one", quote="A quote.", order=1)
    CompanyAsk.objects.create(company="The first one", quote="A quote.", order=0)
    client.force_login(person)
    got = client.get(LIST).json()
    assert [a["company"] for a in got["asks"]] == ["The first one", "The second one"]


# --- The draft: the words one person wrote. ---

def test_a_volunteer_writes_their_own_words(client, person, ask):
    client.force_login(person)
    got = client.post(LIST + f"{ask.id}/draft/", {"text": "My own words about this."},
                      content_type="application/json", **EMBED)
    assert got.status_code == 200
    assert CompanyAskDraft.objects.count() == 1
    assert CompanyAskDraft.objects.get().text == "My own words about this."


def test_a_draft_is_one_person_s(client, person, other, ask):
    """Nobody else sees the words a person wrote."""
    client.force_login(person)
    client.post(LIST + f"{ask.id}/draft/", {"text": "My own words about this."},
                 content_type="application/json", **EMBED)
    client.force_login(other)
    assert client.get(LIST).json()["asks"][0]["draft"] == ""


def test_the_admin_does_not_show_the_words_of_a_draft(client, person, ask, django_user_model):
    draft = CompanyAskDraft.objects.create(user=person, ask=ask, text="My quiet reasons")
    client.force_login(django_user_model.objects.create_superuser("root", password="x"))
    for path in ("", f"{draft.pk}/change/", f"{draft.pk}/delete/"):
        got = client.get(f"/admin/dashboard/companyaskdraft/{path}")
        assert got.status_code == 200 and "My quiet reasons" not in got.content.decode()


def test_the_draft_never_changes_the_ask(client, person, ask):
    """The started edits their own copy; the shared ask is as the editor left it."""
    client.force_login(person)
    client.post(LIST + f"{ask.id}/draft/", {"text": "My own words about this."},
                 content_type="application/json", **EMBED)
    ask.refresh_from_db()
    assert ask.quote == ("We are asking, politely and publicly, for your help "
                         "with the people affected.")


def test_writing_twice_is_one_draft(client, person, ask):
    client.force_login(person)
    client.post(LIST + f"{ask.id}/draft/", {"text": "First."},
                 content_type="application/json", **EMBED)
    client.post(LIST + f"{ask.id}/draft/", {"text": "Second."},
                 content_type="application/json", **EMBED)
    assert CompanyAskDraft.objects.count() == 1
    assert CompanyAskDraft.objects.get().text == "Second."


def test_a_draft_survives_a_reload(client, person, ask):
    client.force_login(person)
    client.post(LIST + f"{ask.id}/draft/", {"text": "My own words about this."},
                 content_type="application/json", **EMBED)
    assert client.get(LIST).json()["asks"][0]["draft"] == "My own words about this."


def test_a_volunteer_can_let_the_draft_go(client, person, ask):
    client.force_login(person)
    client.post(LIST + f"{ask.id}/draft/", {"text": "My own words about this."},
                 content_type="application/json", **EMBED)
    assert client.delete(LIST + f"{ask.id}/draft/", **EMBED).status_code == 204
    assert client.get(LIST).json()["asks"][0]["draft"] == ""
    assert not CompanyAskDraft.objects.exists()


def test_an_empty_draft_is_refused(client, person, ask):
    client.force_login(person)
    assert client.post(LIST + f"{ask.id}/draft/", {"text": "  "},
                       content_type="application/json", **EMBED).status_code == 400


def test_a_draft_is_held_to_its_limit(client, person, ask):
    client.force_login(person)
    assert client.post(LIST + f"{ask.id}/draft/", {"text": "x" * (DRAFT_MAX + 1)},
                       content_type="application/json", **EMBED).status_code == 400


def test_an_ask_that_is_not_offered_takes_no_draft(client, person, ask):
    ask.active = False
    ask.save()
    client.force_login(person)
    assert client.post(LIST + f"{ask.id}/draft/", {"text": "My own words."},
                       content_type="application/json", **EMBED).status_code == 404


def test_the_model_allows_only_one_draft_a_person(client, person, ask):
    """One draft per person per ask: the constraint says so."""
    CompanyAskDraft.objects.create(user=person, ask=ask, text="One.")
    with pytest.raises(IntegrityError):
        CompanyAskDraft.objects.create(user=person, ask=ask, text="Two.")


# --- The card: what a person reads, and where it sits. ---

def test_the_card_is_not_there_when_there_is_no_ask(client, person):
    """Nothing to ask, nothing to show."""
    client.force_login(person)
    assert "<volkit-company-ask" not in client.get("/").content.decode()


def test_the_card_is_there_when_there_is_an_ask(client, started, ask):
    client.force_login(started)
    page = client.get("/").content.decode()
    assert "<volkit-company-ask" in page
    assert "Ask a company to help" in page


def test_the_intro_is_the_one_the_copy_says(client, started, ask):
    client.force_login(started)
    page = client.get("/").content.decode()
    assert ("Companies with business in a region have leverage. We do not accuse, "
            "we ask. A public, polite question from many voices is hard to ignore."
            ) in page


def test_the_card_is_a_card_of_the_grid(client, started, ask):
    """It is a card of its own, in the narrow column beside the posts."""
    client.force_login(started)
    page = client.get("/").content.decode()
    section = page.split('class="card ask-section"')[1].split("</section>")[0]
    assert "<volkit-company-ask" in section


# --- The card's own file: what a person can do with an ask. ---

def test_the_share_links_are_the_two_of_them():
    """The places an ask can be put to: the real compose URLs."""
    js = (STATIC / "asks.js").read_text()
    assert "https://bsky.app/intent/compose?text=" in js
    assert "https://x.com/intent/post?text=" in js


def test_the_buttons_carry_the_person_s_own_words():
    """The draft first, the quote otherwise: what the volunteer wrote is what
    goes out."""
    js = (STATIC / "asks.js").read_text()
    assert "ask.draft || ask.quote" in js


def test_the_text_is_escaped_into_the_link():
    """A quote with a & or a # in it cannot break the query string."""
    js = (STATIC / "asks.js").read_text()
    assert "encodeURIComponent(mentioning(text, ask.x_handle))" in js
    assert "encodeURIComponent(mentioning(text, ask.bluesky_handle))" in js


def test_the_draft_is_written_to_the_server():
    js = (STATIC / "asks.js").read_text()
    assert "'/api/asks/' + ask.id + '/draft/'" in js


def test_the_card_stays_when_there_is_nothing_to_show():
    js = (STATIC / "asks.js").read_text()
    assert "host.hide()" in js
    assert "this.kit.empty(this," in js
    assert "card.hidden" not in js


def test_the_dom_is_never_markup():
    """Zero XSS: what the server said is written as text, never as markup."""
    js = (STATIC / "asks.js").read_text()
    assert "innerHTML" not in js
    assert "insertAdjacentHTML" not in js


def test_the_dom_is_queried_the_way_the_browser_has_it():
    """The browser has querySelector. It has no `query`, and a component that
    calls one breaks in the page while the test's own shim says it works."""
    js = (STATIC / "asks.js").read_text()
    assert not re.search(r"\.query\(", js), "the browser has no `query`"
    assert "querySelector(" in js


def test_the_card_is_wired_once():
    """The grid moves a card when it arranges the page, and a card that moves is
    connected again. The work is done once."""
    js = (STATIC / "asks.js").read_text()
    assert re.search(r"connectedCallback\(\)\s*\{[^}]*if \(this\.started\) return;", js)


def test_the_classes_the_script_uses_are_styled():
    """A class the script puts on the page has a rule in the stylesheet."""
    js = (STATIC / "asks.js").read_text()
    css = page_css()
    for name in ("ask-list", "ask-item", "ask-company", "ask-facts", "ask-fact",
                 "ask-quote", "ask-note", "ask-actions", "ask-btn", "ask-edit",
                 "ask-editor", "ask-editor-label", "ask-editor-field",
                 "ask-editor-hint", "ask-editor-error", "ask-editor-actions",
                 "ask-quiet", "ask-save", "ask-status", "ask-status-error",
                 "ask-session", "ask-signin"):
        assert name in js, "%s is not used by the script" % name
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


def test_the_classes_the_section_s_own_file_uses_are_styled():
    """The card's own file puts its heading and its intro on the page."""
    template = (ROOT / "dashboard" / "templates" / "dashboard" / "ask.html").read_text()
    css = page_css()
    for name in ("ask-section", "ask-head", "ask-heading", "ask-intro"):
        assert name in template, "%s is not used by the section" % name
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


# --- The form's rules, in the browser: the limits are the model's. ---

CASES = """
import { draftSchema, fieldErrors } from '%(uri)s';

const cases = {
  good: { text: 'My own words about this.' },
  trimmed: { text: '  My own words about this.  ' },
  blank: { text: '   ' },
  long: { text: 'x'.repeat(1201) },
};

const out = {};
Object.keys(cases).forEach((name) => {
  const parsed = draftSchema.safeParse(cases[name]);
  if (parsed.success) {
    out[name] = { ok: true, value: parsed.data };
    return;
  }
  const messages = fieldErrors(parsed.error);
  const field = Object.keys(messages)[0];
  out[name] = { ok: false, field: field, message: messages[field] };
});
console.log(JSON.stringify(out));
"""


def run_node(script):
    """What node says."""
    result = subprocess.run(["node", "--input-type=module", "-e", script],
                            capture_output=True, text=True, cwd=ROOT)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def results():
    """What the checker does with each case."""
    return json.loads(run_node(CASES % {"uri": SCHEMA}))


def test_the_limits_are_the_models():
    got = json.loads(run_node(
        f"import {{ LIMITS }} from '{SCHEMA}';"
        "console.log(JSON.stringify(LIMITS));"))
    assert got == {"draftMax": DRAFT_MAX}


def test_a_good_draft_passes():
    got = results()["good"]
    assert got["ok"] is True
    assert got["value"]["text"] == "My own words about this."


def test_what_is_written_is_what_is_read():
    got = results()["trimmed"]
    assert got["ok"] is True
    assert got["value"]["text"] == "My own words about this."


def test_the_words_are_needed():
    got = results()["blank"]
    assert got["ok"] is False
    assert got["field"] == "text"
    assert got["message"] == "Write your own words."


def test_the_words_are_held_to_their_limit():
    got = results()["long"]
    assert got["ok"] is False
    assert got["field"] == "text"
    assert got["message"] == f"At most {DRAFT_MAX} characters."


# --- What the editor adds: where, why, and when the facts were checked. ---

def test_an_old_ask_has_the_new_fields_empty(client, person, ask):
    """An ask written before the fields existed is still valid and says nothing in them."""
    ask.full_clean()
    client.force_login(person)
    one = client.get(LIST).json()["asks"][0]
    assert (one["region"], one["reason"], one["facts_checked_on"]) == ("", "", None)
    assert one["link"] == "https://example.org/where-the-facts-came-from"


def test_the_list_sends_the_new_fields(client, person):
    import datetime
    CompanyAsk.objects.create(company="A company", quote="A quote.", region="Port Sudan",
                              reason="It runs the port.", facts_checked_on=datetime.date(2026, 12, 1))
    client.force_login(person)
    one = client.get(LIST).json()["asks"][0]
    assert (one["region"], one["reason"], one["facts_checked_on"]) == (
        "Port Sudan", "It runs the port.", "2026-12-01")


def test_an_editor_writes_the_new_fields(client, editor):
    client.force_login(editor)
    got = client.post(LIST, body(region="Port Sudan", reason="It runs the port.",
                                 facts_checked_on="2026-12-01"),
                      content_type="application/json", **EMBED)
    assert got.status_code == 201
    one = CompanyAsk.objects.get()
    assert (one.region, one.reason, str(one.facts_checked_on)) == (
        "Port Sudan", "It runs the port.", "2026-12-01")
    got = client.put(LIST + f"{one.id}/", body(region="Khartoum"),
                     content_type="application/json", **EMBED)
    assert got.status_code == 200 and CompanyAsk.objects.get().region == "Khartoum"


def test_a_volunteer_cannot_write_the_new_fields(client, person, ask):
    client.force_login(person)
    assert client.post(LIST, body(region="Port Sudan"),
                       content_type="application/json", **EMBED).status_code == 403
    assert client.put(LIST + f"{ask.id}/", body(reason="Why."),
                      content_type="application/json", **EMBED).status_code == 403
    ask.refresh_from_db()
    assert (ask.region, ask.reason) == ("", "")


def test_the_new_fields_are_held_to_their_limits(client, editor):
    client.force_login(editor)
    post = lambda **over: client.post(LIST, body(**over), content_type="application/json", **EMBED)
    assert post(region="x" * (REGION_MAX + 1)).status_code == 400
    assert post(reason="x" * (REASON_MAX + 1)).status_code == 400
    assert post(region="x" * REGION_MAX, reason="x" * REASON_MAX).status_code == 201


def test_the_date_is_not_in_the_future(client, editor):
    import datetime
    from django.utils import timezone
    client.force_login(editor)
    post = lambda day: client.post(LIST, body(facts_checked_on=day),
                                   content_type="application/json", **EMBED)
    assert post(str(timezone.localdate() + datetime.timedelta(days=1))).status_code == 400
    assert post("not a date").status_code == 400
    assert post(str(timezone.localdate())).status_code == 201
    assert post(None).status_code == 201


def test_a_link_that_is_not_https_is_still_refused(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(link="http://example.org/x"),
                       content_type="application/json", **EMBED).status_code == 400


def test_the_new_rules_write_no_literal_size_or_colour():
    """The region, the proof line, Source and the reason take every size and
    colour from the theme."""
    css = page_css()
    rules = [line for line in css.splitlines()
             if re.match(r"\.ask-(region|proof|checked|source|reason)\b", line)]
    assert len(rules) >= 4
    for rule in rules:
        assert not re.search(r"\d*\.?\d+(px|rem|em)\b|#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", rule), rule


def test_an_ask_put_to_a_company_is_written_down_once_and_shows_in_activity(client, person):
    ask = CompanyAsk.objects.create(company="Acme", quote="Please help.", x_handle="@acme")
    client.force_login(person)
    for _ in range(2):
        assert client.post(f"/api/asks/{ask.id}/share/", {}, content_type="application/json",
                           HTTP_X_EMBED="1", HTTP_ORIGIN="http://testserver").status_code == 200
    got = client.get("/api/asks/").json()["asks"][0]
    assert got["asked"] is True and got["x_handle"] == "@acme"
    mine = client.get("/api/activity/mine/").json()["entries"]
    assert [(e["label"], e["title"]) for e in mine] == [("Asked a company", "Acme")]


@pytest.mark.parametrize("field, value", [("x_handle", "acme corp"), ("bluesky_handle", "acme")])
def test_a_handle_that_is_not_one_is_refused(field, value):
    ask = CompanyAsk(company="Acme", quote="Please help.", **{field: value})
    with pytest.raises(ValidationError):
        ask.full_clean()
