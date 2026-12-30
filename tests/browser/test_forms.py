"""The editors' three dialogs (a task, an event, a post) in a real browser: what an editor typed is
not lost, and a save goes to the form it was pressed in.

Run it as tests/browser/test_pages.py says."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from dashboard.models import Event, ShareablePost, Task

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]

# For each form: the model and its rows, the name of the button that edits one, the parts of the
# form, and the addresses its rules and its saves go to.
FORMS = {
    "task": dict(model=Task, words="title", edit="Edit this task", add="[data-next-add]",
                 dialog="#next-dialog", field="#next-field-title", save="[data-next-save]",
                 rules="**/next/schema.mjs*", writes="**/api/tasks/*/", card="volkit-do-this-next"),
    "event": dict(model=Event, words="title", edit="Edit this event", add="[data-events-add]",
                  dialog="#events-dialog", field="#events-field-title", save="[data-events-save]",
                  rules="**/events/schema.mjs*", writes="**/api/events/*/", card="volkit-events"),
    "post": dict(model=ShareablePost, words="summary", edit="Edit this post", add="[data-amplify-add]",
                 dialog="#amplify-dialog", field="#amplify-field-summary", save="[data-amplify-save]",
                 rules="**/amplify/schema.mjs*", writes="**/api/amplify/*/", card="volkit-amplify"),
}


@pytest.fixture(params=FORMS)
def form(request):
    return FORMS[request.param]


def make(form, words):
    more = {
        Task: dict(description="d", due_on=timezone.localdate() + timedelta(days=5)),
        Event: dict(starts_at=(timezone.now() + timedelta(days=2)).replace(second=0, microsecond=0)),
        ShareablePost: dict(author="Raise the Voices"),
    }[form["model"]]
    return form["model"].objects.create(**{form["words"]: words}, **more)


def edit_buttons(page, form):
    """The rows' edit buttons, with the whole list open."""
    more = page.locator(form["card"]).get_by_role("button", name="Read more")
    if more.count():
        more.click()
    return page.locator(form["card"]).get_by_role("button", name=form["edit"])


def held(page, address, method=None):
    """Keep the requests to an address waiting; the list holds them, to let go."""
    waiting = []

    def keep(route):
        if method and route.request.method != method:
            route.continue_()
        else:
            waiting.append(route)

    page.route(address, keep)
    return waiting


def until(page, ready):
    for _ in range(100):
        if ready():
            return
        page.wait_for_timeout(50)
    raise AssertionError("it did not happen")


def test_selecting_text_past_the_edge_of_the_dialog_keeps_the_form(open_as, form):
    page = open_as("e", staff=True)
    page.locator(form["add"]).click()
    field = page.locator(form["field"])
    field.fill("Words an editor typed")
    box = field.bounding_box()
    page.mouse.move(box["x"] + 60, box["y"] + 10)
    page.mouse.down()
    page.mouse.move(5, box["y"] + 10, steps=4)
    page.mouse.up()
    expect(page.locator(form["dialog"])).to_be_visible()
    expect(field).to_have_value("Words an editor typed")
    # A press on the backdrop itself does leave the form: it asks about what was typed.
    page.mouse.click(5, 300)
    expect(page.get_by_role("button", name="Keep writing")).to_be_visible()


def test_leaving_a_form_asks_about_what_was_typed(open_as, form):
    page = open_as("e", staff=True)
    dialog, field = page.locator(form["dialog"]), page.locator(form["field"])
    keep = page.get_by_role("button", name="Keep writing")
    ways = {
        "Escape": lambda: page.keyboard.press("Escape"),
        "Cancel": lambda: dialog.get_by_role("button", name="Cancel").click(),
        "the x": lambda: dialog.get_by_role("button", name="Close", exact=True).click(),
        "the backdrop": lambda: page.mouse.click(5, 300),
    }
    for way in ways.values():
        # Untouched, it closes at once.
        page.locator(form["add"]).click()
        way()
        expect(dialog).to_be_hidden()
        # With something typed it asks, and the way back has it all.
        page.locator(form["add"]).click()
        field.fill("Words an editor typed")
        way()
        expect(keep).to_be_focused()
        # Escape is the way back too, however often it is pressed.
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
        expect(keep).to_be_focused()
        keep.click()
        expect(field).to_be_visible()
        expect(field).to_have_value("Words an editor typed")
        way()
        page.get_by_role("button", name="Close without saving").click()
        expect(dialog).to_be_hidden()
    assert form["model"].objects.count() == 0


def test_a_form_closed_before_its_rules_came_writes_nothing(open_as, form):
    make(form, "As it was")
    page = open_as("e", staff=True)
    waiting = held(page, form["rules"])
    edit_buttons(page, form).first.click()
    page.locator(form["field"]).fill("Changed")
    page.locator(form["save"]).click()
    until(page, lambda: waiting)
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Close without saving").click()
    waiting[0].continue_()
    expect(page.locator(form["card"])).to_contain_text("was not saved.")
    assert list(form["model"].objects.values_list(form["words"], flat=True)) == ["As it was"]


