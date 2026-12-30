import importlib.util, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("clap", os.path.join(ROOT, "scripts", "clap-trigger.py"))
clap = importlib.util.module_from_spec(spec); spec.loader.exec_module(clap)


def run(times):
    d = clap.ClapDetector()
    return [t for t in times if d.feed(0.5, t)]


def test_claps():
    assert run([1.0, 1.02, 1.5]) == [1.5]              # zwei Klatscher, einer mit Nachhall
    assert run([1.0, 3.0]) == []                       # zu weit auseinander
    assert run([1 + i * 0.02 for i in range(100)]) == []  # Dauerlaerm
    assert run([1.0, 1.5, 2.0, 2.5, 30.0, 30.5]) == [1.5, 30.5]  # Pause, dann wieder bereit
    assert clap.ClapDetector().feed(0.05, 1.0) is False
