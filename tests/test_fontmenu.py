"""Leipätekstin kirjasin- ja kokovalikko koekirjalla, selaimessa.

Valikon vaikutus syntyy vasta selaimessa (attribuutti, muuttuja,
localStorage, inline-skripti ennen sisältöä), joten sivu on avattava
oikeasti.
"""

import pytest

KEY = "jyu-font"
SIZE_KEY = "jyu-text-size"
PANEL = ".jyu-font__panel"
DOWN = ".jyu-font__step[data-step='-1']"
UP = ".jyu-font__step[data-step='1']"
RESET = ".jyu-font__reset"
# Leipätekstin perustaso rem-yksiköissä: teeman .75rem × 1,1 (typography.css).
BASE = 0.75 * 1.1


@pytest.fixture(scope="module")
def base_url(book, serve):
    return serve(book.site)


def open_page(browser, url, init_script=None, **context):
    """Avaa sivun ja kerää skriptivirheet. -> (sivu, virheet)."""
    page = browser.new_page(**context)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    if init_script:
        page.add_init_script(init_script)
    page.goto(url, wait_until="load")
    return page, errors


def body_font(page) -> str | None:
    return page.evaluate("document.body.getAttribute('data-jyu-font')")


def content_font(page) -> str:
    """Artikkelin kirjasinperheen ensimmäinen nimi, lainausmerkit riisuttuna."""
    family = page.evaluate(
        "getComputedStyle(document.querySelector('.md-content__inner')).fontFamily")
    return family.split(",")[0].strip().strip('"')


def font_size(page, selector) -> float:
    """Ensimmäisen osuman laskettu kirjasinkoko pikseleinä."""
    return page.evaluate(
        "s => parseFloat(getComputedStyle(document.querySelector(s)).fontSize)", selector)


def rem(page) -> float:
    return font_size(page, "html")


def label(page) -> str:
    """Painikkeen nimi, jossa nykyiset valinnat kerrotaan. Sama teksti on
    teeman vihjeessä (ks. hints); titleä painikkeella ei ole sivun
    käynnistyttyä."""
    return page.get_attribute(".jyu-font__button", "aria-label")


def title(page) -> str | None:
    return page.get_attribute(".jyu-font__button", "title")


def test_the_browser_has_no_title_to_show(browser, base_url):
    """Teeman vihjeen rinnalle tuli välillä selaimen oma title-vihje, joka jäi
    näkyviin: Chrome ja Safari päivittävät sen tekstin vasta osoittimen
    liikkuessa. Valikko antaa vihjeen tekstin titlenä, ja tooltips.js siirtää
    sen vihjeeseen ennen piirtoa, joten painikkeella ei ole ei-tyhjää titleä
    yhdessäkään kuvaruudussa: ei levossa, ei vihjeen ollessa auki eikä sen
    sulkeuduttua."""
    page, errors = open_page(browser, base_url)
    page.evaluate("""() => { window.titles = [];
        const button = document.querySelector('.jyu-font__button');
        const tick = () => { titles.push(button.getAttribute('title')); requestAnimationFrame(tick) };
        tick() }""")
    assert not title(page)
    page.hover(".jyu-font__button")
    assert hints(page) == ["Leipäteksti: Serif, 100 %"]
    page.click(".jyu-font__button")
    page.click(".jyu-font__item[data-font=literata]")
    page.keyboard.press("Escape")
    page.hover(".jyu-font__button")
    assert hints(page) == ["Leipäteksti: Literata, 100 %"]
    page.mouse.move(10, 400)
    page.click("body", position={"x": 10, "y": 400})
    assert hints(page) == []
    assert not title(page)
    assert not any(page.evaluate("titles"))
    assert errors == []


def active(page) -> str:
    """Kohdistetun elementin tunniste: kohdan data-font, napin data-step,
    luokka tai id."""
    return page.evaluate(
        "(e => e.dataset.font ?? e.dataset.step ?? (e.id || e.classList[0]))"
        "(document.activeElement)")


def test_without_a_choice_the_page_is_as_before(browser, base_url):
    """Oletus on Source Serif 4 perustasolla (teeman koko × 1,1) eikä bodyssä
    ole attribuuttia eikä muuttujaa: ilman valintaa sivu on täsmälleen
    entisensä, ja painikkeen vihje kertoo nykyiset valinnat."""
    page, errors = open_page(browser, base_url)
    assert body_font(page) is None
    assert page.evaluate("document.body.style.length") == 0
    assert content_font(page) == "Source Serif 4"
    assert font_size(page, ".md-content__inner") == pytest.approx(BASE * rem(page))
    assert label(page) == "Leipäteksti: Serif, 100 %"
    assert page.evaluate(f"localStorage.getItem('{KEY}')") is None
    assert page.evaluate(f"localStorage.getItem('{SIZE_KEY}')") is None
    assert page.is_hidden(PANEL)
    assert errors == []


def popup(page, selector) -> dict:
    """Painikkeen ponnahdusattribuutit ja sen ohjaaman elementin rooli."""
    return page.evaluate(
        """s => { const b = document.querySelector(s);
            const target = document.getElementById(b.getAttribute('aria-controls'));
            return { haspopup: b.getAttribute('aria-haspopup'),
                     expanded: b.getAttribute('aria-expanded'),
                     role: target && target.getAttribute('role') } }""", selector)


def test_the_button_tells_it_opens_a_dialog(browser, base_url):
    """Ruudunlukija kertoo, että painike avaa ponnahduksen, vasta
    aria-haspopupista. Paneeli ei ole pelkkä listbox (koon säätörivi ja
    kirjasinlista), joten se on ei-modaalinen dialogi, ja aria-controls
    osoittaa juuri siihen. Teema poistaa molemmat attribuutit vihjeensä
    sulkeutuessa, myös sivun alussa, ja tooltips.js palauttaa ne: ne ovat
    paikallaan sivun auettua ja vihjeen käytyä auki ja kiinni."""
    page, errors = open_page(browser, base_url)
    expected = {"haspopup": "dialog", "expanded": "false", "role": "dialog"}
    assert popup(page, ".jyu-font__button") == expected
    assert page.get_attribute(PANEL, "aria-label") == "Lukuasetukset"
    assert page.get_attribute(".jyu-font__list", "role") == "listbox"
    page.hover(".jyu-font__button")
    assert hints(page) == ["Leipäteksti: Serif, 100 %"]
    page.mouse.move(10, 400)
    assert hints(page) == []
    assert popup(page, ".jyu-font__button") == expected
    assert errors == []


