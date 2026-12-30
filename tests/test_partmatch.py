import json
from pathlib import Path

import numpy as np
import pytest

from partmatch import catalogue, cli
from partmatch.boms import Line, decode, parse
from partmatch.catalogue import shape, squash
from partmatch.match import Matcher, numbers, one_slip, packages, volts
from partmatch.study import folds, labelled, side, tell, threshold_for

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def matcher():
    return Matcher(catalogue.load(), cli.weights())


def best(matcher, value, description="", footprint=""):
    found, none = matcher.rank(Line("U1", value, description, footprint))
    return (matcher.catalogue.parts[found[0].part].name, found[0].chance, none) if found else ("", 0.0, none)


# 1. Reading lists
@pytest.mark.parametrize("text", [
    "Reference,Value,Footprint,MPN\nU1,LM358,SOIC-8,LM358DR\n",
    '"Refs";"Comment";"Package";"Manufacturer Part Number"\n"U1";"LM358";"SOIC-8";"LM358DR"\n',
    "Source:,C:\\board.sch,,\nDate:,today,,\nDesignator\tValue\tFootprint\tMfr. Part #\nU1\tLM358\tSOIC-8\tLM358DR\n",
])
def test_lists_from_different_tools(text):
    line, = [l for l in parse(text) if l.ref == "U1"]
    assert (line.value, line.footprint, line.mpn) == ("LM358", "SOIC-8", "LM358DR")


def test_a_shop_number_is_not_taken_for_the_part_number():
    line, = parse("Designator,Digi-Key Part Number,Manufacturer Part Number,Manufacturer,Description\nU1,296-1395-5-ND,LM358P,TI,op amp\n")
    assert line.mpn == "LM358P" and line.description == "op amp"


def test_odd_files_do_not_crash():
    assert parse("") == [] and parse("just some notes\nand more") == []
    assert decode("Value,Ω".encode("utf-16")).startswith("Value") and "µ" in decode("10µF".encode("latin-1"))


# 2. Ordering codes
@pytest.mark.parametrize("number,name", [("LM358DR", "LM358"), ("STM32F103C8T6", "STM32F103C8Tx"), ("AP2112K-3.3TRG1", "AP2112K-3.3"), ("BSS138-7-F", "BSS138"),
                                         ("ST USBLC6-2SC6", "USBLC6-2SC6"), ("SN74LVC1G17DBVR", "74LVC1G17")])
def test_ordering_codes_are_ignored(matcher, number, name):
    hit = matcher.catalogue.resolve_line(number)
    assert hit and matcher.catalogue.shapes[hit[0]] == shape(name)


def test_a_longer_number_is_another_part(matcher):
    hit = matcher.catalogue.resolve("LM3580")
    assert hit is None or shape("LM358") != matcher.catalogue.shapes[hit[0]]
    assert matcher.catalogue.resolve("RC0603FR-0710KL") is None


def test_small_x_means_any_character():
    assert shape("STM32F103C8Tx") == "STM32F103C8T?" and shape("MCP4251-xxxx-SL") == "MCP4251????SL" and squash("lm 358-n") == "LM358N"


# 3. Slips
def test_one_slip_is_found_with_less_certainty(matcher):
    right, wrong = best(matcher, "ATMEGA32U4-AU", footprint="TQFP-44"), best(matcher, "ATMEGA23U4-AU", footprint="TQFP-44")
    assert right[0].startswith("ATmega32U4") and right[1] > wrong[1]
    assert best(matcher, "USBLC6-2SCG", footprint="SOT-23-6")[1] < cli.weights()["cut_off"]


@pytest.mark.parametrize("a,b,yes", [("LM358", "LM358", False), ("LM385", "LM358", True), ("LM35", "LM358", True), ("LM3588", "LM358", True), ("LM394", "LM358", False), ("LM368", "LM358", True)])
def test_what_counts_as_one_slip(a, b, yes):
    assert one_slip(a, b) is yes


