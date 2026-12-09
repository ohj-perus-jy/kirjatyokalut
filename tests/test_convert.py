"""convert.py:n muunnokset yksin: ei käännöstä, ei selainta.

Lähdepuuna on tests/book/src, jossa on yksi esimerkki jokaisesta muunnoksesta.
"""

import collections
import fcntl
import json
import os
import re
import shutil
import subprocess
import zlib
from pathlib import Path

import pytest
import yaml

import convert


@pytest.fixture(autouse=True)
def page_config(monkeypatch):
    """Kirjan asetukset (kirja.toml) kiinni arvoihin, joille testit on
    kirjoitettu: testit ajetaan myös kirjan submodulena, jolloin convert.py on
    lukenut sen kirjan asetukset."""
    monkeypatch.setattr(convert, "NOT_PAGES", ("exercises/*/starter/*.md",))


@pytest.fixture
def book_src(monkeypatch):
    """convert.SRC osoittamaan koekirjaan: build_nav lukee lähdepuun
    moduulivakiosta."""
    src = convert.TOOL / "tests" / "book" / "src"
    monkeypatch.setattr(convert, "SRC", src)
    return src


# --- Sisennetyt otsikot ------------------------------------------------------

def test_dedent_headings_moves_the_heading_to_column_zero():
    """1-3 välilyöntiä otsikon edestä pois; aidan sisällä rivi on kommentti
    ja jää rauhaan, samoin neljällä sisennetty (koodia CommonMarkissakin)."""
    text = " ## Otsikko\n```bash\n # kommentti\n```\n    # koodia\n   ### Kolmas\n"
    converted, moved = convert.dedent_headings(text)
    assert moved == 2
    assert converted == "## Otsikko\n```bash\n # kommentti\n```\n    # koodia\n### Kolmas\n"


# --- Sisällytykset (README kohta 1) -----------------------------------------

@pytest.mark.parametrize("selector, expected", [
    ("", "a\nb\nc"),
    ("2", "b"),
    ("2:3", "b\nc"),
    ("2:", "b\nc"),
    (":2", "a\nb"),
    ("ANCHOR", None),
    ("1:2:3", None),
    (":", None),
])
def test_take_lines(selector, expected):
    """mdBookin rivivalinnat 1-pohjaisina ja molemmat päät mukaan lukien;
    ankkuri ja tunnistamaton muoto palautuvat None:na."""
    assert convert.take_lines("a\nb\nc\n", selector) == expected


def test_convert_includes_keeps_the_code_fence_tight(tmp_path):
    """Koko tiedosto ilman loppurivinvaihtoa: aidan sisään ei jää tyhjää riviä."""
    (tmp_path / "Main.java").write_text("class Main {\n}\n", encoding="utf-8")
    page = tmp_path / "luku.md"
    converted, includes = convert.convert_includes(
        "```java\n{{#include ./Main.java}}\n```\n", page)
    assert includes == 1
    assert converted == "```java\nclass Main {\n}\n```\n"


def test_convert_includes_single_line_fits_in_a_table_cell(tmp_path):
    """Yhden rivin valinta pysyy yhdellä rivillä: takarajataulukon solu."""
    (tmp_path / "takarajat.md").write_text("eka\ntoka\n", encoding="utf-8")
    page = tmp_path / "luku.md"
    converted, includes = convert.convert_includes(
        "| 2   |{{#include ./takarajat.md:2}}|\n", page)
    assert (converted, includes) == ("| 2   |toka|\n", 1)


def test_convert_includes_reads_the_file_beside_the_page(tmp_path):
    """Polku on suhteessa sivuun, ei työhakemistoon."""
    (tmp_path / "exercises").mkdir()
    (tmp_path / "exercises" / "handout.md").write_text("Tee tämä.", encoding="utf-8")
    (tmp_path / "osa1").mkdir()
    page = tmp_path / "osa1" / "05-tehtavat.md"
    converted, includes = convert.convert_includes(
        "<handout>\n\n{{#include ../exercises/handout.md}}\n\n</handout>\n", page)
    assert includes == 1
    assert "Tee tämä." in converted


@pytest.mark.parametrize("spec, warning", [
    ("./puuttuu.md", "sisällytettävä tiedosto puuttuu"),
    ("./on.md:ANCHOR", "tuntematon rivivalinta"),
])
def test_convert_includes_warns_instead_of_dropping_content(tmp_path, capsys,
                                                            spec, warning):
    """Hiljaa katoava sisällytys näyttäisi sivulla samalta kuin tyhjä
    tehtävänanto, joten makro jää näkyviin ja siitä varoitetaan."""
    (tmp_path / "on.md").write_text("sisältö\n", encoding="utf-8")
    text = f"{{{{#include {spec}}}}}\n"
    converted, includes = convert.convert_includes(text, tmp_path / "luku.md")
    assert (converted, includes) == (text, 0)
    assert warning in capsys.readouterr().err


# --- Ankkurit (README kohta 13) ----------------------------------------------

def test_convert_anchors_strips_the_accents_from_a_link():
    """Lähde kirjoittaa ankkurit mdBookin muodossa, jossa ääkköset säilyvät;
    Zensicalin otsikkotunnuksessa niitä ei ole."""
    text = "Ks. [ohje](../osa7/01-javafx-perusteet.md#ensimmäinen-sovellus).\n"
    converted, links, headings = convert.convert_anchors(text)
    assert (links, headings) == (1, 0)
    assert converted == "Ks. [ohje](../osa7/01-javafx-perusteet.md#ensimmainen-sovellus).\n"


def test_convert_anchors_strips_the_same_way_as_the_theme():
    """Riisuminen on sama NFKD-normalisointi kuin Python-Markdownin slugifyssä;
    muuten linkki osoittaisi tunnukseen, jota sivulla ei ole."""
    slugify = pytest.importorskip("markdown.extensions.toc").slugify
    for title in ("Käyttö", "Ensimmäinen JavaFX-sovellus",
                  "Comparable-rajapinta ja luonnollinen järjestys"):
        anchor = slugify(title, "-")
        text = f"[x](sivu.md#{slugify(title, '-', unicode=True)})"
        assert convert.convert_anchors(text)[0] == f"[x](sivu.md#{anchor})"


def test_convert_anchors_leaves_an_ascii_anchor_alone():
    """Ilman ääkkösiä ei riisuta mitään eikä osumaa lasketa."""
    text = "[x](01-rajapinta.md#alykoti-saadettava)\n"
    assert convert.convert_anchors(text) == (text, 0, 0)


def test_convert_anchors_leaves_an_outside_address_alone():
    """Ulkopuolisen osoitteen ankkurin muodosta päättää toinen sivusto."""
    text = "[x](https://fi.wikipedia.org/wiki/Java#Käyttö)\n"
    assert convert.convert_anchors(text) == (text, 0, 0)


def test_convert_anchors_skips_code_fences():
    """Aidassa näytetty linkki on esimerkki eikä linkki."""
    text = "```markdown\n[x](sivu.md#käyttö)\n```\n"
    assert convert.convert_anchors(text) == (text, 0, 0)


def test_convert_anchors_frees_the_heading_id():
    """attr_list vaatii välilyönnin aaltosulun edellä; muuten sulkulauseke jää
    otsikkotekstiin."""
    text = "## Älykoti: säädettävät laitteet{#alykoti-saadettava}\n"
    converted, links, headings = convert.convert_anchors(text)
    assert (links, headings) == (0, 1)
    assert converted == "## Älykoti: säädettävät laitteet {#alykoti-saadettava}\n"


def test_convert_anchors_leaves_a_spaced_heading_id_alone():
    """Välilyönnillä kirjoitettu tunnus on jo oikein."""
    text = "## Java Development Kit (JDK) {#jdk}\n"
    assert convert.convert_anchors(text) == (text, 0, 0)


def test_convert_anchors_is_repeatable():
    """Vahti ajaa muunnoksen joka tallennuksesta; toinen ajo ei saa muuttaa
    tulosta."""
    text = ("## Otsikko{#tunnus}\n\n[x](sivu.md#käyttö)\n")
    once = convert.convert_anchors(text)[0]
    assert convert.convert_anchors(once) == (once, 0, 0)


# --- Aidan attribuuttilista (README kohta 4) ---------------------------------

@pytest.mark.parametrize("info, expected", [
    ("java,ignore", "{ .java .ignore }"),
    ("java, ignore ", "{ .java .ignore }"),
    ("java,ignore,noplayground", "{ .java .ignore .noplayground }"),
    ("java", "java"),
    ("", ""),
])
def test_fence_info(info, expected):
    """mdBookin määreet attr_listin luokiksi, kieli ennallaan."""
    assert convert.fence_info(info) == expected


def test_fence_info_writes_numbers_as_attributes():
    """Piilo- ja korostusrivien numerot menevät attr_listin kautta lohkon diviin."""
    assert convert.fence_info("java,ignore", [1, 5], {"green": [2], "red": [3]}) == (
        '{ .java .ignore data-hidden="1 5" data-hl-green="2" data-hl-red="3" }')


def test_convert_fences_rewrites_opening_fence():
    text = "```java,ignore\nkoodi\n```\n"
    converted, fences, hidden, marked = convert.convert_fences(text)
    assert converted == "```{ .java .ignore }\nkoodi\n```\n"
    assert (fences, hidden, marked) == (1, 0, 0)


def test_convert_fences_keeps_indent_and_quote():
    """Sisennetty ja lainauslohkon sisällä oleva aita: rivin alku ennallaan."""
    converted, fences, *_ = convert.convert_fences(
        "> ```java,ignore\n> x\n> ```\n")
    assert converted.startswith("> ```{ .java .ignore }")
    assert fences == 1


def test_convert_fences_ignores_fences_inside_code():
    """Aidat käydään pareittain, jottei koodilohkon sisällä oleva aita muutu."""
    text = "````text\n```java,ignore\n````\n"
    converted, fences, hidden, marked = convert.convert_fences(text)
    assert converted == text
    assert (fences, hidden, marked) == (0, 0, 0)


# --- Piilorivit (README kohta 2) ---------------------------------------------

def test_hide_lines_strips_the_prefix_and_numbers_the_lines():
    """Etuliite pois ja rivinumerot talteen; piilottaminen tapahtuu selaimessa."""
    assert convert.hide_lines(["//-void main() {", "koodi;", "//-}"], "java") == (
        ["void main() {", "koodi;", "}"], [1, 3])


def test_hide_lines_keeps_the_rest_of_the_line_as_it_is():
    """Vain etuliite lähtee: sisennys ja etuliitteen jälkeinen väli jäävät."""
    assert convert.hide_lines(["    //-  IO.println(x);"], "java")[0] == [
        "      IO.println(x);"]


def test_hide_lines_keeps_the_quote_marker():
    """Lainauslohkon sisällä rivillä on ">"-etuliite: se on kirjoitettava
    takaisin."""
    assert convert.hide_lines(["> //-void main() {"], "java") == (
        ["> void main() {"], [1])


def test_hide_lines_numbers_from_the_rendered_body():
    """Markdown pudottaa aidan alun ja lopun tyhjät rivit, joten numerointi alkaa
    ensimmäisestä rivistä, jossa on jotain; lainauksessa tyhjä rivi on "> "."""
    assert convert.hide_lines(["", "> ", "//-a", "b", ""], "java")[1] == [1]


def test_hide_lines_only_touches_languages_with_a_prefix():
    """Etuliite on määritelty vain javalle ja javascriptille."""
    assert convert.hide_lines(["//-x"], "text") == (["//-x"], [])
    assert convert.hide_lines(["//-x"], "javascript") == (["x"], [1])


def test_convert_fences_hides_lines_and_writes_their_numbers():
    """Aita ilman määreitäkin kirjoitetaan uusiksi, jos siinä on piilorivejä:
    numerot tarvitaan attribuuttiin."""
    text = "```java\n//-void main() {\nkoodi;\n//-}\n```\n"
    converted, fences, hidden, _ = convert.convert_fences(text)
    assert converted == (
        '```{ .java data-hidden="1 3" }\n'
        "void main() {\n"
        "koodi;\n"
        "}\n"
        "```\n")
    assert (fences, hidden) == (1, 1)


def test_convert_fences_leaves_finished_fences_alone():
    """convert_files kirjoittaa aitansa valmiiksi ja käsittelee omat
    piilorivinsä itse, joten samaa runkoa ei käsitellä kahdesti."""
    text = '```{ .java .multifile }\n//-x\n```\n'
    assert convert.convert_fences(text) == (text, 0, 0, 0)


# --- Korostetut rivit (README kohta 9) ---------------------------------------

def test_mark_highlights_strips_the_markers_and_numbers_the_lines():
    """Merkintärivit pois ja väliin jääneet rivit talteen väreittäin."""
    assert convert.mark_highlights(
        ["a;", "// HIGHLIGHT_GREEN_BEGIN", "b;", "c;",
         "// HIGHLIGHT_GREEN_END", "d;"], "java") == (
        ["a;", "b;", "c;", "d;"], {"green": [2, 3]})


def test_mark_highlights_tolerates_the_spelling():
    """Merkinnät ovat aineistossa epätarkkoja ja mdBookin oma lauseke sietää
    sen: sisennys, "//HIGHLIGHT_" ilman väliä ja välit rivin lopussa."""
    assert convert.mark_highlights(
        ["    //HIGHLIGHT_RED_BEGIN  ", "        a;", "    // HIGHLIGHT_RED_END"],
        "java") == (["        a;"], {"red": [1]})


def test_mark_highlights_numbers_from_the_rendered_body():
    """Numerot lasketaan siitä rungosta, joka jää jäljelle: merkintärivi ei ole
    tyhjä rivi, joten aidan alun tyhjät lasketaan vasta sen poistuttua."""
    assert convert.mark_highlights(
        ["", "// HIGHLIGHT_GREEN_BEGIN", "", "a;", "// HIGHLIGHT_GREEN_END"],
        "java")[1] == {"green": [1]}


def test_mark_highlights_keeps_every_colour_apart():
    """Yhdessä lohkossa voi olla useita alueita ja värejä."""
    assert convert.mark_highlights(
        ["// HIGHLIGHT_GREEN_BEGIN", "a;", "// HIGHLIGHT_GREEN_END",
         "b;", "// HIGHLIGHT_RED_BEGIN", "c;", "// HIGHLIGHT_RED_END",
         "// HIGHLIGHT_GREEN_BEGIN", "d;", "// HIGHLIGHT_GREEN_END"],
        "java")[1] == {"green": [1, 4], "red": [3]}