def test_a_choice_changes_the_font_and_is_remembered(browser, base_url):
    """Valinta vaihtaa artikkelin kirjasimen, päivittää painikkeen vihjeen ja
    tallentuu selaimeen. Paneeli pysyy auki, jotta kokoa voi säätää samalla.
    Seuraavalla sivulla valinta on voimassa jo ennen fontmenu.js:n
    latautumista (header.html:n inline-skripti), joten teksti ei välähdä
    oletuskirjasimella."""
    page, errors = open_page(browser, base_url)
    page.click(".jyu-font__button")
    assert page.is_visible(PANEL)
    assert page.evaluate("document.querySelectorAll('.jyu-font__item').length") == 3
    assert page.get_attribute(".jyu-font__button", "aria-expanded") == "true"

    page.click(".jyu-font__item[data-font=literata]")
    assert page.is_visible(PANEL)
    assert body_font(page) == "literata"
    assert content_font(page) == "Literata"
    assert label(page) == "Leipäteksti: Literata, 100 %"
    assert page.evaluate(f"localStorage.getItem('{KEY}')") == "literata"
    # Otsikot ja koodi eivät vaihda kirjasinta.
    assert page.evaluate(
        "getComputedStyle(document.querySelector('.md-content__inner h1')).fontFamily"
    ).startswith('"Source Sans 3"')
    assert page.get_attribute(".jyu-font__item[data-font=literata]", "aria-selected") == "true"
    assert page.get_attribute(".jyu-font__item[data-font='']", "aria-selected") == "false"

    # Uusi sivulataus ilman fontmenu.js:ää: attribuutin on oltava silti paikallaan.
    page.route("**/fontmenu.js", lambda route: route.abort())
    page.goto(base_url, wait_until="domcontentloaded")
    assert body_font(page) == "literata"
    assert content_font(page) == "Literata"
    assert errors == []


def test_the_print_page_follows_the_choice(browser, base_url):
    """Tulostussivu liittää luvut samaan .md-content__inneriin, joten valittu
    kirjasin ja koko pätevät myös siellä ruudulla ilman omaa koodia."""
    page, errors = open_page(
        browser, f"{base_url}/tulosta/",
        init_script=f"localStorage.setItem('{KEY}', 'atkinson');"
                    f"localStorage.setItem('{SIZE_KEY}', '120')")
    assert body_font(page) == "atkinson"
    assert content_font(page) == "Atkinson Hyperlegible Next"
    assert font_size(page, ".md-content__inner") == pytest.approx(BASE * 1.2 * rem(page))
    assert label(page) == "Leipäteksti: Atkinson, 120 %"
    assert errors == []


def test_choosing_the_default_forgets_the_choice(browser, base_url):
    """Oletuksen valitseminen poistaa tallennuksen ja attribuutin: "ei
    valintaa" ja "Source Serif 4" ovat sama asia."""
    page, errors = open_page(
        browser, base_url,
        init_script=f"localStorage.setItem('{KEY}', 'atkinson')")
    assert body_font(page) == "atkinson"
    page.click(".jyu-font__button")
    page.click(".jyu-font__item[data-font='']")
    assert body_font(page) is None
    assert content_font(page) == "Source Serif 4"
    assert label(page) == "Leipäteksti: Serif, 100 %"
    assert page.evaluate(f"localStorage.getItem('{KEY}')") is None
    assert errors == []


def test_an_unknown_stored_value_is_ignored(browser, base_url):
    """Vanha tai käsin muokattu arvo ei saa jättää bodyyn attribuuttia, jolle
    ei ole kirjasinta, eikä kokoa, joka ei ole portaissa."""
    page, errors = open_page(
        browser, base_url,
        init_script=f"localStorage.setItem('{KEY}', 'comic-sans');"
                    f"localStorage.setItem('{SIZE_KEY}', '133')")
    assert body_font(page) is None
    assert page.evaluate("document.body.style.length") == 0
    assert content_font(page) == "Source Serif 4"
    assert font_size(page, ".md-content__inner") == pytest.approx(BASE * rem(page))
    assert label(page) == "Leipäteksti: Serif, 100 %"
    assert errors == []


def test_the_size_buttons_scale_the_content_only(browser, base_url):
    """+ suurentaa artikkelin tekstin seuraavaan portaaseen ja paneeli pysyy
    auki. Otsikot ja välilehtien nimet seuraavat samassa suhteessa, mutta
    valikko, yläpalkki ja paneeli itse pysyvät ennallaan."""
    page, errors = open_page(browser, f"{base_url}/osa1/01-hei/")
    outside = [".md-nav__link", ".md-header__topic", ".jyu-font__item", ".jyu-font__size"]
    before = {s: font_size(page, s) for s in outside}
    text = font_size(page, ".md-content__inner")
    heading = font_size(page, ".md-content__inner h1")
    tab = font_size(page, ".tabbed-labels > label")

    page.click(".jyu-font__button")
    page.click(UP)
    assert page.is_visible(PANEL)
    # Selain pyöristää lasketut koot, joten suhteellinen toleranssi.
    assert font_size(page, ".md-content__inner") == pytest.approx(1.1 * text, rel=1e-3)
    assert font_size(page, ".md-content__inner h1") == pytest.approx(1.1 * heading, rel=1e-3)
    assert font_size(page, ".tabbed-labels > label") == pytest.approx(1.1 * tab, rel=1e-3)
    assert {s: font_size(page, s) for s in outside} == before
    assert page.inner_text(RESET) == "110 %"
    assert page.get_attribute(RESET, "aria-disabled") == "false"
    assert label(page) == "Leipäteksti: Serif, 110 %"
    assert page.evaluate(f"localStorage.getItem('{SIZE_KEY}')") == "110"

    page.click(UP)
    page.click(UP)
    assert font_size(page, ".md-content__inner") == pytest.approx(1.35 * text, rel=1e-3)
    page.click(DOWN)
    assert font_size(page, ".md-content__inner") == pytest.approx(1.2 * text, rel=1e-3)
    assert errors == []


