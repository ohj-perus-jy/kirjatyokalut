"""Ääneenluku: äänten teko (puhe.py) ilman puhepalvelua, merkkien vaikutus
sivuun oikealla jäsentimellä ja soitin (assets/js/puhe.js) selaimessa.

Synteesi korvataan funktiolla, joka kirjaa pyynnöt. Koko sivun koesivu on
osa1/puhe.md (SUMMARY.md:n ulkopuolella), ja koekirjan äänivaraston täyttää
conftest.py: copy_book valeäänillä, yhtä leikettä lukuun ottamatta
(MISSING_SPEECH).
"""

import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser

import pytest

import convert
import puhe
from conftest import MISSING_SPEECH, MISSING_STEP, copy_book

PAGE = ('<walkthrough scenes="images/k.js" audio>\n\n'
        '<step scene="a">\n\nEka.\n\n</step>\n\n'
        '<step scene="b">\n\nToka.\n\n</step>\n\n'
        "</walkthrough>\n")


def test_ssml_escapes_the_text_and_keeps_the_lines_as_paragraphs():
    assert puhe.ssml("A & B.\nC <D>.", "fi-FI-NooraNeural") == (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="fi-FI">'
        '<voice name="fi-FI-NooraNeural"><p>A &amp; B.</p><p>C &lt;D&gt;.</p></voice></speak>')


def test_the_voice_says_the_words_it_would_misread():
    assert convert.speech_say("Kielet C#, Java ja C++.") == "Kielet see sharp, jaava ja C++."
    assert convert.speech_say("C#-kielessä") == "see sharp-kielessä"
    assert convert.speech_say("C#:n, C#:ssa, C#:ia, C#:iin") == (
        "see sharpin, see sharpissa, see sharpia, see sharpiin")
    assert convert.speech_say("ABC# C#x") == "ABC# C#x"
    assert "<p>see sharp.</p>" in puhe.ssml("C#.")


def test_a_written_ending_is_kept_and_a_letter_name_takes_a_front_vowel():
    assert convert.speech_say("Riderissa, TIMistä ja .NETin") == (
        "raiderissa, Timistä ja dotnetin")
    assert convert.speech_say("macOS:ssä, macOS:lla ja macOS: Pääte") == (
        "mäk oo äsässä, mäk oo äsällä ja mäk oo äs: Pääte")
    assert convert.speech_say("Rider IDE:nä, IDE-ympäristöjä ja IDEAn") == (
        "raider idenä, ide-ympäristöjä ja IDEAn")
    assert convert.speech_say("Timer, time, ASP.NET, ohj1ht") == "Timer, time, ASP.NET, ohj1ht"
    assert convert.speech_say("ohj1-kansio") == "oo hoo jii yksi-kansio"
    assert convert.speech_say("Javassa, JavaFX ja mainittua") == "jaavassa, JavaFX ja mainittua"
    assert convert.speech_say("(engl. class member)") == "(englanniksi class member)"
    assert convert.speech_say("virta <= koko, IO.println, VIRTA-arvo") == (
        "virta pienempi tai yhtä suuri kuin koko, IO.print lain, virta-arvo")


# --- Leikkeet ja varasto ----------------------------------------------------------

@pytest.fixture
def store(tmp_path, monkeypatch):
    """Tyhjä äänivarasto ja git-identiteetti committeja varten."""
    folder = tmp_path / "puhe"
    monkeypatch.setattr(convert, "SPEECH_STORE", folder)
    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{name}_NAME", "Testi")
        monkeypatch.setenv(f"GIT_{name}_EMAIL", "testi@example.invalid")
    return folder


def test_refresh_clips_makes_each_missing_text_once(store):
    """Sama teksti kahdesti on yksi leike; olemassa olevaa ei pyydetä, joten
    toinen ajo ei tee mitään. Tiedoston nimi on leikkeen tunniste."""
    requests: list[str] = []

    def synthesize(document: str) -> bytes:
        requests.append(document)
        return b"mp3"

    def refresh(texts: list[str]) -> list[str]:
        return puhe.refresh_clips(texts, synthesize, log=lambda _: None)

    assert refresh(["Eka.", "Toka.", "Eka."]) == [
        convert.speech_clip("Eka."), convert.speech_clip("Toka.")]
    assert len(requests) == 2 and "<p>Eka.</p>" in requests[0]
    assert refresh(["Toka.", "Eka."]) == []
    assert sorted(file.name for file in store.iterdir()) == sorted(
        f"{convert.speech_clip(text)}.mp3" for text in ("Eka.", "Toka."))


def test_walkthrough_steps_are_clips_in_the_same_store(store, tmp_path, monkeypatch):
    """Vaiheittaisen ohjeen vaihe on leike kuten sivun kappale: ajo löytää
    ohjeen, jonka tagissa on audio, ja käännös vaiheen leikkeen varastosta.
    Muuttunut vaihe jää äänettömäksi, kunnes sen leike tehdään."""
    src = tmp_path / "src"
    (src / "osa1").mkdir(parents=True)
    (src / "osa1" / "ohje.md").write_text(PAGE, encoding="utf-8")
    (src / "osa1" / "hiljainen.md").write_text(PAGE.replace(" audio>", ">"), encoding="utf-8")
    monkeypatch.setattr(convert, "SRC", src)
    monkeypatch.setattr(convert, "SPEECH_PAGES", ())
    assert puhe.all_pages() == ([], ["osa1/ohje.md"])
    texts = list(puhe.step_texts("osa1/ohje.md").values())
    assert puhe.refresh_clips(texts, lambda _: b"mp3", log=lambda _: None) == [
        convert.speech_clip("Eka."), convert.speech_clip("Toka.")]
    assert convert.walkthrough_audio(PAGE.replace("Toka.", "Toinen."),
                                     convert.available_clips()) == (
        {"a": convert.speech_clip("Eka.")}, ["b"])


