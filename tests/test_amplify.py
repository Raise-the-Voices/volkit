"""The posts a started can share: the list, the editor's changes, the post's
own page, and the card they sit in. An editor is the staff of this app; a
started reads."""

import json
import re
import subprocess
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from conftest import EMBED
from dashboard.models import (AUTHOR_MAX, FACT_MAX, FACTS_MAX, HANDLE_MAX,
                              INITIALS_MAX, SUMMARY_MAX, URL_MAX, PostShare,
                              ShareablePost)
from sources import page_css

LIST = "/api/amplify/"
PAGE = "/amplify/"
ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
HOME = ROOT / "dashboards" / "home.json"
SCHEMA = (STATIC / "amplify" / "schema.mjs").as_uri()


@pytest.fixture
def editor(db):
    """Someone who may change the posts."""
    from conftest import finished_list
    user = get_user_model().objects.create_user(
        username="e@example.com", email="e@example.com", is_staff=True)
    return finished_list(user)


@pytest.fixture
def post(db):
    """A post there is to share."""
    return ShareablePost.objects.create(
        author="Raise the Voices", initials="RTV", handle="@raisethevoices",
        summary="Leyla A. disappeared in Khartoum. 41 days since the last report.",
        facts=["Leyla A.", "disappeared, Khartoum", "41 days since last report"],
        source_url="https://raisethevoices.org/leyla")


def body(**over):
    """A post as the form sends it."""
    one = {
        "author": "Raise the Voices",
        "initials": "RTV",
        "handle": "@raisethevoices",
        "summary": "Leyla A. disappeared in Khartoum. 41 days since the last report.",
        "facts": ["Leyla A.", "disappeared, Khartoum", "41 days since last report"],
        "source_url": "https://raisethevoices.org/leyla",
    }
    one.update(over)
    return one


def test_signed_out_is_told_to_sign_in(client, db):
    assert client.get(LIST).status_code == 401
    assert client.post(LIST, body(), content_type="application/json", **EMBED).status_code == 401
    assert client.post(LIST + "1/share/", {}, content_type="application/json", **EMBED).status_code == 401


def test_a_volunteer_reads_the_list(client, person):
    ShareablePost.objects.create(author="Raise the Voices", summary="Leyla A.",
                                 source_url="https://raisethevoices.org/leyla")
    client.force_login(person)
    got = client.get(LIST).json()
    assert [p["author"] for p in got["posts"]] == ["Raise the Voices"]
    assert got["can_edit"] is False


def test_a_post_that_is_not_offered_is_not_in_the_list(client, person):
    ShareablePost.objects.create(author="Raise the Voices", summary="Leyla A.",
                                 source_url="https://raisethevoices.org/leyla", active=False)
    client.force_login(person)
    assert client.get(LIST).json()["posts"] == []


def test_a_volunteer_cannot_write_the_posts(client, person):
    ShareablePost.objects.create(author="Raise the Voices", summary="Leyla A.",
                                 source_url="https://raisethevoices.org/leyla")
    client.force_login(person)
    assert client.post(LIST, body(), content_type="application/json", **EMBED).status_code == 403
    assert client.put(LIST + "1/", body(), content_type="application/json", **EMBED).status_code == 403
    assert client.delete(LIST + "1/", **EMBED).status_code == 403
    assert ShareablePost.objects.count() == 1


def test_an_editor_adds_a_post(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(), content_type="application/json", **EMBED).status_code == 201
    post = ShareablePost.objects.get()
    assert post.author == "Raise the Voices"
    assert post.facts == ["Leyla A.", "disappeared, Khartoum", "41 days since last report"]
    assert client.get(LIST).json()["can_edit"] is True


def test_an_editor_changes_a_post(client, editor):
    post = ShareablePost.objects.create(author="Raise the Voices", summary="Leyla A.",
                                        source_url="https://raisethevoices.org/leyla")
    client.force_login(editor)
    assert client.put(LIST + f"{post.id}/", body(summary="Leyla A., again"),
                       content_type="application/json", **EMBED).status_code == 200
    post.refresh_from_db()
    assert post.summary == "Leyla A., again"