def test_the_size_is_remembered_before_the_script(browser, base_url):
    """Tallennettu koko on voimassa jo ennen fontmenu.js:ää (header.html:n
    inline-skripti), joten teksti ei hyppää sivun latautuessa."""
    page, errors = open_page(
        browser, base_url,
        init_script=f"localStorage.setItem('{SIZE_KEY}', '150')")
    page.route("**/fontmenu.js", lambda route: route.abort())
    page.reload(wait_until="domcontentloaded")
    assert font_size(page, ".md-content__inner") == pytest.approx(BASE * 1.5 * rem(page))
    assert errors == []


def test_the_steps_stop_at_both_ends(browser, base_url):
    """Ääripäässä nappi on aria-disabled eikä tee mitään. Ei disabled, jotta
    kohdistus pysyy napissa."""
    page, errors = open_page(browser, base_url)
    page.click(".jyu-font__button")
    page.click(DOWN)
    assert page.inner_text(RESET) == "90 %"
    assert page.get_attribute(DOWN, "aria-disabled") == "true"
    page.click(DOWN, force=True)  # Playwright ei muuten napsauta aria-disabledia.
    assert page.inner_text(RESET) == "90 %"
    assert font_size(page, ".md-content__inner") == pytest.approx(BASE * 0.9 * rem(page))

    page.evaluate(f"localStorage.setItem('{SIZE_KEY}', '175')")
    page.reload(wait_until="load")
    page.click(".jyu-font__button")
    assert page.get_attribute(UP, "aria-disabled") == "true"
    assert page.get_attribute(DOWN, "aria-disabled") == "false"
    page.focus(UP)
    page.keyboard.press("Enter")
    assert page.inner_text(RESET) == "175 %"
    assert active(page) == "1"
    assert errors == []


def test_the_number_resets_the_size_and_forgets_it(browser, base_url):
    """Prosenttiluku palauttaa oletuskoon ja poistaa tallennuksen; oletuksessa
    se on aria-disabled."""
    page, errors = open_page(
        browser, base_url,
        init_script=f"localStorage.setItem('{SIZE_KEY}', '135')")
    page.click(".jyu-font__button")
    assert page.inner_text(RESET) == "135 %"
    page.click(RESET)
    assert page.inner_text(RESET) == "100 %"
    assert page.get_attribute(RESET, "aria-disabled") == "true"
    assert page.evaluate("document.body.style.length") == 0
    assert font_size(page, ".md-content__inner") == pytest.approx(BASE * rem(page))
    assert page.evaluate(f"localStorage.getItem('{SIZE_KEY}')") is None
    assert errors == []


def test_paper_keeps_the_theme_size(browser, base_url):
    """Koko koskee vain ruutua: tulostettaessa teeman print-koko (.68rem)."""
    page, errors = open_page(
        browser, base_url,
        init_script=f"localStorage.setItem('{SIZE_KEY}', '150')")
    page.emulate_media(media="print")
    assert font_size(page, ".md-content__inner") == pytest.approx(0.68 * rem(page))
    assert errors == []


