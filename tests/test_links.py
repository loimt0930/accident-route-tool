from urllib.parse import parse_qs, urlparse

import pytest

from routerisk.geocode import COMMON_KIND, Place
from routerisk.links import decode_point, encode_point, report_url
from routerisk.places import PLACES


def test_common_place_encodes_as_its_name_and_back():
    p = Place("松山車站", PLACES["松山車站"], COMMON_KIND)
    assert encode_point(p) == "松山車站"
    assert decode_point("松山車站") == p


def test_other_place_encodes_as_coordinates_and_back():
    p = Place("新生南路三段（大安區）", (121.534567, 25.019876), "highway:primary")
    text = encode_point(p)
    assert text == "121.53457,25.01988"
    back = decode_point(text)
    assert back.lonlat == pytest.approx((121.53457, 25.01988))
    assert back.kind == "網址" and "25.0199" in back.label


@pytest.mark.parametrize("text", ["", "   ", "不存在的地方", "1,2,3", "121.5,", "abc,def"])
def test_unreadable_text_decodes_to_none(text):
    assert decode_point(text) is None


def test_report_url_prefills_a_github_issue():
    a = Place("臺大正門", PLACES["臺大正門"], COMMON_KIND)
    b = Place("新生南路三段（大安區）", (121.53457, 25.01988), "highway:primary")
    url = report_url(a, b)
    parsed = urlparse(url)
    assert url.startswith("https://github.com/loimt0930/accident-route-tool/issues/new?")
    q = parse_qs(parsed.query)
    assert "臺大正門" in q["title"][0] and "新生南路三段" in q["title"][0]
    assert "121.53457,25.01988" in q["body"][0]