def test_an_editor_deletes_a_post(client, editor):
    post = ShareablePost.objects.create(author="Raise the Voices", summary="Leyla A.",
                                        source_url="https://raisethevoices.org/leyla")
    client.force_login(editor)
    assert client.delete(LIST + f"{post.id}/", **EMBED).status_code == 204
    post.refresh_from_db()
    assert post.active is False
    assert client.get(LIST).json()["posts"] == []


def test_a_post_that_is_wrong_is_refused_with_the_field(client, editor):
    client.force_login(editor)
    got = client.post(LIST, body(author="  "), content_type="application/json", **EMBED)
    assert got.status_code == 400
    assert "author" in got.json()


def test_a_link_to_share_has_to_be_https(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(source_url="http://raisethevoices.org/leyla"),
                       content_type="application/json", **EMBED).status_code == 400
    assert client.post(LIST, body(source_url="javascript:alert(1)"),
                       content_type="application/json", **EMBED).status_code == 400


def test_a_post_may_have_no_link_of_its_own(client, editor):
    """The post's own page is what a started shares; a source is a bonus."""
    client.force_login(editor)
    assert client.post(LIST, body(source_url=""), content_type="application/json", **EMBED).status_code == 201
    assert ShareablePost.objects.get().source_url == ""


def test_the_facts_are_held_to_the_limits(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(facts=["a"] * 6),
                       content_type="application/json", **EMBED).status_code == 400
    assert client.post(LIST, body(facts=["x" * (FACT_MAX + 1)]),
                       content_type="application/json", **EMBED).status_code == 400
    assert client.post(LIST, body(facts=["a"] * FACTS_MAX),
                       content_type="application/json", **EMBED).status_code == 201


def test_the_model_holds_the_facts_to_the_limit():
    one = ShareablePost(author="Raise the Voices", summary="Leyla A.",
                        source_url="https://raisethevoices.org/leyla", facts=["one"] * 6)
    with pytest.raises(ValidationError):
        one.full_clean()


def test_the_model_will_not_take_a_link_that_is_not_https():
    one = ShareablePost(author="Raise the Voices", summary="Leyla A.",
                        source_url="http://raisethevoices.org/leyla")
    with pytest.raises(ValidationError):
        one.full_clean()


def test_the_badge_is_worked_out_from_the_author():
    """Left empty, the letters on the badge are the author's own."""
    one = ShareablePost(author="Raise the Voices", summary="Leyla A.",
                        source_url="https://raisethevoices.org/leyla")
    assert one.badge == "RTV"
    assert ShareablePost(author="Samir B.", summary="Yousif T.",
                         source_url="https://raisethevoices.org/yousif").badge == "SB"


def test_the_badge_can_be_written_down():
    one = ShareablePost(author="Raise the Voices", initials="rtv", summary="Leyla A.",
                        source_url="https://raisethevoices.org/leyla")
    assert one.badge == "rtv"


def test_the_newest_post_comes_first(client, person):
    ShareablePost.objects.create(author="Raise the Voices", summary="The older one",
                                 source_url="https://raisethevoices.org/one")
    ShareablePost.objects.create(author="Raise the Voices", summary="The newer one",
                                 source_url="https://raisethevoices.org/two")
    client.force_login(person)
    got = client.get(LIST).json()
    assert [p["summary"] for p in got["posts"]] == ["The newer one", "The older one"]


# --- The link a started shares: the post's own page. ---

def test_the_link_to_share_is_the_post_s_own_page(client, person, post):
    """The link the buttons carry is a page of this app, not the post's source."""
    client.force_login(person)
    one = client.get(LIST).json()["posts"][0]
    assert one["share_url"] == f"http://testserver{PAGE}{post.id}/"
    assert one["source_url"] == "https://raisethevoices.org/leyla"


def test_the_link_to_share_follows_the_host_the_app_is_answered_on(client, person, post):
    client.force_login(person)
    got = client.get(LIST, HTTP_HOST="dashboard.example").json()
    assert got["posts"][0]["share_url"] == f"http://dashboard.example{PAGE}{post.id}/"


# --- The share: that this person shared the post. ---

def test_a_volunteer_shares_a_post(client, person, post):
    client.force_login(person)
    assert client.post(LIST + f"{post.id}/share/", {}, content_type="application/json",
                       **EMBED).status_code == 200
    assert client.get(LIST).json()["posts"][0]["shared"] is True
    assert PostShare.objects.filter(user=person, post=post).count() == 1


