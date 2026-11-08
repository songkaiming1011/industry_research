"""Explicit online smoke test. Never contact Tushare during collection."""
import os

import pytest


@pytest.mark.online
def test_tushare_connection():
    token = os.environ.get("TUSHARE_TOKEN", "")
    assert token, "Online test requires TUSHARE_TOKEN in the environment"
    import tushare as ts
    result = ts.pro_api(token).stock_basic(
        exchange="", list_status="L", fields="ts_code,symbol,name,area,industry,list_date",
    )
    assert not result.empty, "Tushare returned no securities"
    assert {"ts_code", "name"}.issubset(result.columns)


def main():
    return pytest.main([__file__, "-m", "online", "-q"])


if __name__ == '__main__':
    raise SystemExit(main())
