"""JB provider chain (api/_jb/providers.js): the JavaScript tests run with the Node that ships inside Playwright, so no separate Node install is needed."""
import os, pathlib, subprocess, pytest
ROOT = pathlib.Path(__file__).resolve().parent.parent


def node():
    import playwright
    p = pathlib.Path(playwright.__file__).parent / "driver" / "node"
    return str(p) if p.exists() else None


@pytest.mark.skipif(node() is None, reason="no Node available")
def test_provider_chain_tests_pass():
    r = subprocess.run([node(), "--test", str(ROOT / "chatbot" / "tests-js" / "providers.test.js")], capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert r.returncode == 0, (r.stdout + r.stderr)[-2500:]


def test_the_module_lives_under_an_underscore_folder_so_it_is_not_a_function():
    assert (ROOT / "api" / "_jb" / "providers.js").exists()
    fns = [p.name for p in (ROOT / "api").iterdir() if p.is_file() and p.suffix in (".js", ".py") and not p.name.startswith("_")]
    assert len(fns) <= 11, ("Vercel Hobby allows 12 functions; JB needs one", fns)
