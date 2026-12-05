import json
import re
import time
from pathlib import Path
from engine import processor, storage

REPO = Path(__file__).resolve().parent.parent


def gaz():
    return json.loads((REPO / "config/countries.json").read_text(encoding="utf-8"))


def iso(text):
    return processor.find_countries(text, gaz())[0]


def test_common_names_aliases_demonyms_and_capitals():
    assert iso("Brazil and Australia sign trade pact") == {"BRA", "AUS"}
    assert iso("Russian forces advance as Moscow denies, Kyiv says") == {"RUS", "UKR"}
    assert iso("The U.S. and the UK warn Tehran") == {"USA", "GBR", "IRN"}
    assert iso("Turkey, Türkiye and Ivory Coast") == {"TUR", "CIV"}
    assert iso("Congo and the Republic of the Congo") == {"COD", "COG"}


def test_longest_name_wins_no_double_counting():
    assert iso("South Sudan faces famine") == {"SSD"}
    assert iso("Papua New Guinea and Guinea-Bissau") == {"PNG", "GNB"}
    assert iso("Nigeria and Niger") == {"NGA", "NER"}
    assert iso("Northern Ireland and Ireland") == {"GBR", "IRL"}


def test_ambiguous_names_and_lowercase_words_not_matched():
    assert iso("Georgia primary results; chad and us talk about turkey recipes") == set()


def test_every_gazetteer_country_has_globe_metadata():
    js = (REPO / "public/globe_data.js").read_text(encoding="utf-8")
    world = json.loads(js[js.index("window.PSY_GLOBE=") + len("window.PSY_GLOBE="):js.rindex(";")])
    codes = {v[0] for v in gaz()["countries"].values()}
    assert codes <= set(world["meta"]), sorted(codes - set(world["meta"]))[:10]
    assert len(world["meta"]) >= 230 and len(world["countries"]) >= 170
    conts = {"north_america", "south_america", "europe", "africa", "asia", "oceania", "other"}
    for k, (name, lat, lon, cont) in world["meta"].items():
        assert -90 <= lat <= 90 and -180 <= lon <= 180 and cont in conts, k
    assert {world["meta"][i][3] for i in ("BRA", "USA", "FRA", "NGA", "CHN", "AUS")} == {"south_america", "north_america", "europe", "africa", "asia", "oceania"}


def test_detection_is_fast_enough_for_full_reprocessing():
    g, text = gaz(), "Russian forces advance near Kyiv while Brazil and Australia discuss trade with the U.S. and China"
    t = time.time()
    for _ in range(20000):
        processor.find_countries(text, g)
    assert time.time() - t < 8