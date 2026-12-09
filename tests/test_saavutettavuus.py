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


# --- Kapea näkymä näppäimistöllä -------------------------------------------
#
# Alle 1180 px:n näkymässä valikko on laatikko, alle 960 px:n sisällysluettelo
# on alakulman napista aukeava paneeli ja alle 740 px:n haku on kuvake. Sama
# näkymä tulee työpöydällä suurennettaessa: 200 % on 1440 px:n näytöllä 720 px.
# Teeman avaimet ovat <label>-elementtejä piilotetuille valintaruuduille,
# joihin sarkain ei vie; assets/js/keys.js tekee niistä painikkeita.

NARROW = (720, 800)
DRAWER = "label.md-header__button[for=__drawer]"
SEARCH = "label.md-header__button[for=__search]"
CONTENTS = "label.md-sidebar-button"
# Hakuikkunan shadow-juuren kohdistettu elementti (tests/test_search.py).
SEARCH_FOCUS = ("[...document.body.children].map(el => el.shadowRoot?.activeElement)"
                ".find(Boolean)?.tagName")

# Kohdistettu elementti: missä se on, näkeekö sen ja onko sillä
# kohdistusrengas. Laatikon linkit ovat suljettuna ruudun vasemmalla puolella
# ja paneelin linkit läpinäkyviä.
FOCUS = """() => {
  const el = document.activeElement;
  if (!el || el === document.body) return null;
  // Teeman vaihdossa kohdistus on piilotetussa valintanapissa ja näkyy sen
  // perässä olevassa kuvakkeessa (label).
  const shown = el.matches('input.md-option') ? el.nextElementSibling : el;
  const box = shown.getBoundingClientRect();
  const style = getComputedStyle(shown);
  return {
    what: el.tagName.toLowerCase() + '.' + el.className + ' '
          + (el.getAttribute('aria-label') || el.textContent).trim().slice(0, 30),
    drawer: !!el.closest('.md-sidebar--primary'),
    contents: !!el.closest('.md-sidebar--secondary .md-sidebar__inner'),
    article: !!el.closest('article'),
    seen: shown.checkVisibility({ opacityProperty: true, visibilityProperty: true })
          && box.width > 0 && box.right > 0 && box.left < innerWidth,
    ring: style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0,
  };
}"""


def tab_to(page, selector, limit=30):
    """Sarkaimella sivun alusta elementtiin. -> kohdistuksen tiedot (FOCUS)."""
    for _ in range(limit):
        page.keyboard.press("Tab")
        if page.evaluate("s => document.activeElement.matches(s)", selector):
            return page.evaluate(FOCUS)
    raise AssertionError(f"sarkain ei vie elementtiin {selector}")


def checked(page, toggle) -> bool:
    return page.evaluate(f"document.getElementById('{toggle}').checked")


@pytest.mark.parametrize("width", [720, 1000])
def test_every_tab_stop_before_the_text_is_visible(open_page, width):
    """WCAG 2.4.3 ja 2.4.7: suljetun valikkolaatikon ja sisällysluettelopaneelin
    linkit eivät ole sarkainjärjestyksessä. Muuten kohdistus kulkee kymmenien
    näkymättömien linkkien läpi ennen tekstiä."""
    page = open_page("osa1/01-hei/", viewport=(width, 800))
    stops = []
    for _ in range(80):
        page.keyboard.press("Tab")
        stop = page.evaluate(FOCUS)
        if stop is None or stop["article"]:
            break
        stops.append(stop)
    assert len(stops) >= 3
    assert [stop["what"] for stop in stops if stop["drawer"] or not stop["seen"]] == []


@pytest.mark.parametrize("key", ["Enter", "Space"])
def test_the_menu_button_opens_the_drawer_from_the_keyboard(open_page, key):
    """WCAG 2.1.1 ja 4.1.2: valikkonappi on sarkainpysäkki ja painike, joka
    kertoo tilansa. Avattaessa kohdistus siirtyy laatikkoon, koska laatikko on
    sivulla vasta yläpalkin muiden nappien jälkeen; Esc sulkee ja palauttaa."""
    page = open_page("osa1/01-hei/", viewport=NARROW)
    focus = tab_to(page, DRAWER)
    assert focus["seen"] and focus["ring"]
    assert page.get_attribute(DRAWER, "role") == "button"
    assert page.text_content(DRAWER).strip()
    assert page.get_attribute(DRAWER, "aria-expanded") == "false"

    page.keyboard.press(key)
    assert checked(page, "__drawer")
    assert page.get_attribute(DRAWER, "aria-expanded") == "true"
    page.wait_for_function("document.activeElement.closest('.md-sidebar--primary')")
    assert page.evaluate(FOCUS)["seen"]

    page.keyboard.press("Escape")
    assert not checked(page, "__drawer")
    assert page.get_attribute(DRAWER, "aria-expanded") == "false"
    assert page.evaluate("s => document.activeElement.matches(s)", DRAWER)


