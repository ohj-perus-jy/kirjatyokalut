"""Saavutettavuus (WCAG 2.1 A ja AA) koekirjalla, selaimessa: asiat, jotka
eivät kuulu yhden ominaisuuden testeihin. Ääneenluvun osuus on
tests/test_puhe.py:ssä, vihjeiden tests/test_tooltips.py:ssä ja haun
tests/test_search.py:ssä.
"""

import pytest

from conftest import CONTRAST


@pytest.fixture
def open_page(browser, book, serve):
    """open_page(polku, scheme, viewport) -> sivu omassa kontekstissaan.
    scheme on selaimen väriteema ("light" tai "dark"), jota sivu seuraa."""
    base = serve(book.site)
    contexts = []

    def opener(path, scheme="light", viewport=(1280, 800)):
        context = browser.new_context(
            viewport={"width": viewport[0], "height": viewport[1]},
            color_scheme=scheme, reduced_motion="reduce")
        contexts.append(context)
        page = context.new_page()
        page.goto(f"{base}/{path}", wait_until="load")
        expected = "slate" if scheme == "dark" else "default"
        assert page.evaluate("document.body.dataset.mdColorScheme") == expected
        return page

    yield opener
    for context in contexts:
        context.close()


def test_code_lines_are_not_tab_stops(open_page):
    """pymdownx.highlight (anchor_linenums) tekisi joka koodiriville tyhjän
    ankkurilinkin: nimetön sarkainpysäkki ilman näkyvää kohdistusta, sivulla
    satoja (WCAG 4.1.2, 2.4.4, 2.4.7). Rivinumeroita ei näytetä, joten
    linkeillä ei ole käyttöä; rivien omat spanit jäävät (hidelines.js)."""
    page = open_page("osa1/01-hei/")
    assert page.locator("article pre code").count() > 0
    assert page.locator("article pre code > span[id^='__span']").count() > 0
    assert page.locator("article a[href^='#__codelineno']").count() == 0
    empty = page.evaluate(
        """[...document.querySelectorAll('article a[href]')]
            .filter(a => !a.textContent.trim() && !a.querySelector('img, svg')
                         && !a.getAttribute('aria-label')).length""")
    assert empty == 0


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_tim_button_text_is_readable(open_page, scheme):
    """WCAG 1.4.3: napin teksti vähintään 4,5:1 täyttöä vasten, myös osoittimen
    alla. Tummassa muste on vaalea, jolloin tekstin pitää olla tumma."""
    page = open_page("osa1/02-tehtavat/", scheme)
    link = page.locator(".task-link > a").first
    assert link.evaluate(CONTRAST)["text"] >= 4.5
    link.hover()
    page.wait_for_timeout(400)
    assert link.evaluate(CONTRAST)["text"] >= 4.5


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_heading_link_is_readable_when_it_shows(open_page, scheme):
    """Otsikon ¶-linkki tulee näkyviin, kun osoitin on otsikolla; teeman väri
    (--md-default-fg-color--lighter) jää alle 3:1:n."""
    page = open_page("osa1/01-hei/", scheme)
    heading = page.locator("article :is(h1, h2):has(.headerlink)").first
    heading.hover()
    link = heading.locator(".headerlink")
    page.wait_for_function(
        "getComputedStyle(document.querySelector('article .headerlink')).opacity === '1'")
    assert link.evaluate(CONTRAST)["text"] >= 4.5
