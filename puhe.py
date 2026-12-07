"""Ääneenluvun äänet pilvipalvelun puhesynteesillä (Azure Speech).

    ./run.sh puhe                        # kaikki: valitut sivut ja vaiheittaiset ohjeet
    ./run.sh puhe ../src/tyokalut.md     # vain annetut sivut
    ./run.sh puhe --teksti               # luettavat tekstit ja hinta-arvio, ei ääniä
    ./run.sh puhe --ei-julkaisua         # äänet varastoon, mutta ei committia eikä pushia

Koko sivun ääneenluku (kirja.toml: [puhe] sivut): convert.py paloittelee
sivun lopullisen Markdownin lohkoiksi (speech_units), ja jokaisesta lohkosta
tulee oma leike äänivarastoon (convert.SPEECH_STORE): <tunniste>.mp3, jossa
tunniste on convert.speech_clip. Leike tehdään vain, jos sitä ei vielä ole,
joten korjauksen jälkeen syntetisoidaan vain muuttunut kappale. Varasto on
erillisen repon (kirja.toml: [puhe] repo) klooni, koska äänet kasvattaisivat
kirjan repoa; ajo kloonaa sen tarvittaessa, ja uudet leikkeet committoidaan
ja pushataan sinne heti, jotta seuraava julkaisu (pages.yml) saa ne.

Vaiheittainen ohje: jos sivun <walkthrough>-tagissa on audio, jokaisesta
vaiheesta tulee samanlainen leike samaan varastoon. Luettava teksti on
convert.py:n walkthrough_speech: sama, josta käännös laskee vaiheen leikkeen
(walkthrough_audio).

Avain ja alue (Azure-portaalissa Speech-resurssin Keys and Endpoint -sivulta)
luetaan avaintiedostosta KEY_FILE, jonka rivit ovat AZURE_SPEECH_KEY=... ja
AZURE_SPEECH_REGION=... Samannimiset ympäristömuuttujat ohittavat tiedoston.
Tiedosto on kotihakemistossa, ei kirjan repossa, eikä avainta tallenneta
muualle.
"""

import argparse
import os
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path

import convert

FORMAT = convert.SPEECH_FORMAT
ssml = convert.ssml

# Hinta-arvio --tekstille: Azuren neuroäänet noin 15 dollaria miljoonalta
# merkiltä (tarkista hinnasto; ilmaistaso 0,5 miljoonaa merkkiä kuukaudessa).
PRICE_PER_MILLION = 15

# MP3:n koko merkkiä kohden FORMATilla, mitattu git-ht-ohjeen äänistä.
BYTES_PER_CHARACTER = 475


# Avaintiedosto on vain käyttäjän luettavissa (chmod 600). Shellin
# käynnistystiedostossa avain periytyisi jokaiselle prosessille; täältä sen
# lukee vain tämä ohjelma.
KEY_FILE = Path.home() / ".config" / "secrets" / "azure-speech.env"


def key_file_values() -> dict[str, str]:
    """Avaintiedoston rivit NIMI=arvo; myös shellin muoto export NIMI="arvo".
    Tyhjä, jos tiedostoa ei ole tai sitä ei voi lukea."""
    try:
        lines = KEY_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    values = {}
    for line in lines:
        name, separator, value = line.strip().removeprefix("export ").partition("=")
        if separator and not name.startswith("#"):
            values[name.strip()] = value.strip().strip("\"'")
    return values


def azure(document: str) -> bytes:
    """SSML-dokumentti Azure Speechin REST-rajapinnalla MP3:ksi."""
    stored = key_file_values()
    key = os.environ.get("AZURE_SPEECH_KEY") or stored.get("AZURE_SPEECH_KEY")
    region = os.environ.get("AZURE_SPEECH_REGION") or stored.get("AZURE_SPEECH_REGION")
    if not key or not region:
        raise SystemExit(
            f"Azure Speechin avain tai alue puuttuu. Kirjoita tiedostoon {KEY_FILE} rivit\n"
            "AZURE_SPEECH_KEY=... ja AZURE_SPEECH_REGION=... (Azure-portaali: Speech-resurssi,\n"
            "Keys and Endpoint) tai aseta samannimiset ympäristömuuttujat.")
    request = urllib.request.Request(
        f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
        data=document.encode("utf-8"),
        headers={
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": FORMAT,
            "User-Agent": f"{convert.BOOK_NAME}-puhe",
        })
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


# --- Koko sivun ääneenluku -----------------------------------------------------

def page_text(source_path: str) -> str:
    """Sivun lopullinen Markdown kuten convert.py:n mainissa."""
    return convert.convert_page(convert.SRC / source_path, source_path).text