def git(*arguments, cwd) -> str:
    return subprocess.run(["git", *arguments], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


def test_publish_pushes_new_clips_and_survives_a_concurrent_push(store, tmp_path, monkeypatch):
    """Ensimmäinen ajo kloonaa tyhjän varaston; uudet leikkeet (myös
    keskeytyneen ajon) committoidaan ja pushataan. Jos joku muu ehti pushata
    ensin, push onnistuu rebasen jälkeen, koska leikkeet eivät ole ristiriidassa."""
    remote = tmp_path / "varasto.git"
    git("init", "--bare", "--initial-branch=main", str(remote), cwd=tmp_path)
    monkeypatch.setattr(convert, "SPEECH_REPO", str(remote))
    logged: list[str] = []
    assert puhe.ensure_store(log=logged.append)
    assert (store / ".git").is_dir()
    assert puhe.publish(log=logged.append)
    (store / "aaaa.mp3").write_bytes(b"1")
    assert puhe.publish(log=logged.append)
    other = tmp_path / "toinen"
    git("clone", str(remote), str(other), cwd=tmp_path)
    (other / "bbbb.mp3").write_bytes(b"2")
    git("add", "bbbb.mp3", cwd=other)
    git("commit", "-m", "toinen", cwd=other)
    git("push", cwd=other)
    (store / "cccc.mp3").write_bytes(b"3")
    assert puhe.publish(log=logged.append)
    assert git("ls-tree", "--name-only", "main", cwd=remote).split() == [
        "aaaa.mp3", "bbbb.mp3", "cccc.mp3"]
    assert puhe.ensure_store(log=logged.append)
    assert not [line for line in logged if line.startswith("varoitus")]


def test_clips_made_before_the_repo_are_joined_by_the_advised_commands(store, tmp_path, monkeypatch):
    """Leikkeet tehtiin ennen kuin [puhe] repo lisättiin: ajo pysähtyy, ja
    virheilmoituksen komennot liittävät kansion varastoon leikkeet säilyttäen."""
    remote = tmp_path / "varasto.git"
    git("init", "--bare", "--initial-branch=main", str(remote), cwd=tmp_path)
    seed = tmp_path / "alku"
    git("clone", str(remote), str(seed), cwd=tmp_path)
    (seed / "README.md").write_text("varasto\n")
    git("add", "README.md", cwd=seed)
    git("commit", "-m", "alku", cwd=seed)
    git("push", "origin", "HEAD", cwd=seed)
    store.mkdir()
    (store / "aaaa.mp3").write_bytes(b"1")
    monkeypatch.setattr(convert, "SPEECH_REPO", str(remote))
    with pytest.raises(SystemExit) as stopped:
        puhe.ensure_store(log=lambda _: None)
    commands = [line.strip() for line in str(stopped.value).splitlines()
                if line.startswith("  ")]
    for command in commands:
        subprocess.run(command, shell=True, check=True, cwd=tmp_path, capture_output=True)
    assert puhe.ensure_store(log=lambda _: None)
    assert (store / "aaaa.mp3").read_bytes() == b"1"
    assert (store / "README.md").exists()
    assert puhe.publish(log=lambda _: None)
    assert git("ls-tree", "--name-only", "main", cwd=remote).split() == [
        "README.md", "aaaa.mp3"]


def test_show_texts_lists_the_units_and_estimates_the_cost(store, monkeypatch):
    """--teksti: jokainen yksikkö ja ohjeen vaihe lajeineen, puuttuvat
    tähdellä, ja yhteenveto uniikeista merkeistä. Leike, joka on jo
    varastossa, ei maksa."""
    monkeypatch.setattr(convert, "SRC", convert.TOOL / "tests" / "book" / "src")
    store.mkdir()
    (store / f"{convert.speech_clip('Viimeinen kappale.')}.mp3").write_bytes(b"")
    lines: list[str] = []
    total, missing = puhe.show_texts(["osa1/puhe.md"], ["osa1/vaiheet.md"], log=lines.append)
    assert "* [koodi] Koodilohko, jota ei lueta ääneen." in lines
    assert "  [kappale] Viimeinen kappale." in lines
    assert "* [välilehdet] 2 välilehteä otsikoilla Windows ja macOS." in lines
    assert f"* [vaihe komento] {MISSING_STEP}" in lines
    assert total - missing == len("Viimeinen kappale.")
    assert lines[-1].startswith("\n") and f"{total} merkkiä" in lines[-1]


@pytest.fixture
def key_file(tmp_path, monkeypatch):
    """Avaintiedosto väliaikaishakemistossa ja ympäristö ilman avainta, jotta
    testi ei lue ajajan oikeaa avainta."""
    file = tmp_path / "azure-speech.env"
    monkeypatch.setattr(puhe, "KEY_FILE", file)
    monkeypatch.delenv("AZURE_SPEECH_KEY", raising=False)
    monkeypatch.delenv("AZURE_SPEECH_REGION", raising=False)
    return file


@pytest.fixture
def requests(monkeypatch):
    """Puhepalvelun tilalla kirjaus: -> lähetetyt pyynnöt."""
    import io

    sent = []

    def answer(request, timeout):
        sent.append(request)
        return io.BytesIO(b"mp3")

    monkeypatch.setattr(puhe.urllib.request, "urlopen", answer)
    return sent


def test_the_key_and_region_come_from_the_key_file(key_file, requests):
    """Ilman ympäristömuuttujia avain ja alue luetaan avaintiedostosta.
    Rivi saa olla myös shellin muodossa: export ja lainausmerkit."""
    key_file.write_text('# Azure Speech\n\nAZURE_SPEECH_KEY=tiedostosta\n'
                        'export AZURE_SPEECH_REGION="northeurope"\n', encoding="utf-8")
    assert puhe.azure("<speak/>") == b"mp3"
    [request] = requests
    assert request.get_header("Ocp-apim-subscription-key") == "tiedostosta"
    assert request.full_url.startswith("https://northeurope.tts.speech.microsoft.com/")


def test_an_environment_variable_wins_over_the_key_file(key_file, requests, monkeypatch):
    """Ympäristömuuttuja ohittaa tiedoston muuttuja kerrallaan, joten kontissa
    tai yhdellä ajolla voi käyttää toista avainta."""
    key_file.write_text("AZURE_SPEECH_KEY=tiedostosta\nAZURE_SPEECH_REGION=northeurope\n",
                        encoding="utf-8")
    monkeypatch.setenv("AZURE_SPEECH_KEY", "ymparistosta")
    puhe.azure("<speak/>")
    [request] = requests
    assert request.get_header("Ocp-apim-subscription-key") == "ymparistosta"
    assert request.full_url.startswith("https://northeurope.tts.speech.microsoft.com/")


def test_without_a_key_the_message_names_the_key_file(key_file, requests):
    """Avain ei ole tiedostossa eikä ympäristössä: ohje kertoo molemmat
    paikat, eikä pyyntöä lähetetä."""
    with pytest.raises(SystemExit) as stopped:
        puhe.azure("<speak/>")
    assert str(key_file) in str(stopped.value)
    assert "AZURE_SPEECH_KEY" in str(stopped.value)
    assert not requests


def test_a_refused_request_ends_the_run_without_claiming_the_clips_are_done(
        store, monkeypatch, capsys):
    """Puhepalvelun virhe (esim. 401 vanhentuneesta avaimesta) päättää ajon
    virheeseen: tuloste kertoo keskeytyksestä eikä väitä ääniä ajan
    tasaisiksi."""
    import io
    import urllib.error

    monkeypatch.setattr(convert, "SRC", convert.TOOL / "tests" / "book" / "src")
    monkeypatch.setattr(convert, "SPEECH_PAGES", ("osa1/puhe.md",))
    monkeypatch.setattr(convert, "SPEECH_REPO", None)
    monkeypatch.setenv("AZURE_SPEECH_KEY", "vanhentunut")
    monkeypatch.setenv("AZURE_SPEECH_REGION", "westeurope")
    monkeypatch.setattr(sys, "argv", ["puhe"])

    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO(b""))

    monkeypatch.setattr(puhe.urllib.request, "urlopen", refuse)
    assert puhe.main() == 1
    out, err = capsys.readouterr()
    assert "puhepalvelu vastasi 401" in err and "keskeytyi" in err
    assert "ajan tasalla" not in out and "tehty" not in out
    assert not list(store.glob("*.mp3"))