def test_a_share_is_one_person_s(client, person, editor, post):
    """Nobody else sees that a person shared a post."""
    client.force_login(person)
    client.post(LIST + f"{post.id}/share/", {}, content_type="application/json", **EMBED)
    client.force_login(editor)
    assert client.get(LIST).json()["posts"][0]["shared"] is False


def test_sharing_twice_is_one_share(client, person, post):
    client.force_login(person)
    client.post(LIST + f"{post.id}/share/", {}, content_type="application/json", **EMBED)
    client.post(LIST + f"{post.id}/share/", {}, content_type="application/json", **EMBED)
    assert PostShare.objects.filter(user=person, post=post).count() == 1


def test_a_post_that_is_not_offered_cannot_be_shared(client, person):
    one = ShareablePost.objects.create(author="Raise the Voices", summary="Leyla A.",
                                      source_url="https://raisethevoices.org/leyla", active=False)
    client.force_login(person)
    assert client.post(LIST + f"{one.id}/share/", {}, content_type="application/json",
                       **EMBED).status_code == 404


# --- The post's own page: the one a started shares. ---

def test_the_post_s_own_page_is_public(client, post):
    """A post is made to be shared: the link has to work for whoever it is sent
    to, signed in or not."""
    page = client.get(PAGE + f"{post.id}/")
    assert page.status_code == 200
    content = page.content.decode()
    assert "Leyla A. disappeared in Khartoum." in content
    assert "disappeared, Khartoum" in content


def test_the_page_says_what_the_post_is(client, post):
    """What a link looks like where it is sent: the title, the description and
    the address of the page."""
    content = client.get(PAGE + f"{post.id}/").content.decode()
    assert '<meta property="og:title" content="Leyla A. disappeared in Khartoum.' in content
    assert '<meta property="og:description" content="Leyla A. · disappeared, Khartoum · ' in content
    assert f'<meta property="og:url" content="http://testserver{PAGE}{post.id}/">' in content


def test_the_page_carries_the_buttons_that_share_it(client, post):
    """The row of buttons on the page shares the page itself."""
    content = client.get(PAGE + f"{post.id}/").content.decode()
    assert "<volkit-share" in content
    assert f'data-url="http://testserver{PAGE}{post.id}/"' in content


def test_the_page_points_at_the_source(client, post):
    content = client.get(PAGE + f"{post.id}/").content.decode()
    assert 'href="https://raisethevoices.org/leyla"' in content
    assert "raisethevoices.org" in content


def test_a_post_that_is_not_offered_has_no_page(client, post):
    post.active = False
    post.save()
    gone = client.get(PAGE + f"{post.id}/")
    assert gone.status_code == 410
    assert "no longer offered" in gone.content.decode()
    assert post.summary not in gone.content.decode()
    removed = client.get(PAGE + "999999/")
    assert removed.status_code == 404
    assert "no longer offered" in removed.content.decode()


def test_the_page_says_that_this_person_shared_it(client, person, post):
    client.force_login(person)
    client.post(LIST + f"{post.id}/share/", {}, content_type="application/json", **EMBED)
    assert "You shared this." in client.get(PAGE + f"{post.id}/").content.decode()
    client.logout()
    assert "You shared this." not in client.get(PAGE + f"{post.id}/").content.decode()


# --- The card: what a person reads, and where it sits. ---

def test_the_section_is_not_there_when_there_is_no_post(client, person):
    """Nothing to share, nothing to show."""
    client.force_login(person)
    assert "<volkit-amplify" not in client.get("/").content.decode()


def test_the_section_is_there_when_there_is_a_post(client, started):
    ShareablePost.objects.create(author="Raise the Voices", summary="Leyla A.",
                                 source_url="https://raisethevoices.org/leyla")
    client.force_login(started)
    page = client.get("/").content.decode()
    assert "<volkit-amplify" in page
    assert "Posts you can share" in page
    assert "1 waiting" in page


def test_the_add_button_is_for_the_editor_only(client, started, editor):
    ShareablePost.objects.create(author="Raise the Voices", summary="Leyla A.",
                                 source_url="https://raisethevoices.org/leyla")
    client.force_login(started)
    assert "data-amplify-add" not in client.get("/").content.decode()
    client.force_login(editor)
    editor_page = client.get("/").content.decode()
    assert "data-amplify-add" in editor_page
    assert 'id="amplify-dialog"' in editor_page