def test_mark_highlights_only_touches_listed_languages():
    """Vain listatut kielet käsitellään; muissa merkintä jää näkyviin."""
    body = ["// HIGHLIGHT_GREEN_BEGIN", "a;", "// HIGHLIGHT_GREEN_END"]
    assert convert.mark_highlights(body, "text") == (body, {})


def test_mark_highlights_handles_settings_json():
    """Työkaluohjeiden settings.json: sisennetty merkintä poistuu ennen
    renderöintiä, joten JSON-lexeri ei näe "//"-riviä."""
    assert convert.mark_highlights(
        ["{", '    "a": 1,', "    // HIGHLIGHT_GREEN_BEGIN", '    "b": 2',
         "    // HIGHLIGHT_GREEN_END", "}"], "json") == (
        ["{", '    "a": 1,', '    "b": 2', "}"], {"green": [3]})


def test_mark_highlights_warns_about_an_unknown_colour(capsys):
    """Tuntematon väri jäisi hiljaisesti värittömäksi, joten siitä varoitetaan."""
    lines, colors = convert.mark_highlights(
        ["// HIGHLIGHT_PINK_BEGIN", "a;", "// HIGHLIGHT_PINK_END"], "java")
    assert (lines, colors) == (["a;"], {"pink": [1]})
    assert "tuntematon korostusväri" in capsys.readouterr().err


def test_convert_fences_writes_the_marked_lines_as_attributes():
    """Aita ilman määreitäkin kirjoitetaan uusiksi, jos siinä on korostuksia:
    numerot tarvitaan attribuuttiin."""
    text = ("```java\n// HIGHLIGHT_GREEN_BEGIN\nkoodi;\n"
            "// HIGHLIGHT_GREEN_END\n```\n")
    converted, fences, hidden, marked = convert.convert_fences(text)
    assert converted == '```{ .java data-hl-green="1" }\nkoodi;\n```\n'
    assert (fences, hidden, marked) == (1, 0, 1)


def test_convert_fences_numbers_hidden_lines_after_the_markers_are_gone():
    """Merkinnät ennen piilorivejä, koska merkintärivit lähtevät rungosta
    pois: piilorivi on rivi 3 vasta sen jälkeen, ei rivi 4."""
    text = ("```java\n//-void main() {\n// HIGHLIGHT_GREEN_BEGIN\nkoodi;\n"
            "// HIGHLIGHT_GREEN_END\n//-}\n```\n")
    converted, _, hidden, marked = convert.convert_fences(text)
    assert converted == (
        '```{ .java data-hidden="1 3" data-hl-green="2" }\n'
        "void main() {\n"
        "koodi;\n"
        "}\n"
        "```\n")
    assert (hidden, marked) == (1, 1)


# --- Monitiedostolohkot (README kohta 5) -------------------------------------

def test_split_files_tolerates_sloppy_markers():
    """mdBookin tapaan: "//FILE:" ilman väliä, välejä nimen perässä, FILE_END
    vapaaehtoinen ja ylimääräinen FILE_END ohitetaan."""
    body = [
        "//FILE: Main.java",
        "public class Main { }",
        "// FILE_END",
        "// FILE: Valo.java  ",
        "public class Valo { }",
    ]
    assert convert.split_files(body) == [
        ("Main.java", ["public class Main { }"]),
        ("Valo.java", ["public class Valo { }"]),
    ]


def test_split_files_without_markers():
    assert convert.split_files(["tavallista koodia"]) == []


def test_convert_files_makes_one_tab_per_file():
    text = "```java,ignore\n// FILE: A.java\na\n// FILE: B.java\nb\n```\n"
    converted, blocks, files, hidden, marked = convert.convert_files(text)
    assert (blocks, files, hidden, marked) == (1, 2, 0, 0)
    # Jokainen tiedosto omaksi välilehdekseen ja aidakseen, alkuperäisen aidan
    # määreineen ja multifile-merkinnällä.
    assert converted == (
        '=== "A.java"\n'
        "\n"
        "    ```{ .java .ignore .multifile }\n"
        "    a\n"
        "    ```\n"
        "\n"
        '=== "B.java"\n'
        "\n"
        "    ```{ .java .ignore .multifile }\n"
        "    b\n"
        "    ```\n"
        "\n"
    )


def test_convert_files_marks_files_for_the_run_button():
    """Ajonappi lähettää tiedostot yhtenä ohjelmana, joten aidat merkitään
    saman lohkon tiedostoiksi."""
    text = "```java\n// FILE: A.java\na\n```\n"
    converted, *_ = convert.convert_files(text)
    assert "```{ .java .multifile }" in converted


def test_convert_files_leaves_language_less_block_without_marker():
    """Kielettömässä lohkossa (aineiston .fxml) määre katoaa kielen mukana:
    ilman kieltä ei ole ajonappia eikä siis merkinnälle käyttöä."""
    text = "```\n// FILE: A.fxml\na\n```\n"
    converted, *_ = convert.convert_files(text)
    assert "    ```\n" in converted
    assert "multifile" not in converted


def test_convert_files_hides_lines_file_by_file():
    """Rivinumerot lasketaan sen aidan sisällä, jossa rivi lopulta on: toisen
    tiedoston piilorivi on sen oma rivi 1 eikä koko lohkon rivi 4."""
    text = "```java\n// FILE: A.java\na\n// FILE: B.java\n//-b\n```\n"
    converted, _, _, hidden, _ = convert.convert_files(text)
    assert "    ```{ .java .multifile }\n    a\n" in converted
    assert '    ```{ .java .multifile data-hidden="1" }\n    b\n' in converted
    assert hidden == 1


def test_convert_files_marks_lines_file_by_file():
    """Kuten piiloriveillä: toisen tiedoston korostettu rivi on sen oma rivi 1."""
    text = ("```java\n// FILE: A.java\na\n// FILE: B.java\n"
            "// HIGHLIGHT_RED_BEGIN\nb\n// HIGHLIGHT_RED_END\n```\n")
    converted, _, _, _, marked = convert.convert_files(text)
    assert "    ```{ .java .multifile }\n    a\n" in converted
    assert '    ```{ .java .multifile data-hl-red="1" }\n    b\n' in converted
    assert marked == 1


def test_convert_files_leaves_ordinary_block_alone():
    text = "```java\nkoodi\n```\n"
    assert convert.convert_files(text) == (text, 0, 0, 0, 0)


def test_convert_files_warns_instead_of_dropping_code(capsys):
    """Koodi ennen ensimmäistä merkintää jätetään ennalleen ja siitä
    varoitetaan."""
    text = "```java\nirrallinen\n// FILE: A.java\na\n```\n"
    assert convert.convert_files(text) == (text, 0, 0, 0, 0)
    assert "koodia ennen ensimmäistä" in capsys.readouterr().err


# --- Avattavat osiot (README kohta 8) ----------------------------------------

def test_convert_details_marks_the_block_for_markdown():
    """Ilman markdown-attribuuttia Python-Markdown ei käsittele lohkon
    sisältöä lainkaan, vaan numeroitu lista ja linkit jäävät lähdemuotoonsa."""
    text = "<details><summary>Vinkki</summary>\n\n1. eka\n2. toka\n\n</details>\n"
    converted, tags, summaries = convert.convert_details(text)
    assert converted.startswith('<details markdown="1"><summary>Vinkki</summary>')
    assert (tags, summaries) == (1, 0)


def test_convert_details_keeps_existing_attributes():
    """Aineiston <details closed> jää paikalleen, vaikka attribuutti ei tee
    mitään."""
    converted, tags, summaries = convert.convert_details("<details closed>\n")
    assert converted == '<details closed markdown="1">\n'
    assert (tags, summaries) == (1, 0)


def test_convert_details_is_repeatable():
    """Jo käännetty tagi ei saa saada toista attribuuttia."""
    text = '<details markdown="1">\n'
    assert convert.convert_details(text) == (text, 0, 0)


def test_convert_details_ignores_details_inside_code():
    """Aidat käydään pareittain, jottei koodissa näytetty esimerkki muuttuisi."""
    text = "```html\n<details>\n```\n"
    assert convert.convert_details(text) == (text, 0, 0)


def test_convert_details_ignores_a_tag_in_inline_code():
    """Rivinsisäisessä koodissa tagi on tekstiä, joka näkyy sivulla."""
    text = "Kirjoita `<summary>`-tagien väliin selvitys.\n\nSeuraava kappale.\n"
    assert convert.convert_details(text) == (text, 0, 0)
    converted, _, _ = convert.convert_details("`<details>` ja <details>\n")
    assert converted == '`<details>` ja <details markdown="1">\n'


def test_escape_pi_in_details_turns_code_with_pi_into_raw_code():
    """md_in_html lukee "<?":n käsittelyohjeeksi (ks. PI_CODE_RE), joten
    koodijakso kirjoitetaan raakana entiteetein; rivinvaihto jakson sisällä
    sallitaan."""
    text = ('<details markdown="1"><summary>S</summary>\n\n'
            'Tyyppi on `Change<?\nextends E>` eli `List<? extends T>`.\n\n</details>\n')
    converted, count = convert.escape_pi_in_details(text)
    assert count == 2
    assert "<code>Change&lt;?\nextends E&gt;</code>" in converted
    assert "<code>List&lt;? extends T&gt;</code>" in converted


def test_escape_pi_in_details_leaves_other_code_alone():
    """Vain lohkon sisällä ja vain jaksot, joissa on "<?": muu koodi, lohkon
    ulkopuolinen teksti ja koodiaidat jäävät ennalleen."""
    text = ('Ulkona `List<? extends T>`.\n\n'
            '<details markdown="1"><summary>S</summary>\n\n'
            '`Change<E>` ja\n\n```xml\n<?xml version="1.0"?>\n```\n\n</details>\n'
            '<details><summary>Ilman attribuuttia</summary>`<?`</details>\n')
    assert convert.escape_pi_in_details(text) == (text, 0)


def test_convert_details_marks_a_summary_that_is_its_own_block():
    """Monirivinen yhteenveto tarvitsee markdown="block": "1" jäsentäisi
    <summary>-tagin sisällön vain rivinsisäisesti."""
    text = ("<details><summary>\n\n### Kulujen seuranta\n\nKuvaus.\n\n"
            "</summary>\n\nSisältö.\n\n</details>\n")
    converted, tags, summaries = convert.convert_details(text)
    assert converted.startswith(
        '<details markdown="1"><summary markdown="block">')
    assert (tags, summaries) == (1, 1)


def test_convert_details_leaves_a_one_line_summary_alone():
    """Yhden rivin yhteenvedossa ei ole Markdownia, ja markdown="block"
    käärisi tekstin <p>:hen eli muuttaisi avauspalkin välistyksen."""
    converted, _, summaries = convert.convert_details(
        "<details><summary>Vinkki</summary>\n")
    assert "<summary>" in converted
    assert summaries == 0


def test_convert_details_leaves_a_wrapped_summary_alone():
    """Ilman tyhjää riviä pulldown-cmark ei jäsennä yhteenvetoa Markdownina,
    joten sitä ei merkitä."""
    text = "<details><summary>Valinnaista lisätietoa:\nJava ei voi</summary>\n"
    converted, _, summaries = convert.convert_details(text)
    assert "<summary>Valinnaista" in converted
    assert summaries == 0


def test_drop_breaks_removes_the_spacer_between_two_blocks():
    """Väljyydeksi kirjoitettu <br /> jäisi omaksi kappaleekseen ja
    kolminkertaistaisi lohkojen välin; tyhjiä rivejä jää yksi."""
    text = "</details>\n\n<br />\n\n<details>\n"
    assert convert.drop_breaks(text) == ("</details>\n\n<details>\n", 1)


def test_drop_breaks_accepts_every_spelling():
    """Aineistossa muoto on <br />, mutta HTML sallii myös nämä."""
    for tag in ("<br>", "<br/>", "<br />", "<br />  "):
        text = f"eka\n\n{tag}\n\ntoka\n"
        assert convert.drop_breaks(text) == ("eka\n\ntoka\n", 1)


def test_drop_breaks_keeps_a_line_break_inside_a_paragraph():
    """Rivin lopussa <br /> on oikea rivinvaihto eikä väljyyttä."""
    text = "rivi<br />\nseuraava rivi\n"
    assert convert.drop_breaks(text) == (text, 0)


def test_drop_breaks_keeps_an_indented_tag():
    """Sisennetty rivi voisi olla sisennettyä koodia, ks. BREAK_LINE_RE."""
    text = "eka\n\n    <br />\n\ntoka\n"
    assert convert.drop_breaks(text) == (text, 0)


def test_drop_breaks_ignores_breaks_inside_code():
    """Aidat käydään pareittain kuten convert_detailsissä."""
    text = "```html\n\n<br />\n\n```\n"
    assert convert.drop_breaks(text) == (text, 0)


def test_drop_breaks_is_repeatable():
    """convert.py ajetaan uudelleen aina kun lähde muuttuu."""
    text = "</details>\n\n<details>\n"
    assert convert.drop_breaks(text) == (text, 0)


# --- Luokkakaaviot (README kohta 15) -----------------------------------------

def test_plantuml_encode_round_trips():
    """Osoitepala on raakaa deflatea PlantUMLin base64-aakkostolla. Valmista
    vertailumerkkijonoa ei voi kirjoittaa, koska zlib saa pakata monella
    tavalla, joten puretaan takaisin."""
    source = "@startuml\nclass Kissa\n@enduml"
    encoded = convert.plantuml_encode(source)
    reverse = {ch: i for i, ch in enumerate(convert.PLANTUML_ALPHABET)}
    bits = "".join(f"{reverse[ch]:06b}" for ch in encoded)
    data = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits) // 8 * 8, 8))
    assert zlib.decompress(data, -15) == source.encode("utf-8")


def test_convert_plantuml_replaces_the_fence_with_an_image(monkeypatch):
    """Ilman muunnosta aidan sisältö olisi sivulla koodilohkona."""
    monkeypatch.setattr(convert, "plantuml_svg", lambda source: "abc.svg")
    text = "ennen\n\n```plantuml\n@startuml\nclass Kissa\n@enduml\n```\n\njälkeen\n"
    converted, diagrams, used = convert.convert_plantuml(
        text, convert.DOCS / "harjoitustyo.md")
    assert converted == ("ennen\n\n![UML-luokkakaavio]"
                         "(assets/plantuml/abc.svg){ .uml }\n\njälkeen\n")
    assert (diagrams, used) == (1, {"abc.svg"})


