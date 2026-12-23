"""The head of a page: what a search engine, a link preview and a browser's tab read."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from dashboard.models import ShareablePost

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
NOINDEX = '<meta name="robots" content="noindex">'


def head(client, path):
    return client.get(path).content.decode().split("</head>")[0]


def test_the_front_page_has_a_title_and_a_preview(client, db, settings):
    settings.SITE_NAME = "Our Site"
    html = head(client, "/")
    assert "<title>Volunteer Workspace · Our Site</title>" in html
    assert '<meta property="og:title" content="Volunteer Workspace · Our Site">' in html
    assert '<meta property="og:site_name" content="Our Site">' in html
    assert '<meta name="description" content="One page that shows a volunteer' in html
    assert "og:image" not in html


def test_a_shared_post_has_its_own_preview_and_no_tag_twice(client, db):
    post = ShareablePost.objects.create(author="The team", summary="A petition.", facts=["Sudan"])
    html = head(client, f"/amplify/{post.id}/")
    assert '<meta property="og:title" content="A petition.">' in html
    assert '<meta name="description" content="Sudan">' in html
    names = re.findall(r'<meta (?:name|property)="([^"]+)"', html)
    assert len(names) == len(set(names)), names


def test_only_the_public_pages_may_be_indexed(client, started):
    post = ShareablePost.objects.create(author="The team", summary="A petition.")
    off = ShareablePost.objects.create(author="The team", summary="Off.", active=False)
    assert NOINDEX not in head(client, "/")
    assert NOINDEX not in head(client, f"/amplify/{post.id}/")
    for path in ("/auth/login/?error=1", "/no-such-page/", f"/amplify/{off.id}/"):
        assert NOINDEX in head(client, path), path
    client.force_login(started)
    for path in ("/", "/onboarding/", "/people/"):
        assert NOINDEX in head(client, path), path


def test_robots_opens_the_public_pages_only(client, db):
    got = client.get("/robots.txt")
    assert got.status_code == 200 and got["Content-Type"].startswith("text/plain")
    assert got.content.decode().splitlines() == [
        "User-agent: *", "Allow: /$", "Allow: /amplify/", "Allow: /static/", "Disallow: /"]


def test_every_page_carries_the_leaf(client, db):
    assert '<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">' in head(client, "/")


@pytest.mark.parametrize("name", ["accent", "accent-soft"])
def test_the_leaf_has_the_themes_colours(name):
    svg, theme = (STATIC / "favicon.svg").read_text(), (STATIC / "embed" / "theme.css").read_text()
    ET.fromstring(svg)
    for token in (f"--theme-{name}", f"--theme-dark-{name}"):
        assert re.search(rf"{token}:\s*(#\w+);", theme).group(1) in svg, token


def test_the_add_people_page_names_the_site(client, editor, settings):
    settings.SITE_NAME = "Our Site"
    client.force_login(editor)
    html = client.get("/people/").content.decode()
    assert "Each email gets access to Our Site" in html
    assert "VolKit" not in html