def refresh_clips(texts: list[str], synthesize: Callable[[str], bytes] = azure,
                  log: Callable[[str], None] = print) -> list[str]:
    """Tee puuttuvat leikkeet varastoon. -> tehtyjen tunnisteet.

    Tiedosto kirjoitetaan valmiina, joten keskeytynyt ajo ei menetä tehtyjä:
    tiedostot itse ovat tila.
    """
    convert.SPEECH_STORE.mkdir(parents=True, exist_ok=True)
    done: list[str] = []
    for text in dict.fromkeys(texts):
        clip = convert.speech_clip(text)
        file = convert.SPEECH_STORE / f"{clip}.mp3"
        if file.is_file():
            continue
        log(f"{clip}: {text[:70]}")
        partial = file.with_suffix(".osittainen")
        partial.write_bytes(synthesize(convert.ssml(text)))
        partial.replace(file)
        done.append(clip)
    return done


def step_texts(source_path: str) -> dict[str, str]:
    """Vaiheittaisen ohjeen vaiheiden luettavat tekstit (kohtaus -> teksti)."""
    return convert.walkthrough_speech((convert.SRC / source_path).read_text(encoding="utf-8"))[1]


def show_texts(pages: Sequence[str], walkthroughs: Sequence[str] = (),
               log: Callable[[str], None] = print) -> tuple[int, int]:
    """--teksti: sivujen yksiköt, ohjeiden vaiheet ja yhteenveto. -> (uniikit
    merkit, puuttuvat merkit).

    Puuttuva leike merkitään tähdellä.
    """
    clips = convert.available_clips() or set()
    seen: dict[str, bool] = {}

    def show(source_path: str, rows: list[tuple[str, str]]) -> None:
        log(f"== {source_path}")
        for kind, spoken in rows:
            missing = convert.speech_clip(spoken) not in clips
            seen[spoken] = missing
            log(f"{'*' if missing else ' '} [{kind}] {spoken}")

    for source_path in pages:
        text = page_text(source_path)
        units, tab_sets = convert.speech_units(text)
        rows = [(unit.kind, unit.text) for unit in units]
        for labels in tab_sets:
            announcement, choices = convert.tab_set_speech(labels)
            rows += [("välilehdet", announcement)] + [("valinta", t) for t in choices.values()]
        show(source_path, rows)
    for source_path in walkthroughs:
        show(source_path, [(f"vaihe {scene}", spoken)
                           for scene, spoken in step_texts(source_path).items()])
    total = sum(len(spoken) for spoken in seen)
    missing = sum(len(spoken) for spoken, absent in seen.items() if absent)
    log(f"\n{len(seen)} leikettä, {total} merkkiä; puuttuu {sum(seen.values())} leikettä, "
        f"{missing} merkkiä (noin {missing * PRICE_PER_MILLION / 1e6:.2f} $, "
        f"{missing * BYTES_PER_CHARACTER / 1e6:.1f} Mt)")
    return total, missing


# --- Äänivarasto ---------------------------------------------------------------

def run_git(*arguments: str) -> subprocess.CompletedProcess:
    """git varaston hakemistossa (kloonaus ylähakemistossa)."""
    folder = convert.SPEECH_STORE
    cwd = folder if (folder / ".git").exists() else folder.parent
    return subprocess.run(["git", *arguments], cwd=cwd, capture_output=True, text=True)


def ensure_store(git: Callable[..., subprocess.CompletedProcess] = run_git,
                 log: Callable[[str], None] = print) -> bool:
    """Varasto ajan tasalle: klooni, jos puuttuu, muuten pull. -> onko se repo."""
    folder = convert.SPEECH_STORE
    if (folder / ".git").exists():
        # Tyhjässä (juuri luodussa) repossa ei ole vielä mitään haettavaa.
        if git("rev-parse", "--verify", "--quiet", "HEAD").returncode == 0:
            pulled = git("pull", "--ff-only", "--quiet")
            if pulled.returncode:
                log(f"varoitus: varaston päivitys epäonnistui: {pulled.stderr.strip()}")
        return True
    if not convert.SPEECH_REPO:
        log(f"varoitus: kirja.toml:ssa ei ole [puhe] repo -osoitetta; äänet vain "
            f"paikallisesti kansioon {folder}")
        return False
    if folder.exists() and any(folder.iterdir()):
        # Tavallisesti leikkeet tehtiin ennen kuin repo lisättiin kirja.toml:iin.
        # Niitä ei poisteta: ne maksoivat, ja kloonin .git siirretään niiden päälle.
        temporary = f"{folder}.klooni"
        raise SystemExit(
            f"Kansiossa {folder} on jo tiedostoja, mutta se ei ole äänivaraston\n"
            f"({convert.SPEECH_REPO}) klooni, joten varastoa ei voi kloonata sinne.\n"
            f"Leikkeet on ehkä tehty ennen kuin [puhe] repo lisättiin kirja.toml:iin.\n"
            f"Liitä kansio varastoon leikkeitä menettämättä:\n\n"
            f"  git clone --no-checkout {convert.SPEECH_REPO} {temporary}\n"
            f"  mv {temporary}/.git {folder}/ && rmdir {temporary}\n"
            f"  git -C {folder} reset --quiet && git -C {folder} checkout -- .\n\n"
            f"Aja sitten puhe uudelleen: se tekee vain puuttuvat leikkeet ja pushaa uudet.")
    log(f"kloonataan {convert.SPEECH_REPO} -> {folder}")
    cloned = git("clone", "--depth", "1", convert.SPEECH_REPO, str(folder))
    if cloned.returncode:
        raise SystemExit(f"varaston kloonaus epäonnistui: {cloned.stderr.strip()}")
    return True