def test_an_edit_needs_only_the_changed_paragraph(tmp_path):
    """Leike on kappale: yhden kappaleen korjaus tuottaa yhden uuden tekstin,
    ja muut leikkeet kelpaavat sellaisinaan."""
    source = convert.TOOL / "tests" / "book" / "src" / "osa1" / "puhe.md"
    edited = tmp_path / "puhe.md"
    edited.write_text(source.read_text(encoding="utf-8").replace(
        "Laatikon teksti.", "Laatikon korjattu teksti."), encoding="utf-8")
    before, after = (set(convert.speech_texts(convert.convert_page(page, "osa1/puhe.md").text))
                     for page in (source, edited))
    assert after - before == {"Laatikon korjattu teksti."}
    assert before - after == {"Laatikon teksti."}


def test_strict_build_fails_without_the_store(tmp_path):
    """Julkaisussa (--strict) puuttuva varasto on virhe: sivut jäisivät hiljaa
    äänettömiksi. Varaston kanssa ääneenluvusta ei valiteta."""
    zensical = copy_book(tmp_path)

    def build() -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "tyokalut/convert.py", "--strict"],
                              cwd=zensical, capture_output=True, text=True)

    assert "äänivarasto" not in build().stderr
    shutil.rmtree(zensical / "puhe")
    result = build()
    assert result.returncode == 1
    assert "virhe: äänivarasto puuttuu" in result.stderr
    assert "./run.sh puhe" in result.stderr


def test_missing_store_is_cloned_not_synthesized(tmp_path):
    """Kun varaston repo on tiedossa, varoitus neuvoo kloonaamaan sen eikä
    tekemään leikkeitä uudelleen Azurella."""
    zensical = copy_book(tmp_path)
    shutil.rmtree(zensical / "puhe")
    config = zensical / "kirja.toml"
    config.write_text(config.read_text(encoding="utf-8")
                      + 'repo = "https://example.com/koekirja-puhe.git"\n', encoding="utf-8")
    result = subprocess.run([sys.executable, "tyokalut/convert.py"],
                            cwd=zensical, capture_output=True, text=True)
    assert result.returncode == 0
    assert "git clone --depth 1 https://example.com/koekirja-puhe.git" in result.stderr
    assert "./run.sh puhe" not in result.stderr