@pytest.mark.parametrize("fails", [False, True])
def test_a_late_answer_leaves_the_form_that_was_opened_since(open_as, form, fails):
    make(form, "The first")
    make(form, "The second")
    page = open_as("e", staff=True)
    waiting = held(page, form["writes"], "PUT")
    buttons = edit_buttons(page, form)
    buttons.nth(0).click()
    page.locator(form["save"]).click()
    until(page, lambda: waiting)
    page.keyboard.press("Escape")
    buttons.nth(1).click()
    page.locator(form["field"]).fill("Typed since")
    if fails:
        waiting[0].fulfill(status=500, body="no")
        expect(page.locator(form["card"])).to_contain_text("was not saved.")
    else:
        waiting[0].continue_()
        expect(page.locator(form["card"])).to_contain_text("was changed.")
    expect(page.locator(form["dialog"])).to_be_visible()
    expect(page.locator(form["field"])).to_have_value("Typed since")
    expect(page.locator(form["dialog"]).locator("[data-error=form]")).to_be_hidden()
    # And this form can be saved at once.
    page.locator(form["save"]).click()
    until(page, lambda: len(waiting) == 2)
    waiting[1].continue_()
    expect(page.locator(form["dialog"])).to_be_hidden()
    assert form["model"].objects.filter(**{form["words"]: "Typed since"}).count() == 1


def test_a_row_somebody_else_changed_is_not_saved_over(open_as, form):
    """The form sends the version it read. Refused, it says why over the words, and closing it brings the
    row as it is now."""
    row = make(form, "As it was")
    detail = "Someone changed this while you were editing, so it was not saved."
    sent = []
    now = {"version": "v1"}

    def read(route):
        try:
            answer = route.fetch()
            data = answer.json()
        except sync_api.Error:  # the test ended while the list was read once more
            return
        for one in data.get("tasks") or data.get("events") or data.get("posts") or []:
            one["version"] = now["version"]
        route.fulfill(response=answer, json=data)

    def write(route):
        if route.request.method != "PUT":
            return route.continue_()
        sent.append(route.request.post_data_json.get("version"))
        if sent[-1] == now["version"]:
            return route.fulfill(json={})
        return route.fulfill(status=409, json={"detail": detail})

    page = open_as("e", staff=True, before=lambda page: (
        page.route(form["writes"].removesuffix("*/"), read), page.route(form["writes"], write)))
    dialog, field = page.locator(form["dialog"]), page.locator(form["field"])
    edit_buttons(page, form).first.click()
    field.fill("Mine")
    # Another editor saves meanwhile.
    form["model"].objects.filter(pk=row.pk).update(**{form["words"]: "Theirs"})
    now["version"] = "v2"
    page.locator(form["save"]).click()
    expect(dialog.locator("[data-error=form]")).to_have_text(detail)
    expect(field).to_have_value("Mine")
    expect(page.get_by_text(detail)).to_have_count(1)
    # As the message says: close it and open it again.
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Close without saving").click()
    expect(page.locator(form["card"])).to_contain_text("Theirs")
    edit_buttons(page, form).first.click()
    expect(field).to_have_value("Theirs")
    page.locator(form["save"]).click()
    expect(dialog).to_be_hidden()
    page.wait_for_load_state("networkidle")  # the list is read once more
    assert sent == ["v1", "v2"]


def test_a_press_before_the_page_is_ready_is_kept(new_page):
    """On a slow line the buttons of a task's page are there before the file that talks to the server."""
    task = Task.objects.create(title="Translate a report", description="d")
    page = new_page(get_user_model().objects.create_user("v"))
    waiting = held(page, "**/task.js*")
    page.goto(f"/tasks/{task.pk}/", wait_until="commit")
    kits = []
    until(page, lambda: waiting)
    page.evaluate("delete window.embedKits")
    page.route("**/embed/kit.js*", kits.append)
    waiting[0].continue_()
    page.get_by_role("button", name="Claim this task").click()
    until(page, lambda: kits)
    # The file did not come: that is said, and the next press asks for it again.
    kits[0].abort()
    expect(page.get_by_text("The task was not claimed.")).to_be_visible()
    page.get_by_role("button", name="Claim this task").click()
    until(page, lambda: len(kits) == 2)
    kits[1].continue_()
    expect(page.get_by_text("The task is yours.")).to_be_visible()


def test_a_list_nobody_touched_goes_back_as_it_was(open_as):
    """A word with a comma in it, made in the admin or the API, is one word after a save too."""
    task = Task.objects.create(title="One", description="d", tags=["Khartoum, Sudan", "writing"],
                               due_on=timezone.localdate() + timedelta(days=5))
    post = ShareablePost.objects.create(author="Raise the Voices", summary="One",
                                        facts=["disappeared, Khartoum", "41 days"])
    page = open_as("e", staff=True)
    for name, words in [("task", "Two"), ("post", "Two")]:
        form = FORMS[name]
        edit_buttons(page, form).first.click()
        page.locator(form["field"]).fill(words)
        page.locator(form["save"]).click()
        expect(page.locator(form["dialog"])).to_be_hidden()
    task.refresh_from_db()
    post.refresh_from_db()
    assert (task.title, task.tags) == ("Two", ["Khartoum, Sudan", "writing"])
    assert (post.summary, post.facts) == ("Two", ["disappeared, Khartoum", "41 days"])