def publish(git: Callable[..., subprocess.CompletedProcess] = run_git,
            log: Callable[[str], None] = print) -> bool:
    """Varaston uudet leikkeet (myös keskeytyneen ajon) repoon: commit ja
    push. Leikkeet ovat sisällön mukaan nimettyjä, joten toisen tekijän samaan
    aikaan pushaamat eivät ole ristiriidassa: hylätty push yritetään kerran
    uudelleen rebasen jälkeen. -> onnistuiko."""
    listed = git("ls-files", "--others", "--exclude-standard", "--", "*.mp3")
    new = listed.stdout.split()
    if not new:
        return True
    git("add", "--", *new)
    committed = git("commit", "--quiet", "-m", f"{len(new)} uutta leikettä")
    if committed.returncode:
        log(f"varoitus: commit epäonnistui: {committed.stderr.strip()}")
        return False
    branch = git("branch", "--show-current").stdout.strip()
    for attempt in range(2):
        pushed = git("push", "--quiet", "origin", "HEAD")
        if not pushed.returncode:
            log(f"{len(new)} leikettä pushattu varastoon")
            return True
        if attempt == 0:
            git("pull", "--rebase", "--quiet", "origin", branch)
    log(f"varoitus: push epäonnistui: {pushed.stderr.strip()}; aja git push "
        f"kansiossa {convert.SPEECH_STORE}")
    return False


# --- Komento -------------------------------------------------------------------

def source_path(page: Path) -> str:
    """Komentorivin sivu (esim. ../src/sivu.md) polkuna lähdepuusta."""
    try:
        return page.resolve().relative_to(convert.SRC.resolve()).as_posix()
    except ValueError:
        raise SystemExit(f"{page} ei ole lähdepuussa {convert.SRC}") from None


def all_pages() -> tuple[list[str], list[str]]:
    """Kirjan valitut sivut ja vaiheittaiset ohjeet, joilla on ääni.
    -> (sivut, ohjeiden sivut), polut lähdepuusta."""
    pages, walkthroughs = [], []
    for origin in sorted(convert.SRC.rglob("*.md")):
        path = origin.relative_to(convert.SRC).as_posix()
        if not convert.is_page(path):
            continue
        if convert.is_speech_page(path):
            pages.append(path)
        text = origin.read_text(encoding="utf-8")
        if "<walkthrough" in text and convert.walkthrough_speech(text)[0]:
            walkthroughs.append(path)
    return pages, walkthroughs


def main() -> int:
    parser = argparse.ArgumentParser(description="Ääneenluvun äänet (Azure Speech)")
    parser.add_argument("pages", type=Path, nargs="*",
                        help="lähteen sivut, esim. ../src/tyokalut.md (oletus: kaikki)")
    parser.add_argument("--teksti", action="store_true",
                        help="näytä luettavat tekstit ja hinta-arvio tekemättä ääniä")
    parser.add_argument("--ei-julkaisua", action="store_true",
                        help="älä committoi äläkä pushaa uusia leikkeitä varastoon")
    args = parser.parse_args()
    pages, walkthroughs = all_pages()
    if args.pages:
        chosen = [source_path(page) for page in args.pages]
        for path in chosen:
            if path not in pages and path not in walkthroughs:
                print(f"{path}: ei kirja.toml:n [puhe] sivut -listalla eikä vaiheittaista "
                      "ohjetta, jolla on audio-attribuutti", file=sys.stderr)
                return 1
        pages = [path for path in pages if path in chosen]
        walkthroughs = [path for path in walkthroughs if path in chosen]
    if args.teksti:
        show_texts(pages, walkthroughs)
        return 0
    repo = ensure_store() if pages or walkthroughs else False
    status = 0
    done: list[str] = []
    try:
        texts = [text for path in pages for text in convert.speech_texts(page_text(path))]
        texts += [text for path in walkthroughs for text in step_texts(path).values()]
        done = refresh_clips(texts)
    except urllib.error.HTTPError as error:
        # Azure vastaa 401 (vanhentunut avain) tyhjällä rungolla, jolloin syy
        # on tilakoodin selite. Ennen virhettä tehdyt leikkeet on jo lueteltu.
        detail = error.read().decode(errors="replace").strip() or error.reason
        print(f"puhepalvelu vastasi {error.code}: {detail}\najo keskeytyi; tehdyt leikkeet "
              "ovat varastossa ja seuraava ajo jatkaa puuttuvista", file=sys.stderr)
        status = 1
    else:
        print(f"tehty {len(done)} leikettä" if done else "sivujen äänet ovat ajan tasalla")
    # Keskeytyneenkin ajon valmiit leikkeet julkaistaan.
    if repo and not args.ei_julkaisua and not publish():
        status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