# --- Merkit eivät muuta sivua ----------------------------------------------------

class Every:
    """Leikejoukko, jossa on jokainen leike."""

    def __contains__(self, clip) -> bool:
        return True


MARKER_RE = re.compile(r'<span class=jyu-puhe data-puhe=[0-9a-f]+></span>| data-puhe="[0-9a-f]+"')
DATA_RE = re.compile(r'\s*<script type="application/json" id="jyu-puhe">.*?</script>', re.S)


def unmarked(text: str) -> str:
    """Merkit pois Markdownista tai HTML:stä (myös tyhjäksi jäävä { })."""
    text = re.sub(r' ?\{ data-puhe="[0-9a-f]+" \}', "", text)
    return DATA_RE.sub("", MARKER_RE.sub("", text)).rstrip()


class Markers(HTMLParser):
    """Merkit renderöidyssä HTML:ssä ja näkyviin jäänyt merkkiteksti."""

    def __init__(self):
        super().__init__()
        self.count = 0
        self.visible: list[str] = []

    def handle_starttag(self, tag, attrs):
        self.count += "data-puhe" in dict(attrs)

    def handle_data(self, data):
        if "puhe" in data and ("data-puhe" in data or "jyu-puhe" in data):
            self.visible.append(data)


def check_pages(zensical_dir) -> int:
    """Jokainen docs/-sivu merkittynä kaikilla leikkeillä: renderöinti ja
    sisällysluettelo ovat merkit pois lukien samat, jokainen merkki päätyy
    attribuutiksi eikä tekstiksi. -> merkkejä yhteensä."""
    from zensical.config import parse_mkdocs_config
    from zensical.markdown.render import render

    parse_mkdocs_config(str(zensical_dir / "mkdocs.yml"))
    total = 0
    docs = zensical_dir / "docs"
    for page in sorted(docs.rglob("*.md")):
        path = page.relative_to(docs).as_posix()
        if path == convert.PRINT_PAGE:
            continue
        text = unmarked(page.read_text(encoding="utf-8")) + "\n"
        units, _ = convert.speech_units(text)
        marked, _, _ = convert.mark_speech(text, Every())
        url = path.removesuffix(".md") + "/"
        plain, spoken = render(text, path, url), render(marked, path, url)
        assert unmarked(spoken["content"]) == plain["content"].rstrip(), path
        assert unmarked(repr(spoken["toc"])) == repr(plain["toc"]), path
        markers = Markers()
        markers.feed(spoken["content"])
        assert markers.visible == [], path
        assert markers.count == len(units), path
        total += markers.count
    return total


def test_markers_do_not_change_the_test_book(book):
    """Koekirjan jokainen sivu, myös ne, joita ei lueta: paloittelun on
    toimittava ennen kuin sivu otetaan ääneenluvun piiriin."""
    assert check_pages(book.zensical) > 50


def test_markers_do_not_change_the_real_book(real_site):
    """Kirjan jokainen sivu (hidas, mutta paloittelija jäljittelee
    Python-Markdownia vain osin, ja kirjan lähteissä on sen rajatapauksia)."""
    assert check_pages(real_site.parent) > 0


def test_the_built_page_links_only_the_clips_that_exist(book):
    """Käännetyllä sivulla on merkki jokaisella lohkolla, jonka leike on
    varastossa, ja leikkeet ovat sivustolla; muilla sivuilla ei merkkejä."""
    html = (book.site / "osa1" / "puhe" / "index.html").read_text(encoding="utf-8")
    clips = set(re.findall(r'data-puhe="?([0-9a-f]{16})', html))
    assert convert.speech_clip(MISSING_SPEECH) not in clips
    assert convert.speech_clip("Viimeinen kappale.") in clips
    assert '<script type="application/json" id="jyu-puhe">' in html
    folder = book.site / "assets" / "puhe"
    listed = set((folder / convert.SPEECH_INDEX).read_text(encoding="utf-8").split())
    assert clips <= listed
    assert all((folder / f"{clip}.mp3").is_file() for clip in listed)
    assert "data-puhe" not in (book.site / "osa1" / "01-hei" / "index.html").read_text(
        encoding="utf-8")


def test_the_built_walkthrough_plays_clips_from_the_store(book):
    """Vaiheittaisen ohjeen vaihe soittaa varaston leikettä sivuston
    assets/puhe/:sta, ja leike on luettelossa; vaihe, jonka leike puuttuu
    (MISSING_STEP), on äänetön."""
    page = book.site / "osa1" / "vaiheet"
    html = (page / "index.html").read_text(encoding="utf-8")
    # Renderöinti järjestää attribuutit, joten ne luetaan järjestyksestä riippumatta.
    sections = [dict(re.findall(r'(data-\w+)="([^"]*)"', attributes))
                for attributes in re.findall(r'<section class="jyu-step"([^>]*)>', html)]
    audio = {section["data-scene"]: section["data-audio"]
             for section in sections if "data-audio" in section}
    source = (book.src / "osa1" / "vaiheet.md").read_text(encoding="utf-8")
    steps = convert.walkthrough_speech(source)[1]
    assert steps["komento"] == MISSING_STEP
    assert audio == {scene: f"../../assets/puhe/{clip}.mp3"
                     for scene, clip in zip(steps, clips(list(steps.values())))
                     if scene != "komento"}
    listed = (book.site / "assets" / "puhe" / convert.SPEECH_INDEX).read_text(encoding="utf-8")
    for url in audio.values():
        assert (page / url).resolve().is_file()
        assert url.removeprefix("../../assets/puhe/").removesuffix(".mp3") in listed.split()