def test_every_field_is_named(client, editor):
    """Every field has a label a screen reader reads, and the same name on it."""
    client.force_login(editor)
    page = client.get("/").content.decode()
    fields = re.findall(r'<(?:input|textarea)\b[^>]*name="([^"]+)"[^>]*>', page)
    assert fields
    for name in fields:
        tag = re.search(r'<(?:input|textarea)\b[^>]*name="%s"[^>]*>' % name, page).group(0)
        assert 'aria-label="' in tag, name
        identifier = re.search(r'id="([^"]+)"', tag).group(1)
        assert '<label class="field-label" for="%s"' % identifier in page, name


def test_the_section_sits_below_the_cases_slot():
    """The posts come after the cases card: they are read after them."""
    cards = json.loads(HOME.read_text())["cards"]
    order = [c["id"] for c in cards]
    assert order.index("cases") < order.index("amplify-posts")


def test_the_handle_is_a_row_of_its_own():
    """The handle is a whole row. Beside a short field it had no room for a
    real handle, and it ran out of the dialog."""
    page = (ROOT / "dashboard" / "templates" / "dashboard" / "amplify_posts.html").read_text()
    dialog = re.search(r"<dialog class=\"amplify-dialog\".*?</dialog>", page, re.S).group(0)
    assert 'id="amplify-field-handle"' in dialog
    assert "field-row" not in dialog, "the handle is still in a row of two"


def test_a_field_s_input_fits_the_field_it_is_in():
    """An input keeps its own minimum width unless it is told otherwise, and a
    long value then runs out of the dialog and brings a scrollbar along."""
    css = page_css()
    rules = re.findall(r"\.field-input\s*\{([^}]*)\}", css)
    assert rules, "there is no rule for a field's input"
    body = " ".join(rules)
    assert "box-sizing: border-box" in body
    assert re.search(r"width:\s*100%", body)
    assert re.search(r"min-width:\s*0", body)


def rows_of_the_grid():
    """The grid's rows, as the grid packs them: left to right in page order,
    twelve columns a row. The sidebar is not a card of the grid, and a card
    inside a section has no place on it either."""
    rows, row, x = [], [], 0
    for c in json.loads(HOME.read_text())["cards"]:
        if c.get("sidebar") or c.get("in_section"):
            continue
        w = int(c.get("w", 4))
        if x + w > 12:
            rows.append(row)
            row, x = [], 0
        row.append(c)
        x += w
    if row:
        rows.append(row)
    return rows


def test_the_amplify_section_starts_a_row_of_its_own():
    """Every row above it is full, so the section is read on a row of its own."""
    rows = rows_of_the_grid()
    ids = [[c["id"] for c in row] for row in rows]
    amplify_row = next(i for i, row in enumerate(ids) if "amplify-posts" in row)
    assert amplify_row > 0, "the section is in the first row"
    for row in rows[:amplify_row]:
        assert sum(int(c["w"]) for c in row) == 12, f"row {row} is not full"


def test_the_section_is_a_row_of_the_grid():
    """The section is on a row of its own, and it fills the row: a row that
    ends early leaves a hole."""
    rows = rows_of_the_grid()
    row = next(r for r in rows if any(c["id"] == "amplify-posts" for c in r))
    assert sum(int(c["w"]) for c in row) == 12, "the row of the section is not full"


def test_the_posts_and_the_ask_share_a_row():
    """The posts are on the wide side, the ask on the narrow side: the row
    reads from the left, the posts first."""
    cards = json.loads(HOME.read_text())["cards"]
    by_id = {c["id"]: c for c in cards}
    assert int(by_id["amplify-posts"]["w"]) == 7, "the posts are not the wide side"
    assert int(by_id["ask"]["w"]) == 5, "the ask is not the narrow side"


def test_the_cases_card_is_beside_the_tasks():
    """The cases card is on the row after the tasks, and the row it is on is
    full: the page reads from the left, the tasks first."""
    rows = rows_of_the_grid()
    order = [c["id"] for c in rows for c in c]
    assert order.index("do-this-next") < order.index("cases")
    row = next(r for r in rows if any(c["id"] == "cases" for c in r))
    assert sum(int(c["w"]) for c in row) == 12, "the row of the cases is not full"
    assert order.index("cases") < order.index("amplify-posts"), "the section is not after the cases"


