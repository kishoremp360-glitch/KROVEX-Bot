from pathlib import Path

from bot.services.echo_memory import EchoMemoryService


def test_echo_memory_guild_and_dm_scope_isolation(tmp_path: Path):
    svc = EchoMemoryService(tmp_path / "echo.sqlite")
    svc.remember("guild:1", title="g1", description="guild one")
    svc.remember("guild:2", title="g2", description="guild two")
    svc.remember("dm:100", title="u1", description="user one private")
    svc.remember("dm:200", title="u2", description="user two private")

    g1 = svc.recall("guild:1", keyword="")
    g2 = svc.recall("guild:2", keyword="")
    d1 = svc.recall("dm:100", keyword="")
    d2 = svc.recall("dm:200", keyword="")

    assert {x["title"] for x in g1} == {"g1"}
    assert {x["title"] for x in g2} == {"g2"}
    assert {x["title"] for x in d1} == {"u1"}
    assert {x["title"] for x in d2} == {"u2"}