# --- Soitin selaimessa ----------------------------------------------------------

# Selaimen ääni korvataan: play kirjaa leikkeen ja pitää elementin soivana,
# kunnes testi kutsuu __advance (ääni loppui). Lataus on oikea, joten
# puuttuvan leikkeen error-tapahtuma tulee palvelimen 404:stä.
FAKE_AUDIO = """
window.__played = [];
Object.defineProperty(HTMLMediaElement.prototype, "paused", {
  configurable: true, get() { return !this.__playing; } });
HTMLMediaElement.prototype.play = function () {
  this.__playing = true;
  window.__current = this;
  window.__played.push(this.src.split("/").pop().replace(".mp3", ""));
  return Promise.resolve();
};
HTMLMediaElement.prototype.pause = function () { this.__playing = false; };
window.__advance = () => {
  const audio = window.__current;
  audio.__playing = false;
  audio.dispatchEvent(new Event("ended"));
};
"""

# Koesivun lohkot näkyvässä järjestyksessä Windows valittuna: macOS-välilehti
# ja suljetun <details>-kohdan sisältö ohitetaan, ja lohko, jonka leike puuttui
# käännöksessä (MISSING_SPEECH), on merkitsemätön.
BEFORE_TABS = [
    "Ääneenluku.",
    "Koko sivun ääneenluvun koesivu (tests/test puhe.py). Ei SUMMARY.md:ssä, "
    "jotta muiden testien laskemat luvut ja lohkot eivät muutu.",
    "Luettelon ensimmäinen kohta.",
    "Toinen kohta, jossa on linkki.",
    "Huomautus.",
    "Laatikon teksti.",
    "Oma tunnus.",
    "2 välilehteä otsikoilla Windows ja macOS.",
]
AFTER_TABS = [
    "Koodilohko, jota ei lueta ääneen.",
    "Avattava kohta: Lisätietoa.",
    "Taulukko, jota ei lueta ääneen.",
    "Viimeinen kappale.",
]


def clips(texts: list[str]) -> list[str]:
    return [convert.speech_clip(text, convert.SPEECH_DEFAULT_VOICE) for text in texts]


@pytest.fixture
def player(browser, book, serve):
    """player(polku, scheme) -> (sivu, virheet). Oma konteksti, jotta välilehden
    valinta ei jää muistiin. Puuttuvan leikkeen 404 ei ole virhe. scheme on
    selaimen väriteema ("light" tai "dark"), jota sivun teema seuraa."""
    base = serve(book.site)
    contexts = []

    def open_page(path="osa1/puhe/", scheme="light"):
        context = browser.new_context(viewport={"width": 1280, "height": 900},
                                      reduced_motion="reduce", color_scheme=scheme)
        contexts.append(context)
        context.add_init_script(FAKE_AUDIO)
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: message.type == "error"
                and "404" not in message.text and errors.append(message.text))
        page.goto(f"{base}/{path}", wait_until="load")
        return page, errors

    yield open_page
    for context in contexts:
        context.close()


def play_all(page) -> list[str]:
    """Soita loppuun: jokainen leike loppuu vuorollaan. -> soitetut leikkeet."""
    for _ in range(40):
        if page.locator(".jyu-puhe-status").text_content() == "Sivu luettu":
            break
        count = page.evaluate("window.__played.length")
        page.evaluate("window.__advance()")
        page.wait_for_function(f"window.__played.length > {count}"
                               " || document.querySelector('.jyu-puhe-status').textContent")
    return page.evaluate("window.__played")


def test_the_speaker_is_shown_only_on_a_page_with_speech(player):
    page, errors = player("osa1/01-hei/")
    assert page.locator(".jyu-puhe-button").is_hidden()
    page, errors = player()
    assert page.locator(".jyu-puhe-button").is_visible()
    assert page.locator(".jyu-puhe-bar").is_hidden()
    assert errors == []


def test_the_page_is_read_in_order_with_the_selected_tab_only(player):
    """Välilehtijoukosta ilmoitus ja valitun välilehden ilmoitus, sitten vain
    sen sisältö; suljetun <details>-kohdan sisältö ohitetaan; lopuksi palkki
    kertoo sivun luetuksi eikä korostusta jää."""
    page, errors = player()
    page.locator(".jyu-puhe-button").click()
    assert page.locator(".jyu-puhe-bar").is_visible()
    assert page.locator(".jyu-puhe-button").get_attribute("aria-pressed") == "true"
    played = play_all(page)
    assert played == clips(BEFORE_TABS + ["Luetaan välilehti Windows, mutta ei muita.",
                                          "Windowsin ohje."] + AFTER_TABS)
    assert page.locator(".jyu-puhe-status").text_content() == "Sivu luettu"
    assert page.locator(".jyu-puhe-nyt").count() == 0
    assert errors == []


def test_the_reader_hears_the_tab_they_have_chosen(player):
    page, _ = player()
    page.get_by_text("macOS", exact=True).first.click()
    page.locator(".jyu-puhe-button").click()
    played = play_all(page)
    assert played == clips(BEFORE_TABS + ["Luetaan välilehti macOS, mutta ei muita.",
                                          "macOSin ohje."] + AFTER_TABS)


