"""The cover ribbon (the blue wave) and the cover layout are the approved design of the Sprint 25 retrospective (Chetan, 25 Dec 2026: "make sure the design of wave stays same in all reports").
This hash covers the RIBBON svg and every .cover CSS rule in scripts/retro_pdf.py. If it changes on purpose, rebuild the real Sprint 24 and 25 PDFs, look at the cover, then update the hash here in the same commit."""
import hashlib, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import retro_pdf as R
APPROVED = "af70f96dab38d935da80eca87f645b5374db27c8af0ba1f03530ec0ad07705c2"


def test_cover_ribbon_and_cover_layout_are_the_approved_design():
    css = [l for l in (ROOT / "scripts" / "retro_pdf.py").read_text().split("\n") if l.startswith(".cover")]
    assert hashlib.sha256((R.RIBBON + "\n".join(css)).encode()).hexdigest() == APPROVED, "the cover ribbon or cover CSS changed: compare with git tag retro-generation-good-25dec"


def test_every_cover_uses_the_one_ribbon_constant():
    M = None
    src = (ROOT / "scripts" / "retro_pdf.py").read_text()
    assert src.count("{RIBBON}") == 1 and src.count("RIBBON = ") == 1, "one ribbon, used by the one cover builder"
