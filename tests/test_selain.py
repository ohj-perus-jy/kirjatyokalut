"""Testien selainsivujen siivous (tests/conftest.py: close_leftover_pages).

Selain on koko ajon yhteinen. Jokainen auki jätetty sivu on oma prosessinsa,
ja kun sivuja jäi auki joka testistä, ajon lopussa oli yli 80 selainprosessia
ja noin 4 Gt muistia: CI-kone tappoi Playwrightin ajurin kesken ajon ja
kaikki sen jälkeiset testit kaatuivat yhteysvirheeseen.
"""

LEFT_OPEN = []


def test_a_test_may_leave_its_page_open(browser):
    """Testin ei tarvitse sulkea sivuaan itse."""
    page = browser.new_page()
    LEFT_OPEN.append(page)
    assert not page.is_closed()


def test_the_page_is_closed_before_the_next_test(browser):
    """Edellisen testin auki jättämä sivu on suljettu ennen seuraavaa."""
    assert LEFT_OPEN and LEFT_OPEN[0].is_closed()
    assert LEFT_OPEN[0].context not in browser.contexts