def test_convert_plantuml_path_follows_the_page(monkeypatch):
    """Zensical ratkaisee suhteellisen osoitteen lähdetiedoston mukaan, joten
    alahakemistossa oleva sivu tarvitsee yhden "../":n."""
    monkeypatch.setattr(convert, "plantuml_svg", lambda source: "abc.svg")
    converted, _, _ = convert.convert_plantuml(
        "```plantuml\n@startuml\n@enduml\n```\n", convert.DOCS / "osa3/01-perinta.md")
    assert "(../assets/plantuml/abc.svg)" in converted


def test_convert_plantuml_keeps_the_fence_when_the_server_is_silent(monkeypatch):
    """Kaaviot ovat versionhallinnassa, joten käännös ei tarvitse verkkoa; jos
    palvelin ei vastaa, aita jää ennalleen eikä käännös kaadu."""
    monkeypatch.setattr(convert, "plantuml_svg", lambda source: None)
    text = "```plantuml\n@startuml\n@enduml\n```\n"
    assert convert.convert_plantuml(text, convert.DOCS / "sivu.md") == (text, 0, set())


def test_convert_plantuml_leaves_an_unclosed_fence_alone(monkeypatch):
    """Sulkematon aita on aineiston virhe, ei syy niellä loppusivua."""
    monkeypatch.setattr(convert, "plantuml_svg", lambda source: "abc.svg")
    text = "```plantuml\n@startuml\n"
    assert convert.convert_plantuml(text, convert.DOCS / "sivu.md") == (text, 0, set())


def test_convert_svgbob_wraps_the_drawing_in_a_div(monkeypatch):
    """Paljas <svg> ei ole Python-Markdownille lohkotason HTML:ää: se päätyisi
    kappaleen sisään ja rivinvaihdot <br />-tageiksi. Kääre on divi, joka on."""
    monkeypatch.setattr(convert, "svgbob_svg",
                        lambda art: '<svg class="svgbob">\n<text>a</text>\n</svg>')
    converted, drawings, used = convert.convert_svgbob(
        "ennen\n\n```bob\n+---+\n```\n\njälkeen\n")
    assert converted == ('ennen\n\n<div class="svgbob">\n<svg class="svgbob">\n'
                         "<text>a</text>\n</svg>\n</div>\n\njälkeen\n")
    assert (drawings, len(used)) == (1, 1)


def test_convert_svgbob_drops_blank_lines(monkeypatch):
    """svgbobin tyylilohkossa on tyhjiä rivejä, ja tyhjä rivi lopettaisi raa'an
    HTML-lohkon: loppu kaaviosta päätyisi sivulle tekstinä."""
    monkeypatch.setattr(convert, "svgbob_svg",
                        lambda art: "<svg>\n\n<text>a</text>\n\n</svg>")
    converted, _, _ = convert.convert_svgbob("```bob\n+---+\n```\n")
    assert "\n\n" not in converted.strip()


def test_convert_svgbob_gives_every_diagram_its_own_ids(monkeypatch):
    """svgbob kirjoittaa joka kaavioon samat nuolenkärkimäärittelyt, joten
    url(#arrow) osoittaisi aina sivun ensimmäiseen."""
    monkeypatch.setattr(
        convert, "svgbob_svg",
        lambda art: '<svg><marker id="arrow"/><line marker-end="url(#arrow)"/></svg>')
    converted, _, _ = convert.convert_svgbob("```bob\na\n```\n\n```bob\nb\n```\n")
    assert 'id="bob1-arrow"' in converted and 'url(#bob1-arrow)' in converted
    assert 'id="bob2-arrow"' in converted and 'url(#bob2-arrow)' in converted


def test_convert_svgbob_keeps_the_fence_without_the_tool(monkeypatch):
    """Kaaviot ovat välimuistissa; ilman svgbobia aita jää ennalleen eikä
    käännös kaadu."""
    monkeypatch.setattr(convert, "svgbob_svg", lambda art: None)
    text = "```bob\n+---+\n```\n"
    assert convert.convert_svgbob(text) == (text, 0, set())


@pytest.fixture
def cargo(monkeypatch, tmp_path):
    """svgbob_cli puuttuu, cargo on. Asennus kirjoittaa komennon CARGO_HOMEen
    (tmp_path), joka ei ole PATHissa. -> ajetut komennot."""
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if command[1:2] == ["install"]:
            (tmp_path / "bin").mkdir()
            (tmp_path / "bin" / "svgbob_cli").touch(mode=0o755)
        return subprocess.CompletedProcess(command, 0, stdout="<svg/>")

    which = shutil.which
    monkeypatch.setattr(convert.shutil, "which", lambda name, path=None:
                        which(name, path=path) if path else
                        "/usr/bin/cargo" if name == "cargo" else None)
    monkeypatch.setattr(convert.subprocess, "run", run)
    monkeypatch.setenv("CARGO_HOME", str(tmp_path))
    monkeypatch.delenv("CARGO_INSTALL_ROOT", raising=False)
    monkeypatch.setattr(convert, "SVGBOB_DIR", tmp_path / "cache")
    monkeypatch.setattr(convert, "FAILED", set())
    convert.install_svgbob.cache_clear()
    yield calls
    convert.install_svgbob.cache_clear()


def test_svgbob_svg_installs_the_tool_for_a_new_drawing(cargo, tmp_path):
    """Uusi kaavio ilman svgbob_cli:tä: asennetaan kiinnitetty versio kerran
    ja piirretään asennetulla komennolla, vaikkei se ole PATHissa."""
    assert convert.svgbob_svg("+--+") == "<svg/>"
    assert convert.svgbob_svg("+----+") == "<svg/>"
    command = str(tmp_path / "bin" / "svgbob_cli")
    assert cargo == [["/usr/bin/cargo", "install", "--locked", "svgbob_cli@0.7.6"],
                     [command, *convert.SVGBOB_OPTIONS],
                     [command, *convert.SVGBOB_OPTIONS]]


def test_svgbob_svg_does_not_install_in_strict_mode(cargo, monkeypatch):
    """Julkaisussa kaavion kuuluu olla jo välimuistissa; puute on virhe."""
    monkeypatch.setattr(convert, "STRICT", True)
    assert convert.svgbob_svg("+--+") is None
    assert cargo == [] and convert.FAILED == {"svgbob"}


def test_svgbob_svg_warns_without_cargo(cargo, monkeypatch):
    monkeypatch.setattr(convert.shutil, "which", lambda name, path=None: None)
    assert convert.svgbob_svg("+--+") is None
    assert cargo == [] and convert.FAILED == {"svgbob"}


# --- Mermaid-kaaviot ---------------------------------------------------------

def test_convert_mermaid_wraps_the_diagram_in_a_div(monkeypatch):
    """Aita -> div.jyu-mermaid, jossa piirtäjän SVG; käytetty tiedosto on
    lähteen sha1. Tyhjät rivit pois kuten svgbobissa."""
    monkeypatch.setattr(convert, "IMAGE_ZOOM", False)
    monkeypatch.setattr(convert, "mermaid_svg",
                        lambda source: "<svg>\n\n<text>a</text>\n</svg>")
    converted, diagrams, used = convert.convert_mermaid(
        "ennen\n\n```mermaid\nclassDiagram\nA <|-- B\n```\n\njälkeen\n")
    assert converted == ('ennen\n\n<div class="jyu-mermaid">\n<svg>\n<text>a</text>\n'
                         "</svg>\n</div>\n\njälkeen\n")
    assert diagrams == 1
    assert used == {convert.mermaid_name("classDiagram\nA <|-- B\n")}


def test_mermaid_name_changes_with_the_renderer(monkeypatch):
    """Nimi on lähteen ja piirtäjän sha1: piirtäjän version tai korjauksen
    muutos piirtää kaaviot uudelleen, vaikka lähde on sama."""
    name = convert.mermaid_name("a\n")
    assert name.endswith(".svg") and name != convert.mermaid_name("b\n")
    monkeypatch.setattr(convert, "mermaid_renderer", lambda: "toinen piirtäjä")
    assert convert.mermaid_name("a\n") != name


def test_mermaid_renderer_names_the_versions_and_the_patches():
    renderer = convert.mermaid_renderer()
    assert "beautiful-mermaid@" in renderer and "elkjs@" in renderer
    assert "fixedAlignment" in renderer  # mermaid/patches/
    assert "renderMermaidSVG" in renderer  # render.mjs


def test_mermaid_installed_wants_a_newer_install_than_the_lock(monkeypatch, tmp_path):
    """npm ci:n merkki (node_modules/.package-lock.json) lukitustiedostoa ja
    korjauksia vanhempi = asennus on vanha, piirretään vasta asennuksen jälkeen."""
    monkeypatch.setattr(convert, "MERMAID_TOOL", tmp_path)
    monkeypatch.setattr(convert, "MERMAID_MODULES", tmp_path / "node_modules")
    monkeypatch.setattr(convert, "MERMAID_PATCHES", tmp_path / "patches")
    (tmp_path / "patches").mkdir()
    (tmp_path / "node_modules").mkdir()
    assert not convert.mermaid_installed()
    lock, patch = tmp_path / "package-lock.json", tmp_path / "patches" / "a.patch"
    marker = tmp_path / "node_modules" / ".package-lock.json"
    for path, time in ((lock, 1), (patch, 2), (marker, 3)):
        path.write_text("")
        os.utime(path, (time, time))
    assert convert.mermaid_installed()
    os.utime(patch, (4, 4))
    assert not convert.mermaid_installed()


def test_convert_mermaid_strips_the_fence_indent(monkeypatch):
    """Sisennetty aita (esim. luettelon kohdassa): sisennys pois lähteestä,
    jotta sama kaavio on sama tiedosto, ja takaisin SVG:n riveille."""
    monkeypatch.setattr(convert, "IMAGE_ZOOM", False)
    sources = []
    monkeypatch.setattr(convert, "mermaid_svg",
                        lambda source: sources.append(source) or "<svg/>")
    converted, _, _ = convert.convert_mermaid("    ```mermaid\n    graph TD\n    A\n    ```\n")
    assert sources == ["graph TD\nA\n"]
    assert converted == '    <div class="jyu-mermaid">\n    <svg/>\n    </div>\n'


def test_convert_mermaid_gives_every_diagram_its_own_ids(monkeypatch):
    """beautiful-mermaid kirjoittaa joka kaavioon samat nuolenkärjet
    (id="cls-arrow"), joten saman sivun kaaviot saavat etuliitteen."""
    monkeypatch.setattr(
        convert, "mermaid_svg",
        lambda source: '<svg><marker id="cls-arrow"/><path marker-end="url(#cls-arrow)"/></svg>')
    converted, _, _ = convert.convert_mermaid(
        "```mermaid\na\n```\n\n```mermaid\nb\n```\n")
    assert 'id="mm1-cls-arrow"' in converted and "url(#mm1-cls-arrow)" in converted
    assert 'id="mm2-cls-arrow"' in converted and "url(#mm2-cls-arrow)" in converted


def test_convert_mermaid_links_the_diagram_to_its_zoom(monkeypatch):
    """kirja.toml: kuvasuurennus = true: kaavio on GLightboxin inline-linkki,
    joka osoittaa SVG:hen itseensä (mermaid_zoom). Leveys 2 kertaa viewBox,
    enintään ikkunan levyinen. Kääre saa viewBox-leveyden muuttujaan, josta
    diagrams.css laskee kaavion em-leveyden."""
    monkeypatch.setattr(convert, "IMAGE_ZOOM", True)
    monkeypatch.setattr(convert, "mermaid_svg",
                        lambda source: '<svg viewBox="0 0 700.4 300" width="700.4">\n</svg>')
    converted, _, _ = convert.convert_mermaid("  ```mermaid\n  a\n  ```\n")
    assert converted == (
        '  <div class="jyu-mermaid" style="--jyu-mermaid-width: 700.4">\n'
        '  <a class="glightbox" href="#mm1-kaavio" data-type="inline"'
        ' data-width="min(95vw, 1401px)" data-height="auto">\n'
        '  <svg id="mm1-kaavio" viewBox="0 0 700.4 300" width="700.4">\n'
        "  </svg>\n  </a>\n  </div>\n")


def mermaid_class(attributes: int, methods: int) -> str:
    """beautiful-mermaid 1.1.3:n luokkaryhmä: otsikko 32 px, jäsenrivi 20 px,
    osaston pystyväli 8 px ja tyhjä osasto 8 px."""
    attribute_height = attributes * 20 + 8 if attributes else 8
    method_height = methods * 20 + 8 if methods else 8
    method_top = 72 + attribute_height
    rows = [f'  <text x="48" y="{72 + 14 + i * 20}" class="mono" dy="0.35em">a{i}</text>'
            for i in range(attributes)]
    rows.append(f'  <line x1="40" y1="{method_top}" x2="160" y2="{method_top}" />')
    rows += [f'  <text x="48" y="{method_top + 14 + i * 20}" class="mono" dy="0.35em">m{i}</text>'
             for i in range(methods)]
    return "\n".join([
        '<g class="class-node" data-id="A" data-label="A">',
        f'  <rect x="40" y="40" width="120" height="{32 + attribute_height + method_height}" />',
        '  <rect x="40" y="40" width="120" height="32" />',
        '  <text x="100" y="56" text-anchor="middle" dy="4.55">A</text>',
        '  <line x1="40" y1="72" x2="160" y2="72" />',
        *rows, "</g>"])


def test_mermaid_clean_fills_a_class_without_members_with_its_name():
    """Jäsenetön luokka: kaksi tyhjää 8 px:n osastoa pois, otsikon tausta koko
    laatikkoon ja nimi keskelle. Laatikon koko pysyy, koska viivat päättyvät
    sen reunaan."""
    assert convert.mermaid_clean(mermaid_class(0, 0)) == "\n".join([
        '<g class="class-node" data-id="A" data-label="A">',
        '  <rect x="40" y="40" width="120" height="48" />',
        '  <rect x="40" y="40" width="120" height="48" />',
        '  <text x="100" y="64" text-anchor="middle" dy="4.55">A</text>',
        "</g>"])


