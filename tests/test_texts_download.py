"""Entpacken der Rohdaten aus den Releases (beide Archivformate)."""

import io
import tarfile

import httpx
import pytest

from pipeline.texts.download import choose_releases, download, extract, extract_all


def _archive(paths: list[str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name in paths:
            data = b"{}"
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


@pytest.mark.parametrize(
    "prefix", ["", "nr/session_5216/"], ids=["Abruf zuoberst", "Rat und Session davor"]
)
def test_extract_finds_snapshot(tmp_path, prefix):
    archive = _archive(["QUELLE.txt", f"{prefix}20261206T215534Z/businesses/20260046_de.json"])
    target = extract(archive, "nr", 5216, tmp_path)
    assert target == tmp_path / "parl_ws" / "nr" / "session_5216" / "20261206T215534Z"
    assert (target / "businesses" / "20260046_de.json").exists()


def test_extract_refuses_two_snapshots(tmp_path):
    archive = _archive(["20261206T215534Z/a.json", "20261206T184921Z/a.json"])
    with pytest.raises(RuntimeError):
        extract(archive, "nr", 5216, tmp_path)


LEG_ARCHIVE = [
    "QUELLE.txt",
    "nr/session_5215/20261207T084720Z/businesses/20260001_de.json",
    "nr/session_5216/20261210T060102Z/businesses/20260002_de.json",
    "sr/session_5216/20261210T060102Z/businesses/20260003_de.json",  # falscher Rat
]


def test_extract_legislature_archive(tmp_path):
    paths = extract_all(_archive(LEG_ARCHIVE), "nr", None, tmp_path)
    assert paths == [
        tmp_path / "parl_ws" / "nr" / "session_5215" / "20261207T084720Z",
        tmp_path / "parl_ws" / "nr" / "session_5216" / "20261210T060102Z",
    ]
    assert not (tmp_path / "parl_ws" / "sr").exists()
    # Nur eine Session; vorhandene Ordner bleiben unverändert
    again = extract_all(_archive(LEG_ARCHIVE), "nr", None, tmp_path, only_session=5216)
    assert again == paths[1:]
    with pytest.raises(RuntimeError, match="5201"):
        extract_all(_archive(LEG_ARCHIVE), "nr", None, tmp_path, only_session=5201)


def test_extract_skips_open_businesses(tmp_path):
    """Snapshot offener Geschäfte im Release: gehört zu keiner Session, KI-Texte lesen ihn nicht."""
    extra = "nr/businesses_leg52/20261221T060500Z/businesses/20260009_de.json"
    paths = extract_all(_archive([*LEG_ARCHIVE, extra]), "nr", None, tmp_path)
    assert {p.parent.name for p in paths} == {"session_5215", "session_5216"}


def _release(tag: str, asset_id: int) -> dict:
    return {"tag_name": tag, "assets": [{"name": "rohdaten.tar.gz", "id": asset_id}]}


RELEASES = [
    _release("daten-nr-5216-20261206T232700Z", 1),
    _release("daten-nr-leg52-20261208T123120Z", 2),
    _release("daten-nr-leg52-20261207T091528Z", 3),
    _release("daten-sr-leg52-20261210T060102Z", 4),
    _release("daten-sr-5216-20261211T000000Z", 5),
    _release("daten-nr-leg51-20231201T000000Z", 6),
    {"tag_name": "web-20261210", "assets": []},
]


def test_choose_releases():
    def tags(**kw):
        return [r.tag for r in choose_releases(RELEASES, {"nr", "sr"}, **kw)]

    # Neuster Release je Rat, gleich welcher Art
    assert tags() == ["daten-nr-leg52-20261208T123120Z", "daten-sr-5216-20261211T000000Z"]
    assert tags(legislature=52) == [
        "daten-nr-leg52-20261208T123120Z",
        "daten-sr-leg52-20261210T060102Z",
    ]
    # Session: Release der Session oder der Legislatur, die sie enthält, der neuere
    assert tags(session=5216) == [
        "daten-nr-leg52-20261208T123120Z",
        "daten-sr-5216-20261211T000000Z",
    ]
    assert tags(session=5203) == [
        "daten-nr-leg52-20261208T123120Z",
        "daten-sr-leg52-20261210T060102Z",
    ]
    assert tags(session=5110) == ["daten-nr-leg51-20231201T000000Z"]


def test_download_through_the_rest_api(tmp_path):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, request.headers.get("accept")))
        if request.url.path.endswith("/releases"):
            return httpx.Response(200, json=RELEASES)
        assert request.url.path.endswith("/releases/assets/2")
        assert request.headers["accept"] == "application/octet-stream"
        return httpx.Response(200, content=_archive(LEG_ARCHIVE))

    paths = download(
        {"nr"},
        session=5216,
        raw=tmp_path,
        transport=httpx.MockTransport(handler),
        auth="token-test",
    )
    assert paths == [tmp_path / "parl_ws" / "nr" / "session_5216" / "20261210T060102Z"]
    assert len(seen) == 2
