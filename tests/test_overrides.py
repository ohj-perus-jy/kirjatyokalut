"""Ylikirjoitetut mallit (overrides/) ajan tasalla teeman kanssa.

overrides/:n tiedosto korvaa teeman samannimisen mallin kokonaan, joten teeman
myöhempi muutos malliin ei tule kirjoihin eikä näy missään: kopio vain jää
jälkeen. Siksi jokaisesta ylikirjoitetusta mallista on tässä teeman oman
tiedoston tiiviste siltä hetkeltä, kun kopio on viimeksi verrattu teemaan. Kun
Zensicalin päivitys (requirements.txt) muuttaa mallia, testi kaatuu ja nimeää
tiedoston.

Korjaus: vertaa teeman uutta mallia kopioon, vie tarvittavat muutokset kopioon
ja vaihda tiiviste (virheilmoitus kertoo uuden). Oman kopion muokkaaminen ei
vaikuta testiin, koska tiiviste on teeman tiedostosta.

Kirjaa ei tarvita: mallit ja Zensicalin versio tulevat molemmat tästä reposta
(zensical kiinnittää zensical-ui:n tarkan version), joten tulos on sama
jokaiselle kirjalle, joka kiinnittää saman työkaluversion.
"""

import hashlib
import importlib.metadata
import importlib.util
from pathlib import Path

import pytest

from conftest import TOOL

OVERRIDES = TOOL / "overrides"

# Teeman mallit asennetussa zensical-ui-paketissa.
THEME = Path(importlib.util.find_spec("zensical_ui").origin).parent / "templates"

# Ylikirjoitettu malli -> teeman saman tiedoston SHA-256. Verrattu viimeksi:
# zensical 0.1.4 (zensical-ui 0.0.44).
COMPARED = {
    "main.html":
        "9948b55a7bc979c35825df99baba9e6971fca4eb298dea3cdde61e990a2de5e0",
    "partials/copyright.html":
        "bbc79815fda41364b775b9cf0eaafe31e72104af109a6193773dbcbb796bf672",
    "partials/header.html":
        "efcbc9f075685fefdccc113e85fb5a60aa86c0cff7b6a9004683bf2deb39c1df",
    "partials/javascripts/content.html":
        "3722e156f0f6339de39fbbfc178b6e401d1a4fb890f189ac5b80c2504bda7dcf",
    "partials/search.html":
        "22b4b48f98bda9db3169d21f90693206b08a39f89ba179bc4965dae612441962",
    "partials/source.html":
        "6847616d67be4920d39c278c2799bf20222bbc02ee2a8393aca85e3eaa518752",
}


def test_every_override_is_compared():
    """Uusi ylikirjoitus lisätään myös tähän ja poistettu poistetaan, muuten
    sen jälkeenjääminen ei näkyisi."""
    overridden = {path.relative_to(OVERRIDES).as_posix()
                  for path in OVERRIDES.rglob("*.html")}
    assert overridden == set(COMPARED)


@pytest.mark.parametrize("template", sorted(COMPARED))
def test_the_theme_template_is_the_one_the_override_was_copied_from(template):
    """Teeman malli on sama kuin silloin, kun kopio viimeksi verrattiin siihen.
    Jos teema on poistanut tai siirtänyt mallin, ylikirjoitus ei enää korvaa
    mitään."""
    version = importlib.metadata.version("zensical-ui")
    theme = THEME / template
    assert theme.is_file(), (
        f"teemassa (zensical-ui {version}) ei ole enää mallia {template}: "
        f"overrides/{template} ei korvaa mitään")
    digest = hashlib.sha256(theme.read_bytes()).hexdigest()
    assert digest == COMPARED[template], (
        f"teema (zensical-ui {version}) on muuttanut mallia {template}. "
        f"Vertaa {theme} kopioon overrides/{template}, vie muutokset kopioon "
        f"ja vaihda tiivisteeksi {digest}")