def test_the_reading_position_stays(browser, base_url):
    """Koon vaihtuessa yläpalkin alla oleva kappale pysyy paikallaan, vaikka
    sen yläpuolinen teksti kasvaa ja sivu vierii."""
    page, errors = open_page(
        browser, f"{base_url}/osa1/01-hei/",
        viewport={"width": 1280, "height": 400})
    header = page.evaluate("document.querySelector('.md-header').getBoundingClientRect().bottom")
    paragraphs = page.locator(".md-content__inner > p")
    target = paragraphs.nth(paragraphs.count() // 2)
    top = lambda: target.evaluate("e => e.getBoundingClientRect().top")
    page.evaluate(f"window.scrollBy(0, {top() - header})")
    scrolled = page.evaluate("scrollY")
    assert scrolled > 0
    assert top() == pytest.approx(header, abs=1)

    page.click(".jyu-font__button")
    for _ in range(3):
        page.click(UP)
    assert page.evaluate("scrollY") > scrolled + 50
    assert top() == pytest.approx(header, abs=2)

    page.click(RESET)
    assert page.evaluate("scrollY") == pytest.approx(scrolled, abs=2)
    assert top() == pytest.approx(header, abs=2)
    assert errors == []


def test_the_menu_works_from_the_keyboard(browser, base_url):
    """Nuoli alas avaa ja kohdistaa valittuun, nuolet liikkuvat, Enter
    valitsee ja paneeli pysyy auki. + ja − muuttavat kokoa missä tahansa
    paneelissa. Esc sulkee ja palauttaa kohdistuksen."""
    page, errors = open_page(browser, base_url)
    page.focus(".jyu-font__button")
    page.keyboard.press("ArrowDown")
    assert page.is_visible(PANEL)
    assert active(page) == ""
    page.keyboard.press("ArrowDown")
    assert active(page) == "atkinson"
    page.keyboard.press("Enter")
    assert page.is_visible(PANEL)
    assert body_font(page) == "atkinson"
    assert active(page) == "atkinson"

    page.keyboard.press("+")
    page.keyboard.press("+")
    page.keyboard.press("-")
    assert page.inner_text(RESET) == "110 %"
    assert label(page) == "Leipäteksti: Atkinson, 110 %"

    page.keyboard.press("Escape")
    assert page.is_hidden(PANEL)
    assert body_font(page) == "atkinson"
    assert active(page) == "jyu-font-button"

    page.keyboard.press("ArrowDown")
    assert page.is_visible(PANEL)
    assert active(page) == "atkinson"
    page.keyboard.press("Escape")
    assert page.is_hidden(PANEL)
    assert errors == []


def test_tab_goes_through_the_panel_and_out(browser, base_url):
    """Sarkain kulkee koon napeista valittuun kirjasimeen ja takaisin.
    Listasta eteenpäin tulevat kapean tekstin ja pikanäppäinten kytkimet;
    jälkimmäisestä kohdistus lähtee valikosta, ja paneeli sulkeutuu."""
    page, errors = open_page(browser, base_url)
    page.focus(".jyu-font__button")
    page.keyboard.press("ArrowDown")
    assert active(page) == ""
    order = []
    for _ in range(3):
        page.keyboard.press("Shift+Tab")
        order.append(active(page))
    assert order == ["1", "jyu-font__reset", "-1"]
    for _ in range(3):
        page.keyboard.press("Tab")
    assert active(page) == ""
    page.keyboard.press("Tab")
    assert active(page) == "jyu-font__narrow"
    page.keyboard.press("Tab")
    assert active(page) == "jyu-font__keys"
    page.keyboard.press("Tab")
    assert page.is_hidden(PANEL)
    assert not page.evaluate(
        "document.querySelector('[data-md-component=jyu-font]').contains(document.activeElement)")
    assert errors == []


def hints(page) -> list[str]:
    """Näkyvien teeman vihjeiden (content.tooltips) tekstit. Teema lisää
    vihjeen bodyyn, kun painikkeella on osoitin tai kohdistus, ja poistaa sen
    250 ms niiden lähdettyä."""
    page.wait_for_timeout(500)
    return page.locator(".md-tooltip2:visible").all_inner_texts()


def test_the_hint_does_not_stay_open_after_the_mouse(browser, base_url):
    """Hiirellä suljettaessa kohdistus ei jää painikkeeseen, koska teeman
    vihje pysyisi silloin auki osoittimen lähdettyä."""
    page, errors = open_page(browser, base_url)
    page.click(".jyu-font__button")
    page.click(".jyu-font__item[data-font=atkinson]")
    page.click(".jyu-font__button")
    assert page.is_hidden(PANEL)
    page.mouse.move(10, 400)
    assert hints(page) == []
    assert not title(page)
    assert label(page) == "Leipäteksti: Atkinson, 100 %"
    assert errors == []


def test_the_hint_does_not_cover_the_panel(browser, base_url):
    """Vihje tulisi painikkeen alle paneelin päälle, joten se on piilossa
    paneelin ollessa auki. Escin jälkeen se palaa, koska osoitin on yhä
    painikkeella, kertoo uudet valinnat ja on tekstinsä levyinen, jotta se
    asettuu painikkeen keskelle."""
    page, errors = open_page(browser, base_url)
    page.hover(".jyu-font__button")
    assert hints(page) == ["Leipäteksti: Serif, 100 %"]
    page.click(".jyu-font__button")
    assert page.is_visible(PANEL)
    assert hints(page) == []
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.keyboard.press("+")
    assert hints(page) == []
    page.keyboard.press("Escape")
    assert hints(page) == ["Leipäteksti: Atkinson, 110 %"]
    assert page.evaluate(
        "(tip => tip.firstElementChild.offsetWidth"
        " === parseFloat(tip.style.getPropertyValue('--md-tooltip-width')))"
        "(document.querySelector('.md-tooltip2'))")
    assert errors == []


def test_the_hint_names_the_new_choice(browser, base_url):
    """Näppäimistöllä kohdistus palaa painikkeeseen, ja vihje kertoo uuden
    valinnan, kun kohdistus seuraavan kerran tulee painikkeeseen, vaikka
    valinta tehtiin edellisen vihjeen ollessa auki."""
    page, errors = open_page(browser, base_url)
    page.focus(".jyu-font__button")
    assert hints(page) == ["Leipäteksti: Serif, 100 %"]
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.keyboard.press("Escape")
    assert active(page) == "jyu-font-button"
    assert hints(page) == []
    page.keyboard.press("Tab")
    page.keyboard.press("Shift+Tab")
    assert active(page) == "jyu-font-button"
    assert hints(page) == ["Leipäteksti: Atkinson, 100 %"]
    # Seuraava painike (teemanvaihdin) näyttää oman vihjeensä.
    page.keyboard.press("Tab")
    assert not [hint for hint in hints(page) if hint.startswith("Leipäteksti")]
    assert not title(page)
    assert label(page) == "Leipäteksti: Atkinson, 100 %"
    assert errors == []


def test_escape_does_not_leave_the_hint_open(browser, base_url):
    """Kirjasin hiirellä, sitten Esc: kohdistus palaa painikkeeseen, mutta
    kohdistus ei pidä teeman vihjettä auki, koska osoitin on muualla ja
    valinta näkyi juuri paneelissa. Vihje näkyy vain osoittimen ollessa
    painikkeella, myös kun osoitin käy painikkeella ja lähtee, kunnes
    kohdistus lähtee painikkeesta."""
    page, errors = open_page(browser, base_url)
    page.click(".jyu-font__button")
    page.click(".jyu-font__item[data-font=literata]")
    page.keyboard.press("Escape")
    assert page.is_hidden(PANEL)
    assert active(page) == "jyu-font-button"
    assert hints(page) == []
    page.hover(".jyu-font__button")
    assert hints(page) == ["Leipäteksti: Literata, 100 %"]
    page.mouse.move(10, 400)
    assert active(page) == "jyu-font-button"
    assert hints(page) == []
    page.hover(".jyu-font__button")
    assert hints(page) == ["Leipäteksti: Literata, 100 %"]
    assert errors == []


def test_the_mouse_moves_the_focus_so_one_item_is_highlighted(browser, base_url):
    """Hiiren alla oleva kohta saa kohdistuksen, ja korostus seuraa vain
    kohdistusta: nuolella siirtyminen ei jätä toista korostusta hiiren alle."""
    page, errors = open_page(browser, base_url)
    page.click(".jyu-font__button")
    page.hover(".jyu-font__item[data-font=literata]")
    assert active(page) == "literata"
    page.keyboard.press("ArrowUp")
    highlighted = page.evaluate(
        "[...document.querySelectorAll('.jyu-font__item')]"
        ".filter(item => getComputedStyle(item).backgroundColor !== 'rgba(0, 0, 0, 0)')"
        ".map(item => item.dataset.font)")
    assert highlighted == ["atkinson"]
    assert errors == []


def test_the_fonts_are_requested_before_the_list_opens(browser, base_url):
    """Kohtien nimet näkyvät omilla kirjasimillaan. Lataus pyydetään jo kun
    osoitin tulee painikkeelle, jotta nimet eivät vaihda kirjasinta paneelin
    auettua."""
    page, errors = open_page(
        browser, base_url,
        init_script="window.requested = []; const load = FontFaceSet.prototype.load;"
        "FontFaceSet.prototype.load = function (font, text) {"
        " window.requested.push(font); return load.call(this, font, text); };")
    assert page.evaluate("window.requested") == []
    page.hover(".jyu-font__button")
    assert page.is_hidden(PANEL)
    requested = page.evaluate("window.requested")
    assert len(requested) == 3
    for family in ("Source Serif 4", "Atkinson Hyperlegible Next", "Literata"):
        # Selain jättää yksisanaisen perheen (Literata) ilman lainausmerkkejä.
        assert any(family in font for font in requested)
    assert errors == []


def test_the_focused_font_has_a_ring_from_the_keyboard(browser, base_url):
    """WCAG 2.4.7: näppäimistöllä kohdistettu kirjasin erottuu renkaalla;
    pelkkä 5 %:n taustasävy ei näy. Hiirellä kohdistus seuraa osoitinta, ja
    silloin sävy riittää (osoitin näyttää paikan)."""
    page, errors = open_page(browser, base_url)
    page.focus(".jyu-font__button")
    page.keyboard.press("ArrowDown")
    outline = page.evaluate(
        "(() => { const s = getComputedStyle(document.activeElement);"
        " return [s.outlineStyle, parseFloat(s.outlineWidth)]; })()")
    assert page.evaluate("document.activeElement.classList.contains('jyu-font__item')")
    assert outline[0] == "solid" and outline[1] >= 2
    assert errors == []


KEYS = ".jyu-font__keys"
# Hakuikkuna on shadow DOM:issa (tests/test_search.py): auki, kun sen kenttä
# on kohdistettu.
SEARCH_OPEN = ("[...document.body.children]"
               ".some(el => el.shadowRoot?.activeElement?.tagName === 'INPUT')")


def switch_keys(page):
    """Avaa valikon, painaa kytkintä ja sulkee valikon niin, ettei kohdistus
    jää mihinkään."""
    page.click(".jyu-font__button")
    page.click(KEYS)
    page.keyboard.press("Escape")
    page.evaluate("document.activeElement.blur()")


def test_the_shortcut_switch_turns_the_single_keys_off(browser, base_url):
    """WCAG 2.1.4: yhden näppäimen oikotiet (n, p, pilkku ja piste vaihtavat
    sivua, / avaa haun, b piilottaa valikon) voi kytkeä pois. Kytkin on
    valikossa oletuksena päällä; valinta tallentuu ja on voimassa heti
    seuraavan sivun auettua."""
    page, errors = open_page(browser, f"{base_url}/osa1/",
                             viewport={"width": 1280, "height": 800})
    page.click(".jyu-font__button")
    assert page.get_attribute(KEYS, "role") == "switch"
    assert page.get_attribute(KEYS, "aria-checked") == "true"
    assert page.inner_text(KEYS).strip() == "Pikanäppäimet"
    page.click(KEYS)
    assert page.get_attribute(KEYS, "aria-checked") == "false"
    assert page.evaluate("localStorage.getItem('jyu-keys')") == "off"
    assert page.is_visible(PANEL)
    page.keyboard.press("Escape")
    page.evaluate("document.activeElement.blur()")

    url = page.url
    for key in ("n", "p", ".", ",", "b", "/"):
        page.keyboard.press(key)
    page.wait_for_timeout(400)
    assert page.url == url
    assert page.evaluate("document.documentElement.getAttribute('data-jyu-rail')") is None
    assert not page.evaluate(SEARCH_OPEN)

    page.reload(wait_until="load")
    page.keyboard.press("n")
    page.keyboard.press("b")
    page.wait_for_timeout(400)
    assert page.url == url
    assert page.evaluate("document.documentElement.getAttribute('data-jyu-rail')") is None
    page.click(".jyu-font__button")
    assert page.get_attribute(KEYS, "aria-checked") == "false"
    page.keyboard.press("Escape")
    assert errors == []
    page.close()


def test_switching_the_shortcuts_back_on_forgets_the_choice(browser, base_url):
    """Oletus (päällä) ei tallennu, ja näppäimet toimivat taas: n vie
    seuraavalle sivulle."""
    page, errors = open_page(browser, f"{base_url}/osa1/",
                             init_script="if (!sessionStorage.getItem('set')) {"
                                         " localStorage.setItem('jyu-keys', 'off');"
                                         " sessionStorage.setItem('set', '1') }",
                             viewport={"width": 1280, "height": 800})
    switch_keys(page)
    assert page.evaluate("localStorage.getItem('jyu-keys')") is None
    url = page.url
    page.keyboard.press("n")
    page.wait_for_url(lambda now: now != url)
    assert errors == []
    page.close()


def test_typing_works_with_the_shortcuts_off(browser, base_url):
    """Esto koskee vain oikoteitä: samat merkit menevät yhä hakukenttään."""
    page, errors = open_page(browser, f"{base_url}/osa1/",
                             viewport={"width": 1280, "height": 800})
    switch_keys(page)
    page.click(".md-search__button")
    page.wait_for_function(SEARCH_OPEN)
    page.keyboard.type("b/n.p,")
    assert page.evaluate(
        "[...document.body.children].map(el => el.shadowRoot?.activeElement)"
        ".find(Boolean).value") == "b/n.p,"
    assert errors == []
    page.close()


def test_the_switch_works_from_the_keyboard_and_shows_its_state(browser, base_url):
    """Sarkain vie kirjasinlistasta kytkimeen; välilyönti kytkee. Tila näkyy
    muutenkin kuin värinä: nuppi siirtyy (WCAG 1.4.1), ja kytkimen ääriviiva
    erottuu taustasta vähintään 3:1 (1.4.11)."""
    page, errors = open_page(browser, f"{base_url}/osa1/",
                             viewport={"width": 1280, "height": 800})
    page.focus(".jyu-font__button")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    assert active(page) == "jyu-font__keys"
    ring = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
    assert ring != "none"
    knob = "document.querySelector('.jyu-font__keys .jyu-font__knob').getBoundingClientRect().left"
    on = page.evaluate(knob)
    page.keyboard.press("Space")
    assert page.get_attribute(KEYS, "aria-checked") == "false"
    page.wait_for_timeout(300)
    assert page.evaluate(knob) < on - 4
    assert errors == []
    page.close()


NARROW = ".jyu-font__narrow"
NARROW_KEY = "jyu-narrow"
WIDE = {"width": 1920, "height": 900}
# Palstan enimmäisleveys kytkin päällä, leipätekstin em:inä.
CAP = 34

# Koesivun (osa1/kapea.md) lohkojen leveydet. em on leveys elementin omalla
# kirjasinkoolla; laatikosta myös sisällön leveys ilman täytettä ja reunaa.
WIDTHS = """() => {
    const measure = (selector) => {
        const element = document.querySelector(`.md-content__inner ${selector}`)
        const style = getComputedStyle(element)
        const width = element.getBoundingClientRect().width
        const inner = width - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight)
            - parseFloat(style.borderLeftWidth) - parseFloat(style.borderRightWidth)
        return {px: width, em: width / parseFloat(style.fontSize), inner}
    }
    const box = s => document.querySelector(s).getBoundingClientRect()
    return {
        text: measure('> p'),
        code: measure('> .highlight'),
        item: measure('> ol > li:nth-child(1)'),
        code_item: measure('> ol > li:nth-child(2)'),
        item_code: measure('> ol > li:nth-child(2) .highlight'),
        box: measure('> .admonition:not(:has(.highlight))'),
        box_text: measure('> .admonition:not(:has(.highlight)) > p:not(.admonition-title)'),
        code_box: measure('> .admonition:has(.highlight)'),
        code_box_text: measure('> .admonition:has(.highlight) > p:not(.admonition-title)'),
        table: measure('table'),
        heading: measure('> h2'),
        content: box('.md-content__inner').left,
        toc: box('.md-sidebar--secondary').left,
        column: box('.md-content__inner').width,
        height: document.documentElement.scrollHeight,
    }
}"""


def narrow_attr(page) -> str | None:
    return page.evaluate("document.documentElement.getAttribute('data-jyu-narrow')")


# Kiskon, palstan ja sisällysluettelon paikat. left ja right ovat tyhjä tila
# ryhmän kummallakin puolella; rail_gap ja toc_gap tekstin etäisyydet kiskosta
# ja luettelosta rem-yksiköissä (--jyu-margin on 1,6).
PLACES = """() => {
    const box = s => document.querySelector(s).getBoundingClientRect()
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize)
    const window_right = box('.md-header').right
    const rail = box('.md-sidebar--primary'), toc = box('.md-sidebar--secondary')
    const text = box('.md-content__inner')
    return {
        left: rail.left, right: window_right - toc.right,
        rail_gap: (text.left - rail.right) / rem, toc_gap: (toc.left - text.right) / rem,
        text_left: text.left, toc_left: toc.left,
        controls: box('.jyu-print-button').right
            + parseFloat(getComputedStyle(document.querySelector('.jyu-print-button')).marginRight)
            - box('.md-sidebar--secondary .md-nav__list').right,
        footer_text: box('.md-copyright').left - text.left,
        // Kiskon ja levyn reunan liu'ut (layout.css); muut siirtymät, kuten
        // kytkimen nuppi, eivät kuulu tähän.
        moving: document.getAnimations().filter(a => a.transitionProperty
            && (a.effect.target === document.body || a.effect.target === document.querySelector('.md-sidebar--primary')))
            .map(a => `${a.effect.target.localName}:${a.transitionProperty}`),
        overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    }
}"""


def test_the_narrow_switch_narrows_the_whole_page(browser, base_url):
    """Leveällä näytöllä rivit ovat yli sata merkkiä pitkiä. Kytkin "Kapea
    teksti" kaventaa koko palstan 34 em:ään (noin 70 merkkiä): kappaleet,
    luettelot, laatikot, otsikot ja myös koodin ja taulukot. Valikko ja
    sisällysluettelo siirtyvät palstan viereen ja ryhmä keskitetään, kuten
    Wikipedian leveysvalinnassa: tyhjä tila jakautuu tasan reunoille eikä
    jää tekstin ja luettelon väliin. Yläpalkin painikkeet ja alatunnisteen
    nuolet siirtyvät mukana. Leveä koodi vierii omassa laatikossaan, sivu
    ei. Tila vaihtuu kerralla, ilman liukua. Kytkin on oletuksena pois, ja
    valinta tallentuu."""
    page, errors = open_page(browser, f"{base_url}/osa1/kapea/", viewport=WIDE)
    before, places = page.evaluate(WIDTHS), page.evaluate(PLACES)
    assert narrow_attr(page) is None
    assert before["text"]["em"] > 45
    for key in ("code", "item_code", "code_box", "box", "heading"):
        assert before[key]["px"] > 0.8 * before["column"], key

    page.click(".jyu-font__button")
    assert page.get_attribute(NARROW, "role") == "switch"
    assert page.get_attribute(NARROW, "aria-checked") == "false"
    assert page.inner_text(NARROW).strip() == "Kapea teksti"
    help_id = page.get_attribute(NARROW, "aria-describedby")
    help_text = page.inner_text(f"#{help_id}")
    assert help_text == "Kaventaa palstan noin 70 merkin levyiseksi."
    page.click(NARROW)
    narrow = page.evaluate(PLACES)
    assert narrow["moving"] == []
    assert page.is_visible(PANEL)
    assert page.get_attribute(NARROW, "aria-checked") == "true"
    assert narrow_attr(page) == "on"
    assert page.evaluate(f"localStorage.getItem('{NARROW_KEY}')") == "on"

    after = page.evaluate(WIDTHS)
    assert after["text"]["em"] == pytest.approx(CAP, abs=0.05)
    for key in ("text", "code", "box", "code_box", "heading"):
        assert after[key]["px"] == pytest.approx(after["column"], abs=0.5), key
    for key in ("item", "code_item", "item_code", "box_text", "code_box_text"):
        assert after[key]["px"] < after["column"], key
    assert after["table"]["px"] <= after["column"]
    assert after["height"] > before["height"]
    # Ryhmä on keskellä ja tiiviimpi: reunoille jää enemmän tilaa kuin
    # ennen, yhtä paljon kummallekin (pyöristyksen jäännös alle 8 px), ja
    # teksti on kiskosta ja luettelosta saman marginaalin päässä.
    assert narrow["left"] > places["left"] + 100
    assert narrow["left"] == pytest.approx(narrow["right"], abs=8)
    assert narrow["toc_gap"] == pytest.approx(1.6, abs=0.01)
    assert 1.6 - 0.01 <= narrow["rail_gap"] < 2.1
    assert narrow["controls"] == pytest.approx(0, abs=1)
    assert narrow["footer_text"] == pytest.approx(places["footer_text"], abs=8)
    assert not narrow["overflow"]
    # Pitkä koodirivi vierii lohkossaan.
    assert page.evaluate(
        "(code => code.scrollWidth > code.clientWidth)"
        "(document.querySelector('.md-content__inner > .highlight code'))")
    assert errors == []


def test_hiding_the_rail_does_not_move_the_narrow_text(browser, base_url):
    """Kapeassa tilassa palsta ei levene piilotetun valikon paikalle: teksti
    ja sisällysluettelo pysyvät paikallaan ja palsta 34 em:ssä."""
    page, errors = open_page(
        browser, f"{base_url}/osa1/kapea/", viewport=WIDE, reduced_motion="reduce",
        init_script=f"localStorage.setItem('{NARROW_KEY}', 'on')")
    before = page.evaluate(PLACES)
    page.keyboard.press("b")
    assert page.evaluate("document.documentElement.getAttribute('data-jyu-rail')") == "hidden"
    after = page.evaluate(PLACES)
    assert after["text_left"] == before["text_left"]
    assert after["toc_left"] == before["toc_left"]
    assert page.evaluate(WIDTHS)["text"]["em"] == pytest.approx(CAP, abs=0.05)
    page.keyboard.press("b")
    assert errors == []


@pytest.mark.parametrize("width, size", [(1180, 120), (1280, 120), (1440, 150), (1600, 175)])
def test_narrow_text_fits_when_the_window_is_not_wide_enough(browser, base_url, width, size):
    """Kun 34 em, kisko ja luettelo eivät mahdu ikkunaan (kapea ikkuna tai
    suuri teksti), kisko on reunassa ja palsta on niin leveä kuin mahtuu,
    enintään 34 em, samoin marginaalein kuin muutenkin. Sivu ei vieri
    sivusuunnassa."""
    page, errors = open_page(
        browser, f"{base_url}/osa1/kapea/", viewport={"width": width, "height": 800},
        init_script=f"localStorage.setItem('{NARROW_KEY}', 'on');"
                    f"localStorage.setItem('{SIZE_KEY}', '{size}')")
    places, widths = page.evaluate(PLACES), page.evaluate(WIDTHS)
    assert widths["text"]["em"] <= CAP + 0.05
    assert widths["text"]["em"] > 20
    assert widths["column"] == pytest.approx(widths["text"]["px"], abs=0.5)
    assert places["left"] < 12
    assert places["toc_gap"] == pytest.approx(1.6, abs=0.01)
    assert 1.6 - 0.01 <= places["rail_gap"] < 2.1
    assert not places["overflow"]
    assert errors == []


@pytest.mark.parametrize("width", [1180, 1440, 2560])
def test_narrow_text_centres_the_page_at_any_desktop_width(browser, base_url, width):
    """Ryhmä on keskellä aina kun se mahtuu, 11 tuuman iPadista (1180 px)
    leveään näyttöön: reunoilla on yhtä paljon tilaa ja teksti on kiskon ja
    luettelon vieressä."""
    page, errors = open_page(
        browser, f"{base_url}/osa1/kapea/", viewport={"width": width, "height": 800},
        init_script=f"localStorage.setItem('{NARROW_KEY}', 'on')")
    places, widths = page.evaluate(PLACES), page.evaluate(WIDTHS)
    assert widths["text"]["em"] == pytest.approx(CAP, abs=0.05)
    assert widths["column"] == pytest.approx(widths["text"]["px"], abs=0.5)
    assert places["left"] > 0
    assert places["left"] == pytest.approx(places["right"], abs=8)
    assert places["toc_gap"] == pytest.approx(1.6, abs=0.01)
    assert 1.6 - 0.01 <= places["rail_gap"] < 2.1
    assert places["moving"] == []
    assert not places["overflow"]
    assert errors == []


@pytest.mark.parametrize("width, toc", [(1100, True), (900, False)])
def test_narrow_text_without_the_rail_is_centred(browser, base_url, width, toc):
    """Alle 1180 px:n ikkunassa valikko on laatikko. Palsta on silti enintään
    34 em ja keskellä: sisällysluettelon kanssa (960 px:stä) ne ovat
    vierekkäin, kapeammalla palsta yksin."""
    page, errors = open_page(
        browser, f"{base_url}/osa1/kapea/", viewport={"width": width, "height": 800},
        init_script=f"localStorage.setItem('{NARROW_KEY}', 'on')")
    widths = page.evaluate(WIDTHS)
    assert widths["text"]["em"] == pytest.approx(CAP, abs=0.05)
    assert widths["column"] == pytest.approx(widths["text"]["px"], abs=0.5)
    edges = page.evaluate("""() => {
        const box = s => document.querySelector(s).getBoundingClientRect()
        const text = box('.md-content__inner'), toc = box('.md-sidebar--secondary')
        const visible = matchMedia('(min-width: 60em)').matches
        const grid = box('.md-main__inner')
        return {left: grid.left, right: box('.md-header').right - grid.right,
                toc: visible, gap: visible ? toc.left - text.right : 0,
                overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth}
    }""")
    assert edges["toc"] == toc
    assert edges["left"] > 50
    assert edges["left"] == pytest.approx(edges["right"], abs=1)
    assert edges["gap"] < 40
    assert not edges["overflow"]
    assert errors == []


def test_a_phone_is_as_before_with_narrow_text(browser, base_url):
    """Puhelimessa palsta on jo kapeampi kuin 34 em, joten kytkin ei muuta
    mitään."""
    page, errors = open_page(browser, f"{base_url}/osa1/kapea/",
                             viewport={"width": 400, "height": 800})
    before = page.evaluate(WIDTHS)
    page.evaluate(f"localStorage.setItem('{NARROW_KEY}', 'on')")
    page.reload(wait_until="load")
    assert narrow_attr(page) == "on"
    after = page.evaluate(WIDTHS)
    for key in ("text", "code", "content", "column", "height"):
        assert after[key] == before[key], key
    assert errors == []


def test_the_narrow_text_is_remembered_before_the_script(browser, base_url):
    """Tallennettu valinta on voimassa jo ennen fontmenu.js:ää (header.html:n
    inline-skripti), joten rivit eivät lyhene vasta sivun latauduttua."""
    page, errors = open_page(
        browser, f"{base_url}/osa1/kapea/", viewport=WIDE,
        init_script=f"localStorage.setItem('{NARROW_KEY}', 'on')")
    page.route("**/fontmenu.js", lambda route: route.abort())
    page.reload(wait_until="domcontentloaded")
    assert narrow_attr(page) == "on"
    assert page.evaluate(WIDTHS)["text"]["em"] == pytest.approx(CAP, abs=0.05)
    assert errors == []


def test_switching_the_narrow_text_off_forgets_the_choice(browser, base_url):
    """Oletus (pois) ei tallennu: attribuutti ja tallennus poistuvat ja sivu
    on entisensä. Tuntematon tallennettu arvo ei kytke mitään."""
    page, errors = open_page(
        browser, f"{base_url}/osa1/kapea/", viewport=WIDE,
        init_script=f"if (!sessionStorage.getItem('set')) {{"
                    f" localStorage.setItem('{NARROW_KEY}', 'on');"
                    f" sessionStorage.setItem('set', '1') }}")
    page.click(".jyu-font__button")
    assert page.get_attribute(NARROW, "aria-checked") == "true"
    page.click(NARROW)
    assert page.get_attribute(NARROW, "aria-checked") == "false"
    assert narrow_attr(page) is None
    assert page.evaluate(f"localStorage.getItem('{NARROW_KEY}')") is None
    assert page.evaluate(WIDTHS)["text"]["em"] > 45

    page.evaluate(f"localStorage.setItem('{NARROW_KEY}', 'kapea')")
    page.reload(wait_until="load")
    assert narrow_attr(page) is None
    page.click(".jyu-font__button")
    assert page.get_attribute(NARROW, "aria-checked") == "false"
    assert errors == []


def test_the_reading_position_stays_when_the_text_narrows(browser, base_url):
    """Kytkin pidentää yläpuolista tekstiä, joten luettava kappale pidetään
    paikallaan yläpalkin alla kuten kokoa vaihdettaessa."""
    page, errors = open_page(browser, f"{base_url}/osa1/kapea/",
                             viewport={"width": 1920, "height": 500})
    header = page.evaluate("document.querySelector('.md-header').getBoundingClientRect().bottom")
    paragraphs = page.locator(".md-content__inner > p")
    target = paragraphs.nth(3)  # otsikon Lisää tekstiä jälkeen, alla riittävästi sivua
    top = lambda: target.evaluate("e => e.getBoundingClientRect().top")
    page.evaluate(f"window.scrollBy(0, {top() - header})")
    scrolled = page.evaluate("scrollY")
    assert scrolled > 0
    assert top() == pytest.approx(header, abs=1)

    page.click(".jyu-font__button")
    page.click(NARROW)
    assert page.evaluate("scrollY") > scrolled + 50
    assert top() == pytest.approx(header, abs=2)
    page.click(NARROW)
    assert page.evaluate("scrollY") == pytest.approx(scrolled, abs=2)
    assert top() == pytest.approx(header, abs=2)
    assert errors == []


def test_narrow_text_follows_the_text_size(browser, base_url):
    """Raja on em-yksiköissä, joten rivin merkkimäärä pysyy samana tekstin
    kokoa vaihdettaessa: suuremmalla tekstillä rivi on pikseleinä leveämpi."""
    page, errors = open_page(
        browser, f"{base_url}/osa1/kapea/", viewport=WIDE,
        init_script=f"localStorage.setItem('{NARROW_KEY}', 'on')")
    before = page.evaluate(WIDTHS)["text"]
    page.click(".jyu-font__button")
    page.click(UP)
    assert page.evaluate(PLACES)["moving"] == []
    after = page.evaluate(WIDTHS)["text"]
    assert after["em"] == pytest.approx(CAP, abs=0.05)
    assert after["px"] == pytest.approx(1.1 * before["px"], rel=1e-3)
    assert errors == []


def test_paper_ignores_the_narrow_text(browser, base_url):
    """Kytkin koskee vain ruutua: paperilla rivin pituuden määrää arkki."""
    page, errors = open_page(
        browser, f"{base_url}/osa1/kapea/", viewport=WIDE,
        init_script=f"localStorage.setItem('{NARROW_KEY}', 'on')")
    assert page.evaluate(WIDTHS)["text"]["em"] == pytest.approx(CAP, abs=0.05)
    page.emulate_media(media="print")
    widths = page.evaluate(WIDTHS)
    assert widths["text"]["px"] == pytest.approx(widths["heading"]["px"], abs=1)
    assert widths["text"]["em"] > 45
    assert errors == []


def test_the_narrow_switch_works_from_the_keyboard(browser, base_url):
    """Sarkain vie kirjasinlistasta kytkimeen, välilyönti kytkee, kohdistus
    näkyy renkaana ja tila nupin paikasta (WCAG 2.4.7, 1.4.1)."""
    page, errors = open_page(browser, f"{base_url}/osa1/kapea/", viewport=WIDE)
    page.focus(".jyu-font__button")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Tab")
    assert active(page) == "jyu-font__narrow"
    assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") != "none"
    # Nupin paikka urassaan: koko valikko siirtyy yläpalkin mukana.
    knob = (f"(e => e.getBoundingClientRect().left - e.parentElement.getBoundingClientRect().left)"
            f"(document.querySelector('{NARROW} .jyu-font__knob'))")
    off = page.evaluate(knob)
    page.keyboard.press("Space")
    assert page.get_attribute(NARROW, "aria-checked") == "true"
    assert narrow_attr(page) == "on"
    page.wait_for_timeout(300)
    assert page.evaluate(knob) > off + 4
    assert errors == []