@pytest.mark.parametrize(("attributes", "methods", "shift"), [(0, 2, -4), (2, 0, 4)])
def test_mermaid_clean_drops_one_empty_section(attributes, methods, shift):
    """Toinen osasto tyhjä: sen rajaviiva pois ja jäsenet puolet tyhjästä
    tilasta kohti sitä, jolloin ylä- ja alareunaan jää yhtä paljon tilaa."""
    cleaned = convert.mermaid_clean(mermaid_class(attributes, methods))
    assert cleaned.count("<line") == 1 and 'y1="72"' in cleaned
    rows = [float(y) for y in re.findall(r'y="([^"]*)" class="mono"', cleaned)]
    first = 72 + 14 if attributes else 80 + 14
    assert rows == [first + shift, first + 20 + shift]
    assert 'y="56"' in cleaned


def test_mermaid_clean_keeps_a_class_with_both_sections():
    group = mermaid_class(1, 1)
    assert convert.mermaid_clean(group) == group


def test_convert_mermaid_keeps_the_fence_without_the_renderer(monkeypatch):
    """Kaaviot ovat välimuistissa; ilman piirtäjää aita jää ennalleen eikä
    käännös kaadu (--strict kaataa, ks. FAILED)."""
    monkeypatch.setattr(convert, "mermaid_svg", lambda source: None)
    text = "```mermaid\nclassDiagram\n```\n"
    assert convert.convert_mermaid(text) == (text, 0, set())


def test_convert_mermaid_leaves_an_unclosed_fence_alone(monkeypatch):
    monkeypatch.setattr(convert, "mermaid_svg", lambda source: "<svg/>")
    text = "```mermaid\nclassDiagram\n"
    assert convert.convert_mermaid(text) == (text, 0, set())


# beautiful-mermaid 1.1.3:n tuloste olennaisilta osiltaan.
MERMAID_RAW = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 236" width="200" height="236" style="--bg:#FFFFFF;--fg:#27272A">
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&amp;display=swap');
  @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&amp;display=swap');
  text { font-family: 'Inter', system-ui, sans-serif; }
  .mono { font-family: 'JetBrains Mono', 'SF Mono', 'Fira Code', ui-monospace, monospace; }
  svg {
    --_text:          var(--fg);
  }
</style>
<text x="48" y="94" class="mono"><tspan fill="a">- </tspan><tspan fill="b">kortit</tspan><tspan fill="c">: </tspan><tspan fill="d">List~Kortti~</tspan></text>
<text x="48" y="114" class="mono" font-style="italic"><tspan fill="a">+ </tspan><tspan fill="b">huolla()</tspan><tspan fill="c">: </tspan><tspan fill="d">* boolean</tspan></text>
<text x="48" y="134" class="mono" font-style="italic"><tspan fill="a">+ </tspan><tspan fill="b">puhdista()</tspan><tspan fill="c">: </tspan><tspan fill="d">*</tspan></text>
<text x="48" y="154" class="mono" text-decoration="underline"><tspan fill="a">+ </tspan><tspan fill="b">laske()</tspan><tspan fill="c">: </tspan><tspan fill="d">$ int</tspan></text>
</svg>
"""


def test_mermaid_clean_takes_fonts_and_colors_from_the_page():
    """Google Fontsin @import-rivit pois, kirjasimet teeman muuttujiksi ja
    juuren värit (style-attribuutti) pois: diagrams.css antaa --bg:n ja --fg:n,
    eikä attribuutti saa voittaa sitä."""
    cleaned = convert.mermaid_clean(MERMAID_RAW)
    assert "@import" not in cleaned and "googleapis" not in cleaned
    assert "  text { font-family: var(--md-text-font-family); }\n" in cleaned
    assert "  .mono { font-family: var(--md-code-font-family); }\n" in cleaned
    assert cleaned.startswith('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 236"'
                              ' width="200" height="236">\n<style>\n  text {')
    assert "--_text:          var(--fg);" in cleaned


def test_mermaid_clean_writes_members_in_uml_notation():
    """Geneerinen tyyppi kulmasulkeisiin (XML-koodattuna) ja abstraktin tai
    staattisen jäsenen merkki pois tekstistä; kursiivi ja alleviivaus jäävät.
    Ilman paluutyyppiä myös kaksoispiste pois."""
    cleaned = convert.mermaid_clean(MERMAID_RAW)
    texts = [re.sub(r"<[^>]+>", "", t) for t in re.findall(r"<text[^>]*>.*?</text>", cleaned)]
    assert texts == ["- kortit: List&lt;Kortti&gt;", "+ huolla(): boolean",
                     "+ puhdista()", "+ laske(): int"]
    assert cleaned.count('font-style="italic"') == 2
    assert cleaned.count('text-decoration="underline"') == 1


@pytest.fixture
def npm(monkeypatch, tmp_path):
    """node ja npm ovat, piirtäjän paketit (node_modules) puuttuvat. Asennus
    luo hakemiston ja npm ci:n merkin (ks. mermaid_installed). -> ajetut
    komennot."""
    calls = []
    modules = tmp_path / "node_modules"

    def run(command, **kwargs):
        calls.append(command)
        if command[1:2] == ["ci"]:
            modules.mkdir()
            (modules / ".package-lock.json").write_text("")
        return subprocess.CompletedProcess(command, 0, stdout="<svg/>")

    monkeypatch.setattr(convert.shutil, "which", lambda name, path=None:
                        f"/usr/bin/{name}" if name in ("node", "npm") else None)
    monkeypatch.setattr(convert.subprocess, "run", run)
    monkeypatch.setattr(convert, "MERMAID_MODULES", modules)
    monkeypatch.setattr(convert, "MERMAID_DIR", tmp_path / "cache")
    monkeypatch.setattr(convert, "FAILED", set())
    convert.install_mermaid.cache_clear()
    yield calls
    convert.install_mermaid.cache_clear()


def test_mermaid_svg_installs_the_packages_for_a_new_diagram(npm, tmp_path):
    """Uusi kaavio ilman paketteja: npm ci kerran, sitten piirto; toinen kaavio
    piirtyy ilman asennusta ja tulos jää välimuistiin."""
    assert convert.mermaid_svg("a") == "<svg/>"
    assert convert.mermaid_svg("b") == "<svg/>"
    render = ["/usr/bin/node", str(convert.MERMAID_RENDER)]
    assert npm == [["/usr/bin/npm", "ci", "--no-audit", "--no-fund"], render, render]
    assert sorted(p.name for p in (tmp_path / "cache").iterdir()) == sorted(
        convert.mermaid_name(s) for s in "ab")
    assert convert.FAILED == set()
    assert convert.RENDERED["mermaid"] == 2


def test_mermaid_svg_reads_the_cache_without_the_renderer(npm, tmp_path):
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / convert.mermaid_name("a")).write_text("<svg>x</svg>")
    assert convert.mermaid_svg("a") == "<svg>x</svg>"
    assert npm == []


def test_mermaid_svg_does_not_install_in_strict_mode(npm, monkeypatch):
    """Julkaisussa kaavion kuuluu olla jo välimuistissa; puute on virhe."""
    monkeypatch.setattr(convert, "STRICT", True)
    assert convert.mermaid_svg("a") is None
    assert npm == [] and convert.FAILED == {"mermaid"}


def test_mermaid_svg_warns_without_node(npm, monkeypatch):
    monkeypatch.setattr(convert.shutil, "which", lambda name, path=None: None)
    assert convert.mermaid_svg("a") is None
    assert npm == [] and convert.FAILED == {"mermaid"}


def test_mermaid_svg_reports_a_broken_diagram(npm, monkeypatch, capsys):
    """Piirtäjän virhe (syntaksi, tyhjä kaavio): aita jää, varoitus kertoo
    syyn, eikä välimuistiin jää mitään."""
    convert.MERMAID_MODULES.mkdir()
    (convert.MERMAID_MODULES / ".package-lock.json").write_text("")

    def run(command, **kwargs):
        raise subprocess.CalledProcessError(1, command, stderr="rivi 2: odottamaton merkki\n")
    monkeypatch.setattr(convert.subprocess, "run", run)
    assert convert.mermaid_svg("a") is None
    assert convert.FAILED == {"mermaid"}
    assert "mermaid-kaavio ei piirry: rivi 2: odottamaton merkki" in capsys.readouterr().err
    assert not convert.MERMAID_DIR.exists()


@pytest.mark.parametrize("art, svg, problem", [
    # svgbob 0.7.6:n oikea tuloste: palat menevät päällekkäin, ä ja n puuttuvat.
    ("| Käännä |\n", '<text x="18" y="12">Kän</text><text x="34" y="12">änä</text>',
     "teksti sotkeutuu: | Käännä |"),
    ('| "Käännä" |\n', '<text x="18" y="12" >Käännä</text>', None),
    ("  Main()\n", '<text x="18" y="12" >Main</text>',
     "sulut piirtyvät kaarina: Main()"),
    ('  "Main()"\n', '<text x="18" y="12" >Main()</text>', None),
    ("( )\n", "", None),
    # Soikio, jonka sisällä on tekstiä: väli sulun jälkeen kertoo aikomuksen.
    ("|---( -148)---( 18  )--->\n", "", None),
])
def test_svgbob_problems(art, svg, problem):
    """Kumpaakaan vikaa ei näe ilman kuvaa, ja lainausmerkit korjaavat
    molemmat; piirrosmerkkinä käytetty sulku (tyhjä tai soikio) ei ole vika."""
    assert convert.svgbob_problems(art, svg) == ([problem] if problem else [])


@pytest.mark.parametrize("texts, size", [
    # Lainattu teksti oikealla ja alla: svgbob 0.7.6 mitoittaa vain laatikon.
    ('<text x="74" y="12" >pitka teksti tassa</text>', (224, 64)),
    ('<text x="18" y="76" >alla</text>', (56, 96)),
    ('<text x="18" y="28" >a</text>', (56, 64)),
    ("", (56, 64)),
])
def test_svgbob_fit_text(texts, size):
    """Koko kasvaa sekä <svg>:ssä että taustassa, muttei piirroksen laatikossa
    eikä koskaan pienene."""
    svg = ('<svg width="56" height="64" class="svgbob">'
           '<rect class="backdrop" x="0" y="0" width="56" height="64"></rect>'
           f'<rect x="20" y="8" width="24" height="32"></rect>{texts}</svg>')
    fitted = convert.svgbob_fit_text(svg)
    assert fitted.count('width="%d" height="%d"' % size) == 2
    assert 'width="24" height="32"' in fitted


def test_convert_svgbob_warns_with_the_page(monkeypatch, capsys):
    monkeypatch.setattr(convert, "svgbob_svg",
                        lambda art: '<svg><text x="2" y="12" >Main</text></svg>')
    convert.convert_svgbob("```bob\nMain()\n```\n", "osa2/sivu.md")
    assert ("varoitus: osa2/sivu.md: svgbob-kaavio, sulut piirtyvät kaarina: Main()"
            in capsys.readouterr().err)


# --- Vaatimusdivit (README kohta 25) -----------------------------------------

def test_convert_divs_marks_the_block_for_markdown():
    """Myös uloin divi tarvitsee attribuutin: md_in_html ei etene sisempiin
    lohkoihin, jos uloin on käsittelemätöntä HTML:ää."""
    text = '<div class="ht-reqs">\n\n<div class="req">\n\n### Vaatimus 1\n\n'
    converted, tags = convert.convert_divs(text)
    assert converted.startswith('<div class="ht-reqs" markdown="1">')
    assert '<div class="req" markdown="1">' in converted
    assert tags == 2


def test_convert_divs_leaves_a_div_inside_a_paragraph_alone():
    """Python-Markdown tunnistaa lohkotason HTML:n vain omana kappaleenaan,
    joten kesken kappaleen olevalle diville attribuutti ei tekisi mitään."""
    text = "teksti <div>ei lohko</div>\n"
    assert convert.convert_divs(text) == (text, 0)


def test_convert_divs_is_repeatable():
    """Jo käännetty tagi ei saa saada toista attribuuttia."""
    text = '<div class="req" markdown="1">\n'
    assert convert.convert_divs(text) == (text, 0)


def test_convert_divs_ignores_divs_inside_code():
    """Aidat käydään pareittain kuten convert_detailsissä."""
    text = '```html\n<div class="req">\n```\n'
    assert convert.convert_divs(text) == (text, 0)


# --- Tehtäväkortit (README kohta 6) -----------------------------------------

TASK = """\
<task>
  <task-title num="2.1">Kello<points>1 p.</points></task-title>
  <handout>

Tee luokka `Kello`.

  </handout>
  <task-link><a href="https://tim.jyu.fi/x">Tee tehtävä TIMissä</a></task-link>