def test_the_block_being_read_is_highlighted_and_can_be_changed(player):
    """Korostus seuraa lohkoa; seuraava ja edellinen vaihtavat lohkoa, ja
    lohkon klikkaus lukee siitä, linkin klikkaus ei."""
    page, errors = player()
    page.locator(".jyu-puhe-button").click()
    assert page.locator(".jyu-puhe-nyt").text_content().startswith("Ääneenluku")
    page.locator(".jyu-puhe-next").click()
    assert page.locator(".jyu-puhe-nyt").text_content().startswith("Koko sivun")
    page.locator(".jyu-puhe-prev").click()
    assert page.locator(".jyu-puhe-nyt").text_content().startswith("Ääneenluku")
    page.get_by_text("Viimeinen kappale.").click()
    assert page.evaluate("window.__played.at(-1)") == clips(["Viimeinen kappale."])[0]
    played = page.evaluate("window.__played.length")
    page.route("https://example.invalid/**", lambda route: route.abort())
    page.locator("article a[href^='https://example.invalid']").click(modifiers=["Control"])
    assert page.evaluate("window.__played.length") == played
    assert errors == []


def test_a_clip_that_does_not_load_is_skipped(player):
    """Käännöksen jälkeen kadonnut leike: seuraava soi ilman odottelua."""
    page, _ = player()
    table, last = clips(["Taulukko, jota ei lueta ääneen.", "Viimeinen kappale."])
    page.route(f"**/{table}.mp3", lambda route: route.abort())
    page.locator(".jyu-puhe-button").click()
    page.locator("article table").click()
    page.wait_for_function(f"window.__played.at(-1) === '{last}'")
    assert page.evaluate("window.__played.slice(-2)") == [table, last]


def test_closing_stops_the_reading(player):
    page, _ = player()
    page.locator(".jyu-puhe-button").click()
    page.locator(".jyu-puhe-close").click()
    assert page.locator(".jyu-puhe-bar").is_hidden()
    assert page.locator(".jyu-puhe-nyt").count() == 0
    assert page.locator(".jyu-puhe-button").get_attribute("aria-pressed") == "false"
    assert page.evaluate("document.querySelector('.jyu-puhe-button') && "
                         "[...document.querySelectorAll('audio')].every(a => a.paused)")
    page.locator(".jyu-puhe-button").click()
    page.locator(".jyu-puhe-button").click()
    assert page.locator(".jyu-puhe-bar").is_hidden()


def test_the_speaker_tooltip_closes_after_a_click(player):
    """Teeman vihje on auki myös kohdistuksen ajan: hiiren painallus ei jätä
    sitä auki, eikä nimi vaihdu (tila on aria-pressedissä)."""
    page, _ = player()
    button = page.locator(".jyu-puhe-button")
    button.hover()
    page.wait_for_selector(".md-tooltip2--active")
    button.click()
    page.mouse.move(600, 500)
    page.wait_for_selector(".md-tooltip2--active", state="detached")
    # Title on tooltips.js:n hallussa (ei attribuuttina), nimi aria-labelissa.
    assert button.get_attribute("aria-pressed") == "true"
    assert not button.get_attribute("title")
    assert button.get_attribute("aria-label") == "Kuuntele sivu"
    button.hover()
    page.wait_for_selector(".md-tooltip2--active")
    assert page.locator(".md-tooltip2--active").text_content().strip() == "Kuuntele sivu"
    page.mouse.move(600, 500)
    button.focus()
    page.keyboard.press("Enter")
    assert button.get_attribute("aria-pressed") == "false"
    assert page.evaluate("document.activeElement.classList.contains('jyu-puhe-button')")


def test_the_speed_cycles_applies_to_the_next_clip_and_is_remembered(player):
    page, errors = player()
    speed = page.locator(".jyu-puhe-speed")
    page.locator(".jyu-puhe-button").click()
    assert speed.text_content() == "1×"
    shown = []
    for _ in range(6):
        speed.click()
        shown.append(speed.text_content())
    assert shown == ["1,1×", "1,25×", "1,5×", "1,75×", "2×", "1×"]
    speed.click()
    speed.click()
    assert speed.get_attribute("aria-label") == "Lukunopeus 1,25×"
    page.locator(".jyu-puhe-next").click()
    assert page.evaluate("window.__current.playbackRate") == 1.25
    page.reload()
    page.locator(".jyu-puhe-button").click()
    assert speed.text_content() == "1,25×"
    assert page.evaluate("window.__current.playbackRate") == 1.25
    assert errors == []


def test_the_player_buttons_get_the_themes_tooltip(player):
    """Soitinpalkki lisätään ennen kuin teema käynnistyy, mutta teema ei tee
    sen napeille vihjettä; tooltips.js tekee, teeman näköisenä."""
    page, errors = player()
    page.click(".jyu-puhe-button")
    page.hover(".jyu-puhe-close")
    page.wait_for_selector(".md-tooltip2--active")
    assert page.locator(".md-tooltip2--active").text_content().strip() == "Lopeta lukeminen"
    assert errors == []


@pytest.mark.parametrize("selector", [".jyu-puhe-prev", ".jyu-puhe-close"])
def test_the_player_tooltips_stay_on_screen(player, selector):
    """Palkki on ruudun alareunassa, joten napin alle vihje ei mahdu: se tulee
    napin yläpuolelle, ja reunimmaistenkin nappien vihje on kokonaan ruudulla."""
    page, errors = player()
    page.click(".jyu-puhe-button")
    page.hover(selector)
    page.wait_for_selector(".md-tooltip2--active")
    page.wait_for_timeout(500)
    button = page.locator(selector).bounding_box()
    tip = page.locator(".md-tooltip2--active .md-tooltip2__inner").bounding_box()
    view = page.viewport_size
    assert 0 <= tip["y"] and tip["y"] + tip["height"] < button["y"]
    assert 0 <= tip["x"] and tip["x"] + tip["width"] <= view["width"]
    assert errors == []