@pytest.mark.parametrize("key", ["Enter", "Space"])
def test_the_search_button_opens_the_search_from_the_keyboard(open_page, key):
    page = open_page("osa1/01-hei/", viewport=NARROW)
    focus = tab_to(page, SEARCH)
    assert focus["seen"] and focus["ring"]
    assert page.get_attribute(SEARCH, "role") == "button"
    assert page.text_content(SEARCH).strip()
    page.keyboard.press(key)
    page.wait_for_function(f"{SEARCH_FOCUS} === 'INPUT'")


@pytest.mark.parametrize("key", ["Enter", "Space"])
def test_the_contents_button_opens_the_contents_from_the_keyboard(open_page, key):
    """Sisällysluettelonapilla ei ole tekstiä, joten nimi on aria-labelissa.
    Paneeli on heti napin jälkeen, joten sarkain vie siihen; Esc sulkee."""
    page = open_page("osa1/01-hei/", viewport=NARROW)
    focus = tab_to(page, CONTENTS)
    assert focus["seen"] and focus["ring"]
    assert page.get_attribute(CONTENTS, "role") == "button"
    assert page.get_attribute(CONTENTS, "aria-label") == "Sisällysluettelo"
    assert page.get_attribute(CONTENTS, "aria-expanded") == "false"

    page.keyboard.press(key)
    assert checked(page, "__toc")
    assert page.get_attribute(CONTENTS, "aria-expanded") == "true"
    page.keyboard.press("Tab")
    page.wait_for_function(f"({FOCUS})().seen")
    assert page.evaluate(FOCUS)["contents"]

    page.keyboard.press("Escape")
    assert not checked(page, "__toc")
    assert page.get_attribute(CONTENTS, "aria-expanded") == "false"
    assert page.evaluate("s => document.activeElement.matches(s)", CONTENTS)


def test_a_click_still_toggles_the_drawer_once(open_page):
    """Painikkeeksi tehty label vaihtaa ruudun yhä itse, kerran: hiiren
    napautus ei saa kytkeä kahdesti (auki ja heti kiinni)."""
    page = open_page("osa1/01-hei/", viewport=NARROW)
    page.click(DRAWER)
    assert checked(page, "__drawer")
    assert page.get_attribute(DRAWER, "aria-expanded") == "true"
    page.keyboard.press("Escape")
    assert not checked(page, "__drawer")
    page.click(CONTENTS)
    assert checked(page, "__toc")
    assert page.get_attribute(CONTENTS, "aria-expanded") == "true"
    page.click("article h1")
    assert not checked(page, "__toc")
    page.wait_for_function(
        "s => document.querySelector(s).getAttribute('aria-expanded') === 'false'", arg=CONTENTS)


def test_the_menu_section_toggles_are_named_buttons(open_page):
    """WCAG 4.1.2: valikon osan nuoli on teemassa nimetön <label>, joka on
    sarkainpysäkki. Se saa painikkeen roolin, osan nimen ja tilan, ja
    välilyönti kytkee sen kuten Enter (kerran)."""
    page = open_page("osa1/01-hei/")
    toggles = page.locator(".md-sidebar--primary label.md-nav__link[for^='__nav_']:visible")
    assert toggles.count() >= 2
    for index in range(toggles.count()):
        toggle = toggles.nth(index)
        section = toggle.locator("xpath=preceding-sibling::a").inner_text().strip()
        assert toggle.get_attribute("role") == "button"
        assert toggle.get_attribute("aria-label") == f"Alasivut: {section}"
        state = toggle.evaluate("label => String(document.getElementById(label.htmlFor).checked)")
        assert toggle.get_attribute("aria-expanded") == state

    toggle = toggles.first
    before = toggle.get_attribute("aria-expanded")
    toggle.focus()
    for key in ("Space", "Enter"):
        page.keyboard.press(key)
        after = toggle.get_attribute("aria-expanded")
        assert after != before
        assert after == toggle.evaluate(
            "label => String(document.getElementById(label.htmlFor).checked)")
        before = after


def test_the_focused_file_tab_has_a_ring(open_page):
    """WCAG 2.4.7: teema näyttää välilehden kohdistuksen vain tekstin ja
    alleviivan värinä (musta -> sininen). Kohdistettu välilehti on aina
    valittu, joten valinnan osoitin (.tabbed-labels::before) piirretään
    kohdistettuna renkaaksi välilehden ympärille."""
    page = open_page("osa1/01-hei/")
    tab = ".tabbed-set > input:checked"
    tab_to(page, tab, limit=60)
    ring = page.evaluate("""() => {
      const input = document.activeElement, label = input.labels[0];
      const labels = input.parentElement.querySelector('.tabbed-labels');
      const style = getComputedStyle(labels, '::before');
      return { outline: style.outlineStyle, width: parseFloat(style.outlineWidth),
               height: parseFloat(style.height), label: label.getBoundingClientRect().height };
    }""")
    assert ring["outline"] == "solid" and ring["width"] >= 2
    assert ring["height"] >= ring["label"] - 1