</task>
"""


def test_convert_tasks_names_every_part():
    """Kortista tulee luokitellut divit (tasks.css) eikä tuntematonta tagia jää."""
    converted, cards = convert.convert_tasks(TASK)
    assert cards == 1
    assert '<div class="task" markdown="1">' in converted
    assert ('<div class="task-head"><span class="task-num">2.1</span>'
            '<span class="task-name">Kello</span>'
            '<span class="task-points">1 p.</span></div>') in converted
    assert '<div class="task-handout" markdown="1">' in converted
    assert ('<div class="task-link">'
            '<a href="https://tim.jyu.fi/x">Tee tehtävä TIMissä</a></div>') in converted
    assert "<task" not in converted and "<points>" not in converted


def test_convert_tasks_marks_only_the_handout_for_markdown():
    """Tehtävänanto on Markdownia ja tarvitsee attribuutin, tunnusrivi ja
    TIM-linkki ovat tekstiä ja HTML:ää eivätkä tarvitse."""
    converted, _ = convert.convert_tasks(TASK)
    assert converted.count('markdown="1"') == 2


def test_convert_tasks_puts_the_bonus_badge_inside_the_name():
    """Liuska jää nimen sisään, jotta se seuraa viimeistä sanaa myös nimen
    rivittyessä."""
    text = ('<task-title num="1.7"><i class="jyu-star"></i>'
            "Numerolaskuri<points>1 p.</points></task-title>\n")
    converted, _ = convert.convert_tasks(text)
    assert '<span class="task-name">Numerolaskuri <span class="task-bonus">' in converted
    assert converted.count('<span class="task-bonus">') == 1
    assert "jyu-star" not in converted


def test_task_badge_draws_the_bonus_mark_as_decoration():
    """Liuskassa lukee "Bonus", joten merkki on koriste eikä sitä nimetä
    ruudunlukijalle."""
    text = ('<task-title num="1.7"><i class="jyu-star"></i>'
            "Numerolaskuri<points>1 p.</points></task-title>\n")
    converted, _ = convert.convert_tasks(text)
    assert '<span class="twemoji jyu-bonus" aria-hidden="true">' in converted
    assert convert.BONUS_MARK_PATH in converted
    assert "aria-label" not in converted


def test_convert_bonus_marks_names_the_mark_when_the_line_has_no_bonus_word():
    """Vaatimuslistassa merkki on rivin ainoa ero pakolliseen, joten se saa nimen."""
    text = ' * <i class="jyu-star"></i> Kulukategoria voi olla *pakollinen*.\n'
    converted, marks = convert.convert_bonus_marks(text)
    assert marks == 1
    assert 'role="img" aria-label="Bonus"' in converted
    assert "jyu-star" not in converted


def test_convert_bonus_marks_leaves_the_mark_silent_next_to_the_word():
    """Rivi alkaa sanalla "Bonus:", jolloin nimi vain toistaisi otsikon."""
    text = ('<details markdown="1"><summary><i class="jyu-star"></i>'
            " Bonus: Lisää ominaisuuksia</summary>\n")
    converted, marks = convert.convert_bonus_marks(text)
    assert marks == 1
    assert 'aria-hidden="true"' in converted
    assert "aria-label" not in converted


def test_convert_bonus_marks_skips_code_fences():
    """Aidan sisällä näytetty esimerkki on tekstiä eikä merkintää."""
    text = '```html\n<i class="jyu-star"></i>\n```\n'
    converted, marks = convert.convert_bonus_marks(text)
    assert marks == 0
    assert converted == text


# --- Loput ikonit (README kohta 17) ------------------------------------------

def test_convert_icons_writes_the_path_arrow_as_a_character():
    """Valikkopolun nuoli on välimerkki eikä kuvake; molemmat nuoli-ikonit
    saavat saman merkin."""
    text = ('**File** <i class="bi bi-chevron-right"></i> **Settings**\n'
            'Oikea nappi <i class="bi bi-arrow-right"></i> Controller class\n')
    converted, arrows, icons, unknown = convert.convert_icons(text)
    assert (arrows, icons, unknown) == (2, 0, set())
    assert converted == (
        '**File** <span class="jyu-path">›</span> **Settings**\n'
        'Oikea nappi <span class="jyu-path">›</span> Controller class\n')


def test_convert_icons_reads_a_tag_that_wraps_across_lines():
    """Lähteessä tagi on rivitetty kesken; lainauslohkossa väliin tulee myös
    ">"."""
    text = ('> **File** <i class="bi\n> bi-chevron-right"></i> **Settings**\n'
            'Tallenna <i\n   class="bi bi-chevron-right"></i> Save\n')
    converted, arrows, _, _ = convert.convert_icons(text)
    assert arrows == 2
    assert converted == ('> **File** <span class="jyu-path">›</span> '
                         '**Settings**\n'
                         'Tallenna <span class="jyu-path">›</span> Save\n')


def test_convert_icons_wraps_a_path_arrow_written_as_a_character():
    """Suoraan kirjoitettu › saa saman kääreen kuin tagista tehty, muuten se
    jäisi täyteen tekstiväriin. Koodissa ja attribuutissa merkki ei ole polun
    erotin."""
    text = ('> **Muokkaa › Korvaukset**\n'
            'Kirjoita `a › b` tai ``c › d``, <a title="e › f">g</a> › h\n')
    converted, arrows, icons, unknown = convert.convert_icons(text)
    assert (arrows, icons, unknown) == (2, 0, set())
    assert converted == (
        '> **Muokkaa <span class="jyu-path">›</span> Korvaukset**\n'
        'Kirjoita `a › b` tai ``c › d``, <a title="e › f">g</a> '
        '<span class="jyu-path">›</span> h\n')


def test_convert_icons_draws_the_icon_in_the_theme_wrapper():
    """Kääre on teeman oma .twemoji, joten koon, kohdistuksen ja värin hoitaa
    teeman CSS; kuvake itse on koriste, koska nappi on nimetty vieressä."""
    text = "ajopainikkeella (<i class=\"bi bi-play-fill\"></i>)\n"
    converted, _, icons, _ = convert.convert_icons(text)
    assert icons == 1
    assert '<span class="twemoji" aria-hidden="true"><svg' in converted
    assert 'd="M8 5.14v14l11-7z"' in converted
    assert "aria-label" not in converted


def test_convert_icons_skips_code_fences():
    """Aidan sisällä esimerkki on tekstiä; pala palalta luettu teksti ei saa
    muuttua muualta."""
    text = ('ennen <i class="bi bi-chevron-right"></i> jälkeen\n'
            '```html\n<i class="bi bi-chevron-right"></i>\n```\n'
            'lopuksi <i class="bi bi-bug"></i>\n')
    converted, arrows, icons, _ = convert.convert_icons(text)
    assert (arrows, icons) == (1, 1)
    assert converted.count('<i class="bi bi-chevron-right"></i>') == 1
    assert converted.splitlines()[1:4] == [
        "```html", '<i class="bi bi-chevron-right"></i>', "```"]


def test_convert_icons_keeps_a_leading_fence_where_it_is():
    """Aidan raja synnyttää tyhjän palan; se ei saa muuttua riviksi."""
    text = '```html\n<i class="bi bi-bug"></i>\n```\nteksti\n'
    assert convert.convert_icons(text)[0] == text


def test_convert_icons_names_an_unknown_icon_instead_of_dropping_it():
    """Uusi ikoni: näkyvä tagi ja varoitus ovat parempia kuin hiljaa kadonnut
    kuvake."""
    text = '<i class="bi bi-rocket-takeoff"></i>\n'
    converted, arrows, icons, unknown = convert.convert_icons(text)
    assert (arrows, icons) == (0, 0)
    assert unknown == {"bi-rocket-takeoff"}
    assert converted == text


def test_convert_icons_warns_about_a_missing_glyph(monkeypatch, capsys,
                                                   tmp_path):
    """Puuttuva glyfitiedosto ei saa kadottaa merkintää sivulta."""
    monkeypatch.setattr(convert, "ICONS", tmp_path)
    text = '<i class="bi bi-bug"></i>\n'
    converted, _, icons, unknown = convert.convert_icons(text)
    assert (icons, converted) == (0, text)
    assert unknown == {"bi-bug"}
    assert "glyfi puuttuu" in capsys.readouterr().err


def test_convert_icons_is_repeatable():
    """Valmiissa tekstissä ei ole enää tagia eikä kääreetöntä ›:tä, johon
    muunnos osuisi."""
    text = ('**File** <i class="bi bi-chevron-right"></i> **Save**, '
            '**Edit › Undo**, ajopainike <i class="bi bi-play-fill"></i>\n')
    converted = convert.convert_icons(text)[0]
    assert convert.convert_icons(converted) == (converted, 0, 0, set())


def test_icon_glyphs_are_the_theme_files():
    """Glyfit ovat kopioita (convert.py ajetaan systeemin python3:lla), joten
    ero teemaan näkyy tässä."""
    # Mallit ovat 0.0.74:stä alkaen zensical-ui-paketissa, joten polku kysytään
    # Zensicalilta eikä johdeta sen omasta sijainnista.
    config = pytest.importorskip("zensical.config")
    icons = Path(config.get_builtin_theme_dir()) / ".icons"
    for icon in sorted(set(convert.ICON_MAP.values())):
        theme = icons / f"{icon}.svg"
        assert theme.is_file(), f"teemalla ei ole glyfiä {icon}"
        assert (convert.ICONS / f"{icon}.svg").read_text(
            encoding="utf-8") == theme.read_text(encoding="utf-8")


@pytest.mark.parametrize("icon, css, variable", [
    ("material/play", "playground.css", "--jyu-run-icon"),
    ("material/eye-outline", "hidelines.css", "--jyu-eye-icon"),
])
def test_icon_glyph_matches_the_button_it_points_at(icon, css, variable):
    """Ohjeen kuvake ja nappi, johon ohje osoittaa, ovat sama glyfi: napit
    piirtyvät CSS:n mask-imagesta, ohje inline-SVG:stä."""
    rule = (convert.ASSETS / "css" / css).read_text(encoding="utf-8")
    drawn = (convert.ICONS / f"{icon}.svg").read_text(encoding="utf-8")
    path = re.search(r'd="(?P<path>[^"]+)"', drawn)["path"]
    assert f"{variable}:" in rule
    assert path in rule


def test_convert_tasks_lifts_the_tags_out_of_the_indentation():
    """Neljällä välilyönnillä sisennetty rivi olisi koodilohko; sisennys on
    lähteessä pelkkää muotoilua."""
    converted, _ = convert.convert_tasks("    <handout>\nteksti\n")
    assert converted.startswith('<div class="task-handout" markdown="1">\n\n')


def test_convert_tasks_does_not_pile_up_blank_lines():
    """Tagin perässä on lähteessä usein jo tyhjä rivi; sitä ei oteta toiseen
    kertaan, jotta docs/ pysyy luettavana."""
    converted, _ = convert.convert_tasks("<task>\n\nteksti\n")
    assert converted == '<div class="task" markdown="1">\n\nteksti\n'


def test_convert_tasks_is_repeatable():
    """Valmiissa tekstissä ei ole enää tagia, johon muunnos osuisi."""
    converted, _ = convert.convert_tasks(TASK)
    assert convert.convert_tasks(converted) == (converted, 0)


def test_convert_tasks_ignores_tasks_inside_code():
    """Aidat käydään pareittain, jottei koodissa näytetty esimerkki muuttuisi."""
    text = "```markdown\n<task>\n```\n"
    assert convert.convert_tasks(text) == (text, 0)


# --- Vaiheittainen ohje (assets/js/walkthrough.js) ----------------------------

WALK = (
    '<walkthrough scenes="images/vaiheet.js">\n\n'
    "## Luku\n\n"
    '<step scene="alku">\n\n'
    "### Vaihe\n\n"
    "Teksti.\n\n"
    "</step>\n\n"
    "</walkthrough>\n")


def test_convert_walkthroughs_turns_the_tags_into_html():
    """Kohtaustiedosto <script>-tagiksi ohjeen eteen, ohje diviksi ja vaihe
    sectioniksi; markdown="1", jotta sisältö käännetään Markdownina."""
    assert convert.convert_walkthroughs(WALK, "osa1/vaiheet.md") == (
        '<script src="images/vaiheet.js"></script>\n\n'
        '<div class="jyu-walk" markdown="1">\n\n'
        "## Luku\n\n"
        '<section class="jyu-step" data-scene="alku" markdown="1">\n\n'
        "### Vaihe\n\n"
        "Teksti.\n\n"
        "</section>\n\n"
        "</div>\n", 1)


def test_convert_walkthroughs_keeps_the_scenes_path_of_the_source():
    """Polku on lähteessä sivun hakemistosta, kuten linkeissä, ja sivu on
    docs/:ssä samassa paikassa, joten polku siirtyy sellaisenaan (siistittynä).
    Hakemisto-osoitteen askeleen lisää Zensical kuten <asciinema src>:lle."""
    converted, _ = convert.convert_walkthroughs(
        '<walkthrough scenes="./../images/git-ht-ohje/scenes.js">\n</walkthrough>\n',
        "git/git-ht-ohje.md")
    assert converted.startswith(
        '<script src="../images/git-ht-ohje/scenes.js"></script>\n')


def test_convert_walkthroughs_lifts_the_tags_out_of_the_indentation():
    """Sisennetty tagi olisi Python-Markdownille koodilohko, kuten <task>."""
    converted, _ = convert.convert_walkthroughs('    <step scene="a">\nx\n', "index.md")
    assert converted == '<section class="jyu-step" data-scene="a" markdown="1">\n\nx\n'


def test_convert_walkthroughs_is_repeatable():
    """Valmiissa tekstissä ei ole enää tagia, johon muunnos osuisi."""
    converted, _ = convert.convert_walkthroughs(WALK, "osa1/vaiheet.md")
    assert convert.convert_walkthroughs(converted, "osa1/vaiheet.md") == (converted, 0)


def test_convert_walkthroughs_ignores_tags_inside_code():
    """Ohjeen merkinnät voi näyttää koodiesimerkissä."""
    text = '```markdown\n<step scene="a">\n</step>\n```\n'
    assert convert.convert_walkthroughs(text, "index.md") == (text, 0)


def test_convert_walkthroughs_gives_the_steps_their_audio():
    """audio ei muuta ohjeen HTML:ää; vaihe, jonka leike on varastossa
    (walkthrough_audio), saa sen osoitteen data-audiona."""
    text = WALK.replace('scenes="images/vaiheet.js"', 'scenes="images/vaiheet.js" audio')
    converted, count = convert.convert_walkthroughs(text, "osa1/vaiheet.md", {"alku": "abc123"})
    assert count == 1
    assert converted.startswith(
        '<script src="images/vaiheet.js"></script>\n\n<div class="jyu-walk" markdown="1">\n')
    assert ('<section class="jyu-step" data-scene="alku"'
            ' data-audio="../../assets/puhe/abc123.mp3" markdown="1">') in converted


def test_convert_animations_turns_the_tag_into_a_div_and_loads_the_scenes_at_the_end():
    """Tagista div markdown="1" varasisällön ympärille ja kohtaustiedostosta
    <script>-tagi sivun loppuun."""
    text = ("Teksti.\n"
            '<animation scenes="images/vaiheet.js" scene="a">\n\n'
            "![Kuva](kuva.png)\n\n"
            "</animation>\n\n"
            "Loppu.\n")
    assert convert.convert_animations(text, "osa1/vaiheet.md") == (
        "Teksti.\n\n"
        '<div class="jyu-anim" data-scene="a" markdown="1">\n\n'
        "![Kuva](kuva.png)\n\n"
        "</div>\n\n"
        "Loppu.\n\n"
        '<script src="images/vaiheet.js"></script>\n', 1)


def test_convert_animations_keeps_the_tag_in_its_list_item_and_tab():
    """Sisennys säilyy, jotta animaatio jää välilehdelle ja listan kohtaan;
    skripti tulee sarakkeeseen 0 viimeisen välilehden ulkopuolelle."""
    text = ('=== "Windows"\n\n'
            "    1. Kohta\n\n"
            '        <animation scenes="images/vaiheet.js" scene="a">\n\n'
            "        ![Kuva](kuva.png)\n\n"
            "        </animation>\n")
    assert convert.convert_animations(text, "osa1/vaiheet.md") == (
        '=== "Windows"\n\n'
        "    1. Kohta\n\n"
        '        <div class="jyu-anim" data-scene="a" markdown="1">\n\n'
        "        ![Kuva](kuva.png)\n\n"
        "        </div>\n\n"
        '<script src="images/vaiheet.js"></script>\n', 1)


def test_convert_animations_loads_each_scenes_file_once():
    """Sama tiedosto kahdesti -> yksi <script>, myös eri kirjoitusasuin."""
    tag = '<animation scenes="{}" scene="{}">\n</animation>\n'
    converted, count = convert.convert_animations(
        tag.format("../images/git-ht-ohje/scenes.js", "a")
        + tag.format("./../images/git-ht-ohje/scenes.js", "b"), "git/index.md")
    assert count == 2
    assert converted.count("<script") == 1
    assert converted.endswith('<script src="../images/git-ht-ohje/scenes.js"></script>\n')


def test_convert_animations_is_repeatable():
    """Valmiissa tekstissä ei ole enää tagia, eikä skriptiä lisätä toista kertaa."""
    converted, _ = convert.convert_animations(
        '<animation scenes="a.js" scene="a">\n\n![Kuva](kuva.png)\n\n</animation>\n', "index.md")
    assert convert.convert_animations(converted, "index.md") == (converted, 0)


def test_convert_animations_ignores_tags_inside_code():
    """Animaation merkinnän voi näyttää koodiesimerkissä."""
    text = '```markdown\n<animation scenes="a.js" scene="a">\n</animation>\n```\n'
    assert convert.convert_animations(text, "index.md") == (text, 0)


def test_walkthrough_speech_reads_the_text_without_addresses_or_code():
    """Otsikko, kappale, luettelon kohta ja laatikon otsikko omille riveilleen;
    linkeistä teksti, osoitteet ja koodilohkot pois; polun erottimet,
    näppäimet ja valikkopolku sanoina; tiedostonimen piste säilyy."""
    source = (
        '<walkthrough scenes="images/vaiheet.js" audio>\n\n'
        '<step scene="alku">\n\n'
        "### Avaa sivu\n\n"
        "Mene osoitteeseen <https://gitlab.jyu.fi> ja lue [ohje\n"
        "tästä](git.md#fork). Paina **Access › Personal access tokens**.\n\n"
        "```bash\ngit clone https://gitlab.jyu.fi/x.git .\n```\n\n"
        "- **Windows**: paina <kbd>Ctrl</kbd> + <kbd>V</kbd> kansiossa\n"
        "  `C:\\Users\\olli\\ohj1` (Git Bashissa `/c/Users/olli/ohj1/`).\n\n"
        '!!! warning "Varoitus"\n\n'
        "    Älä anna `git add --all` -komentoa vain `.gitignore`-tiedostolle.\n\n"
        "</step>\n\n</walkthrough>\n")
    assert convert.walkthrough_speech(source) == (True, {"alku": (
        "Avaa sivu.\n"
        "Mene osoitteeseen ja lue ohje tästä. Paina Access, Personal access tokens.\n"
        "Windows: paina Control plus V kansiossa C-asema kenoviiva Users kenoviiva olli"
        " kenoviiva ohj1 (Git Bashissa kauttaviiva c kauttaviiva Users kauttaviiva olli"
        " kauttaviiva ohj1).\n"
        "Varoitus.\n"
        "Älä anna git add all -komentoa vain .gitignore-tiedostolle.")})


def test_walkthrough_audio_uses_the_clips_of_the_current_text():
    """Vaiheen leike on sen nykyisen tekstin leike (speech_clip): vanhan
    tekstin leike ei kelpaa, ja vaiheet, joiden leike puuttuu, listataan.
    Ilman audiota ohjetta ei lueta."""
    source = ('<walkthrough scenes="../images/git-ht-ohje/scenes.js" audio>\n'
              '<step scene="a">\nEka.\n</step>\n<step scene="b">\nToka.\n</step>\n'
              '<step scene="c">\nKolmas.\n</step>\n</walkthrough>\n')
    clips = {convert.speech_clip("Eka."), convert.speech_clip("Vanha.")}
    assert convert.walkthrough_audio(source, clips) == (
        {"a": convert.speech_clip("Eka.")}, ["b", "c"])
    assert convert.walkthrough_audio(WALK, clips) == ({}, [])


def test_clip_url_climbs_to_the_site_root_from_the_page_address():
    """Osoitteessa on hakemisto-osoitteen askel (sivu.md -> sivu/), koska
    Zensical ei korjaa data-attribuutteja; index.md:n osoite on sen kansio."""
    assert convert.clip_url("abc", "git/git-ht-ohje.md") == "../../assets/puhe/abc.mp3"
    assert convert.clip_url("abc", "git/index.md") == "../assets/puhe/abc.mp3"
    assert convert.clip_url("abc", "index.md") == "assets/puhe/abc.mp3"
    assert convert.clip_url("abc", "sivu.md") == "../assets/puhe/abc.mp3"


# --- Koko sivun ääneenluku (speech_units, mark_speech) -------------------------

class Every:
    """Leikejoukko, jossa on jokainen leike."""

    def __contains__(self, clip) -> bool:
        return True


# Sivun lopullista Markdownia (convert_pagen tulos), yksi jokaista lohkoa.
SPEECH_PAGE = """\
# Otsikko