# --- Saavutettavuus -------------------------------------------------------------

# Tekstin ja sen taustan kontrasti (WCAG). Läpikuultavat taustat ladotaan
# kankaalle sivun levyn väristä alkaen, joten selain tulkitsee värit itse
# (color-mix, alfa). -> suhde, esim. 4.5.
CONTRAST = """
(element) => {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 1;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  const paint = (color) => { context.fillStyle = color; context.fillRect(0, 0, 1, 1); };
  const pixel = () => [...context.getImageData(0, 0, 1, 1).data].slice(0, 3);
  const luminance = (rgb) => rgb.map((value) => value / 255)
    .map((value) => (value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4))
    .reduce((sum, value, index) => sum + value * [0.2126, 0.7152, 0.0722][index], 0);
  const ratio = (a, b) => {
    const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);
    return (light + 0.05) / (dark + 0.05);
  };
  const probe = document.createElement("span");
  probe.style.backgroundColor = "var(--md-default-bg-color)";
  document.body.append(probe);
  paint(getComputedStyle(probe).backgroundColor);
  probe.remove();
  const plate = pixel();
  const layers = [];
  for (let node = element; node && node.localName !== "article"; node = node.parentElement) {
    layers.unshift(getComputedStyle(node).backgroundColor);
  }
  layers.forEach(paint);
  const back = pixel();
  paint(getComputedStyle(element).color);
  const text = ratio(pixel(), back);
  /* Reunaviivat: varjon värit levyä vasten. */
  const edges = (getComputedStyle(element).boxShadow.match(/(rgba?|color)\\([^)]*\\)/g) || [])
    .map((color) => { paint(`rgb(${plate.join(",")})`); paint(color); return ratio(pixel(), plate); });
  return { text, edge: Math.max(0, ...edges) };
}
"""


def in_scheme(player, scheme: str):
    """Koesivu vaaleassa ("light") tai tummassa ("dark") teemassa."""
    page, errors = player(scheme=scheme)
    expected = "slate" if scheme == "dark" else "default"
    assert page.locator("body").get_attribute("data-md-color-scheme") == expected
    return page, errors


def test_opening_with_the_keyboard_moves_focus_to_the_player(player):
    """Palkki on sivun lopussa, joten ilman siirtoa sen napit olisivat koko
    sivun sarkainpysäkkien takana (WCAG 2.4.3)."""
    page, errors = player()
    page.locator(".jyu-puhe-button").focus()
    page.keyboard.press("Enter")
    assert page.locator(".jyu-puhe-bar").is_visible()
    assert page.evaluate("document.activeElement.classList.contains('jyu-puhe-play')")
    assert errors == []


def test_closing_with_the_keyboard_returns_focus_to_the_speaker(player):
    page, errors = player()
    speaker = page.locator(".jyu-puhe-button")
    speaker.focus()
    page.keyboard.press("Enter")
    page.locator(".jyu-puhe-close").focus()
    page.keyboard.press("Enter")
    assert page.locator(".jyu-puhe-bar").is_hidden()
    assert page.evaluate("document.activeElement.classList.contains('jyu-puhe-button')")
    assert errors == []


def test_escape_in_the_player_closes_it(player):
    page, errors = player()
    page.locator(".jyu-puhe-button").focus()
    page.keyboard.press("Enter")
    page.keyboard.press("Escape")
    assert page.locator(".jyu-puhe-bar").is_hidden()
    assert page.locator(".jyu-puhe-button").get_attribute("aria-pressed") == "false"
    assert page.evaluate("document.activeElement.classList.contains('jyu-puhe-button')")
    assert errors == []


def test_when_no_clip_loads_the_player_says_so(player):
    """Verkko poikki tai äänivarasto poissa: lukeminen pysähtyy muutaman
    leikkeen jälkeen eikä käy sivua läpi ja väitä sitä luetuksi."""
    page, _ = player()
    page.route("**/assets/puhe/*.mp3", lambda route: route.abort())
    page.locator(".jyu-puhe-button").click()
    status = page.locator(".jyu-puhe-status")
    page.wait_for_function("document.querySelector('.jyu-puhe-status').textContent")
    assert status.text_content() == "Ääntä ei voitu ladata"
    assert page.evaluate("window.__played.length") <= 3
    assert page.locator(".jyu-puhe-nyt").count() == 0
    assert page.locator(".jyu-puhe-play").get_attribute("aria-label") == "Toista"


def test_play_tries_again_after_a_failed_load(player):
    page, _ = player()
    page.route("**/assets/puhe/*.mp3", lambda route: route.abort())
    page.locator(".jyu-puhe-button").click()
    page.wait_for_function("document.querySelector('.jyu-puhe-status').textContent")
    assert page.locator(".jyu-puhe-status").text_content() == "Ääntä ei voitu ladata"
    page.unroute("**/assets/puhe/*.mp3")
    played = page.evaluate("window.__played.length")
    page.locator(".jyu-puhe-play").click()
    page.wait_for_function(f"window.__played.length > {played}")
    assert page.locator(".jyu-puhe-status").text_content() == ""
    assert page.locator(".jyu-puhe-nyt").count() == 1
    assert page.locator(".jyu-puhe-play").get_attribute("aria-label") == "Tauko"


def advance(page, times: int):
    for _ in range(times):
        count = page.evaluate("window.__played.length")
        page.evaluate("window.__advance()")
        page.wait_for_function(f"window.__played.length > {count}")