# --- The share actions: what a person can do with a post. ---

def test_the_share_actions_are_wired():
    """The places a post can be shared, the phone's own share sheet, and the
    link on the clipboard."""
    js = (STATIC / "amplify.js").read_text()
    assert "navigator.share" in js, "there is no share sheet"
    assert "https://bsky.app/intent/compose?text=" in js
    assert "https://x.com/intent/tweet?url=" in js
    assert "https://api.whatsapp.com/send?text=" in js
    assert "navigator.clipboard" in js, "the link cannot be copied"
    assert "Copied" in js, "the copy says nothing"


def test_only_a_web_link_is_shared():
    """The link the buttons carry is an address; anything else is not shared."""
    js = (STATIC / "amplify.js").read_text()
    assert "/^https?:" in js and ".test(url)" in js


def test_the_buttons_carry_the_post_s_own_page():
    """The link the buttons carry is the one the server gave: the post's page."""
    js = (STATIC / "amplify.js").read_text()
    assert "share.dataset.url = post.share_url" in js
    assert "post.url" not in js, "the source link is shared instead of the page"


def test_a_share_is_written_down():
    """The buttons say that this person shared the post."""
    js = (STATIC / "amplify.js").read_text()
    assert "'/api/amplify/' + postId + '/share/'" in js
    assert "kit.changed('shared', postId)" in js


def test_three_posts_are_on_show_to_begin_with():
    """A long list does not stretch the page down: the rest is one click away."""
    js = (STATIC / "amplify.js").read_text()
    assert "var VISIBLE = 3;" in js
    assert "this.posts.slice(0, VISIBLE)" in js


def test_the_rest_of_the_posts_is_behind_a_button():
    js = (STATIC / "amplify.js").read_text()
    assert "'Read more (' + hidden + ' more)'" in js
    assert "'Show fewer'" in js
    assert "aria-expanded" in js
    assert "aria-controls" in js


def test_the_card_is_wired_once():
    """The grid moves a card when it arranges the page, and a card that moves is
    connected again. The work is done once, so one click is one request."""
    js = (STATIC / "amplify.js").read_text()
    assert re.search(r"connectedCallback\(\)\s*\{[^}]*if \(this\.started\) return;", js)
    assert js.count("this.wire();") == 1


def test_the_classes_the_script_uses_are_styled():
    """A class the script puts on the page has a rule in the stylesheet."""
    js = (STATIC / "amplify.js").read_text()
    css = page_css()
    for name in ("amp-list", "amp-post", "amp-post-new", "amp-post-head", "amp-badge",
                 "amp-name", "amp-handle", "amp-spacer", "amp-when", "amp-post-text",
                 "amp-facts", "amp-fact", "amp-share", "amp-share-btn", "amp-copied",
                 "amp-post-edit", "amp-alt", "amp-remove", "amp-status",
                 "amp-status-error", "amp-empty", "amp-shared", "amp-more",
                 "amp-share-note"):
        assert name in js, "%s is not used by the script" % name
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


# --- The form's rules, in the browser: the limits are the model's. ---