# 4. Package and voltage decide
def test_voltage_picks_the_variant(matcher):
    for v in ("3.3", "5.0"):
        found, _ = matcher.rank(Line("U1", "AMS1117", f"LDO regulator {v}V fixed", "SOT-223"))
        assert matcher.catalogue.parts[found[0].part].name == f"AMS1117-{v}"


def test_package_words():
    assert packages("Package_SO:SOIC-8_3.9x4.9mm") == {"SOIC8"} and "SOT23" in packages("TSOT-23-5") and packages("PDIP-8") == packages("DIP-8")
    assert volts("LDO 3V3 out, 15V max, 100mV") == {3.3, 15.0}
    assert "LM358" in numbers("LM 358 dual") and numbers("SOT-23 100nF") == [] 


# 5. Not in the catalogue
@pytest.mark.parametrize("value,description,footprint", [
    ("10k", "Resistor 1% 0603", "R_0603_1608Metric"), ("100nF", "Ceramic capacitor 50V X7R", "C_0402"), ("USB4105-GF-A", "USB-C receptacle", "USB_C_Receptacle"),
    ("", "", ""), ("QZX9931-77B", "mystery chip", "QFN-32")])
def test_unknown_parts_are_never_accepted(matcher, value, description, footprint):
    assert best(matcher, value, description, footprint)[1] < cli.weights()["cut_off"]


# 6. A fair study
def test_the_answer_is_not_in_the_text_shown():
    line = Line("U1", "op amp", "dual", "SOIC-8", mpn="LM358DR")
    assert "LM358" not in line.text


def test_the_matcher_ignores_the_answer(matcher):
    shown = matcher.rank(Line("U1", "op amp", "dual", "SOIC-8", mpn="LM358DR"))
    assert shown == matcher.rank(Line("U1", "op amp", "dual", "SOIC-8", mpn="NE555"))


def test_one_owner_is_never_on_both_sides(matcher):
    assert side("Someone__board-a") == side("someone__board-b")
    rows = labelled([Line("U1", f"x{k}", "", "", "LM358DR", f"owner{k % 7}__r{k}") for k in range(50)], matcher.catalogue)
    for k in range(7):
        assert sum(any(l.source.startswith(f"owner{k}__") for (l, _), h in zip(rows, held) if h) for held in folds(rows)) == 1


def test_cut_off_keeps_the_precision_and_does_not_split_ties():
    chance, right = np.array([0.99, 0.9, 0.9, 0.8]), np.array([True, True, False, True])
    assert threshold_for(chance, right, 0.99) == 0.99
    assert threshold_for(np.array([0.9, 0.9]), np.array([True, False]), 0.99) > 1


def test_counts_by_hand():
    got = tell(np.array([0.9, 0.8, 0.2]), np.array([True, False, True]), np.array([True, True, True]), 0.5)
    assert got["accepted"] == 2 and got["precision"] == 0.5 and got["no_touch"] == round(1 / 3, 4)


# 7, demo and command line
def test_demo_is_offline_and_self_contained(tmp_path, monkeypatch, capsys):
    for name in ("examples", "study"):
        (tmp_path / name).symlink_to(ROOT / name)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["demo"]) == 0
    page = (tmp_path / "demo" / "index.html").read_text()
    assert "__DATA__" not in page and "<link" not in page and "src=" not in page
    study = json.loads((ROOT / "study" / "results.json").read_text())
    assert {"partmatch", "exact lookup", "nearest spelling"} <= set(study["methods"])


def test_bom_command_writes_a_csv(tmp_path, capsys):
    (tmp_path / "in.csv").write_text("Ref,Value,Footprint,MPN\nU1,mcu,LQFP-48,STM32F103C8T6\nR1,10k,0603,\n")
    assert cli.main(["bom", str(tmp_path / "in.csv"), "--out", str(tmp_path / "out.csv")]) == 0
    out = (tmp_path / "out.csv").read_text()
    assert "STM32F103C8Tx" in out and "not in catalogue" in out
    (tmp_path / "bad.csv").write_text("hello\n")
    assert cli.main(["bom", str(tmp_path / "bad.csv")]) == 2 and cli.main(["bom", str(tmp_path / "none.csv")]) == 2