def test_the_view_does_not_leave_a_link_the_reader_tabbed_to(player):
    """Kohdistuksen siirto on lukijan omaa liikkumista kuten vierityskin:
    seuraava lohko ei saa viedä näkymää pois juuri kohdistetusta linkistä."""
    page, _ = player()
    page.set_viewport_size({"width": 1280, "height": 400})
    page.locator(".jyu-puhe-button").click()
    page.locator("article a[href^='https://example.invalid']").focus()
    before = page.evaluate("scrollY")
    advance(page, 8)
    assert not page.locator(".jyu-puhe-nyt").is_visible() or page.evaluate(
        "document.querySelector('.jyu-puhe-nyt').getBoundingClientRect().top > innerHeight")
    assert page.evaluate("scrollY") == before


def test_the_view_stays_where_the_reader_dragged_it(player):
    """Vierityspalkista vetäminen ei tuota rulla- eikä näppäintapahtumaa,
    vain scroll-tapahtuman."""
    page, _ = player()
    page.set_viewport_size({"width": 1280, "height": 400})
    page.locator(".jyu-puhe-button").click()
    page.evaluate("scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_function("scrollY > 0")
    before = page.evaluate("scrollY")
    advance(page, 1)
    assert page.evaluate("scrollY") == before


def test_the_player_still_follows_the_text_when_the_reader_is_idle(player):
    """Vertailu kahdelle edelliselle: ilman lukijan liikettä näkymä seuraa."""
    page, _ = player()
    page.set_viewport_size({"width": 1280, "height": 400})
    page.locator(".jyu-puhe-button").click()
    advance(page, 8)
    box = page.locator(".jyu-puhe-nyt").bounding_box()
    assert page.evaluate("scrollY") > 0
    assert 0 <= box["y"] < 400


def test_a_focused_element_is_not_left_under_the_bar(player):
    """Kiinteä palkki peittäisi alareunaan kohdistetun elementin; sivun
    vieritysreunus pitää sen palkin yläpuolella."""
    page, _ = player()
    page.set_viewport_size({"width": 1280, "height": 400})
    page.locator(".jyu-puhe-button").click()
    page.locator(".jyu-puhe-play").click()
    page.evaluate("""() => {
      const box = document.querySelector("article summary").getBoundingClientRect();
      scrollBy(0, box.bottom - (innerHeight - 5));
    }""")
    summary = page.locator("article summary")
    bar = page.locator(".jyu-puhe-bar").bounding_box()
    assert summary.bounding_box()["y"] + summary.bounding_box()["height"] > bar["y"]
    summary.focus()
    box = summary.bounding_box()
    assert box["y"] + box["height"] <= bar["y"]


def test_the_bar_does_not_cover_the_contents_button_on_a_narrow_screen(player):
    page, _ = player()
    page.set_viewport_size({"width": 600, "height": 800})
    page.locator(".jyu-puhe-button").click()
    toc = page.locator(".md-sidebar--secondary .md-sidebar-button")
    assert toc.is_visible()
    box = toc.bounding_box()
    bar = page.locator(".jyu-puhe-bar").bounding_box()
    assert box["y"] + box["height"] <= bar["y"]


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_play_icon_stands_out_from_its_button(player, scheme):
    """WCAG 1.4.11: kuvake vähintään 3:1 täytettyä nappia vasten."""
    page, _ = in_scheme(player, scheme)
    page.locator(".jyu-puhe-button").click()
    play = page.locator(".jyu-puhe-play")
    assert play.evaluate(CONTRAST)["text"] >= 3
    play.hover()
    assert play.evaluate(CONTRAST)["text"] >= 3


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_highlight_keeps_inline_code_readable(player, scheme):
    """WCAG 1.4.3: korostus ei saa laskea tekstin sisäisen koodin eikä
    linkin sisäisen koodin kontrastia alle 4,5:1:n."""
    page, _ = in_scheme(player, scheme)
    page.locator(".jyu-puhe-button").click()
    page.locator(".jyu-puhe-next").click()
    page.locator(".jyu-puhe-nyt").evaluate(
        """(block) => block.insertAdjacentHTML("beforeend",
          ' <code id="koe-koodi">koodi</code> <a href="#oma"><code id="koe-linkki">linkki</code></a>')""")
    assert page.locator(".jyu-puhe-nyt").evaluate(CONTRAST)["text"] >= 4.5
    assert page.locator("#koe-koodi").evaluate(CONTRAST)["text"] >= 4.5
    assert page.locator("#koe-linkki").evaluate(CONTRAST)["text"] >= 4.5


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_highlight_has_an_edge_that_stands_out(player, scheme):
    """Pelkkä taustasävy erottuu sivusta heikosti (1,06:1 vaaleassa), joten
    luettavalla lohkolla on reunaviiva, joka erottuu vähintään 3:1."""
    page, _ = in_scheme(player, scheme)
    page.locator(".jyu-puhe-button").click()
    assert page.locator(".jyu-puhe-nyt").evaluate(CONTRAST)["edge"] >= 3


def test_the_highlight_survives_forced_colors(player):
    """Pakotetut värit poistavat taustat ja varjot; ääriviiva jää."""
    page, _ = player()
    page.emulate_media(forced_colors="active")
    page.locator(".jyu-puhe-button").click()
    style = page.locator(".jyu-puhe-nyt").evaluate(
        "(block) => [getComputedStyle(block).outlineStyle, getComputedStyle(block).outlineWidth]")
    assert style[0] == "solid" and float(style[1].removesuffix("px")) >= 2
