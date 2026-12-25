"""P2-4: each adapter normalizes a raw fixture into the unified NormalizedJob.
Derives 04_TRD §4.1. Pure mapping — no network, no DB."""

from decimal import Decimal

from app.adapters.himalayas import HimalayasAdapter
from app.adapters.remoteok import RemoteOKAdapter
from app.adapters.remotive import RemotiveAdapter
from app.adapters.weworkremotely import WeWorkRemotelyAdapter, parse_items


def test_remoteok_normalize() -> None:
    raw = {
        "id": "98765",
        "position": "Senior Python Engineer",
        "company": "Acme",
        "description": "<p>Build <b>APIs</b></p>",
        "tags": ["Python", "FastAPI", "Python"],  # dup collapses
        "salary_min": 90000,
        "salary_max": 120000,
        "url": "https://remoteok.com/l/98765",
        "date": "2026-11-20T10:00:00+00:00",
    }
    job = RemoteOKAdapter().normalize(raw)
    assert job.platform == "remoteok"
    assert job.external_id == "98765"
    assert job.title == "Senior Python Engineer"
    assert job.description == "Build APIs"
    assert job.company == "Acme"
    assert job.skills == ["python", "fastapi"]
    assert job.budget_min == Decimal("90000")
    assert job.budget_max == Decimal("120000")
    assert job.url == "https://remoteok.com/l/98765"
    assert job.posted_at is not None


def test_remotive_normalize() -> None:
    raw = {
        "id": 42,
        "title": "Backend Developer",
        "company_name": "Globex",
        "category": "Software Development",
        "tags": ["Go", "Postgres"],
        "description": "Work on <i>services</i>",
        "url": "https://remotive.com/jobs/42",
        "publication_date": "2026-11-19T08:30:00",
    }
    job = RemotiveAdapter().normalize(raw)
    assert job.platform == "remotive"
    assert job.external_id == "42"
    assert job.title == "Backend Developer"
    assert job.company == "Globex"
    assert job.category == "Software Development"
    assert job.skills == ["go", "postgres"]
    assert job.description == "Work on services"
    assert job.budget_min is None  # Remotive salary not mapped → neutral


def test_himalayas_normalize() -> None:
    raw = {
        "guid": "hima-7",
        "title": "Product Designer",
        "companyName": "Initech",
        "description": "Design things",
        "categories": ["Design", "UX"],
        "applicationLink": "https://himalayas.app/jobs/7",
        "pubDate": "Wed, 19 Nov 2026 12:00:00 +0000",
    }
    job = HimalayasAdapter().normalize(raw)
    assert job.platform == "himalayas"
    assert job.external_id == "hima-7"
    assert job.company == "Initech"
    assert job.category == "Design"
    assert job.skills == ["design", "ux"]
    assert job.url == "https://himalayas.app/jobs/7"
    assert job.posted_at is not None


def test_wwr_normalize_splits_company_title() -> None:
    raw = {
        "title": "Acme Corp: Rails Developer",
        "description": "Ruby on Rails role",
        "link": "https://weworkremotely.com/jobs/abc",
        "guid": "wwr-abc",
        "pubDate": "Tue, 18 Nov 2026 09:00:00 +0000",
        "category": "Programming",
    }
    job = WeWorkRemotelyAdapter().normalize(raw)
    assert job.platform == "wwr"
    assert job.external_id == "wwr-abc"
    assert job.company == "Acme Corp"
    assert job.title == "Rails Developer"
    assert job.category == "Programming"
    assert job.url == "https://weworkremotely.com/jobs/abc"


def test_wwr_parse_items() -> None:
    rss = """<?xml version="1.0"?>
    <rss><channel>
      <item>
        <title>Foo Inc: Frontend Engineer</title>
        <description>React work</description>
        <link>https://weworkremotely.com/jobs/1</link>
        <guid>wwr-1</guid>
        <pubDate>Mon, 17 Nov 2026 09:00:00 +0000</pubDate>
      </item>
      <item>
        <title>Bar LLC: Data Analyst</title>
        <description>SQL work</description>
        <link>https://weworkremotely.com/jobs/2</link>
        <guid>wwr-2</guid>
        <pubDate>Mon, 17 Nov 2026 10:00:00 +0000</pubDate>
      </item>
    </channel></rss>"""
    items = parse_items(rss, category="Programming")
    assert len(items) == 2
    assert items[0]["title"] == "Foo Inc: Frontend Engineer"
    assert items[0]["category"] == "Programming"
    jobs = [WeWorkRemotelyAdapter().normalize(i) for i in items]
    assert [j.title for j in jobs] == ["Frontend Engineer", "Data Analyst"]


def test_strip_html_preserves_paragraphs() -> None:
    from app.adapters.base import strip_html

    html = "<p>First paragraph.</p><p>Second paragraph.</p>"
    result = strip_html(html)
    assert "First paragraph.\nSecond paragraph." == result


def test_strip_html_converts_list_items() -> None:
    from app.adapters.base import strip_html

    html = "<ul><li>Alpha</li><li>Beta</li></ul>"
    result = strip_html(html)
    assert "• Alpha" in result
    assert "• Beta" in result


def test_strip_html_fixes_mojibake() -> None:
    from app.adapters.base import strip_html

    # "2–3" encoded as UTF-8 then misread as latin-1 gives "2â\x80\x933"
    mojibake = "2â\u0080\u00933 years"
    result = strip_html(mojibake)
    assert result == "2–3 years"


def test_strip_html_headings_and_br() -> None:
    from app.adapters.base import strip_html

    html = "<h2>Requirements</h2><p>Line one.<br/>Line two.</p>"
    result = strip_html(html)
    assert "Requirements" in result
    assert "Line one.\nLine two." in result


def test_normalize_skips_missing_title() -> None:
    # fetch_normalized isolates a bad item; normalize raises on missing title.
    import pytest

    with pytest.raises(ValueError):
        RemoteOKAdapter().normalize({"id": "1", "position": ""})
