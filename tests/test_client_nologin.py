"""Tests with a non-login client."""

from pathlib import Path

import pytest

from HinetPy import Client
from HinetPy.client import _parse_code


# http://docs.pytest.org/en/latest/fixture.html
# @pytest.fixture is better, but pytest prior 2.10 doesn't support
@pytest.fixture(scope="module")
def client():
    return Client()


class TestClientOthersClass:
    def test_parse_code(self, client):
        assert _parse_code("0101") == ("01", "01", "0")
        assert _parse_code("0103A") == ("01", "03A", "0")
        assert _parse_code("010503") == ("01", "05", "010503")
        assert _parse_code("030201") == ("03", "02", "030201")

        with pytest.raises(ValueError):
            _parse_code("01013")

    def test_info(self, client):
        client.info()
        client.info("0101")

    def test_string(self, client):
        print(client)


class TestContinuousWaveformBatches:
    """Requests are sent and downloaded in batches of 100 sub-requests."""

    @pytest.fixture
    def server(self, client, monkeypatch, tmp_path):
        """
        Replace the server and catwin32, and record the calls made to them.
        """
        calls = {"requested": [], "downloaded": [], "merged": []}

        def request(_code, starttime, _span):
            calls["requested"].append(starttime.strftime("%Y%m%d%H%M"))
            return calls["requested"][-1]

        def download(job):
            calls["downloaded"].append(job.id)
            Path(f"{job.id}.cnt").touch()
            Path("01_01_20200101.euc.ch").touch()
            return [f"{job.id}.cnt"], "01_01_20200101.euc.ch"

        monkeypatch.chdir(tmp_path)
        # get_continuous_waveform() caches these on the shared client
        monkeypatch.setattr(client, "_code", None)
        monkeypatch.setattr(client, "_max_span", 0)
        monkeypatch.setattr(client, "_get_allowed_span", lambda _code: 5)
        monkeypatch.setattr(client, "_request_cont_waveform", request)
        monkeypatch.setattr(client, "_download_cont_waveform", download)
        monkeypatch.setattr(
            "HinetPy.client.merge", lambda data, _total: calls["merged"].extend(data)
        )
        return calls

    @pytest.mark.parametrize("njobs", [1, 100, 101, 288])
    def test_each_subrequest_is_downloaded_once(self, client, server, njobs):
        data, ctable = client.get_continuous_waveform(
            "0101", "202001010000", njobs * 5, max_span=5
        )
        assert data == f"0101_202001010000_{njobs * 5}.cnt"
        assert ctable == "0101_20200101.ch"
        assert len(server["requested"]) == njobs
        assert sorted(server["downloaded"]) == server["requested"]
        assert server["merged"] == [f"{id_}.cnt" for id_ in server["requested"]]

    def test_failed_subrequest_in_second_batch(self, client, server, monkeypatch):
        request = client._request_cont_waveform

        def fail_on_last(code, starttime, span):
            id_ = request(code, starttime, span)
            return None if len(server["requested"]) == 101 else id_

        monkeypatch.setattr(client, "_request_cont_waveform", fail_on_last)
        assert client.get_continuous_waveform(
            "0101", "202001010000", 505, max_span=5
        ) == (None, None)
        assert server["merged"] == []