CASES = """
import { postSchema, fieldErrors } from '%(uri)s';

const good = {
  author: 'Raise the Voices',
  initials: 'RTV',
  handle: '@raisethevoices',
  summary: 'Leyla A. disappeared in Khartoum.',
  facts: ['Leyla A.', 'disappeared, Khartoum'],
  source_url: 'https://raisethevoices.org/leyla',
};

const cases = {
  good: good,
  trimmed: { ...good, author: '  Raise the Voices  ', facts: [' Leyla A. '] },
  blankAuthor: { ...good, author: '  ' },
  longAuthor: { ...good, author: 'x'.repeat(81) },
  badInitials: { ...good, initials: 'R T' },
  blankSummary: { ...good, summary: '  ' },
  longSummary: { ...good, summary: 'x'.repeat(301) },
  badFact: { ...good, facts: ['<script>'] },
  longFact: { ...good, facts: ['x'.repeat(61)] },
  manyFacts: { ...good, facts: ['a', 'b', 'c', 'd', 'e', 'f'] },
  plainLink: { ...good, source_url: 'http://raisethevoices.org/leyla' },
  scriptLink: { ...good, source_url: 'javascript:alert(1)' },
  noLink: { ...good, source_url: '' },
  longLink: { ...good, source_url: 'https://' + 'x'.repeat(200) },
};

const out = {};
Object.keys(cases).forEach((name) => {
  const parsed = postSchema.safeParse(cases[name]);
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
    assert got == {
        "authorMax": AUTHOR_MAX,
        "initialsMax": INITIALS_MAX,
        "handleMax": HANDLE_MAX,
        "summaryMax": SUMMARY_MAX,
        "factMax": FACT_MAX,
        "factsMax": FACTS_MAX,
        "urlMax": URL_MAX,
    }


def test_a_good_post_passes():
    got = results()["good"]
    assert got["ok"] is True
    assert got["value"]["summary"] == "Leyla A. disappeared in Khartoum."


def test_what_is_written_is_what_is_read():
    got = results()["trimmed"]
    assert got["ok"] is True
    assert got["value"]["author"] == "Raise the Voices"
    assert got["value"]["facts"] == ["Leyla A."]


def test_the_author_is_needed_and_held_to_its_limit():
    got = results()
    assert got["blankAuthor"]["ok"] is False
    assert got["blankAuthor"]["field"] == "author"
    assert got["longAuthor"]["ok"] is False
    assert got["longAuthor"]["message"] == f"At most {AUTHOR_MAX} characters."


def test_the_badge_letters_are_letters():
    got = results()
    assert got["badInitials"]["ok"] is False
    assert got["badInitials"]["field"] == "initials"


def test_the_post_is_needed_and_held_to_its_limit():
    got = results()
    assert got["blankSummary"]["ok"] is False
    assert got["blankSummary"]["field"] == "summary"
    assert got["longSummary"]["ok"] is False
    assert got["longSummary"]["message"] == f"At most {SUMMARY_MAX} characters."


def test_the_facts_are_a_few_short_labels():
    got = results()
    assert got["badFact"]["ok"] is False
    assert got["badFact"]["field"] == "facts"
    assert got["longFact"]["ok"] is False
    assert got["longFact"]["message"] == f"A fact is at most {FACT_MAX} characters."
    assert got["manyFacts"]["ok"] is False
    assert got["manyFacts"]["message"] == f"At most {FACTS_MAX} facts."


def test_a_link_has_to_be_https():
    got = results()
    assert got["plainLink"]["ok"] is False
    assert got["plainLink"]["field"] == "source_url"
    assert got["scriptLink"]["ok"] is False
    assert got["scriptLink"]["message"] == "Use a link that starts with https://."


def test_a_post_without_a_link_is_allowed():
    """The source is optional: the post's own page is what is shared."""
    got = results()["noLink"]
    assert got["ok"] is True
    assert got["value"]["source_url"] == ""


def test_a_link_is_held_to_its_limit():
    got = results()
    assert got["longLink"]["ok"] is False
    assert got["longLink"]["field"] == "source_url"
    assert got["longLink"]["message"] == f"At most {URL_MAX} characters."


def test_the_form_says_the_post_is_public(client, editor):
    """The facts go on a public page and into its link preview, so the form says so
    where they are typed, and its example names no person."""
    client.force_login(editor)
    page = client.get("/").content.decode()
    dialog = re.search(r"<dialog class=\"amplify-dialog\".*?</dialog>", page, re.S).group(0)
    hint = re.search(r'<p class="amplify-dialog-sub" id="amplify-hint-public">(.*?)</p>', dialog).group(1)
    assert "This post is public." in hint and "Leave out private case details." in hint
    for field in ("summary", "facts"):
        tag = re.search(rf'<\w+ [^>]*id="amplify-field-{field}"[^>]*>', dialog).group(0)
        assert "amplify-hint-public" in re.search(r'aria-describedby="([^"]*)"', tag).group(1).split()
    assert 'placeholder="Sudan, open petition, 2 minutes to read"' in dialog


def test_the_server_takes_the_words_the_form_takes(client, editor):
    facts = ["مُتَطَوِّع", "می‌خواهم", "40% of families", "$20 a day", "Leyla’s case"]
    client.force_login(editor)
    answer = client.post(LIST, body(initials="رف", facts=facts), content_type="application/json", **EMBED)
    assert answer.status_code == 201
    assert (answer.json()["initials"], answer.json()["facts"]) == ("رف", facts)