Kappale, jossa on [linkki](https://example.invalid/)
ja toinen rivi.

- Kohta
- [x] Tehty kohta
    - Sisäkohta

!!! note "Huomautus"

    Laatikon teksti.

## Omalla tunnuksella {#oma}

=== "Windows"

    Windowsin ohje.

=== "macOS"

    macOSin ohje.

```csharp
int luku = 1;
```

    sisennetty koodi

<details markdown="1"><summary>Lisätietoa</summary>

Piilossa.

</details>

| A | B |
|---|---|
| 1 | 2 |

![Kuvan kuvaus](kuva.png)

<div class="svgbob">
<svg><text>ei tätä</text></svg>
</div>

<!-- kommentti -->

Loppu
=====
"""


def test_speech_units_reads_blocks_and_announces_what_is_left_unread():
    """Otsikot, kappaleet, kohdat ja laatikon otsikko luetaan; koodista,
    taulukosta ja kaaviosta ilmoitus, kuvasta vaihtoehtoinen teksti.
    Sisennetty koodi ja kommentti jäävät pois, koska niitä ei voi merkitä."""
    units, tab_sets = convert.speech_units(SPEECH_PAGE)
    assert [(unit.kind, unit.text) for unit in units] == [
        ("otsikko", "Otsikko."),
        ("kappale", "Kappale, jossa on linkki ja toinen rivi."),
        ("kohta", "Kohta."),
        ("kohta", "Tehty kohta."),
        ("kohta", "Sisäkohta."),
        ("laatikko", "Huomautus."),
        ("kappale", "Laatikon teksti."),
        ("otsikko", "Omalla tunnuksella."),
        ("kappale", "Windowsin ohje."),
        ("kappale", "macOSin ohje."),
        ("koodi", "Koodilohko, jota ei lueta ääneen."),
        ("avattava", "Avattava kohta: Lisätietoa."),
        ("kappale", "Piilossa."),
        ("taulukko", "Taulukko, jota ei lueta ääneen."),
        ("kuva", "Kuva: Kuvan kuvaus."),
        ("kaavio", "Kaavio, jota ei lueta ääneen."),
        ("otsikko", "Loppu."),
    ]
    assert tab_sets == [["Windows", "macOS"]]


def test_mark_speech_puts_each_marker_where_the_renderer_keeps_it():
    """Kappaleen, kohdan (tehtävälistassa ruudun jälkeen), laatikon otsikon ja
    taulukon alkuun tyhjä span; otsikkoon attr_list-attribuutti (olemassa
    olevaan listaan), aitaan otsikon attribuutti ja tagiin attribuutti.
    Välilehtien ilmoitukset sivun loppuun."""
    marked, used, missing = convert.mark_speech(SPEECH_PAGE, Every())
    clip = convert.speech_clip
    lines = marked.split("\n")
    span = '<span class=jyu-puhe data-puhe={}></span>'.format
    assert lines[0] == f'# Otsikko {{ data-puhe="{clip("Otsikko.")}" }}'
    assert lines[2].startswith(span(clip("Kappale, jossa on linkki ja toinen rivi.")) + "Kappale")
    assert lines[6] == f"- [x] {span(clip('Tehty kohta.'))}Tehty kohta"
    assert lines[7] == f"    - {span(clip('Sisäkohta.'))}Sisäkohta"
    assert lines[9] == f'!!! note "{span(clip("Huomautus."))}Huomautus"'
    assert lines[13] == f'## Omalla tunnuksella {{#oma data-puhe="{clip("Omalla tunnuksella.")}" }}'
    assert lines[23] == f'```{{ .csharp data-puhe="{clip("Koodilohko, jota ei lueta ääneen.")}" }}'
    assert lines[27] == "    sisennetty koodi"
    assert lines[29] == ('<details markdown="1"><summary data-puhe="'
                         f'{clip("Avattava kohta: Lisätietoa.")}">Lisätietoa</summary>')
    assert lines[35] == f"| {span(clip('Taulukko, jota ei lueta ääneen.'))}A | B |"
    assert lines[41] == f'<div data-puhe="{clip("Kaavio, jota ei lueta ääneen.")}" class="svgbob">'
    assert lines[45] == "<!-- kommentti -->"
    assert lines[47] == f'Loppu {{ data-puhe="{clip("Loppu.")}" }}'
    choices = {"joukko": clip("2 välilehteä otsikoilla Windows ja macOS."),
               "valinta": {"Windows": clip("Luetaan välilehti Windows, mutta ei muita."),
                           "macOS": clip("Luetaan välilehti macOS, mutta ei muita.")}}
    data = json.dumps({"valilehdet": {"Windows\nmacOS": choices}}, ensure_ascii=False)
    assert lines[-2] == f'<script type="application/json" id="jyu-puhe">{data}</script>'
    assert missing == [] and len(set(used)) == 17 + 3


def test_mark_speech_marks_only_the_blocks_with_a_clip():
    """Leikkeettömästä lohkosta ei tule merkkiä, vaan sen teksti palautetaan
    puuttuvana; ilman leikkeitä sivu pysyy ennallaan."""
    text = "Eka.\n\nToka.\n"
    marked, used, missing = convert.mark_speech(text, {convert.speech_clip("Toka.")})
    assert marked == f"Eka.\n\n<span class=jyu-puhe data-puhe={used[0]}></span>Toka.\n"
    assert missing == ["Eka."]
    assert convert.mark_speech(text, set()) == (text, [], ["Eka.", "Toka."])


def test_mark_speech_keeps_the_closing_hashes_last():
    """Python-Markdown poistaa otsikon lopun risuaidat ennen attr_listiä, joten
    merkki menee niiden eteen ("## C#" on otsikko "C")."""
    marked, used, _ = convert.mark_speech("## C#\n", Every())
    assert marked == f'## C {{ data-puhe="{used[0]}" }}#\n'
    assert convert.speech_units("## C#\n")[0][0].text == "C."


def test_speech_units_puts_a_fence_after_a_list_item_inside_the_item():
    """Aita heti kohdan perässä kuuluu kohtaan (Python-Markdown), joten
    ilmoitus tulee kohdan jälkeen ja seuraava rivi on uusi kohta."""
    text = "1. Aja:\n```bash\nls\n```\n2. Katso tulos.\n"
    assert [(unit.kind, unit.line) for unit in convert.speech_units(text)[0]] == [
        ("kohta", 0), ("koodi", 1), ("kohta", 4)]


def test_speech_units_announces_a_multifile_block_once():
    """Monitiedostolohko (convert_files) on koodia: yksi ilmoitus ensimmäisestä
    aidasta, ei välilehti-ilmoitusta."""
    text = ('=== "A.cs"\n\n    ```{ .csharp .multifile }\n    class A {}\n    ```\n\n'
            '=== "B.cs"\n\n    ```{ .csharp .multifile }\n    class B {}\n    ```\n')
    units, tab_sets = convert.speech_units(text)
    assert [(unit.kind, unit.line) for unit in units] == [("koodi", 2)]
    assert tab_sets == []


def test_speech_units_reads_the_task_head_and_skips_quizzes_and_walkthroughs():
    """Tehtäväkortista tunnusrivi ja tehtävänanto; visasta ja vaiheittaisesta
    ohjeesta ilmoitus, jottei vastauksia tai vaiheita lueta."""
    text = ('<div class="task" markdown="1">\n\n'
            '<div class="task-head"><span class="task-num">T1*</span>'
            '<span class="task-name">Tulostaminen</span>'
            '<span class="task-points">1 p.</span></div>\n\n'
            '<div class="task-handout" markdown="1">\n\nTee ohjelma.\n\n</div>\n\n</div>\n\n'
            '<div class="jyu-visa" markdown="1">\n\nKysymys?\n\n</div>\n\n'
            '<div class="jyu-walk" markdown="1">\n\nVaihe.\n\n</div>\n')
    assert [unit.text for unit in convert.speech_units(text)[0]] == [
        "Tehtävä T1: Tulostaminen, 1 piste.", "Tee ohjelma.",
        "Testaa tietosi -kysymyksiä, joita ei lueta ääneen.",
        "Vaiheittainen ohje, jota ei lueta ääneen."]


def test_speech_units_skip_front_matter_and_expand_tabs():
    """Front matter ei ole sivua; sarkain on neljä välilyöntiä kuten
    Python-Markdownissa, joten sarakkeet viittaavat laajennettuun tekstiin."""
    units, _ = convert.speech_units("---\ntitle: X\n---\n\n-\tKohta\n")
    assert [(unit.line, unit.column, unit.text) for unit in units] == [(4, 4, "Kohta.")]


def test_tab_set_speech_keeps_the_labels_in_the_basic_form():
    """Otsikoita ei taivuteta: "välilehti macOS", ei "macOS:n"."""
    assert convert.tab_set_speech(["Windows", "macOS", "Linux"]) == (
        "3 välilehteä otsikoilla Windows, macOS ja Linux.",
        {"Windows": "Luetaan välilehti Windows, mutta ei muita.",
         "macOS": "Luetaan välilehti macOS, mutta ei muita.",
         "Linux": "Luetaan välilehti Linux, mutta ei muita."})


def test_speech_clip_depends_on_the_text_and_the_voice():
    """Sama teksti on sama leike; teksti tai ääni vaihtaa tunnisteen."""
    clip = convert.speech_clip("Kappale.", "fi-FI-HarriNeural")
    assert re.fullmatch(r"[0-9a-f]{16}", clip)
    assert clip == convert.speech_clip("Kappale.", "fi-FI-HarriNeural")
    assert clip != convert.speech_clip("Kappale!", "fi-FI-HarriNeural")
    assert clip != convert.speech_clip("Kappale.", "fi-FI-NooraNeural")


def test_speech_line_drops_footnotes_attributes_and_entities():
    """Alaviiteviittaus ja attr_list-attribuutit pois, HTML-entiteetit
    merkeiksi, loppuun välimerkki."""
    assert convert.speech_line("Teksti[^1] &ndash; toinen {: .luokka }") == "Teksti – toinen."


def test_speech_line_drops_icon_shortcodes_but_not_in_code():
    """Kuvake lyhytkoodina luetaan kuten valmis SVG eli ei mitenkään, jottei
    leikkeen tunniste vaihdu; koodissa näytetty luetaan."""
    assert convert.speech_line("**:material-information-outline: Huomautus:** Tyyppi ei vaihdu") == (
        "Huomautus: Tyyppi ei vaihdu.")
    assert convert.speech_line("Kello 12:30: kirjoita `:material-menu:` riville") == (
        "Kello 12:30: kirjoita :material-menu: riville.")


def test_speech_line_reads_what_is_inside_angle_brackets_in_code():
    """Koodin kulmasulut eivät ole tageja: paikkamerkki ja tyyppiparametri
    luetaan, vertailu jää."""
    assert convert.speech_line(r"Kansio `C:\Users\<käyttäjänimi>\ohj1`") == (
        "Kansio C-asema kenoviiva Users kenoviiva käyttäjänimi kenoviiva ohj1.")
    assert convert.speech_line("Kirjoita `<summary>`- ja `</summary>`-tagien väliin") == (
        "Kirjoita summary- ja summary-tagien väliin.")
    assert convert.speech_line("Lista `List<T>`, ehto `a < b` ja `x -> y`") == (
        "Lista List T, ehto a < b ja x -> y.")


# --- Testaa tietosi -visa (assets/js/visa.js) --------------------------------

QUIZ = """\
<visa>

**Totta vai tarua?**

<vaittama vastaus="tarua">
Käännösvirhe ilmenee vasta, kun `ohjelmaa` ajetaan.
<perustelu>
**Tarua.** Käännösvirhe estää kääntämisen.
</perustelu>
</vaittama>

<kysymys>
Mitä koodi tulostaa?

```csharp,ignore
- [x] tämä on koodia
```

- [ ] `Iso luku`
- [x] Ei mitään, koska ehto on epätosi ja rivi on niin pitkä, että se
  jatkuu toiselle riville
- [ ] Käännösvirheen

<perustelu>
**b.** Ehto on epätosi.
</perustelu>
</kysymys>

</visa>
"""


def test_convert_quizzes_turns_a_claim_into_a_true_false_question():
    """Väittämän vaihtoehdot kirjoittaa muunnos; vastaus tulee tagista ja
    perustelu on ilman skriptiä tavallinen <details>."""
    text, questions = convert.convert_quizzes(QUIZ)
    assert questions == 2
    assert re.search(
        r'<div class="jyu-visa-q" data-vastaus="tarua" data-id="[0-9a-f]{8}" markdown="1">\n\n'
        + re.escape(
            'Käännösvirhe ilmenee vasta, kun `ohjelmaa` ajetaan.\n\n'
            '<ul class="jyu-visa-vaihtoehdot jyu-visa-tt">\n'
            '<li data-arvo="totta">Totta</li>\n<li data-arvo="tarua">Tarua</li>\n</ul>\n\n'
            '<details markdown="1">\n<summary>Näytä vastaus</summary>\n\n'
            '**Tarua.** Käännösvirhe estää kääntämisen.\n\n</details>\n\n</div>\n'), text)


def test_convert_quizzes_reads_the_answer_from_the_marked_option():
    """Oikea vastaus on [x]-rivin kirjain. Lista tulee vaihtoehtojen paikalle
    koodilohkon jälkeen, sisennetty jatkorivi kuuluu vaihtoehtoon, ja aidan
    sisällä oleva [x] on koodia."""
    text, _ = convert.convert_quizzes(QUIZ)
    assert 'data-vastaus="b"' in text
    assert ('```csharp,ignore\n- [x] tämä on koodia\n```\n\n'
            '<ol class="jyu-visa-vaihtoehdot" type="a" markdown="1">\n'
            '<li data-arvo="a" markdown="1">`Iso luku`</li>\n'
            '<li data-arvo="b" markdown="1">Ei mitään, koska ehto on epätosi ja rivi on'
            ' niin pitkä, että se jatkuu toiselle riville</li>\n'
            '<li data-arvo="c" markdown="1">Käännösvirheen</li>\n</ol>\n\n'
            '<details markdown="1">') in text


def test_convert_quizzes_wraps_the_quiz_and_leaves_no_tags():
    text, _ = convert.convert_quizzes(QUIZ)
    assert text.startswith('<div class="jyu-visa" markdown="1">\n\n**Totta vai tarua?**\n\n')
    assert text.endswith("</div>\n\n</div>\n")
    assert not re.search(r"</?(visa|vaittama|kysymys|perustelu)\b", text)


def test_convert_quizzes_identifies_a_question_by_its_text():
    """Tallennettu vastaus seuraa kysymystä, ei sen paikkaa: tunniste säilyy,
    kun perustelu tai järjestys muuttuu, ja vaihtuu, kun kysymys muuttuu."""
    def identifiers(text):
        return re.findall(r'data-id="([0-9a-f]{8})"', convert.convert_quizzes(text)[0])

    first, second = identifiers(QUIZ)
    assert first != second
    assert identifiers(QUIZ.replace("Ehto on epätosi.", "Toinen perustelu.")) == [first, second]
    assert identifiers(QUIZ.replace("Mitä koodi tulostaa?", "Mitä tämä tulostaa?")) != [first, second]


def test_convert_quizzes_is_repeatable():
    once, _ = convert.convert_quizzes(QUIZ)
    assert convert.convert_quizzes(once) == (once, 0)


def test_convert_quizzes_ignores_tags_inside_code():
    text = "```html\n<visa>\n<kysymys>\n- [x] a\n</kysymys>\n</visa>\n```\n"
    assert convert.convert_quizzes(text) == (text, 0)


@pytest.mark.parametrize("question, problem", [
    ("<kysymys>\nKumpi?\n\n- [ ] a\n- [ ] b\n</kysymys>\n", "täsmälleen yksi [x]"),
    ("<kysymys>\nKumpi?\n\n- [x] a\n- [x] b\n</kysymys>\n", "täsmälleen yksi [x]"),
    ('<vaittama vastaus="ehka">\nOnko?\n</vaittama>\n', "pitää olla totta tai tarua"),
    ('<vaittama vastaus="totta">\nOnko?\n', "jää sulkematta"),
])
def test_convert_quizzes_warns_about_a_question_without_one_answer(capsys, question, problem):
    """Vastaukseton kysymys näyttäisi jokaisen valinnan vääräksi."""
    convert.convert_quizzes(f"<visa>\n\n{question}\n</visa>\n", "osa1/sivu.md")
    warning = capsys.readouterr().err
    assert warning.startswith("varoitus: osa1/sivu.md: ") and problem in warning


# --- Käyttöjärjestelmävälilehdet (README kohta 23) ---------------------------

def test_convert_tabs_first_label_wins_per_id():
    """Saman tunnuksen välilehdet saavat saman otsikon: Material yhdistää
    joukot otsikkotekstistä, mdBook yhdisti tunnuksesta."""
    text = ("### [GitLab (JY)](#tab/gitlab)\n\na\n\n***\n\n"
            "#### [GitLab (JYU)](#tab/gitlab)\n\nb\n\n***\n")
    converted, _, labels = convert.convert_tabs(text)
    assert labels == {"GitLab (JY)"}
    assert converted.count('=== "GitLab (JY)"') == 2


def test_convert_tabs_keeps_paragraphs_apart():
    """Tyhjä rivi joukon eteen, jottei edellinen kappale liimaudu siihen."""
    text = ("edellinen\n### [Windows](#tab/win)\n\nW\n\n***\nseuraava\n")
    converted, sets, labels = convert.convert_tabs(text)
    assert (sets, labels) == (1, {"Windows"})
    assert converted.startswith('edellinen\n\n=== "Windows"\n')


# --- Tiedostot, jotka eivät ole sivuja ---------------------------------------

@pytest.mark.parametrize("source_path, page", [
    ("index.md", True),
    ("exercises/1-1-1-tulostaminen/handout.md", True),
    ("SUMMARY.md", False),
    ("exercises/1-8-1-bonus_editorin_kayttaminen/starter/pohja.md", False),
])
def test_is_page(source_path, page):
    """SUMMARY.md on navigaatio ja tehtävän aloituspohja opiskelijan tiedosto;
    muut .md-tiedostot ovat sivuja, myös SUMMARY.md:n ulkopuoliset."""
    assert convert.is_page(source_path) is page


# --- Navigaatio (README kohdat 10, 11 ja Tenttiohjeet) -----------------------

def test_build_nav(book_src):
    """Numeron saavat vain listakohdat, juoksevasti myös ---erottimien yli;
    osan etusivu toistuu ensimmäisenä lapsena numeroineen; sisennetty
    etulinkki Tenttiohjeet on Tentin alasivu; ulkoinen linkki tulee mukaan sellaisenaan."""
    assert convert.build_nav() == (
        'nav:\n'
        '  - "Aloitus": index.md\n'
        '  - "Tentti":\n'
        '    - "Tentti": tentti/index.md\n'
        '    - "Tenttiohjeet": tentti/tenttiohjeet.md\n'
        '  - "1 Perusteet":\n'
        '    - "1 Perusteet": osa1/index.md\n'
        '    - "1.1 Hei, maailma": osa1/01-hei.md\n'
        '    - "1.2 Tehtävät": osa1/02-tehtavat.md\n'
        '  - "2 Työkalut":\n'
        '    - "2 Työkalut": osa2/index.md\n'
        '    - "2.1 Tehtävät": osa2/01-tehtavat.md\n'
        '    - "2.2 Huomiot": osa2/02-huomiot.md\n'
        '    - "2.3 Sisällytys": osa2/03-sisallytys.md\n'
        '  - "Eteneminen": https://example.invalid/tim\n'
    )


def test_build_nav_nests_indented_prefix_link(tmp_path, monkeypatch):
    """Sisennetty etulinkki on edellisen etulinkin alasivu ilman numeroa;
    edellinen on hakemistonsa index.md (navigation.indexes). Luettelon
    perään sisennetty etulinkki ei ole alasivu, koska sen yläpuolella ei ole
    etulinkkiä."""
    (tmp_path / "SUMMARY.md").write_text(
        "# Summary\n\n"
        "[Aloitus](./index.md)\n"
        "[Tentti](./tentti/index.md)\n"
        "  [Tenttiohjeet](./tentti/tenttiohjeet.md)\n"
        "[Tyyliopas](./tyyliopas.md)\n\n---\n\n"
        "- [Osa 1](./osa1/index.md)\n\n---\n\n"
        "  [Eteneminen](./eteneminen.md)\n", encoding="utf-8")
    monkeypatch.setattr(convert, "SRC", tmp_path)
    assert convert.build_nav() == (
        'nav:\n'
        '  - "Aloitus": index.md\n'
        '  - "Tentti":\n'
        '    - "Tentti": tentti/index.md\n'
        '    - "Tenttiohjeet": tentti/tenttiohjeet.md\n'
        '  - "Tyyliopas": tyyliopas.md\n'
        '  - "1 Osa 1": osa1/index.md\n'
        '  - "Eteneminen": eteneminen.md\n'
    )


def test_build_nav_accepts_star_bullets_and_uneven_indent(tmp_path, monkeypatch):
    """ohj1:n SUMMARY.md: "*"-luettelomerkki, etulinkit sarakkeessa 0 ja osat
    yhdellä välilyönnillä sisennettyinä, alasivut kolmella tai neljällä.
    Etulinkki on aina ylin taso, ja osien alasivut ovat samalla tasolla
    sisennyksen leveydestä riippumatta. Kommentoitu rivi ei ole luku."""
    (tmp_path / "SUMMARY.md").write_text(
        "# Summary\n\n"
        "[Aloitus](./index.md)\n\n---\n\n"
        " * [Osa 1](./osa1/index.md)\n"
        "   * [Luento 1](./luennot/luento1.md)\n"
        "<!-- * [Piilossa](./osa1/piilossa.md) -->\n"
        " * [Osa 2](./osa2/index.md)\n"
        "    * [Luento 2](./luennot/luento2.md)\n"
        " * [Extrat](./luennot/extra.md)\n", encoding="utf-8")
    monkeypatch.setattr(convert, "SRC", tmp_path)
    assert convert.build_nav() == (
        'nav:\n'
        '  - "Aloitus": index.md\n'
        '  - "1 Osa 1":\n'
        '    - "1 Osa 1": osa1/index.md\n'
        '    - "1.1 Luento 1": luennot/luento1.md\n'
        '  - "2 Osa 2":\n'
        '    - "2 Osa 2": osa2/index.md\n'
        '    - "2.1 Luento 2": luennot/luento2.md\n'
        '  - "3 Extrat": luennot/extra.md\n'
    )


# --- Tulostussivun runko (README kohta 24) -----------------------------------

def test_build_print_page_lists_every_chapter(book_src):
    """Luettelo kaikista luvuista kirjan järjestyksessä. Ulkoinen linkki ei
    ole luku, joten se jää pois."""
    page = convert.build_print_page(convert.build_nav())
    assert page.count("\n- [") == 10
    assert page.index("- [Aloitus](index.md)") < page.index("- [1 Perusteet]")
    assert "example.invalid" not in page


def test_build_print_page_is_excluded_from_search(book_src):
    """Sivu ei mene hakuindeksiin: se on koko kirja toiseen kertaan."""
    page = convert.build_print_page(convert.build_nav())
    assert page.startswith("---\ntitle: Koko kirja\nsearch:\n  exclude: true\n")


def test_build_extra_drops_the_edit_link_of_the_generated_page():
    """Muokkauslinkki osoittaa ../src:ään; generoitua sivua ei ole siellä, joten
    siltä linkki jätetään pois. Muut sivut ovat samassa polussa, eivät riviä."""
    extra = convert.build_extra({"Windows"})
    assert '  edit_source:\n    "tulosta.md": ""\n  tab_labels:' in extra
    assert '"tulosta.md": ""' in extra
    assert '    - "Windows"' in extra


# --- Vahti (README: "Muokkaa aina ../src:ää") --------------------------------

@pytest.fixture
def watched(tmp_path, monkeypatch):
    """Vahdittavat puut väliaikaishakemistoon."""
    src, assets = tmp_path / "src", tmp_path / "assets"
    (src / "osa1").mkdir(parents=True)
    assets.mkdir()
    (src / "osa1" / "sivu.md").write_text("a", encoding="utf-8")
    (assets / "tyyli.css").write_text("b", encoding="utf-8")
    monkeypatch.setattr(convert, "SRC", src)
    monkeypatch.setattr(convert, "ASSETS", assets)
    return src, assets


def test_watch_paths_follows_the_source_tree_constant(watched):
    """SRC:n vaihtaminen näkyy vahdille asti: siksi funktio eikä vakio."""
    src, assets = watched
    assert convert.watch_paths() == (src, assets)


def test_snapshot_covers_both_trees(watched):
    """Assetit ovat mukana, koska nekin päätyvät sivustolle vain convert.py:n
    kautta: ilman niitä CSS:n muutos jäisi näkymättä kuten tekstinkin."""
    src, assets = watched
    assert set(convert.snapshot()) == {str(src / "osa1" / "sivu.md"),
                                       str(assets / "tyyli.css")}


def test_changed_files_sees_edit_add_and_delete(watched):
    """Muutos, lisäys ja poisto ovat kaikki kolme syy ajaa muunnos."""
    src, assets = watched
    before = convert.snapshot()
    page = src / "osa1" / "sivu.md"
    page.write_text("muutettu", encoding="utf-8")
    # Aika asetetaan käsin, jottei testi nojaa tiedostojärjestelmän kellon
    # tarkkuuteen.
    stamp = before[str(page)] + 10 ** 9
    os.utime(page, ns=(stamp, stamp))
    (src / "uusi.md").write_text("c", encoding="utf-8")
    (assets / "tyyli.css").unlink()
    assert convert.changed_files(before, convert.snapshot()) == sorted(
        [str(page), str(src / "uusi.md"), str(assets / "tyyli.css")])


def test_watch_label_names_one_file_and_counts_the_rest(monkeypatch, tmp_path):
    """Vahdin rivi on yksi rivi, koska se kulkee palvelimen lokin seassa.
    Polku näytetään kirjan repon juuresta."""
    monkeypatch.setattr(convert, "BOOK", tmp_path / "zensical")
    page = str(tmp_path / "src" / "osa1" / "sivu.md")
    style = str(tmp_path / "zensical" / "tyokalut" / "assets" / "css" / "tasks.css")
    assert convert.watch_label([page]) == "src/osa1/sivu.md"
    assert convert.watch_label(sorted([page, style])) == "src/osa1/sivu.md (+1)"


# --- Turhat kirjoitukset ja rinnakkaiset ajot -------------------------------

def test_copy_if_changed_leaves_an_identical_file_alone(tmp_path):
    """Turha kirjoitus on vahdille tapahtuma: palvelin ilmoittaisi tiedostosta
    selaimelle, joka lataisi sivun uudelleen kesken käännöksen."""
    source, target = tmp_path / "lahde", tmp_path / "kohde"
    source.write_text("sama", encoding="utf-8")
    convert.copy_if_changed(source, target)
    stamp = target.stat().st_mtime_ns
    convert.copy_if_changed(source, target)
    assert target.stat().st_mtime_ns == stamp
    source.write_text("eri sisältö", encoding="utf-8")
    convert.copy_if_changed(source, target)
    assert target.read_text(encoding="utf-8") == "eri sisältö"


def test_write_if_changed_creates_the_folder(tmp_path):
    """Sivut kirjoitetaan suoraan lopulliseen paikkaansa, myös uuteen
    alahakemistoon."""
    target = tmp_path / "osa9" / "sivu.md"
    convert.write_if_changed(target, "teksti")
    assert target.read_text(encoding="utf-8") == "teksti"


def test_prune_diagrams_removes_only_unused(tmp_path):
    """Nimi on lähteen sha1, joten muokattu kaavio jättäisi vanhan tiedoston."""
    (tmp_path / "kaytossa.svg").write_text("a", encoding="utf-8")
    (tmp_path / "vanha.svg").write_text("b", encoding="utf-8")
    assert convert.prune_diagrams(tmp_path, {"kaytossa.svg"}) == 1
    assert [f.name for f in tmp_path.glob("*.svg")] == ["kaytossa.svg"]


def test_prune_diagrams_keeps_everything_when_a_diagram_failed(tmp_path):
    """Piirtämättä jäänyt kaavio puuttuu käytettyjen joukosta, joten joukko ei
    kerro mikä on käyttämätöntä. Tiedostot ovat versionhallinnassa."""
    (tmp_path / "kaytossa.svg").write_text("a", encoding="utf-8")
    (tmp_path / "toinen.svg").write_text("b", encoding="utf-8")
    assert convert.prune_diagrams(tmp_path, {"kaytossa.svg"}, complete=False) == 0
    assert len(list(tmp_path.glob("*.svg"))) == 2


def test_report_diagrams_tells_what_to_commit(tmp_path, monkeypatch, capsys):
    """Piirretyt ja poistetut kaaviot ovat versionhallinnassa, joten muunnos
    kertoo ne; piirtäjä ilman muutoksia ei tulosta riviä."""
    book = tmp_path / "zensical"
    monkeypatch.setattr(convert, "BOOK", book)
    for name in ("PLANTUML_DIR", "SVGBOB_DIR", "MERMAID_DIR"):
        monkeypatch.setattr(convert, name, book / "cache" / name.split("_")[0].lower())
    monkeypatch.setattr(convert, "RENDERED", collections.Counter(mermaid=3, svgbob=1))
    convert.report_diagrams({"mermaid": 1, "plantuml": 2})
    err = capsys.readouterr().err
    assert ("mermaid: piirretty 3 kaaviota, poistettu 1 kaavio"
            " (zensical/cache/mermaid/ on versionhallinnassa, committoi)") in err
    assert "svgbob: piirretty 1 kaavio (" in err
    assert "plantuml: poistettu 2 kaaviota (" in err


def test_report_diagrams_is_silent_without_changes(monkeypatch, capsys):
    monkeypatch.setattr(convert, "RENDERED", collections.Counter())
    convert.report_diagrams({"mermaid": 0})
    assert capsys.readouterr().err == ""


def test_only_one_run_keeps_a_second_conversion_out(tmp_path, monkeypatch):
    """Kaksi yhtäaikaista ajoa sekoittaa docs/:n ja poistaa kaaviotiedostoja,
    ks. only_one_run."""
    monkeypatch.setattr(convert, "LOCK", tmp_path / ".convert.lock")
    with convert.only_one_run():
        with open(convert.LOCK, "w", encoding="utf-8") as second:
            with pytest.raises(BlockingIOError):
                fcntl.flock(second, fcntl.LOCK_EX | fcntl.LOCK_NB)


# --- Työkalut ja kirja eri hakemistoissa (kirja.toml) ---------------------------

def test_find_book_prefers_the_working_directory(tmp_path, monkeypatch):
    """Kirja on siellä, missä kirja.toml on: ajohakemisto käy ensin, koska
    run.sh, pages.yml ja testit ajavat kirjan hakemistosta."""
    (tmp_path / convert.CONFIG_NAME).write_text('nimi = "koe"\n', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert convert.find_book() == tmp_path


def test_find_book_falls_back_to_the_parent_of_the_tools(tmp_path, monkeypatch):
    """Submodulena työkalut ovat kirjan hakemiston alla, joten muualta
    ajettaessa kirja on työkalujen ylähakemisto."""
    monkeypatch.chdir(tmp_path)
    assert convert.find_book() == convert.TOOL.parent


def test_main_refuses_to_run_without_the_book_config(tmp_path, monkeypatch, capsys):
    """Ilman kirja.tomlia docs/ syntyisi väärään paikkaan."""
    monkeypatch.setattr(convert, "BOOK", tmp_path)
    assert convert.main() == 1
    assert "kirja.toml puuttuu" in capsys.readouterr().err
    assert not (tmp_path / "docs").exists()


def test_build_base_points_the_theme_to_the_tools(tmp_path, monkeypatch):
    """Zensical ratkaisee custom_dirin kirjan mkdocs.yml:n sijainnista, joten
    pohjan paikkamerkki korvataan polulla kirjasta työkaluihin."""
    monkeypatch.setattr(convert, "BOOK", convert.TOOL.parent)
    base = convert.build_base()
    assert f"  custom_dir: {convert.TOOL.name}/overrides\n" in base
    assert "custom_dir: TYOKALUT" not in base
    assert "extra_css:" in base and "extra_javascript:" in base
    # nav: ja extra: tulevat perään (build_nav, build_extra), eivät pohjasta.
    assert not re.search(r"^(nav|extra):", base, re.MULTILINE)


@pytest.mark.parametrize("zoom", [False, True])
def test_build_base_adds_image_zoom_only_when_the_book_asks(monkeypatch, zoom):
    """kirja.toml: kuvasuurennus = true lisää GLightboxin pohjan
    laajennuslistaan ja sen kirjaston tyyli- ja skriptilistan loppuun, jottei
    teema hae sitä unpkg.comista; muut kirjat saavat pohjan sellaisenaan."""
    monkeypatch.setattr(convert, "IMAGE_ZOOM", zoom)
    base = convert.build_base()
    extensions = base.split("\nmarkdown_extensions:\n", 1)[1]
    assert extensions.startswith("  zensical.extensions.glightbox: {}\n") == zoom
    assert ("glightbox" in base) == zoom
    config = yaml.safe_load(base)
    assert (config["extra_css"][-1] == "assets/css/glightbox.min.css") == zoom
    assert (config["extra_javascript"][-1] == "assets/js/glightbox.min.js") == zoom
    for path in ("assets/css/glightbox.min.css", "assets/js/glightbox.min.js"):
        assert (convert.TOOL / path).is_file()


def describing(monkeypatch, zoom=False):
    """Piirtäjän tilalle tynkä, joka muistaa saamansa lähteet."""
    seen = []
    monkeypatch.setattr(convert, "IMAGE_ZOOM", zoom)
    monkeypatch.setattr(convert, "mermaid_svg",
                        lambda source: seen.append(source) or '<svg viewBox="0 0 10 10">\n</svg>')
    return seen


def test_convert_mermaid_gives_the_diagram_its_description(monkeypatch):
    """WCAG 1.1.1: mermaidin accDescr-rivi on kaavion tekstivastine. Se
    otetaan lähteestä pois ennen piirtämistä, jolloin piirtäjän ei tarvitse
    tuntea sitä eikä kuvauksen muokkaus piirrä kaaviota uudelleen (nimi on
    lähteen tiiviste). SVG:stä tulee kuva, jonka nimi kuvaus on."""
    seen = describing(monkeypatch)
    converted, _, used = convert.convert_mermaid(
        '```mermaid\nclassDiagram\n    accDescr: Valo perii luokan "Laite" & toteuttaa rajapinnan.\n'
        "A <|-- B\n```\n")
    assert seen == ["classDiagram\nA <|-- B\n"]
    assert used == {convert.mermaid_name("classDiagram\nA <|-- B\n")}
    assert ('<svg role="img" aria-label="Valo perii luokan &quot;Laite&quot; &amp;'
            ' toteuttaa rajapinnan." viewBox="0 0 10 10">') in converted


def test_convert_mermaid_reads_a_title_and_a_description_block(monkeypatch):
    """Mermaidin molemmat muodot: accTitle-rivi ja monirivinen accDescr { }.
    Otsikko ja kuvaus yhdistetään nimeksi."""
    seen = describing(monkeypatch)
    converted, _, _ = convert.convert_mermaid(
        "```mermaid\nclassDiagram\naccTitle: Laitteet\naccDescr {\n    Valo perii luokan Laite\n"
        "    ja toteuttaa rajapinnan.\n}\nA <|-- B\n```\n")
    assert seen == ["classDiagram\nA <|-- B\n"]
    assert ('aria-label="Laitteet. Valo perii luokan Laite ja toteuttaa rajapinnan."'
            in converted)


def test_convert_mermaid_keeps_the_description_on_the_zoomed_diagram(monkeypatch):
    """Suurennuslinkin nimi tulee sen sisällöstä eli kuvasta, kuten linkitetyllä
    kuvalla alt-tekstistä."""
    describing(monkeypatch, zoom=True)
    converted, _, _ = convert.convert_mermaid("```mermaid\na\naccDescr: Kuvaus.\n```\n")
    assert '<svg id="mm1-kaavio" role="img" aria-label="Kuvaus." viewBox' in converted
    assert "<a class=\"glightbox\" href=\"#mm1-kaavio\"" in converted


def test_convert_mermaid_without_a_description_is_as_before(monkeypatch):
    describing(monkeypatch)
    converted, _, _ = convert.convert_mermaid("```mermaid\na\n```\n")
    assert "role=" not in converted and "aria-label" not in converted


def test_speech_reads_the_description_of_a_diagram():
    """Kuvattu kaavio luetaan kuten kuva ("Kuva: …"); kuvaamattomasta
    sanotaan yhä, ettei sitä lueta."""
    described = ('<div class="jyu-mermaid" style="--jyu-mermaid-width: 10">\n'
                 '<a class="glightbox" href="#mm1-kaavio" data-type="inline">\n'
                 '<svg id="mm1-kaavio" role="img" aria-label="Valo perii luokan &quot;Laite&quot;'
                 ' &amp; toteuttaa rajapinnan" viewBox="0 0 10 10">\n<text>Valo</text>\n</svg>\n'
                 "</a>\n</div>\n")
    plain = '<div class="jyu-mermaid">\n<svg viewBox="0 0 10 10">\n</svg>\n</div>\n'
    units, _ = convert.speech_units(f"Alku\n\n{described}\n{plain}\nLoppu\n")
    assert [(unit.kind, unit.text) for unit in units] == [
        ("kappale", "Alku."),
        ("kaavio", 'Kaavio: Valo perii luokan "Laite" & toteuttaa rajapinnan.'),
        ("kaavio", "Kaavio, jota ei lueta ääneen."),
        ("kappale", "Loppu."),
    ]
